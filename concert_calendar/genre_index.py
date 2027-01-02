from __future__ import annotations

import json
import re
from pathlib import Path

from concert_calendar.content_index import (
    load_artist_identity_overrides,
    _genre_only_identity,
    _canonical_electric_eye_article_url,
    normalize_artist,
    slugify,
)
from concert_calendar.genre_external import (
    apple_detailed_lookup,
    anchored_detailed_lookup,
    ANCHOR_KEYS,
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


from concert_calendar.genre_review import (
    load_review, reviewed_rules, reviewed_corrections, unique_content_identities, verified_anchors,
    historical_genres, other_artist_labels, approved_historical_label,
    CONTINUITY_PATH, EDITORIAL_CONTINUITY_PATH, principal_bill_matches,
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
    profile_registry: dict | None = None,
) -> dict:
    mappings = json.loads(
        Path(mappings_path).read_text(encoding="utf-8")
    )
    taxonomy = load_genre_taxonomy()
    rules = reviewed_rules(content_index, taxonomy)
    corrections = reviewed_corrections(content_index, taxonomy)
    review_data = load_review()
    historical_heavy = review_data.get("historicalHeavyMetal", {})
    stage2 = review_data.get("stage2", {})
    principal_bills = stage2.get("principalBills", {})
    non_musical = {key for key, (slug, record) in unique_content_identities(content_index).items()
                   if normalize_artist(stage2.get("nonMusicalArtists", {}).get(slug, "")) == key}
    continuity = load_review(CONTINUITY_PATH)
    editorial_continuity = load_review(EDITORIAL_CONTINUITY_PATH)
    canonical_entries = unique_content_identities(content_index)
    external_evidence_by_slug = {}
    raw_article_evidence = {}
    review_queue = []
    mapping_evidence_by_identity = {}
    reviewed_genres = {row["name"] for row in taxonomy["genres"]}
    genre_terms = {
        normalize_artist(term) for row in taxonomy["genres"]
        for term in [row["name"], *(row.get("aliases") or [])]
    }

    genres: dict[str, dict] = {}

    for record in taxonomy.get("genres", []):
        name = record["name"]
        genres[name] = {
            "name": name,
            "parent": record.get("parent"),
            "aliases": record.get("aliases", []),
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
        key = normalize_artist(artist)
        # Exact slug-specific rules are only projected to name-keyed legacy
        # sources if that name resolves to one canonical content identity.
        if key in non_musical:
            return set()
        return direct_genres - excluded_genres_by_identity.get(key, set()) - rules.get(key, {}).get("remove", set())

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
        for genre in direct_genres:
            mapping_evidence_by_identity.setdefault(identity_key, {}).setdefault(genre, []).append({
                "rawGenre": record.get("genre"), "source": record.get("evidence_source"),
                "type": record.get("evidence_type"), "reviewDate": record.get("review_date"),
                "notes": record.get("notes"), "url": record.get("source_url") or record.get("evidence_url"),
            })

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
        label_to_slugs = {}
        for slug, row in content_artists.items():
            for name in [row.get("n"), *(row.get("al") or []), *((row.get("identity") or {}).get("aliases") or [])]:
                if name:
                    label_to_slugs.setdefault(normalize_artist(name), set()).add(slug)

        # Blogger labels are flat article metadata. A multi-artist article
        # cannot establish which genre belongs to which artist, even when all
        # artist names appear in the title. Count artist-to-article
        # associations from the authoritative artist records rather than
        # relying on article["a"], because historical articles may not carry
        # the reverse association.
        article_artist_counts: dict[int, int] = {}
        reverse_subjects: dict[int, set[str]] = {}

        for associated_slug, associated_artist in content_artists.items():
            seen_article_ids = set()
            performance_only = set(associated_artist.get("ra") or [])

            for article_id in associated_artist.get("ar") or []:
                if not isinstance(article_id, int) or article_id in performance_only:
                    continue
                if article_id < 0 or article_id >= len(articles):
                    continue
                if article_id in seen_article_ids:
                    continue

                seen_article_ids.add(article_id)
                reverse_subjects.setdefault(article_id, set()).add(associated_slug)
                article_artist_counts[article_id] = (
                    article_artist_counts.get(article_id, 0) + 1
                )

        # Same-show duplicated genre bundles are a review signal, not proof
        # of artist-specific error. The archive's articles stay untouched.
        bundles = {}
        for article_id, article in enumerate(articles):
            if article.get("y") != "concert_review" or " @ " not in (article.get("t") or ""):
                continue
            suffix = normalize_artist(article["t"].split(" @ ", 1)[-1])
            tags = {canonicalize_genre_term(raw, taxonomy) for raw in article.get("l") or []}
            tags.discard(None)
            subjects = set(article.get("a") or [])
            if len(tags) >= 4 and len(subjects) == 1 and suffix:
                bundle_key = (article.get("ed") or article.get("d"), suffix, tuple(sorted(tags)))
                bundles.setdefault(bundle_key, []).append((next(iter(subjects)), article.get("u")))
        for (_, _, tags), members in bundles.items():
            if len({slug for slug, _ in members}) > 1:
                review_queue.append({"reason": "shared_show_label_bundle", "genres": list(tags),
                                     "artists": [slug for slug, _ in members], "articles": [url for _, url in members]})

        for slug, artist_record in content_artists.items():
            artist = (artist_record.get("n") or "").strip()
            if not artist or _genre_only_identity(artist):
                continue

            direct_genres = set()

            identity = artist_record.get("identity") or {}
            identity_genres = set()
            article_genres = set()
            principal_evidence = {}
            for raw in identity.get("genres") or []:
                canonical = canonicalize_genre_term(raw, taxonomy)
                if canonical:
                    identity_genres.add(canonical)

            performance_only = set(artist_record.get("ra") or [])
            for article_id in artist_record.get("ar") or []:
                if not isinstance(article_id, int) or article_id in performance_only:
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

                others = other_artist_labels(article, slug, label_to_slugs, genre_terms)
                principal_specific = principal_bill_matches(
                    slug, artist_record, article,
                    reverse_subjects.get(article_id, set()) | set(article.get("a") or []),
                    others, principal_bills)
                if artist_specific or principal_specific:
                    url = _canonical_electric_eye_article_url(article.get("u")) or article.get("u")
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
                        if not canonical:
                            if normalize_artist(raw) in {"prog", "goth", "gothic"}:
                                review_queue.append({"slug": slug, "article": url, "raw": raw, "reason": "ambiguous_genre_label"})
                            continue
                        old_scoped = approved_historical_label(editorial_continuity, slug, url, raw)
                        if principal_specific:
                            if canonical in principal_bills[slug]["genres"] and url:
                                principal_evidence.setdefault(canonical, {})[url] = {
                                    "raw": raw, "article": url, "scope": "reviewed_principal_subject"}
                            continue
                        if others and not old_scoped:
                            review_queue.append({"slug": slug, "article": url, "raw": raw,
                                                 "otherArtistSlugs": sorted(others), "reason": "flat_multi_artist_label"})
                            continue
                        article_genres.add(canonical)
                        raw_article_evidence.setdefault(slug, {}).setdefault(canonical, []).append({
                            "raw": raw, "article": url, "scope": "audited_historical" if others else "single_artist_title",
                        })
                    continue

                # Non-artist-specific articles cannot establish an
                # artist-level genre identity. This includes playlists:
                # a multi-genre article may associate many artists with many
                # genres without identifying which genre belongs to which
                # artist.
                continue

            for genre, evidence in principal_evidence.items():
                if len(evidence) >= 2:
                    article_genres.add(genre)
                    raw_article_evidence.setdefault(slug, {}).setdefault(genre, []).extend(evidence.values())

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

    # New external evidence requires a reviewed provider entity ID. Legacy
    # name-keyed diagnostics are never used as identity verification.
    # An explicit, bounded migration preserves previously audited historical
    # associations for the same slug, editorial subject and unchanged anchors.
    excluded_content_subjects = {
        normalize_artist("Musée de la Musique"),
        normalize_artist("Play It Loud"),
    }
    broad = set(taxonomy.get("roots") or [])
    provider_budget = 30
    registry_plans = {}
    if profile_registry:
        # Use the same typed, conflict-aware registry plan as the automatic
        # concert genre resolver; no independent name search here.
        from concert_calendar.genre_automatic import _anchor_plan, name_key
        registry_plans = _anchor_plan(content_index, {"schemaVersion": 1, "artists": profile_registry})

    def apply_external(artist, key, slug, direct, source):
        direct = filter_reviewed_exclusions(artist, set(direct) & reviewed_genres)
        if not direct:
            return False
        artist_names_by_identity.setdefault(key, artist)
        artist_genres.setdefault(key, set()).update(direct)
        record_sources(artist, direct, source)
        return True

    for key, correction in corrections.items():
        slug, record = canonical_entries[key]
        direct = filter_reviewed_exclusions(record["n"], set(correction["genres"]))
        if direct != set(correction["genres"]):
            raise ValueError(f"Corrected genre conflicts with an exclusion: {slug}")
        apply_external(record["n"], key, slug, direct, "audit_evidence_correction")

    anchor_owners = {}
    for key, (slug, record) in canonical_entries.items():
        for anchor_type, anchor in verified_anchors(record).items():
            anchor_owners.setdefault((anchor_type, anchor), set()).add(slug)

    for key, (slug, record) in sorted(canonical_entries.items()):
        artist = record["n"]
        if _genre_only_identity(artist) or key in excluded_content_subjects or key in non_musical:
            continue
        if key in artist_genres and not artist_genres[key]:
            artist_genres.pop(key, None)
        existing = artist_genres.get(key, set())
        if not existing or key in corrections:
            migrated = historical_genres(slug, record, continuity)
            for raw_genre, sources in migrated.items():
                genre = canonicalize_genre_term(raw_genre, taxonomy)
                if not genre:
                    continue
                if apply_external(artist, key, slug, {genre}, "audited_historical_provider"):
                    external_evidence_by_slug.setdefault(slug, {})[genre] = {
                        "status": "historical_audit_continuity",
                        "historicalProviders": sources,
                        "publishedBaseline": continuity["publishedBaseline"],
                        "entityId": None,
                        "anchors": verified_anchors(record),
                    }
        existing = artist_genres.get(key, set())
        if existing and not existing <= broad:
            continue
        anchors = verified_anchors(record)
        if registry_plans:
            plan = registry_plans.get(name_key(artist), {})
            registry_anchor = {
                "musicBrainzId": plan.get("anchors", {}).get("musicbrainz"),
                "appleArtistId": plan.get("anchors", {}).get("apple"),
                "wikidataId": plan.get("qid"),
            }
            if any(value and anchors.get(k) and anchors[k] != str(value) for k, value in registry_anchor.items()):
                review_queue.append({"slug": slug, "reason": "verified_anchor_conflict"})
                continue
            anchors.update({k: str(v) for k, v in registry_anchor.items() if v})
        prior = (published_external_evidence or {}).get(slug, {})
        for provider in ("musicbrainz", "wikidata", "apple"):
            anchor = anchors.get(ANCHOR_KEYS[provider])
            if not anchor or len(anchor_owners.get((ANCHOR_KEYS[provider], anchor), {slug})) != 1:
                continue
            if published_external_evidence is not None:
                # Replay only an exact slug+provider+current ID match. Former
                # name-only snapshots cannot be replayed as verified metadata.
                matching = [
                    value for value in prior.values()
                    if isinstance(value, dict) and value.get("provider") == provider
                    and value.get("entityId") == anchor and value.get("status") == "resolved"
                ]
                if not matching:
                    continue
                result = matching[0]
                candidates = {canonicalize_genre_term(ev.get("raw"), taxonomy)
                              for ev in result.get("rawEvidence", []) if ev.get("weight", 2) >= 2}
            else:
                if provider_budget > 0:
                    result = anchored_detailed_lookup(artist, provider, anchor)
                    if not result.get("fromCache"):
                        provider_budget -= 1
                else:
                    result = anchored_detailed_lookup(artist, provider, anchor, allow_network=False)
                candidates = set(result.get("genres") or [])
            if result.get("entityId") != anchor or result.get("provider") != provider:
                continue
            candidates &= reviewed_genres
            if existing:
                # A broad-only trusted assertion may be refined, but metadata
                # from an unrelated family cannot overwrite or expand it.
                candidates = {genre for genre in candidates
                              if set(genre_parent_chain(genre, taxonomy)) & existing}
            candidates = filter_reviewed_exclusions(artist, candidates)
            if apply_external(artist, key, slug, candidates, provider):
                for genre in candidates:
                    external_evidence_by_slug.setdefault(slug, {})[genre] = result
                break

    # Final owner decisions and taxonomy closure are calculated once, from
    # direct evidence. Exclusions apply to both layers: an excluded parent
    # MUST NOT reappear via a retained child, and retaining a child must not
    # delete its independent siblings or other origins.
    for key, (slug, record) in canonical_entries.items():
        rule = rules.get(key, {})
        if not rule.get("keep"):
            continue
        artist = record["n"]
        existing = filter_reviewed_exclusions(artist, artist_genres.get(key, set()))
        members = {parent for genre in existing for parent in genre_parent_chain(genre, taxonomy)}
        for genre in rule["keep"]:
            if genre in excluded_genres_by_identity.get(key, set()):
                raise ValueError(f"Owner decision conflicts with prior exclusion: {slug}/{genre}")
            if genre not in members:
                artist_names_by_identity.setdefault(key, artist)
                artist_genres.setdefault(key, set()).add(genre)
                record_sources(artist, {genre}, "owner_audit_keep")
            elif genre in existing:
                record_sources(artist, {genre}, "owner_audit_keep")

    # New ambiguous umbrella usage is held for review where a more specific
    # nontraditional metal style already establishes Metal. Historical tags
    # reviewed without issue and explicit owner/manual assertions are exempt.
    for key, (slug, record) in canonical_entries.items():
        direct = artist_genres.get(key, set())
        if "Heavy Metal" not in direct or historical_heavy.get(slug) == record["n"]:
            continue
        sources = artist_genre_sources.get(key, {}).get("Heavy Metal", set())
        if sources & {"reviewed_identity", "content_identity", "owner_audit_keep", "audit_evidence_correction"}:
            continue
        specific = {genre for genre in direct - {"Metal", "Heavy Metal"}
                    if "Metal" in genre_parent_chain(genre, taxonomy)}
        if specific and "Heavy Metal" not in rules.get(key, {}).get("keep", set()):
            direct.remove("Heavy Metal")
            review_queue.append({"slug": slug, "raw": "Heavy Metal",
                                 "specificGenres": sorted(specific), "reason": "metal_umbrella_or_specific_style"})

    for row in genres.values():
        row["artists"].clear()
        row["directArtists"].clear()
    for key, direct in list(artist_genres.items()):
        artist = artist_names_by_identity[key]
        direct = filter_reviewed_exclusions(artist, direct)
        if not direct:
            del artist_genres[key]
            artist_genre_sources.pop(key, None)
            continue
        artist_genres[key] = direct
        excluded = excluded_genres_by_identity.get(key, set()) | rules.get(key, {}).get("remove", set())
        by_genre = artist_genre_sources.get(key, {})
        artist_genre_sources[key] = {genre: sources for genre, sources in by_genre.items() if genre in direct}
        for genre in direct:
            genres[genre]["directArtists"].add(artist)
            for parent in genre_parent_chain(genre, taxonomy):
                if parent not in excluded:
                    genres[parent]["artists"].add(artist)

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
        if key in canonical_names:
            ambiguous_names.add(key)
        elif key:
            canonical_names[key] = name

    retired = identity_overrides.get("retiredArtistSlugs", {})
    def public_artist_name(name):
        key = normalize_artist(name)
        target = retired.get(slugify(name))
        if target and target in (content_index or {}).get("artists", {}):
            return content_index["artists"][target]["n"]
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
            "aliases": record["aliases"],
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

    # Fail closed if a published canonical artist violates an applicable decision.
    for key, rule in rules.items():
        row = review_genres.get(rule["slug"])
        if row is None:
            continue
        present = set(row["filter"])
        if present & rule["remove"] or rule["keep"] - present:
            raise ValueError(f"Owner genre decisions violated for {rule['slug']}")

    return {
        "version": 1,
        "browseGenreGroups": build_browse_genre_groups(taxonomy),
        "retiredGenreSlugs": taxonomy.get("retiredGenreSlugs", {}),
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
            "genreReviewQueue": review_queue,
            "genreEvidenceBackedCorrections": {
                canonical_entries[key][0]: correction for key, correction in corrections.items()
            },
            "genreEvidenceBySlug": {
                slug: {genre: sorted(sources) for genre, sources in artist_genre_sources.get(key, {}).items()}
                for key, (slug, _) in canonical_entries.items() if slug in review_genres
            },
            "genreExternalEvidenceBySlug": {
                slug: {genre: info for genre, info in values.items()
                       if genre in review_genres.get(slug, {}).get("direct", [])}
                for slug, values in external_evidence_by_slug.items() if slug in review_genres
            },
            "genreArticleEvidenceBySlug": {
                slug: {genre: items for genre, items in rows.items()
                       if genre in review_genres.get(slug, {}).get("direct", [])}
                for slug, rows in raw_article_evidence.items() if slug in review_genres
            },
            "genreMappingEvidenceBySlug": {
                slug: {genre: items for genre, items in mapping_evidence_by_identity.get(key, {}).items()
                       if genre in review_genres.get(slug, {}).get("direct", [])}
                for key, (slug, _) in canonical_entries.items() if slug in review_genres
                and mapping_evidence_by_identity.get(key)
            },
            "indexedArtistCount": len(review_genres),
            "indexedResolvedArtistCount": sum(bool(row["direct"]) for row in review_genres.values()),
            "indexedMembershipCount": sum(len(row["filter"]) for row in review_genres.values()),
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
