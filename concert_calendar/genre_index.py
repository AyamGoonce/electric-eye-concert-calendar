from __future__ import annotations

import json
import re
from pathlib import Path

from concert_calendar.content_index import (
    load_artist_identity_overrides,
    _genre_only_identity,
    _canonical_electric_eye_article_url,
    normalize_artist,
)
from concert_calendar.genre_external import (
    apple_detailed_lookup,
    musicbrainz_relationship_genres,
    resolve_musicbrainz_genres,
    wikidata_detailed_lookup,
)
from concert_calendar.genres import (
    canonicalize_genre_term,
    build_browse_genre_groups,
    genre_parent_chain,
    load_genre_taxonomy,
)


MAPPINGS_PATH = Path(__file__).with_name("genre_mappings.json")


SAFE_BROAD_FALLBACKS = {
    "Pop": "Pop",
    "Electronic": "Electronic",
    "Hip-hop / Rap": "Hip-Hop",
    "R&B / Soul / Funk": "R&B / Soul / Funk",
    "Chanson Française / Variétés": "Chanson Française",
    "Reggae / Dub / Ska": "Reggae / Dub / Ska",
    "Comedy / Spoken Word": "Comedy / Spoken Word",
    "Classical / Orchestral": "Classical",
    "Soundtracks / Film & Gaming": "Soundtrack",
    "Musicals / Musical Theatre": "Musical Theatre",
    "Experimental / Avant-Garde": "Experimental",
}


EVIDENCE_PATTERNS = (
    re.compile(r"dominant MusicBrainz tags:\s*(.+?)(?:\.$|$)", re.I),
    re.compile(r"Exact Bandcamp artist match; tags:\s*(.+?)(?:\.$|$)", re.I),
    re.compile(r"Wikidata genres:\s*(.+?)(?:\.$|$)", re.I),
    re.compile(
        r"subgenres map to one defensible public bucket:\s*(.+?)(?:\.$|$)",
        re.I,
    ),
    re.compile(
        r"described as an?\s+([a-z0-9 &'/-]+?)\s+(?:band|artist|group|act|musician)(?:\.|$)",
        re.I,
    ),
)


def extract_raw_genres(notes: str) -> list[str]:
    values: list[str] = []

    for pattern in EVIDENCE_PATTERNS:
        match = pattern.search(notes or "")
        if not match:
            continue

        for raw in match.group(1).split(","):
            raw = raw.strip()
            if raw:
                values.append(raw)

    return values


def normalized_phrase_in_text(phrase: str, text: str) -> bool:
    """Match a normalized artist/genre phrase on complete token boundaries."""
    normalized_phrase = normalize_artist(phrase)
    normalized_text = normalize_artist(text)

    if not normalized_phrase or not normalized_text:
        return False

    return re.search(
        rf"(?:^| ){re.escape(normalized_phrase)}(?: |$)",
        normalized_text,
    ) is not None


def genre_term_is_artist_name_fragment(term: str, artist: str) -> bool:
    """Reject ambiguous article labels that are merely part of the artist name."""
    return normalized_phrase_in_text(term, artist)


def public_genre_names(
    genre_records: list[dict],
    visible_artists: set[str],
    article_backed_artists: set[str],
) -> set[str]:
    """Apply the public index threshold without deleting taxonomy records."""
    by_name = {record["name"]: record for record in genre_records}
    children = {name: [] for name in by_name}

    for record in genre_records:
        parent = record.get("parent")
        if parent in children:
            children[parent].append(record["name"])

    memo = {}
    qualifying_artists = visible_artists | article_backed_artists

    def should_keep(name: str) -> bool:
        if name in memo:
            return memo[name]

        artists = set(by_name[name].get("artists") or [])
        keep = bool(artists & qualifying_artists) or any(
            should_keep(child) for child in children[name]
        )
        memo[name] = keep
        return keep

    return {name for name in by_name if should_keep(name)}


def build_review_article_genres(content_index: dict, taxonomy: dict) -> dict:
    """Canonical genre labels on individual concert reviews, not artist evidence.

    Key by stable Electric Eye article URL because the Blogger page has its
    own independent ordering and billing names. Do not assign any of these
    labels to artists or change the public artist/genre catalogue.
    """
    artists = content_index.get("artists") or {}
    direct_by_url: dict[str, set[str]] = {}
    canonical_labels: dict[str, str | None] = {}

    for article in content_index.get("articles") or []:
        kind = article.get("y")
        # The hand-curated Concert Reviews page is authoritative for archive
        # membership even when older Blogger titles/labels are nonstandard.
        # Do not reclassify news, albums, playlists, or unlisted other posts.
        if kind != "concert_review" and not (kind == "other" and article.get("reviewArchive") is True):
            continue
        url = _canonical_electric_eye_article_url(article.get("u"))
        if not url:
            continue

        # A Blogger label identical to a credited artist's name/alias may
        # denote that artist instead of a genre (e.g. Jungle). Keep the
        # exact-name ambiguity safeguard, not the artist-in-title or
        # single-artist requirement used for artist-level inference.
        artist_labels = set()
        for slug in article.get("a") or []:
            entry = artists.get(slug) or {}
            identity = entry.get("identity") or {}
            artist_labels.update(
                normalize_artist(name)
                for name in [entry.get("n"), *(entry.get("al") or []),
                             *(identity.get("aliases") or [])]
                if name
            )

        direct = direct_by_url.setdefault(url, set())
        for label in article.get("l") or []:
            if not isinstance(label, str) or normalize_artist(label) in artist_labels:
                continue
            if label not in canonical_labels:
                canonical_labels[label] = canonicalize_genre_term(label, taxonomy)
            if canonical := canonical_labels[label]:
                direct.add(canonical)

    return {
        url: {
            "direct": sorted(direct, key=str.casefold),
            "filter": sorted(
                {parent for genre in direct
                 for parent in genre_parent_chain(genre, taxonomy)},
                key=str.casefold,
            ),
        }
        for url, direct in sorted(direct_by_url.items())
        if direct
    }


def build_genre_index(
    mappings_path: str | Path = MAPPINGS_PATH,
    content_index: dict | None = None,
    *,
    published_external_evidence: dict | None = None,
) -> dict:
    mappings = json.loads(
        Path(mappings_path).read_text(encoding="utf-8")
    )
    taxonomy = load_genre_taxonomy()

    genres: dict[str, dict] = {}

    for record in taxonomy.get("genres", []):
        name = record["name"]
        genres[name] = {
            "name": name,
            "parent": record.get("parent"),
            "artists": set(),
            "directArtists": set(),
        }

    unresolved_artists = []
    resolved_artists = 0
    artist_genres: dict[str, set[str]] = {}
    artist_names_by_identity: dict[str, str] = {}
    artist_genre_sources: dict[str, dict[str, set[str]]] = {}

    # Highest-priority genre evidence: manually reviewed Electric Eye
    # artist identity overrides. These are explicit editorial assertions,
    # so they must take precedence over inferred/article/external genres.
    identity_overrides = load_artist_identity_overrides()
    excluded_genres_by_identity = {}

    for artist, override in (identity_overrides.get("artists") or {}).items():
        excluded = {
            canonical
            for raw in override.get("excludedGenres") or []
            if (canonical := canonicalize_genre_term(raw, taxonomy))
        }
        if excluded:
            excluded_genres_by_identity[normalize_artist(artist)] = excluded

    def filter_reviewed_exclusions(
        artist: str,
        direct_genres: set[str],
    ) -> set[str]:
        return direct_genres - excluded_genres_by_identity.get(
            normalize_artist(artist),
            set(),
        )

    def record_sources(
        artist: str,
        direct_genres: set[str],
        source: str,
    ) -> None:
        identity_key = normalize_artist(artist)
        by_genre = artist_genre_sources.setdefault(identity_key, {})
        for genre in direct_genres:
            by_genre.setdefault(genre, set()).add(source)

    for artist, override in (identity_overrides.get("artists") or {}).items():
        if _genre_only_identity(artist):
            continue
        direct_genres = set()

        for raw in override.get("genres") or []:
            canonical = canonicalize_genre_term(raw, taxonomy)
            if canonical:
                direct_genres.add(canonical)

        direct_genres = filter_reviewed_exclusions(artist, direct_genres)

        if not direct_genres:
            continue

        identity_key = normalize_artist(artist)
        artist_names_by_identity.setdefault(identity_key, artist)

        if identity_key not in artist_genres:
            resolved_artists += 1
            artist_genres[identity_key] = set()

        artist_genres[identity_key].update(direct_genres)
        record_sources(artist, direct_genres, "reviewed_identity")

        for direct in direct_genres:
            if direct not in genres:
                continue

            genres[direct]["directArtists"].add(artist)

            for inherited in genre_parent_chain(
                direct,
                taxonomy,
            ):
                if inherited in genres:
                    genres[inherited]["artists"].add(artist)

    for record in mappings.get("artists", []):
        artist = (record.get("artist") or "").strip()
        if not artist or _genre_only_identity(artist):
            continue

        direct_genres = set()

        for raw in extract_raw_genres(record.get("notes") or ""):
            canonical = canonicalize_genre_term(raw, taxonomy)
            if canonical:
                direct_genres.add(canonical)

        if not direct_genres:
            fallback = SAFE_BROAD_FALLBACKS.get(
                record.get("genre")
            )

            if fallback:
                direct_genres.add(fallback)
            else:
                unresolved_artists.append(artist)
                continue

        direct_genres = filter_reviewed_exclusions(artist, direct_genres)
        if not direct_genres:
            unresolved_artists.append(artist)
            continue

        resolved_artists += 1
        identity_key = normalize_artist(artist)
        artist_names_by_identity.setdefault(identity_key, artist)
        artist_genres.setdefault(identity_key, set()).update(direct_genres)
        record_sources(
            artist, direct_genres,
            "mapping:" + (record.get("evidence_type") or "unspecified"),
        )

        for direct in direct_genres:
            if direct not in genres:
                continue

            genres[direct]["directArtists"].add(artist)

            for inherited in genre_parent_chain(
                direct,
                taxonomy,
            ):
                if inherited in genres:
                    genres[inherited]["artists"].add(artist)

    if content_index:
        content_artists = content_index.get("artists") or {}
        articles = content_index.get("articles") or []

        # Blogger labels are flat article metadata. A multi-artist article
        # cannot establish which genre belongs to which artist, even when all
        # artist names appear in the title. Count artist-to-article
        # associations from the authoritative artist records rather than
        # relying on article["a"], because historical articles may not carry
        # the reverse association.
        article_artist_counts: dict[int, int] = {}

        for associated_artist in content_artists.values():
            seen_article_ids = set()

            for article_id in associated_artist.get("ar") or []:
                if not isinstance(article_id, int):
                    continue
                if article_id < 0 or article_id >= len(articles):
                    continue
                if article_id in seen_article_ids:
                    continue

                seen_article_ids.add(article_id)
                article_artist_counts[article_id] = (
                    article_artist_counts.get(article_id, 0) + 1
                )

        for slug, artist_record in content_artists.items():
            artist = (artist_record.get("n") or "").strip()
            if not artist or _genre_only_identity(artist):
                continue

            direct_genres = set()

            identity = artist_record.get("identity") or {}
            identity_genres = set()
            article_genres = set()
            for raw in identity.get("genres") or []:
                canonical = canonicalize_genre_term(raw, taxonomy)
                if canonical:
                    identity_genres.add(canonical)

            for article_id in artist_record.get("ar") or []:
                if not isinstance(article_id, int):
                    continue
                if article_id < 0 or article_id >= len(articles):
                    continue

                article = articles[article_id]
                title = (article.get("t") or "").strip()
                # We are already iterating articles explicitly associated
                # with this artist through artist_record["ar"]. Historical
                # articles may not carry the reverse article["a"] association,
                # so require the artist name in the title as the additional
                # safeguard before accepting article genre labels.
                reverse_artist_count = article_artist_counts.get(
                    article_id,
                    0,
                )
                article_artist_count = len(
                    {
                        slug
                        for slug in (article.get("a") or [])
                        if slug
                    }
                )
                associated_artist_count = max(
                    reverse_artist_count,
                    article_artist_count,
                )

                # Only reviewed aliases belonging to this identity may match
                # the title. Do not expand through collaborators or members.
                title_names = [artist, *(artist_record.get("al") or []),
                               *(identity.get("aliases") or [])]
                artist_specific = (
                    associated_artist_count == 1
                    and article.get("y") != "playlist"
                    and any(normalized_phrase_in_text(name, title)
                            for name in title_names if name)
                )

                if artist_specific:
                    for raw in article.get("l") or []:
                        # Preserve the canonical-name fragment safeguard.
                        # A genre occurring inside a longer billing alias
                        # (e.g. Soul in Disciples of Soul) is not by itself
                        # evidence that the standalone label names an artist.
                        if (
                            genre_term_is_artist_name_fragment(raw, artist)
                            or any(normalize_artist(raw) == normalize_artist(name)
                                   for name in title_names if name)
                        ):
                            continue
                        canonical = canonicalize_genre_term(raw, taxonomy)
                        if canonical:
                            article_genres.add(canonical)
                    continue

                # Non-artist-specific articles cannot establish an
                # artist-level genre identity. This includes playlists:
                # a multi-genre article may associate many artists with many
                # genres without identifying which genre belongs to which
                # artist.
                continue

            identity_genres = filter_reviewed_exclusions(artist, identity_genres)
            article_genres = filter_reviewed_exclusions(artist, article_genres)
            direct_genres = identity_genres | article_genres
            if not direct_genres:
                continue

            identity_key = normalize_artist(artist)
            already_known = artist_genres.get(identity_key, set())
            new_genres = direct_genres - already_known

            if identity_key not in artist_genres:
                resolved_artists += 1
                artist_genres[identity_key] = set()
                artist_names_by_identity[identity_key] = artist
            else:
                artist_names_by_identity.setdefault(identity_key, artist)

            artist_genres[identity_key].update(direct_genres)
            record_sources(artist, identity_genres, "content_identity")
            record_sources(artist, article_genres, "electric_eye_article")

            for direct in new_genres:
                if direct not in genres:
                    continue

                genres[direct]["directArtists"].add(artist)

                for inherited in genre_parent_chain(direct, taxonomy):
                    if inherited in genres:
                        genres[inherited]["artists"].add(artist)

    # External fallbacks are strictly hierarchical:
    #
    #   Electric Eye evidence
    #       -> MusicBrainz direct
    #       -> Wikidata
    #       -> Apple/iTunes
    #
    # Once an artist resolves at one layer, lower-priority providers do not
    # add additional genres.

    excluded_content_subjects = {
        normalize_artist("Musée de la Musique"),
        normalize_artist("Play It Loud"),
    }

    if content_index:
        content_artists = content_index.get("artists") or {}

        unresolved_content_artists = []

        for artist_record in content_artists.values():
            artist = (artist_record.get("n") or "").strip()
            if not artist or _genre_only_identity(artist):
                continue

            identity_key = normalize_artist(artist)

            if identity_key in excluded_content_subjects:
                continue

            if identity_key not in artist_genres:
                unresolved_content_artists.append(artist)

        unresolved_content_artists = sorted(
            set(unresolved_content_artists),
            key=str.casefold,
        )

        def apply_external_genres(
            artist: str,
            direct_genres: set[str],
            source: str,
        ) -> bool:
            nonlocal resolved_artists

            direct_genres = {
                genre
                for genre in direct_genres
                if genre in genres
            }
            direct_genres = filter_reviewed_exclusions(
                artist,
                direct_genres,
            )

            if not direct_genres:
                return False

            identity_key = normalize_artist(artist)

            if identity_key not in artist_genres:
                resolved_artists += 1
                artist_genres[identity_key] = set()
                artist_names_by_identity[identity_key] = artist

            already_known = artist_genres[identity_key]
            new_genres = direct_genres - already_known
            already_known.update(direct_genres)
            record_sources(artist, direct_genres, source)

            for direct in new_genres:
                genres[direct]["directArtists"].add(artist)

                for inherited in genre_parent_chain(
                    direct,
                    taxonomy,
                ):
                    if inherited in genres:
                        genres[inherited]["artists"].add(artist)

            return True

        if published_external_evidence is not None:
            # Editorial-only refreshes use exact-name, previously published
            # external evidence without launching new provider research.
            # Current editorial and reviewed mappings still take precedence.
            for artist in unresolved_content_artists:
                evidence = published_external_evidence.get(artist, {})
                for provider in ("musicbrainz", "wikidata", "apple"):
                    direct = {genre for genre, sources in evidence.items() if provider in sources}
                    if apply_external_genres(artist, direct, provider):
                        break
        else:
            # 1. MusicBrainz direct.
            musicbrainz_results = resolve_musicbrainz_genres(
                unresolved_content_artists
            )

            remaining = []

            for artist in unresolved_content_artists:
                identity_key = normalize_artist(artist)
                result = musicbrainz_results.get(identity_key) or {}

                if apply_external_genres(
                    artist,
                    {
                        genre
                        for genre in result.get("genres") or []
                        if (result.get("scores") or {}).get(genre, 2) >= 2
                    },
                    "musicbrainz",
                ):
                    continue

                remaining.append(artist)

            # Relationship metadata is not direct artist genre evidence.
            # Continue to exact-artist providers instead of inheriting genres
            # from bandmates, collaborators or associated acts.

            # 3. Wikidata.
            next_remaining = []

            for artist in remaining:
                result = wikidata_detailed_lookup(artist)

                if apply_external_genres(
                    artist,
                    set(result.get("genres") or []),
                    "wikidata",
                ):
                    continue

                next_remaining.append(artist)

            remaining = next_remaining

            # 4. Apple/iTunes.
            for artist in remaining:
                result = apple_detailed_lookup(artist)

                apply_external_genres(
                    artist,
                    set(result.get("genres") or []),
                    "apple",
                )

    hidden_artist_keys = {
        normalize_artist(artist)
        for artist, override in (identity_overrides.get("artists") or {}).items()
        if override.get("hideFromArtistIndex") is True
    }

    # Persistent mappings may use promoter capitalization rather than the
    # canonical editorial spelling. Emit the indexed name for exact normalized
    # matches, without merging distinct identities or guessing aliases.
    canonical_names = {}
    ambiguous_names = set()
    for entry in (content_index or {}).get("artists", {}).values():
        name = (entry.get("n") or "").strip()
        key = normalize_artist(name)
        if key in canonical_names and canonical_names[key] != name:
            ambiguous_names.add(key)
        elif key:
            canonical_names[key] = name

    def public_artist_name(name):
        key = normalize_artist(name)
        if key in ambiguous_names:
            return name
        return canonical_names.get(key, name)

    output_genres = []

    for name in sorted(genres, key=str.casefold):
        record = genres[name]

        public_artists = {
            public_artist_name(artist)
            for artist in record["artists"]
            if normalize_artist(artist) not in hidden_artist_keys
        }
        public_direct_artists = {
            public_artist_name(artist)
            for artist in record["directArtists"]
            if normalize_artist(artist) not in hidden_artist_keys
        }

        if not public_artists and not public_direct_artists:
            continue

        output_genres.append({
            "name": name,
            "parent": record["parent"],
            "artistCount": len(public_artists),
            "directArtistCount": len(public_direct_artists),
            "artists": sorted(
                public_artists,
                key=str.casefold,
            ),
            "directArtists": sorted(
                public_direct_artists,
                key=str.casefold,
            ),
        })

    resolved_identity_keys = set(artist_genres)

    final_unresolved_artists = []

    if content_index:
        excluded_content_subjects = {
            normalize_artist("Musée de la Musique"),
            normalize_artist("Play It Loud"),
        }

        for artist_record in (content_index.get("artists") or {}).values():
            artist = (artist_record.get("n") or "").strip()
            if not artist or _genre_only_identity(artist):
                continue

            identity_key = normalize_artist(artist)

            if identity_key in excluded_content_subjects:
                continue

            if identity_key not in resolved_identity_keys:
                final_unresolved_artists.append(artist)

    else:
        final_unresolved_artists = [
            artist
            for artist in unresolved_artists
            if normalize_artist(artist) not in resolved_identity_keys
        ]

    final_unresolved_artists = sorted(
        set(final_unresolved_artists),
        key=str.casefold,
    )

    direct_artist_counts = {
        name: len(record["directArtists"])
        for name, record in genres.items()
    }
    genre_outliers = []

    for identity_key, direct_genres in sorted(artist_genres.items()):
        artist = artist_names_by_identity.get(identity_key, identity_key)
        roots = {
            genre_parent_chain(genre, taxonomy)[-1]
            for genre in direct_genres
            if genre_parent_chain(genre, taxonomy)
        }

        if len(direct_genres) >= 8:
            genre_outliers.append({
                "artist": artist,
                "reason": "high_direct_genre_count",
                "genres": sorted(direct_genres, key=str.casefold),
            })

        if len(roots) >= 4:
            genre_outliers.append({
                "artist": artist,
                "reason": "unrelated_top_level_families",
                "genres": sorted(direct_genres, key=str.casefold),
                "families": sorted(roots, key=str.casefold),
            })

        for genre in sorted(direct_genres, key=str.casefold):
            sources = artist_genre_sources.get(identity_key, {}).get(genre, set())
            if (
                direct_artist_counts.get(genre) == 1
                and len(sources) == 1
                and next(iter(sources), "") in {
                    "musicbrainz",
                    "musicbrainz_relationship",
                    "wikidata",
                    "apple",
                }
            ):
                genre_outliers.append({
                    "artist": artist,
                    "reason": "singleton_external_genre",
                    "genre": genre,
                    "sources": sorted(sources),
                })

    # Compact canonical artist crosswalk for review archives. Keep direct
    # display genres separate from hierarchical filter membership.
    review_genres = {}
    for slug, entry in (content_index or {}).get("artists", {}).items():
        name = (entry.get("n") or "").strip()
        key = normalize_artist(name)
        if not key or key in hidden_artist_keys or key in ambiguous_names:
            continue
        direct = sorted(
            (row["name"] for row in output_genres
             if name in row["directArtists"]),
            key=str.casefold,
        )
        membership = sorted(
            (row["name"] for row in output_genres if name in row["artists"]),
            key=str.casefold,
        )
        review_genres[slug] = {"direct": direct, "filter": membership}

    return {
        "version": 1,
        "browseGenreGroups": build_browse_genre_groups(taxonomy),
        "reviewGenres": review_genres,
        "reviewArticleGenres": build_review_article_genres(content_index or {}, taxonomy),
        "source": "concert_calendar/genre_mappings.json",
        "genreCount": len(output_genres),
        "resolvedArtistCount": len(resolved_identity_keys),
        "unresolvedArtistCount": len(final_unresolved_artists),
        "genres": output_genres,
        "unresolvedArtists": final_unresolved_artists,
        "diagnostics": {
            "genreOutliers": genre_outliers,
            "genreEvidence": {
                artist_names_by_identity[key]: {
                    genre: sorted(sources)
                    for genre, sources in sorted(by_genre.items())
                }
                for key, by_genre in sorted(artist_genre_sources.items())
                if key in artist_names_by_identity and key not in hidden_artist_keys
            },
        },
    }
