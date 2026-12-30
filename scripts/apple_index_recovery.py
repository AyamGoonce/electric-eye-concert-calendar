"""Conservative Apple recommendation recovery using Electric Eye's artist index.

Only build a public fallback for recently published articles with a verified
artist identity in the public index and matching article title + either a
Blogger label or a repeatedly mentioned headline-suffix artist.
Repair objectively contaminated festival payloads using indexed performers.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import unicodedata
import time
from html.parser import HTMLParser
from pathlib import Path

ARTIST_INDEX_URL = "https://archive.electriceyerock.com/proof/electric-eye-artist-lookup.js"
BLOG_FEED_URL = "https://www.electriceyerock.com/feeds/posts/default"
ITUNES_URL = "https://itunes.apple.com/search"
# Reviewed Electric Eye artist identities, not search-result popularity.
REVIEWED_ARTIST_IDS = {"wargasm": "1476730259", "wargasm uk": "1476730259",
                       "spiders": "544336980",
                       "darts": "1146114068", "the darts": "1146114068",
                       "darts us": "1146114068", "the darts us": "1146114068",
                       "darts u s": "1146114068", "the darts u s": "1146114068"}


# Preserve the established READY repair scope; newly reviewed subjects are
# corrected by the explicit article repair, not a bulk rewrite of READY rows.
LEGACY_READY_REPAIR_IDS = dict(REVIEWED_ARTIST_IDS)


def get_text(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "ElectricEyeAppleRecovery/1.0"}
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read().decode("utf-8-sig")


def normalize(value: str) -> str:
    # Normalize punctuation without removing meaningful words such as "The".
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", str(value or "").casefold()).encode("ascii", "ignore").decode()))


# Read the same reviewed identities used by the content-index builder. Local
# source deliberately takes precedence over a stale published index.
IDENTITY_OVERRIDES = json.loads((Path(__file__).resolve().parents[1] / "concert_calendar" / "artist_identity_overrides.json").read_text(encoding="utf-8"))
REVIEWED_ARTISTS = IDENTITY_OVERRIDES["artists"]
for _name, _record in REVIEWED_ARTISTS.items():
    if _record.get("appleIdentityConfidence") == "HIGH" and str(_record.get("appleArtistId", "")).isdigit():
        REVIEWED_ARTIST_IDS[normalize(_name)] = str(_record["appleArtistId"])
for _alias, _canonical in IDENTITY_OVERRIDES.get("aliases", {}).items():
    if normalize(_canonical) in REVIEWED_ARTIST_IDS:
        REVIEWED_ARTIST_IDS[normalize(_alias)] = REVIEWED_ARTIST_IDS[normalize(_canonical)]
_REVIEWED_NAME_ALIASES = {normalize(n): normalize(c) for n,c in IDENTITY_OVERRIDES.get("aliases", {}).items()}

def catalogue_name_key(name):
    """Match exact names, permitting only independently reviewed aliases."""
    key=normalize(name)
    return _REVIEWED_NAME_ALIASES.get(key,key)

REVIEWED_THEMES = {
    pid: record["recommendationTheme"] for pid, record in IDENTITY_OVERRIDES.get("articleOverrides", {}).items()
    if (record.get("recommendationTheme") or {}).get("mode") == "THEME_PRIMARY"
}
REVIEWED_ARTICLE_REPAIRS = {
    pid: record for pid, record in IDENTITY_OVERRIDES.get("articleOverrides", {}).items()
    if record.get("appleRecommendationRepair")
}


def article_excluded_names(post_id):
    return {normalize(name) for name in IDENTITY_OVERRIDES.get("articleOverrides", {})
            .get(str(post_id), {}).get("excludedArtists", [])}


def filter_article_exclusions(payload):
    """Apply reviewed article-specific exclusions even to retained public rows."""
    pid = str(payload.get("postId") or "")
    excluded = article_excluded_names(pid)
    if not excluded:
        return payload
    subject = payload.get("subject") or {}
    identity = payload.get("identity") or {}
    names = subject.get("primaryArtists") or []
    artist_ids = identity.get("artistIds") or {}
    kept_names = [name for name in names if normalize(name) not in excluded]
    kept_ids = {name: aid for name, aid in artist_ids.items()
                if normalize(name) not in excluded}
    excluded_ids = {str(aid) for name, aid in artist_ids.items()
                    if normalize(name) in excluded and aid}
    if names and not kept_names and identity.get("artistId"):
        excluded_ids.add(str(identity["artistId"]))
    # Never discard a verified ID shared with an allowed canonical name.
    excluded_ids -= {str(aid) for aid in kept_ids.values() if aid}
    groups = []
    for group in payload.get("categories") or []:
        items = [item for item in group.get("items") or []
                 if normalize(item.get("creator")) not in excluded
                 and str(item.get("appleArtistId") or "") not in excluded_ids]
        if items:
            groups.append(dict(group, items=items))
    if not groups and pid not in REVIEWED_THEMES:
        return None
    if groups == payload.get("categories") and kept_names == names and kept_ids == artist_ids:
        return payload
    updated_identity = dict(identity)
    if "artistIds" in updated_identity:
        updated_identity["artistIds"] = kept_ids
    if str(updated_identity.get("artistId") or "") in excluded_ids:
        updated_identity.pop("artistId", None)
    if updated_identity.get("level") == "INDEX_VERIFIED" and not (
            kept_ids or updated_identity.get("artistId")):
        updated_identity["level"] = "NONE"
    return dict(payload, subject=dict(subject, primaryArtists=kept_names,
                                     playlistArtists=[n for n in subject.get("playlistArtists", []) if normalize(n) not in excluded]),
                identity=updated_identity, categories=groups)


def load_artist_terms(fetch=get_text) -> dict[str, str]:
    text = fetch(ARTIST_INDEX_URL).strip()
    prefix = "window.ElectricEyeArtistLookup=Object.freeze("
    if not text.startswith(prefix):
        raise ValueError("Unexpected published artist index format")
    # The published JS also dispatches an event after Object.freeze(...).
    # Read only the JSON expression, not the subsequent JavaScript.
    body = text[len(prefix):]
    payload_json, separator, _ = body.partition(");")
    if not separator:
        raise ValueError("Unexpected artist index closure")
    data = json.loads(payload_json)
    return data["terms"]


def find_index_artist(post: dict, artist_terms: dict[str, str]) -> str | None:
    title = str(post.get("title") or "")
    labels = {normalize(label) for label in post.get("labels") or []}
    title_norm = normalize(title)
    body_norm = normalize(post.get("content") or "")
    headline_suffix = normalize(re.split(r"\\s*[:–—]\\s*", title)[-1])
    possibilities = []
    for name, key in artist_terms.items():
        n = normalize(name)
        if not n or len(n) < 6 or not key:
            continue
        corroborated = n in labels or (headline_suffix == n and len(re.findall(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", body_norm)) >= 2)
        if not corroborated:
            continue
        if not re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", title_norm):
            continue
        possibilities.append((len(n), name, key))
    if not possibilities:
        return None
    possibilities.sort(reverse=True)
    # Distinct equally strong artist matches make identity ambiguous.
    if len(possibilities) > 1 and possibilities[0][0] == possibilities[1][0] and possibilities[0][2] != possibilities[1][2]:
        return None
    return possibilities[0][1]


def recent_posts(fetch=get_text, max_results=80) -> list[dict]:
    url = BLOG_FEED_URL + "?" + urllib.parse.urlencode({
        "alt": "json", "orderby": "published", "max-results": max_results,
    })
    entries = json.loads(fetch(url)).get("feed", {}).get("entry", [])
    results = []
    for entry in entries:
        raw_id = str(entry.get("id", {}).get("$t", ""))
        post_id = raw_id.rsplit("post-", 1)[-1]
        if not post_id.isdigit():
            continue
        links = entry.get("link") or []
        alternate = next((x.get("href") for x in links if x.get("rel") == "alternate"), "")
        results.append({
            "id": post_id, "title": entry.get("title", {}).get("$t", ""),
            "url": alternate, "labels": [c.get("term", "") for c in entry.get("category") or []],
            "content": (entry.get("content") or entry.get("summary") or {}).get("$t", ""),
        })
    return results


def generate_artist_payload(post: dict, artist: str, fetch=get_text, *, minimum_albums=3, exact_artist_id=None, search_when_sparse=False) -> dict | None:
    reviewed = REVIEWED_ARTIST_IDS.get(normalize(artist))
    if exact_artist_id and (not str(exact_artist_id).isdigit() or (reviewed and reviewed != str(exact_artist_id))):
        return None
    pinned = reviewed or (str(exact_artist_id) if exact_artist_id else None)
    params = {"country": "fr", "entity": "album", "limit": 200}
    if pinned:
        params["id"] = pinned
        endpoint = "https://itunes.apple.com/lookup"
    else:
        params.update(term=artist, media="music")
        endpoint = ITUNES_URL
    url = endpoint + "?" + urllib.parse.urlencode(params)
    rows = json.loads(fetch(url)).get("results") or []
    artist_norm = catalogue_name_key(artist)
    albums = {}
    candidate_ids = set()
    def collect_album_rows(rows):
        for row in rows:
            if row.get("wrapperType") != "collection":
                continue
            row_id = str(row.get("artistId") or "")
            if pinned:
                if row_id != pinned:
                    continue
                if exact_artist_id and not reviewed and catalogue_name_key(row.get("artistName", "")) != artist_norm:
                    continue
            elif catalogue_name_key(row.get("artistName", "")) != artist_norm:
                continue
            else:
                candidate_ids.add(row_id)
            album_id = row.get("collectionId")
            title = row.get("collectionName")
            link = row.get("collectionViewUrl")
            artwork = row.get("artworkUrl100")
            if not (str(album_id or "").isdigit() and title and link and artwork and row_id.isdigit()):
                continue
            key = str(album_id)
            if key in albums:
                continue
            albums[key] = {
                "category": "LISTEN", "title": title,
                "creator": row["artistName"], "mediaType": "Album",
                "url": link, "canonicalAppleUrl": link,
                "artworkUrl": artwork.replace("100x100bb", "300x300bb"),
                "appleArtistId": str(row.get("artistId") or ""),
                "relevanceTier": "DIRECT",
                "relevanceReason": "Album by the article's verified artist.",
                "relationshipContext": "Album by the article's verified artist.",
            }
    collect_album_rows(rows)
    if pinned and search_when_sparse and len(albums) < 3:
        # A partial ID lookup must not be mistaken for the entire catalogue.
        # Search is discovery only: every result still needs the verified ID.
        search_url = ITUNES_URL + "?" + urllib.parse.urlencode({
            "term": artist, "country": "fr", "media": "music", "entity": "album", "limit": 200})
        try:
            collect_album_rows(json.loads(fetch(search_url)).get("results") or [])
        except Exception:
            if not albums:
                raise
    if not pinned and (len(candidate_ids) != 1 or "" in candidate_ids):
        return None
    if len(albums) < minimum_albums:
        return None
    return {
        "schemaVersion": 1, "postId": post["id"], "url": post.get("url") or "",
        "storefront": "FR",
        "subject": {"title": post["title"], "primaryArtists": [artist], "people": []},
        "identity": {"level": "HIGH" if pinned else "INDEX_VERIFIED", "artist": artist,
                     "artistId": pinned or next(iter(candidate_ids))},
        "categories": [{"category": "LISTEN", "items": list(albums.values())}],
    }


def _album_allowed(item, albums):
    title = normalize(item.get("title"))
    return any(title == normalize(name) or title.startswith(normalize(name) + " ") for name in albums)


def repair_reviewed_articles(best, *, fetch=get_text, previous=None):
    """Rebuild reviewed article subjects independently of stale index/sheet rows.

    Apply only explicitly reviewed associations. An existing correctly owned
    payload is retained; contaminated rows are never augmented with unrelated
    items. A reviewed repertoire fallback keeps catalogue and subject identities
    distinct. Prefer the previous verified public payload on temporary failure.
    """
    previous = previous or {}
    repairs = {}
    catalogues = {}

    def catalogue(name):
        if name not in catalogues:
            pinned = REVIEWED_ARTIST_IDS.get(normalize(name))
            if not pinned:
                raise ValueError("Missing reviewed Apple identity for " + name)
            # Exact ID lookup; reuse only a verified recording catalogue.
            payload = generate_artist_payload({"id": "0", "title": name}, name, fetch, minimum_albums=1)
            rows = [i for g in (payload or {}).get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", []) if str(i.get("appleArtistId")) == pinned]
            catalogues[name] = rows
        return catalogues[name]

    for pid, record in REVIEWED_ARTICLE_REPAIRS.items():
        metadata = record["appleRecommendationRepair"]
        # Recommendation subjects may include reviewed embedded performers
        # without promoting them to primary subjects in the article index.
        names = metadata.get("recommendationArtists") or record["primaryArtists"]
        # For a reviewed no-recordings case, require the explicitly related
        # repertoire; ordinary artist relationships never grant ownership.
        expected = {}
        for name in names:
            fallback = REVIEWED_ARTISTS.get(name, {}).get("appleRecordingFallback")
            owner = fallback["artist"] if fallback else name
            expected[str(REVIEWED_ARTIST_IDS[normalize(owner)])] = (name, owner, fallback)

        def valid(payload):
            if not payload or str(payload.get("postId")) != pid:
                return False
            if {normalize(n) for n in (payload.get("subject") or {}).get("primaryArtists", [])} != {normalize(n) for n in names}:
                return False
            items = [i for g in payload.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])]
            if not items or {str(i.get("appleArtistId")) for i in items} != set(expected):
                return False
            if metadata.get("strictMusicOwnership"):
                videos = [i for g in payload.get("categories", []) if g.get("category") == "WATCH"
                          for i in g.get("items", [])
                          if normalize(i.get("mediaType")).replace(" ", "") == "musicvideo"]
                if any(str(i.get("appleArtistId")) not in expected for i in videos):
                    return False
            for aid, (_, _, fallback) in expected.items():
                if fallback and not all(any(str(i.get("appleArtistId")) == aid and _album_allowed(i, [title]) for i in items) for title in fallback["albums"]):
                    return False
            return all(not expected[str(i.get("appleArtistId"))][2] or (
                _album_allowed(i, expected[str(i.get("appleArtistId"))][2]["albums"]) and i.get("recommendationProvenance") == "RELATIONSHIP_BACKFILL"
            ) for i in items)

        current = best.get(pid, (None, {}))[1]
        if valid(current):
            continue
        retained = previous.get(pid)
        if valid(retained):
            repairs[pid] = retained
            continue
        # Never pass an objectively wrong existing payload through when the
        # exact replacement cannot be fetched. Retry on the next export.
        try:
            pools, ids = [], {}
            for aid, (name, owner, fallback) in expected.items():
                release_id = metadata.get("embeddedReleaseIds", {}).get(owner)
                preferred = metadata.get("preferredReleaseIds", {}).get(owner, [])
                try:
                    rows = []
                    if metadata.get("reuseVerifiedCatalogues"):
                        rows = merge_cards([i for _, source in best.values()
                            if aid in verified_artist_ids(source).values()
                            for g in source.get("categories", []) if g.get("category") == "LISTEN"
                            for i in g.get("items", [])
                            if str(i.get("appleArtistId"))==aid and i.get("relevanceTier")=="DIRECT"
                            and i.get("artworkUrl") and affiliate_link(i.get("url") or i.get("canonicalAppleUrl"),"LISTEN")
                            and (catalogue_name_key(i.get("creator"))==catalogue_name_key(owner)
                                 or card_key(i) in metadata.get("sharedReleaseIds",[]))])
                    if not rows:
                        rows = catalogue(owner)
                except Exception:
                    if not release_id and not preferred:
                        raise
                    rows = []
                if preferred:
                    # Explicitly linked releases outrank ordinary catalogue
                    # discovery. Missing streaming-only albums get a separate
                    # exact-ID lookup, never a name-only substitute.
                    def album_id(card):
                        url = card.get("canonicalAppleUrl") or card.get("url") or ""
                        return urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1].removeprefix("id")

                    by_id = {album_id(card): card for card in rows}
                    lead = []
                    for ident in preferred:
                        card = by_id.get(ident)
                        if not card:
                            try:
                                url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode({"id": ident, "country": "fr", "entity": "album"})
                                found = json.loads(fetch(url)).get("results", [])
                                card = next((c for r in found if (c := linked_album_row(r, ident, "fr")) and c["appleArtistId"] == aid), None)
                            except Exception:
                                card = None
                            if not card:
                                try:
                                    card = public_linked_album(fetch("https://music.apple.com/fr/album/" + ident + "?l=en"), ident, "fr", expected_artist_id=aid)
                                except Exception:
                                    card = None
                        if card and str(card.get("appleArtistId")) == aid:
                            lead.append(card)
                    lead_ids = {album_id(card) for card in lead}
                    rows = lead + [card for card in rows if album_id(card) not in lead_ids]
                if not rows and release_id:
                    # Streaming-only releases may be missing from the artist
                    # lookup. Resolve the exact editorial album in France.
                    try:
                        url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode({"id": release_id, "country": "fr", "entity": "album"})
                        found = json.loads(fetch(url)).get("results", [])
                        card = next((c for r in found if (c := linked_album_row(r, release_id, "fr")) and c["appleArtistId"] == aid), None)
                    except Exception:
                        card = None
                    if not card:
                        card = public_linked_album(fetch("https://music.apple.com/fr/album/" + release_id + "?l=en"), release_id, "fr")
                    if card and card["appleArtistId"] == aid:
                        rows = [card]
                if fallback:
                    selected = []
                    for album in fallback["albums"]:
                        matches = [i for i in rows if _album_allowed(i, [album])]
                        if not matches:
                            raise ValueError("Missing reviewed repertoire album " + album)
                        item = min(matches, key=lambda i: (normalize(i["title"]) != normalize(album), len(i["title"])))
                        selected.append(dict(item, relevanceTier="RELATED", recommendationProvenance="RELATIONSHIP_BACKFILL", relevanceReason=fallback["reason"], relationshipContext=fallback["reason"]))
                    rows = selected
                if not rows:
                    raise ValueError("No eligible recordings for " + owner)
                pools.append(rows)
                ids[owner] = aid
            items = [rows[n] for n in range(max(map(len, pools))) for rows in pools if n < len(rows)]
            if metadata.get("reuseVerifiedCatalogues"): items=merge_cards(items)
            payload = {"schemaVersion": 1, "postId": pid, "title": metadata["title"], "url": metadata["url"], "storefront": "FR",
                       "subject": {"title": metadata["title"], "primaryArtists": names, "people": []},
                       "identity": {"level": "INDEX_VERIFIED", "artistIds": ids,
                                    "subjectArtistIds": {name: REVIEWED_ARTIST_IDS[normalize(name)] for name in names}},
                       "categories": [{"category": "LISTEN", "items": items}]}
            if metadata.get("reuseVerifiedCatalogues"):
                # Recover verified recordings/videos already present on other
                # articles. Keep non-music cards scoped to the current article;
                # the ordinary READ/film discovery stages enrich both subjects.
                videos=merge_cards([i for _, source in best.values()
                    if set(verified_artist_ids(source).values()) & set(expected)
                    for g in source.get("categories",[]) if g.get("category")=="WATCH"
                    for i in g.get("items",[]) if str(i.get("appleArtistId")) in expected
                    and i.get("relevanceTier")=="DIRECT"
                    and normalize(i.get("mediaType")).replace(" ","")=="musicvideo"
                    and catalogue_name_key(i.get("creator"))==catalogue_name_key(expected[str(i["appleArtistId"])][1])
                    and i.get("artworkUrl") and affiliate_link(i.get("url") or i.get("canonicalAppleUrl"),"WATCH")])
                if videos: payload["categories"].append({"category":"WATCH","items":videos})
                payload["categories"].extend(g for g in current.get("categories",[]) if g.get("category")=="READ")
            if not valid(payload):
                raise ValueError("Reviewed payload validation failed")
            repairs[pid] = payload
        except Exception as exc:
            print("Reviewed article recovery unavailable:", pid, repr(exc))
            # A reviewed multi-performer expansion must not destroy an
            # otherwise accurate partial payload on a transient lookup error.
            # Retry on the next export, but never retain a namesake.
            def safe_partial(payload):
                if not payload or str(payload.get("postId")) != pid:
                    return False
                items = [i for g in payload.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])]
                return bool(items) and {str(i.get("appleArtistId")) for i in items} <= set(expected)
            if metadata.get("recommendationArtists"):
                if safe_partial(current):
                    continue
                if safe_partial(retained):
                    repairs[pid] = retained
                    continue
            # Remove only this known-invalid payload, not the healthy archive.
            repairs[pid] = None
    return repairs


def recover_missing(best: dict, *, fetch=get_text, max_recovered=12) -> dict[str, dict]:
    terms = dict(load_artist_terms(fetch))
    # Newly reviewed names are safe even before the next content-index publication.
    for name in REVIEWED_ARTISTS:
        if normalize(name) in REVIEWED_ARTIST_IDS:
            terms.setdefault(name, normalize(name).replace(" ", "-"))
    recovered = {}
    for post in recent_posts(fetch):
        pid = post["id"]
        if pid in REVIEWED_ARTICLE_REPAIRS or pid in REVIEWED_THEMES:
            continue
        artist = find_index_artist(post, terms)
        if not artist or normalize(artist) in article_excluded_names(pid):
            continue
        if pid in best:
            old = best[pid][1]
            subject = old.get("subject") or {}
            labels = {normalize(label) for label in post.get("labels") or []}
            title_norm = normalize(post.get("title"))
            corroborated = {key for name, key in terms.items() if key and normalize(name) in labels
                            and re.search(r"(?<![a-z0-9])" + re.escape(normalize(name)) + r"(?![a-z0-9])", title_norm)}
            # A nominal HIGH level without an artist ID is not a verified
            # identity. Only replace single-subject, non-playlist rows when
            # both the headline and exact artist label corroborate a match.
            if (verified_artist_ids(old) or len(subject.get("primaryArtists") or []) > 1
                    or subject.get("playlistArtists") or "playlist" in normalize(post.get("title"))
                    or "playlist" in labels or normalize(artist) not in labels or len(corroborated) != 1
                    or (old.get("identity") or {}).get("source") == "PLAYLIST_TRACKLIST"):
                continue
        try:
            payload = generate_artist_payload(post, artist, fetch)
        except Exception as exc:
            print("Index recovery unavailable for", post["id"], repr(exc))
            continue
        if payload:
            recovered[post["id"]] = payload
        if len(recovered) >= max_recovered:
            break
    return recovered

def repair_reviewed_ready(best: dict, *, fetch=get_text) -> dict[str, dict]:
    """Repair only single-artist READY rows with a reviewed identity conflict.

    Prefer a previously correct full catalogue; never copy the other band's
    items or overwrite a healthy row. If neither history nor lookup is usable,
    fail closed rather than publish an identified wrong-artist payload.
    """
    repairs = {}
    for post_id, (_, payload) in best.items():
        if post_id in REVIEWED_ARTICLE_REPAIRS or (payload.get("identity") or {}).get("source") == "PLAYLIST_TRACKLIST":
            continue  # explicit reviewed subjects and tracklists have separate identity rules
        names = (payload.get("subject") or {}).get("primaryArtists") or []
        if len(names) != 1 or REVIEWED_ARTISTS.get(names[0], {}).get("appleRecordingFallback"):
            continue
        pinned = LEGACY_READY_REPAIR_IDS.get(normalize(names[0]))
        if not pinned:
            continue
        def valid(candidate):
            identity = candidate.get("identity") or {}
            items = [item for group in candidate.get("categories") or []
                     if group.get("category") == "LISTEN"
                     for item in group.get("items") or []]
            return (str(identity.get("artistId") or "") == pinned and bool(items)
                    and all(str(item.get("appleArtistId") or "") == pinned for item in items))
        if valid(payload):
            continue
        historical = [other for _, other in best.values()
                      if valid(other) and len((other.get("subject") or {}).get("primaryArtists") or []) == 1
                      and LEGACY_READY_REPAIR_IDS.get(normalize(other["subject"]["primaryArtists"][0])) == pinned]
        if historical:
            source = max(historical, key=lambda x: sum(len(g.get("items") or []) for g in x.get("categories") or []))
            replacement = dict(payload)
            replacement["identity"] = dict(source["identity"])
            replacement["categories"] = source["categories"]
        else:
            replacement = generate_artist_payload({"id": post_id, "title": payload.get("title") or (payload.get("subject") or {}).get("title") or names[0], "url": payload.get("url")}, names[0], fetch)
        if not replacement or not valid(replacement):
            raise RuntimeError("Cannot safely repair reviewed Apple identity for post " + post_id)
        repairs[post_id] = replacement
    repairs.update(repair_contextual_reunions(best, fetch=fetch))
    return repairs


# Verified artist relationships, not per-article overrides. Require both
# members in the headline before replacing a standalone recovered catalogue.
CONTEXTUAL_GROUPS = (
    ("R.E.M.", "311145", ("Peter Buck", "Michael Stipe")),
)


def repair_contextual_reunions(best, *, fetch=get_text):
    repairs = {}
    for pid, (_, old) in best.items():
        subject = old.get("subject") or {}
        title = old.get("title") or subject.get("title") or ""
        names = {normalize(n) for n in subject.get("primaryArtists") or []}
        for band, band_id, members in CONTEXTUAL_GROUPS:
            member_keys = {normalize(n) for n in members}
            if not names.intersection(member_keys | {normalize(band)}):
                continue
            headline = " " + normalize(title) + " "
            if not all(" " + n + " " in headline for n in member_keys):
                continue
            # Reuse a verified band catalogue if available; otherwise look up
            # the verified artist ID directly, never a same-name search hit.
            items = {}
            for _, candidate in best.values():
                for group in candidate.get("categories") or []:
                    if group.get("category") != "LISTEN":
                        continue
                    for item in group.get("items") or []:
                        if str(item.get("appleArtistId") or "") == band_id and normalize(item.get("creator")) == normalize(band):
                            items[item.get("url") or item.get("title")] = item
            if not items:
                try:
                    url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode(
                        {"id": band_id, "country": "fr", "entity": "album", "limit": 100})
                    for row in json.loads(fetch(url)).get("results") or []:
                        if (row.get("wrapperType") != "collection" or str(row.get("artistId")) != band_id
                            or normalize(row.get("artistName")) != normalize(band)):
                            continue
                        link, artwork, name = row.get("collectionViewUrl"), row.get("artworkUrl100"), row.get("collectionName")
                        if link and artwork and name:
                            items[link] = {"category": "LISTEN", "title": name, "creator": band,
                                           "mediaType": "Album", "url": link, "canonicalAppleUrl": link,
                                           "artworkUrl": artwork.replace("100x100bb", "300x300bb"),
                                           "appleArtistId": band_id, "relevanceTier": "DIRECT"}
                except Exception as exc:
                    print("Contextual group lookup unavailable:", band, repr(exc))
            rows = [dict(item, relevanceReason="Recording by the band shared by the article's subjects.",
                         relationshipContext="Shared band of headline artists") for item in items.values()]
            # Do not keep an unrelated standalone catalogue if lookup fails.
            repairs[pid] = dict(old, title=title,
                subject=dict(subject, title=title, primaryArtists=[band], people=list(members)),
                identity={"level": "HIGH", "artistIds": {band: band_id}},
                categories=[{"category": "LISTEN", "items": rows}] if rows else [])
    return repairs


ARTIST_ASSOCIATIONS_URL = "https://archive.electriceyerock.com/proof/artist-index.json"

# Editorially reviewed article scope; performer names are loaded from the
# canonical index rather than independently maintained in this module.
REVIEWED_FESTIVAL_POSTS = {
    "6171744279621653866": "https://www.electriceyerock.com/2025/11/an-interview-with-david-vincent-of.html",
    "2449100182166302159": "https://www.electriceyerock.com/2025/07/the-darts-killer-kin-join-forces-in.html",
    "2056876380820259209": "https://www.electriceyerock.com/2025/12/chicago-blues-festival-tour-feat-selwyn.html",
    "7196149893880762788": "https://www.electriceyerock.com/2026/12/chicago-blues-festival-tour-feat-zac.html",
}

def repair_indexed_festivals(best: dict, *, fetch=get_text) -> dict[str, dict]:
    index = json.loads(fetch(ARTIST_ASSOCIATIONS_URL))
    repairs = {}
    for post_id, url in REVIEWED_FESTIVAL_POSTS.items():
        names = sorted({a["canonicalName"] for a in index["artists"]
                        if post_id in map(str, a.get("articleIds") or [])
                        and url in (a.get("articleUrls") or [])
                        and normalize(a["canonicalName"]) != "chicago blues festival"})
        if post_id == "2449100182166302159":
            names = ["The Darts", "Killer Kin"]
        if post_id == "6171744279621653866":
            # The interview subject is a person, not a verified solo Apple ID.
            # Never accept a same-name solo catalogue without recording evidence.
            names = ["Morbid Angel", "Terrorizer", "Vltimas", "I Am Morbid"]
        if not names:
            raise RuntimeError("Missing canonical festival performers: " + post_id)
        old = best.get(post_id, (None, {}))[1]
        allowed = {normalize(n) for n in names}
        old_names = {normalize(n) for n in (old.get("subject") or {}).get("primaryArtists", [])}
        old_items = [i for g in old.get("categories") or [] for i in g.get("items") or []]
        def matches_reviewed(item):
            creator = normalize(item.get("creator"))
            pinned = REVIEWED_ARTIST_IDS.get(creator)
            if pinned:
                return any(REVIEWED_ARTIST_IDS.get(name) == pinned for name in allowed) and str(item.get("appleArtistId")) == pinned
            return creator in allowed
        if old_names == allowed and old_items and all(matches_reviewed(i) for i in old_items) and all(any(normalize(i.get("creator")) == name or (REVIEWED_ARTIST_IDS.get(name) and str(i.get("appleArtistId")) == REVIEWED_ARTIST_IDS[name]) for i in old_items) for name in allowed):
            continue
        post = {"id": post_id, "url": url, "title": old.get("title") or (old.get("subject") or {}).get("title") or " & ".join(names)}
        groups = {}
        resolved = {}
        for name in names:
            try:
                payload = generate_artist_payload(post, name, fetch, minimum_albums=1)
            except Exception as exc:
                print("Festival performer lookup unavailable:", name, repr(exc))
                continue
            if not payload:
                continue
            resolved[name] = payload["identity"]["artistId"]
            for group in payload["categories"]:
                items = group["items"]
                if post_id == "6171744279621653866":
                    items = [dict(item, relevanceReason="Recording by a band associated with interview subject David Vincent; individual recording credit not verified.", relationshipContext="David Vincent associated act") for item in items]
                groups.setdefault(group["category"], []).append(items)
        if not resolved:
            # Do not publish known unrelated items or block the whole archive.
            print("No verified festival catalogue:", post_id)
        categories = []
        for category, lists in groups.items():
            items = [rows[n] for n in range(max(map(len, lists))) for rows in lists if n < len(rows)]
            categories.append({"category": category, "items": items})
        repairs[post_id] = {"schemaVersion": 1, "postId": post_id, "url": url,
                            "title": post["title"], "storefront": "FR",
                            "subject": {"title": post["title"], "primaryArtists": names, "people": ["David Vincent"] if post_id == "6171744279621653866" else []},
                            "identity": {"level": "INDEX_VERIFIED", "artistIds": resolved},
                            "categories": categories}
    return repairs

# Recover archive omissions without replacing healthy READY concert reviews.
# Playlist evidence is kept separate from direct editorial subject identity.
def verified_artist_ids(payload):
    identity = payload.get("identity") or {}
    if identity.get("level") not in {"HIGH", "INDEX_VERIFIED"}:
        return {}
    raw_ids = dict(identity.get("artistIds") or {})
    raw_ids.update(identity.get("subjectArtistIds") or {})
    mapping = {str(n): str(a) for n, a in raw_ids.items() if str(a).isdigit()}
    names = (payload.get("subject") or {}).get("primaryArtists") or []
    if len(names) == 1 and str(identity.get("artistId") or "").isdigit():
        mapping.setdefault(names[0], str(identity["artistId"]))
    allowed = {normalize(n) for n in names + (payload.get("subject") or {}).get("playlistArtists", [])}
    return {n: a for n, a in mapping.items() if normalize(n) in allowed
            and (not REVIEWED_ARTIST_IDS.get(normalize(n)) or REVIEWED_ARTIST_IDS[normalize(n)] == a)}


def corroborate_index_identities(best, content_index):
    """Promote a single MEDIUM artist only with independent editorial and
    existing exact-ID catalogue evidence; never promote on a name alone."""
    articles = content_index.get("articles", [])
    artists = content_index.get("artists", {})
    by_pid = {str(a.get("pi")): (offset, a) for offset, a in enumerate(articles)}
    sightings = {}
    for _, payload in best.values():
        for name, aid in verified_artist_ids(payload).items():
            sightings.setdefault(normalize(name), set()).add(aid)
        for group in payload.get("categories", []):
            if group.get("category") == "LISTEN":
                for card in group.get("items", []):
                    if card.get("relevanceTier") == "DIRECT" and str(card.get("appleArtistId") or "").isdigit():
                        sightings.setdefault(normalize(card.get("creator")), set()).add(str(card["appleArtistId"]))
    repairs = {}
    for pid, (_, payload) in best.items():
        identity, subject = payload.get("identity") or {}, payload.get("subject") or {}
        names = subject.get("primaryArtists") or []
        aid = str(identity.get("artistId") or "")
        if (identity.get("level") != "MEDIUM" or not aid.isdigit() or len(names) != 1
                or subject.get("playlistArtists") or pid in REVIEWED_THEMES
                or pid in REVIEWED_ARTICLE_REPAIRS or pid not in by_pid):
            continue
        name = names[0]
        key = normalize(name)
        if not key or key in article_excluded_names(pid) or sightings.get(key) != {aid}:
            continue
        if REVIEWED_ARTIST_IDS.get(key, aid) != aid:
            continue
        offset, article = by_pid[pid]
        slugs = article.get("a") or []
        if len(slugs) != 1:
            continue
        indexed = artists.get(slugs[0], {})
        title = normalize(subject.get("title") or payload.get("title"))
        ambiguity = (indexed.get("identity") or {}).get("ambiguityClass")
        if (ambiguity in {"ambiguous", "common_word"} or len(key.split()) < 2) and REVIEWED_ARTIST_IDS.get(key) != aid:
            continue
        if (normalize(indexed.get("n")) != key or offset not in indexed.get("da", [])
                or key not in {normalize(label) for label in article.get("l", [])}
                or normalize(article.get("t")) != title
                or not re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", title)
                or "playlist" in title):
            continue
        releases = set()
        for group in payload.get("categories", []):
            if group.get("category") != "LISTEN":
                continue
            for card in group.get("items", []):
                url = card.get("canonicalAppleUrl") or card.get("url") or ""
                parsed = urllib.parse.urlsplit(url)
                if (card.get("relevanceTier") == "DIRECT" and normalize(card.get("creator")) == key
                        and str(card.get("appleArtistId") or "") == aid
                        and normalize(card.get("mediaType")) == "album"
                        and parsed.scheme == "https"
                        and parsed.hostname in {"music.apple.com", "geo.music.apple.com", "itunes.apple.com"}
                        and "/album/" in parsed.path and re.search(r"/(?:id)?[0-9]+$", parsed.path)):
                    releases.add(card_key(card))
        if len(releases) >= 2:
            repairs[pid] = dict(payload, identity=dict(identity, level="INDEX_VERIFIED",
                verificationSource="CONTENT_INDEX_CATALOGUE"))
    return repairs


def reconcile_editorial_subjects(best, content_index, state, *, fetch=get_text, now=None, max_lookups=8):
    """Repair missing/incorrect primary identities using independent editorial
    direct-subject evidence and exact-name Apple catalogue corroboration.

    In particular, a real playlist track credit can establish an artist ID,
    but its parent album is never copied as a discography entry. A verified
    exact-ID catalogue lookup establishes ownership. Leading articles are
    meaningful: 'The X' and 'X' can be two unrelated recording artists.
    """
    now = int(time.time()) if now is None else now
    artists = content_index.get("artists") or {}
    articles = content_index.get("articles") or []
    track_ids, direct_ids = {}, {}
    for _, payload in best.values():
        playlist = (payload.get("identity") or {}).get("source") == "PLAYLIST_TRACKLIST"
        ids = verified_artist_ids(payload)
        for group in payload.get("categories", []):
            if group.get("category") != "LISTEN":
                continue
            for card in group.get("items", []):
                name = normalize(card.get("creator"))
                aid = str(card.get("appleArtistId") or "")
                if not name or not aid.isdigit() or card.get("relevanceTier") != "DIRECT":
                    continue
                if not any(normalize(n)==name and a==aid for n,a in ids.items()):
                    continue
                if playlist and card.get("recommendationProvenance") == "PLAYLIST_TRACKLIST":
                    track_ids.setdefault(name,set()).add(aid)
                elif not playlist and card.get("recommendationProvenance") != "PLAYLIST_TRACKLIST":
                    direct_ids.setdefault(name,set()).add(aid)

    def proof(name, indexed):
        key=normalize(name)
        pin=REVIEWED_ARTIST_IDS.get(key)
        info=indexed.get("identity") or {}
        if pin:
            return pin
        if info.get("appleIdentityConfidence")=="HIGH" and str(info.get("appleArtistId") or "").isdigit():
            return str(info["appleArtistId"])
        if info.get("ambiguityClass") in {"ambiguous","common_word"} or len(key.split())<2:
            return None
        # A different same-spelling Apple identity is a genuine conflict,
        # not an excuse to choose whichever has more albums.
        ids=track_ids.get(key,set()) | direct_ids.get(key,set())
        return next(iter(ids)) if len(ids)==1 and track_ids.get(key) else None

    def album_rows(rows,name,aid):
        valid=[]
        for i in rows:
            if (str(i.get("appleArtistId") or "")==aid and normalize(i.get("creator"))==normalize(name)
                    and i.get("relevanceTier")=="DIRECT" and normalize(i.get("mediaType"))=="album"
                    and i.get("recommendationProvenance")!="PLAYLIST_TRACKLIST"
                    and i.get("artworkUrl") and affiliate_link(i.get("url") or i.get("canonicalAppleUrl"),"LISTEN")):
                valid.append(i)
        return merge_cards(valid)

    repairs, queried = {}, {}
    calls=0
    for offset, article in enumerate(articles):
        pid=str(article.get("pi") or "")
        if pid not in best or pid in REVIEWED_THEMES or pid in REVIEWED_ARTICLE_REPAIRS:
            continue
        old=best[pid][1]
        subject=old.get("subject") or {}
        identity=old.get("identity") or {}
        title=normalize(article.get("t"))
        if (subject.get("playlistArtists") or identity.get("source")=="PLAYLIST_TRACKLIST"
                or "playlist" in title or article.get("y") not in {"news","concert_review","album_review","interview"}):
            continue
        old_title=normalize(subject.get("title") or old.get("title"))
        same_article=(title==old_title or bool(article.get("u") and article.get("u")==old.get("url")))
        # Legacy READY payloads may omit the URL and have an abbreviated
        # headline. The stable Blogger ID plus exact indexed direct-subject
        # label and reviewed Apple pin can independently corroborate them.
        # Keep the stricter headline/URL guard for unreviewed identities.
        labels={normalize(n) for n in article.get("l",[])}
        old_ids=verified_artist_ids(old)
        actual={}
        for slug in article.get("a",[]):
            artist=artists.get(slug,{})
            name=artist.get("n") or ""
            key=normalize(name)
            if (not key or key in article_excluded_names(pid) or key not in labels
                    or offset not in artist.get("da",[])
                    or not re.search(r"(?<![a-z0-9])"+re.escape(key)+r"(?![a-z0-9])",title)):
                continue
            aid=proof(name,artist)
            if not same_article and not (
                    aid and REVIEWED_ARTIST_IDS.get(key)==aid
                    and key in {normalize(n) for n in subject.get("primaryArtists",[])}
                    and re.search(r"(?<![a-z0-9])"+re.escape(key)+r"(?![a-z0-9])",old_title)):
                continue
            if aid:
                actual[name]=aid
        if not actual:
            continue
        # Only reconcile missing subjects, mistaken spelling/ID, or a
        # catalogue consisting solely of fallback/supplemental material.
        listen=[i for g in old.get("categories",[]) if g.get("category")=="LISTEN" for i in g.get("items",[])]
        needs={n:a for n,a in actual.items()
               if old_ids.get(n)!=a or not album_rows(listen,n,a)}
        if not needs:
            continue
        resolved={}
        for name,aid in needs.items():
            cache_key="catalogue|"+aid
            entry=state.get(cache_key,{})
            rows=album_rows(entry.get("items",[]),name,aid)
            if not rows and aid not in queried and calls<max_lookups:
                retry=state.get("editorial-identity-retry|"+aid,{}).get("retryAt",0)
                if now>=retry:
                    calls+=1
                    try:
                        fresh=generate_artist_payload({"id":pid,"title":article["t"],"url":article.get("u","")},
                            name,fetch,minimum_albums=1,exact_artist_id=aid,search_when_sparse=True)
                        rows=album_rows(fresh["categories"][0]["items"],name,aid) if fresh else []
                        if rows:
                            state[cache_key]={"items":rows,"retryAt":now+30*86400,"lookupVersion":2}
                        else:
                            state["editorial-identity-retry|"+aid]={"retryAt":now+86400}
                    except Exception as exc:
                        print("Editorial identity catalogue temporarily unavailable:",name,repr(exc))
                        state["editorial-identity-retry|"+aid]={"retryAt":now+3600}
                    queried[aid]=rows
            if not rows:
                rows=album_rows(queried.get(aid,[]),name,aid)
            if rows or REVIEWED_ARTIST_IDS.get(normalize(name)) == aid:
                resolved[name]=(aid,rows)
        if not resolved:
            continue
        # A directly indexed canonical name supersedes only the conflicting
        # old identity, not other independently verified co-headliners.
        old_names=subject.get("primaryArtists") or []
        conflicting={n for n in old_names if any(
            normalize(n).removeprefix("the ")==normalize(c).removeprefix("the ") and
            (normalize(n)!=normalize(c) or old_ids.get(n)!=a)
            for c,(a,_) in resolved.items())}
        bad_ids={old_ids[n] for n in conflicting if n in old_ids}
        known={n:a for n,a in old_ids.items() if n not in conflicting}
        known.update({n:a for n,(a,_) in resolved.items()})
        repertoire = {normalize(r) for n in known for r in REVIEWED_ARTISTS.get(n, {}).get("repertoireArtists", [])}
        known = {n:a for n,a in known.items() if normalize(n) not in repertoire}
        bad_ids-=set(known.values())
        # A legacy scalar ID is not a verified ownership mapping when the
        # payload has several artist names. Once a titled subject is proved,
        # discard that orphaned catalogue unless its owner is independently
        # verified among the retained subjects. Do not discard verified
        # co-headliners or explicitly linked non-subject repertoire.
        legacy_id = str(identity.get("artistId") or "")
        orphaned_legacy = (len(old_names)>1 and legacy_id.isdigit()
                           and legacy_id not in known.values()
                           and not any(a==legacy_id for a in old_ids.values()))
        if orphaned_legacy:
            bad_ids.add(legacy_id)
        orphaned_names = {normalize(i.get("creator")) for i in listen
                          if orphaned_legacy and str(i.get("appleArtistId") or "")==legacy_id}
        orphaned_names -= {normalize(n) for n in known}
        # If the old payload had no valid identity, its generic fallback
        # is not an independent recommendation for the now-known subject.
        fallback_tiers={"CONTENT_GENRE_FALLBACK","GENRE_NEIGHBOR"}
        fallback_sources={"GENRE_NEIGHBOR","ARTICLE_CONTENT_GENRE"}
        def keep(i):
            return (str(i.get("appleArtistId") or "") not in bad_ids
                    and normalize(i.get("creator")) not in ({normalize(n) for n in conflicting if n not in known} | orphaned_names)
                    and i.get("relevanceTier") not in fallback_tiers
                    and i.get("recommendationProvenance") not in fallback_sources)
        direct=[i for i in listen if keep(i) and any(album_rows([i],n,a) for n,a in known.items())]
        pools=[rows for n,(_,rows) in resolved.items() if n in known]
        first=[r[j] for j in range(max(map(len,pools),default=0)) for r in pools if j<len(r)]
        # Keep valid existing direct releases and put newly verified primary
        # subjects ahead of any supplementary or genre-based recommendations.
        combined=merge_cards(first,direct,[i for i in listen if keep(i) and i not in direct])
        groups=[{"category":"LISTEN","items":combined}]
        for group in old.get("categories",[]):
            if group.get("category")=="LISTEN":
                continue
            items=[i for i in group.get("items",[]) if keep(i)]
            if items:
                groups.append(dict(group,items=items))
        clean_identity={k:v for k,v in identity.items() if k not in {"artist","artistId","artistIds","subjectArtistIds","confidenceScore","source"}}
        clean_identity.update(level="INDEX_VERIFIED",artistIds=known,verificationSource="EDITORIAL_INDEX_EXACT_CATALOGUE")
        if len(known)==1:
            clean_identity["artistId"]=next(iter(known.values()))
        repairs[pid]=dict(old,subject=dict(subject,primaryArtists=list(known)),identity=clean_identity,categories=groups)
    print(json.dumps({"editorialIdentityLookups":calls,"editorialIdentityRepairs":len(repairs)}))
    return repairs


def card_key(item):
    url = urllib.parse.urlsplit(str(item.get("canonicalAppleUrl") or item.get("url") or ""))
    path = url.path.rstrip("/")
    stable = re.search(r"/(umc\.(?:cmc|cmr\.its\.bun)\.[a-z0-9]+|(?:id)?[0-9]+)$", path)
    if stable:
        return stable.group(1).removeprefix("id")
    return path or str(item.get("stableId") or (normalize(item.get("title")), normalize(item.get("creator"))))


def merge_cards(*groups, limit=None):
    items, seen = [], set()
    for rows in groups:
        for i in rows:
            key = card_key(i)
            if key not in seen:
                seen.add(key)
                items.append(i)
    return items if limit is None else items[:limit]


# Strong genre evidence only (title, label, explicit body mention).
GENRE_ALIASES = {
    "jazz": ("jazz", "jazz fusion", "jazz funk", "bebop", "hard bop"),
    "funk": ("funk", "jazz funk", "funk music"),
    "power metal": ("power metal",),
    "metal": ("heavy metal", "power metal", "metal", "thrash metal", "death metal", "doom metal", "black metal"),
    "punk": ("punk rock", "punk", "hardcore punk", "post punk"),
    "blues": ("blues", "blues rock"),
    "hip hop": ("hip hop", "rap"),
    "soul": ("soul music", "soul", "r b soul funk"),
    "rock": ("rock music", "rock and roll", "rock n roll", "rock"),
    "electronic": ("electronic music", "electronica", "techno", "house music", "electronic"),
    "country": ("country music", "country", "americana"),
    "pop": ("pop music", "pop"),
}

def playlist_genres(article):
    title = normalize(article.get("title"))
    labels = {normalize(x) for x in article.get("labels") or []}
    parser = _PlaylistText()
    parser.feed(article.get("content") or "")
    text = normalize(" ".join(parser.parts))
    genres = []
    for genre, aliases in GENRE_ALIASES.items():
        for alias in aliases:
            pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
            if alias in labels or re.search(pattern, title) or re.search(
                r"(?:genre|idiom|music|style|scene|sound) (?:of |of the )?" + pattern + r"|" +
                pattern + r" (?:genre|idiom|music|style|scene|sound)", text):
                genres.append(genre)
                break
    return genres


class _ArticleLabels(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.labels = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "ee-schema-label" in (values.get("class") or "").split() and values.get("data-label"):
            self.labels.append(values["data-label"])


def historical_ready_repairs(best, posts, queue, *, fetch=get_text, now=None, max_checks=6):
    """Repair older READY rows only if exact title and real labels corroborate
    a single indexed identity. Persist successes independently of stale source.
    """
    now = int(time.time()) if now is None else now
    candidates = []
    repaired = {}
    for pid, post in posts.items():
        old = best.get(pid, (None, {}))[1]
        if (not old or pid in REVIEWED_ARTICLE_REPAIRS or pid in REVIEWED_THEMES
                or post.get("playlist") or "fridays-playlist" in post.get("url", "").lower()
                or verified_artist_ids(old)):
            continue
        subject = old.get("subject") or {}
        title = old.get("title") or subject.get("title") or ""
        if (not title or len(subject.get("primaryArtists") or []) > 1
                or subject.get("playlistArtists") or "playlist" in normalize(title)):
            continue
        options = [n for n in post.get("names", []) if len(normalize(n)) >= 6
                   and normalize(n) not in article_excluded_names(pid)
                   and re.search(r"(?<![a-z0-9])" + re.escape(normalize(n)) + r"(?![a-z0-9])", normalize(title))]
        if not options:
            continue
        key = "article:" + pid
        entry = queue.get(key, {})
        cached = entry.get("payload")
        if cached and cached.get("postId") == pid and (cached.get("subject") or {}).get("title") == title:
            ids = verified_artist_ids(cached)
            if len(ids) == 1 and next(iter(ids)) in options:
                repaired[pid] = cached
        if now >= entry.get("retryAt", 0):
            candidates.append((entry.get("retryAt", 0), pid, post, title, options))
    for _, pid, post, title, options in sorted(candidates)[:max_checks]:
        key = "article:" + pid
        try:
            url = urllib.parse.urlsplit(post["url"])
            if url.scheme != "https" or url.hostname not in {"www.electriceyerock.com", "electriceyerock.com"}:
                continue
            parser = _ArticleLabels()
            parser.feed(fetch(post["url"]))
            labels = {normalize(label) for label in parser.labels}
            names = list(dict.fromkeys(n for n in options if normalize(n) in labels))
            if len(names) != 1 or "playlist" in labels:
                queue[key] = {"retryAt": now + 30*86400}
                continue
            payload = generate_artist_payload(dict(post, title=title), names[0], fetch, minimum_albums=1)
            if payload:
                repaired[pid] = payload
                queue[key] = {"retryAt": now + 30*86400, "payload": payload}
            else:
                queue[key] = dict(queue.get(key, {}), retryAt=now + 7*86400)
        except Exception as exc:
            print("Historical identity check unavailable:", pid, repr(exc))
            queue[key] = dict(queue.get(key, {}), retryAt=now + 3600)
    return repaired


def recover_archive(best, *, fetch=get_text, max_lookups=24, queue=None, now=None, playlist_posts=None):
    queue = queue if queue is not None else {}
    now = int(time.time()) if now is None else now
    index = json.loads(fetch(ARTIST_ASSOCIATIONS_URL))
    posts = {}
    catalogues = {}
    for artist in index.get("artists", []):
        name = artist["canonicalName"]
        if normalize(name) in {"chicago blues festival", "paris"}:
            continue
        for pid, url in zip(artist.get("articleIds", []), artist.get("articleUrls", [])) if len(artist.get("articleIds", [])) == len(artist.get("articleUrls", [])) else []:
            if str(pid).isdigit():
                p = posts.setdefault(str(pid), {"id": str(pid), "url": url, "names": []})
                if name not in p["names"]:
                    p["names"].append(name)
    # Full-text playlist discovery is optional: an unavailable feed must not
    # interrupt the already working archive recovery or publication.
    if playlist_posts is not None or fetch is get_text:
        try:
            # Merge the reviewed registry with the published index; the latter
            # only contains artists already associated with Electric Eye posts.
            artist_registry = list(index.get("artists", []))
            indexed_names = {normalize(a["canonicalName"]) for a in artist_registry}
            artist_registry.extend({"canonicalName": name} for name in REVIEWED_ARTISTS
                                   if normalize(name) not in indexed_names)
            for article in (playlist_posts if playlist_posts is not None else fetch_playlist_posts(fetch)):
                if not article["url"]:
                    continue
                names = playlist_cited_names(article, artist_registry, index.get("structuralLabels", []))
                if not names:
                    continue
                p = posts.setdefault(article["id"], {"id": article["id"], "url": article["url"], "names": []})
                p["playlist"] = True
                p["title"] = article["title"]
                p["names"] = list(dict.fromkeys(names + p["names"]))
                p["citedNames"] = names
                p["genres"] = playlist_genres(article)
        except Exception as exc:
            print("Full-text playlist discovery unavailable:", repr(exc))
    # Reviewed playlist subjects remain available even if the Blogger feed or
    # published index temporarily fails to supply every named artist.
    for pid, override in IDENTITY_OVERRIDES.get("articleOverrides", {}).items():
        reviewed = override.get("playlistArtists") or []
        if not reviewed:
            continue
        old = best.get(pid, (None, {}))[1]
        url = (posts.get(pid) or {}).get("url") or old.get("url")
        if not url:
            continue
        p = posts.setdefault(pid, {"id": pid, "url": url, "names": []})
        p["playlist"] = True
        p["reviewedPlaylist"] = True
        p["names"] = list(dict.fromkeys(reviewed + p["names"]))

    # Reuse only independently consistent direct catalogue items, never a
    # name-only match whose artist IDs conflict.
    for _, payload in best.values():
        for group in payload.get("categories", []):
            if group.get("category") != "LISTEN":
                continue
            for item in group.get("items", []):
                name = catalogue_name_key(item.get("creator"))
                aid = str(item.get("appleArtistId") or "")
                if (not name or not aid or item.get("relevanceTier") != "DIRECT"
                        or item.get("recommendationProvenance") == "PLAYLIST_TRACKLIST"):
                    # A track credit does not prove ownership of its parent
                    # album (compilations, guest appearances, soundtracks).
                    continue
                catalogues.setdefault(name, {}).setdefault(aid, {})[item.get("url") or item.get("title")] = item
    # Prioritize the two explicitly reported omissions, then newest archive
    # entries. Reused catalogues do not consume the network budget.
    priority = {"8373703717852838003": 0, "901705768580208745": 1}
    ordered = sorted(posts.values(), key=lambda p: p["url"], reverse=True)
    ordered.sort(key=lambda p: (-1 if p.get("reviewedPlaylist") else
                               priority.get(p["id"], 2 if p.get("playlist") or "fridays-playlist" in p["url"] else 3)))
    repairs = historical_ready_repairs(best, posts, queue, fetch=fetch, now=now)
    queried = {}
    calls = 0
    for post in ordered:
        pid = post["id"]
        # A playlist is strong evidence, not an exclusive recommendation mode.
        old_payload = best.get(pid, (None, {}))[1]
        has_tracks = (old_payload.get("identity") or {}).get("source") == "PLAYLIST_TRACKLIST"
        if pid in REVIEWED_ARTICLE_REPAIRS:
            continue
        playlist = post.get("playlist", False) or "fridays-playlist" in post["url"].lower()
        if pid in best and not playlist:
            continue
        old = filter_article_exclusions(best.get(pid, (None, {}))[1]) or {}
        title = post.get("title") or old.get("title") or (old.get("subject") or {}).get("title") or " / ".join(post["names"])
        # Preserve any existing playlist items; only augment from corroborated
        # indexed artists. Do not claim session credits from a name alone.
        # Only explicitly cited artists supplement a tracklist or a reviewed
        # theme; stale index-only associations are not enough.
        candidate_names = (post.get("citedNames", []) +
                           IDENTITY_OVERRIDES.get("articleOverrides", {}).get(pid, {}).get("playlistArtists", [])
                           if has_tracks or pid in REVIEWED_THEMES else post["names"])
        names = [name for name in dict.fromkeys(candidate_names)
                 if normalize(name) not in article_excluded_names(pid)]
        if not names:
            continue
        existing = [i for g in old.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])]
        covered = {catalogue_name_key(i.get("creator")) for i in existing}
        if playlist and old and all(catalogue_name_key(n) in covered for n in names):
            if not has_tracks or all(any(catalogue_name_key(i.get("creator")) == catalogue_name_key(n)
                                    and i.get("recommendationProvenance") != "PLAYLIST_TRACKLIST"
                                    for i in existing) for n in names):
                continue
        pools = []
        ids = {}
        for name in names:
            key = catalogue_name_key(name)
            pinned = REVIEWED_ARTIST_IDS.get(normalize(name))
            candidates = catalogues.get(key, {})
            valid = {aid: items for aid, items in candidates.items() if not pinned or aid == pinned}
            if len(valid) == 1:
                aid, items = next(iter(valid.items()))
                rows = list(items.values())
            else:
                # Use the exact normalized spelling (or reviewed ID) for
                # persisted state; do not merge unrelated names by article stripping.
                queue_key = "id:" + pinned if pinned else "name:" + catalogue_name_key(name)
                entry = queue.get(queue_key, {})
                cached = entry.get("payload")
                if cached:
                    cached_id = str((cached.get("identity") or {}).get("artistId") or "")
                    cached_items = [i for g in cached.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])]
                    if (not cached_id or not cached_items or (pinned and cached_id != pinned)
                        or any(str(i.get("appleArtistId") or "") != cached_id for i in cached_items)
                        or (not pinned and any(catalogue_name_key(i.get("creator")) != key for i in cached_items))):
                        cached = None
                        entry = {}
                if queue_key not in queried:
                    candidate = cached
                    if calls < max_lookups and now >= entry.get("retryAt", 0):
                        calls += 1
                        try:
                            fresh = generate_artist_payload(dict(post, title=title), name, fetch, minimum_albums=1)
                            if fresh:
                                candidate = fresh
                                queue[queue_key] = {"status": "resolved", "retryAt": now + 30 * 86400, "payload": fresh}
                            else:
                                queue[queue_key] = {"status": "unresolved", "retryAt": now + 7 * 86400}
                                candidate = None
                        except Exception as exc:
                            print("Archive catalogue unavailable:", name, repr(exc))
                            queue[queue_key] = {"status": "temporary_failure", "retryAt": now + 3600}
                            if cached:
                                queue[queue_key]["payload"] = cached
                    queried[queue_key] = candidate
                candidate = queried.get(queue_key)
                if not candidate:
                    continue
                aid = candidate["identity"]["artistId"]
                rows = candidate["categories"][0]["items"]
            ids[name] = aid
            if playlist:
                rows = [dict(i, relevanceReason="Recording by an artist featured in this playlist article; session credit not verified.", relationshipContext="Artist featured in the article") for i in rows]
            pools.append(rows)
        if not pools:
            continue
        if playlist and existing and not has_tracks:
            for creator in sorted(covered):
                if not any(catalogue_name_key(n) == creator for n in ids):
                    rows = [i for i in existing if catalogue_name_key(i.get("creator")) == creator]
                    retained_ids = {str(i.get("appleArtistId") or "") for i in rows}
                    if len(retained_ids) == 1 and "" not in retained_ids:
                        ids[rows[0]["creator"]] = next(iter(retained_ids))
                        pools.append(rows)
        combined = []
        seen = set()
        for n in range(max(map(len, pools))):
            for rows in pools:
                if n >= len(rows):
                    continue
                item = rows[n]
                key = item.get("url") or (item.get("creator"), item.get("title"))
                if key not in seen:
                    seen.add(key)
                    combined.append(item)
        if has_tracks:
            combined = merge_cards(existing, combined)
            ids = dict((old.get("identity") or {}).get("artistIds") or {}, **ids)
        else:
            combined = merge_cards(combined)
        categories = [{"category": "LISTEN", "items": combined}]
        categories.extend(g for g in old.get("categories", []) if g.get("category") != "LISTEN")
        subject = dict(old.get("subject") or {}, title=title, primaryArtists=list(ids))
        subject["genres"] = list(dict.fromkeys(subject.get("genres", []) + post.get("genres", [])))
        identity = dict(old.get("identity") or {}, level="INDEX_VERIFIED", artistIds=ids)
        repairs[pid] = dict(old, schemaVersion=1, postId=pid, title=title, url=post["url"], storefront="FR",
                            subject=subject, identity=identity, categories=categories)
    print(json.dumps({"archiveLookups": calls, "queueEntries": len(queue)}))
    return repairs

class _PlaylistText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


# Only infer previously unknown names from explicit musical relationships,
# not arbitrary capitalized phrases (e.g. venues, cities, film titles).
_MUSIC_NAME_CUE = re.compile(
    r"\b(?:the work of|(?:artists|musicians|bands|pioneers|architects|performers|composers|singers|guitarists|bassists|drummers|vocalists)\s+(?:like|such as|including)|(?:recorded|played|performed|toured|collaborated|worked)\s+with)\s+",
    re.IGNORECASE,
)
_NAME_TOKEN = r"[A-ZÀ-ÖØ-Þ][^\W\d_]*(?:[’'\-][^\W\d_]+)*"
_PERSON_NAME = re.compile(_NAME_TOKEN + r"(?:[ \t]+" + _NAME_TOKEN + r"){1,3}(?![\w’'])")
_NAME_SEPARATOR = re.compile(r"\s*(?:,\s*(?:and\s+)?|(?:and|&)\s+)")

def music_context_names(body):
    for cue in _MUSIC_NAME_CUE.finditer(body):
        position = cue.end()
        for _ in range(12):
            match = _PERSON_NAME.match(body, position)
            if not match:
                break
            yield match.group()
            separator = _NAME_SEPARATOR.match(body, match.end())
            if not separator:
                break
            position = separator.end()


def playlist_cited_names(post, artists, structural_labels=()):
    """Identify explicit artist mentions, not arbitrary words in HTML attributes."""
    parser = _PlaylistText()
    parser.feed(post.get("content") or "")
    body = " ".join(parser.parts)
    normalized_body = normalize(body)
    labels = {normalize(x) for x in post.get("labels", [])}
    title = normalize(post.get("title"))
    blocked = {normalize(x) for x in structural_labels} | {
        "concerts", "playlists", "sessions", "contributions", "reviews",
        "drums", "bass", "guitar", "guitarist", "music", "rip", "r i p",
        "rest in peace", "paris", "france", "apple music", "live", "video",
        "rock and roll", "hip hop", "r b soul funk", "rock n roll"
    }
    ambiguous = {"air", "accept", "ash", "asia", "beat", "circle", "down",
                 "earth", "europe", "fish", "garbage", "ghost", "kiss",
                 "live", "ride", "seal", "spoon", "sugar", "trust", "winter", "yes"}
    def occurs(key, text):
        return bool(key and re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", text))
    excluded = article_excluded_names(post.get("id"))
    result = []
    for artist in artists:
        name = artist["canonicalName"]
        key = normalize(name)
        if key in blocked or key in excluded:
            continue
        surfaces = [name, *artist.get("aliases", [])]
        terms = {normalize(n) for n in surfaces} - {""}
        for term in terms:
            if term in blocked or term in excluded:
                continue
            if term in labels or occurs(term, title):
                if term not in ambiguous or term in labels:
                    result.append(name)
                    break
            # A distinctive multiword name is useful even if cited once.
            # Single-word body matches require exact spelling/capitalization;
            # especially ambiguous names also need a music-context cue.
            if (len(term) >= 6 and term not in ambiguous and occurs(term, normalized_body)
                    and (" " in term or any(normalize(surface) == term and re.search(
                        r"(?<!\w)" + re.escape(surface) + r"(?!\w)", body)
                        for surface in surfaces))):
                result.append(name)
                break
            if term in ambiguous and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", body) and re.search(r"(?i)\b(?:recorded|played|album|track|song|worked|recording|sessions|with)\b[^.!?]{0,80}(?<!\w)" + re.escape(name) + r"(?!\w)", body):
                result.append(name)
                break
    known = {normalize(n) for n in result}
    # Unknown but explicitly labelled and mentioned names may be resolved
    # directly by Apple; ambiguous catalogue matches remain rejected.
    for label in post.get("labels", []):
        if re.match(r"^\s*theme\s*:", str(label), re.I):
            continue
        key = normalize(label)
        if key not in blocked and key not in excluded and key not in known and len(key) >= 5 and (occurs(key, title) or occurs(key, normalized_body)):
            result.append(label)
            known.add(key)
    # Apple catalog resolution subsequently rejects ambiguous or unmatched
    # names, so this is discovery only, not a confirmed artist identity.
    for name in music_context_names(body):
        key = normalize(name)
        if key not in blocked and key not in excluded and key not in known:
            result.append(name)
            known.add(key)
    return list(dict.fromkeys(result))


# Public Apple Music playlist pages include their rendered track records in a
# serialized JSON script. Read only the published page, never a private API,
# token, or hidden user data. Fail closed if Apple changes the schema.
_PLAYLIST_ID = re.compile(r"pl\.[A-Za-z0-9._-]{1,120}\Z")
_APPLE_HOSTS = {"music.apple.com", "embed.music.apple.com", "geo.music.apple.com"}


def playlist_ids_from_html(content):
    class Links(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.ids = []

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            link = a.get("src") if tag == "iframe" else a.get("href") if tag == "a" else None
            if not link:
                return
            try:
                u = urllib.parse.urlsplit(link)
            except ValueError:
                return
            parts = u.path.strip("/").split("/")
            if (u.scheme == "https" and u.hostname in _APPLE_HOSTS and "playlist" in parts
                    and _PLAYLIST_ID.fullmatch(parts[-1]) and parts[-1] not in self.ids):
                self.ids.append(parts[-1])
    parser = Links()
    parser.feed(content or "")
    return parser.ids


def fetch_public_playlist_html(playlist_id):
    if not _PLAYLIST_ID.fullmatch(playlist_id):
        raise ValueError("Invalid Apple playlist identifier")
    url = "https://music.apple.com/fr/playlist/" + playlist_id + "?l=en"
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; ElectricEyePlaylistMetadata/1.0)",
        "Accept": "text/html",
    })
    with urllib.request.urlopen(request, timeout=15) as response:
        if urllib.parse.urlsplit(response.geturl()).hostname != "music.apple.com":
            raise ValueError("Unexpected Apple playlist redirect")
        raw = response.read(12 * 1024 * 1024 + 1)
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("Apple playlist page exceeds size bound")
    return raw.decode("utf-8-sig")


def parse_public_playlist_tracks(html, playlist_id):
    class SerializedData(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.active = False
            self.parts = []

        def handle_starttag(self, tag, attrs):
            if tag == "script" and dict(attrs).get("id") == "serialized-server-data":
                self.active = True

        def handle_endtag(self, tag):
            if tag == "script":
                self.active = False

        def handle_data(self, data):
            if self.active:
                self.parts.append(data)
    parser = SerializedData()
    parser.feed(html)
    data = json.loads("".join(parser.parts))
    pages = [p for p in data.get("data", [])
             if p.get("intent", {}).get("contentDescriptor", {}).get("identifiers", {}).get("storeAdamID") == playlist_id
             and p.get("intent", {}).get("contentDescriptor", {}).get("kind") == "playlist"]
    if len(pages) != 1:
        raise ValueError("Apple playlist identity not verified")
    sections = pages[0]["data"]["sections"]
    counts = [i.get("trackCount") for s in sections if s.get("itemKind") == "containerDetailHeaderLockup"
              for i in s.get("items", []) if isinstance(i.get("trackCount"), int)]
    track_rows = [i for s in sections if s.get("itemKind") == "trackLockup" for i in s.get("items", [])]
    if len(counts) != 1 or not counts[0] or counts[0] != len(track_rows):
        raise ValueError("Apple playlist tracklist incomplete")
    def descriptor(link, kind):
        d = (link.get("segue") or {}).get("destination", {}).get("contentDescriptor") or {}
        identifier = str((d.get("identifiers") or {}).get("storeAdamID") or "")
        url = str(d.get("url") or "")
        parsed = urllib.parse.urlsplit(url)
        if (d.get("kind") == kind and identifier.isdigit() and parsed.scheme == "https"
                and parsed.hostname == "music.apple.com" and parsed.path.rstrip("/").endswith("/" + identifier)):
            return (str(link.get("title") or ""), identifier, url)
        return None
    tracks = []
    for row in track_rows:
        if row.get("isDisabled"):
            continue
        song = row.get("contentDescriptor") or {}
        song_id = str((song.get("identifiers") or {}).get("storeAdamID") or "")
        artists = [d for link in row.get("subtitleLinks") or [] if (d := descriptor(link, "artist"))]
        albums = [d for link in row.get("tertiaryLinks") or [] if (d := descriptor(link, "album"))]
        artwork = str(((row.get("artwork") or {}).get("dictionary") or {}).get("url") or "")
        picture = urllib.parse.urlsplit(artwork)
        if (song.get("kind") != "song" or not song_id.isdigit() or not artists or len(albums) != 1
                or not row.get("title") or not artwork or picture.scheme != "https"
                or not (picture.hostname or "").endswith(".mzstatic.com")):
            continue
        album_title, album_id, album_url = albums[0]
        if not album_title or not artists[0][0]:
            continue
        art = artwork.replace("{w}", "600").replace("{h}", "600").replace("{f}", "jpg")
        if "{" in art or "}" in art:
            continue
        tracks.append({"trackId": song_id, "trackTitle": row["title"], "credit": row.get("artistName") or artists[0][0],
                       "artists": [{"name": name, "id": aid} for name, aid, _ in artists if name],
                       "albumId": album_id, "albumTitle": album_title, "albumUrl": album_url, "artworkUrl": art})
    # Missing/unavailable songs are acceptable only if the page itself was
    # complete and most entries still have usable official album metadata.
    if not tracks or len(tracks) < 0.7 * counts[0]:
        raise ValueError("Insufficient verified track metadata")
    return tracks


def playlist_tracklist_payload(article, tracks, old, limit=None):
    pid = str(article["id"])
    if pid in REVIEWED_ARTICLE_REPAIRS:
        return None
    excluded = article_excluded_names(pid)
    # Editorially named artists first, then one album per distinct artist
    # before a second. If there are more artists than slots, sample across
    # the playlist rather than omitting the latter half.
    priorities = {normalize(n) for n in (article.get("names") or [])}
    priorities.update(normalize(n) for n in IDENTITY_OVERRIDES.get("articleOverrides", {}).get(pid, {}).get("playlistArtists", []))
    groups = {}
    seen = set()
    all_ids = {}
    for track in tracks:
        artists = track.get("artists") or []
        if not artists or any(normalize(a["name"]) in excluded for a in artists):
            continue
        for a in artists:
            all_ids.setdefault(a["name"], a["id"])
        artist = next((a for a in artists if normalize(a["name"]) in priorities), artists[0])
        if track["albumId"] in seen:
            continue
        seen.add(track["albumId"])
        groups.setdefault((artist["name"], artist["id"]), []).append(track)
    if not groups:
        return None
    preferred = [a for a in groups if normalize(a[0]) in priorities]
    others = [a for a in groups if a not in preferred]
    if limit is not None and len(preferred) + len(others) > limit:
        remaining = max(0, limit - len(preferred))
        if remaining and len(others) > remaining:
            others = [others[round(i * (len(others) - 1) / max(1, remaining - 1))] for i in range(remaining)]
        else:
            others = others[:remaining]
    ordered = (preferred + others) if limit is None else (preferred + others)[:limit]
    items = []
    ids = {}
    for i in range(max(len(groups[a]) for a in ordered)):
        for name, aid in ordered:
            rows = groups[(name, aid)]
            if i >= len(rows) or (limit is not None and len(items) >= limit):
                continue
            t = rows[i]
            # This is the credited track artist, not an assertion that the
            # parent album is a solo record (e.g. compilations/collaborations).
            if name in ids and ids[name] != aid:
                continue
            ids[name] = aid
            items.append({"category": "LISTEN", "stableId": t["albumId"], "title": t["albumTitle"],
                          "creator": name, "appleArtistId": aid,
                          "mediaType": ("Single" if t["albumTitle"].endswith(" - Single") else
                                        "EP" if t["albumTitle"].endswith(" - EP") else "Album"),
                          "url": t["albumUrl"], "canonicalAppleUrl": t["albumUrl"], "artworkUrl": t["artworkUrl"],
                          "relevanceTier": "DIRECT", "relevanceScore": 110,
                          "relevanceReason": "Contains playlist track: " + t["trackTitle"],
                          "relationshipContext": "Playlist track credited to " + t["credit"],
                          "recommendationProvenance": "PLAYLIST_TRACKLIST"})
    if not items:
        return None
    title = article.get("title") or old.get("title") or (old.get("subject") or {}).get("title") or ""
    # Preserve independently verified title/body artist albums, but not
    # unrelated or previously generated tracklist cards after a playlist edit.
    old_ids = verified_artist_ids(old)
    extras = [i for g in old.get("categories", []) if g.get("category") == "LISTEN"
              for i in g.get("items", []) if i.get("recommendationProvenance") not in {"PLAYLIST_TRACKLIST", "THEME_LISTEN", "GENRE_LISTEN"}
              and normalize(i.get("creator")) not in excluded
              and str(i.get("appleArtistId") or "") in set(old_ids.values())]
    ids.update({n: aid for n, aid in old_ids.items() if normalize(n) not in excluded})
    primary = list(ids)
    all_ids.update(ids)
    items = merge_cards(items, extras)
    return dict(old, schemaVersion=1, postId=pid, title=title, url=article["url"], storefront="FR",
                subject=dict(old.get("subject") or {}, title=title, primaryArtists=primary,
                             playlistArtists=list(all_ids), genres=article.get("genres", [])),
                identity={"level": "INDEX_VERIFIED", "source": "PLAYLIST_TRACKLIST", "artistIds": all_ids},
                categories=[{"category": "LISTEN", "items": items}] +
                [g for g in old.get("categories", []) if g.get("category") != "LISTEN"])


def recover_playlist_tracklists(best, playlist_posts, state, *, fetch=fetch_public_playlist_html, max_lookups=6, now=None):
    """Bounded public retrieval, persistent cache, no loss on a temporary failure."""
    now = int(time.time()) if now is None else now
    entries = state.setdefault("playlists", {})
    associations = state.setdefault("articles", {})
    current = set()
    for article in playlist_posts:
        pid = str(article["id"])
        current.add(pid)
        refs = playlist_ids_from_html(article.get("content"))
        if refs and article.get("url"):
            names = playlist_cited_names(article, [{"canonicalName": n} for n in REVIEWED_ARTISTS])
            associations[pid] = {"id": pid, "title": article["title"], "url": article["url"], "refs": refs, "names": names, "genres": playlist_genres(article)}
        else:
            associations.pop(pid, None)
    # New/unseen playlists before refreshes; newest first, with the reviewed
    # jazz-funk test case prioritized until cached.
    articles = [a for pid, a in associations.items() if (pid in current or pid in best)
                and pid not in REVIEWED_ARTICLE_REPAIRS]
    articles.sort(key=lambda a: a["url"], reverse=True)
    articles.sort(key=lambda a: (0 if a["id"] == "2073130613575012966" and
                                  not all(entries.get(ref, {}).get("tracks") for ref in a["refs"]) else
                                 1 if any(not entries.get(ref, {}).get("tracks") for ref in a["refs"]) else 2))
    repairs, calls = {}, 0
    for article in articles:
        tracks = []
        for ref in article["refs"]:
            if not _PLAYLIST_ID.fullmatch(ref):
                continue
            entry = entries.get(ref, {})
            if calls < max_lookups and now >= entry.get("retryAt", 0):
                calls += 1
                try:
                    fresh = parse_public_playlist_tracks(fetch(ref), ref)
                    entry = {"tracks": fresh, "retryAt": now + 30 * 86400, "status": "resolved"}
                except Exception as exc:
                    print("Public playlist unavailable:", ref, repr(exc))
                    entry = dict(entry, retryAt=now + 86400, status="temporary_failure")
                entries[ref] = entry
            tracks.extend(entry.get("tracks") or [])
        if tracks and all(entries.get(ref, {}).get("tracks") for ref in article["refs"]):
            payload = playlist_tracklist_payload(article, tracks, best.get(article["id"], (None, {}))[1])
            if payload:
                repairs[article["id"]] = payload
    print(json.dumps({"playlistTracklistLookups": calls, "playlistTracklistArticles": len(repairs),
                      "playlistTracklistCache": len(entries)}))
    return repairs


def fetch_playlist_posts(fetch=get_text, max_pages=20):
    """Fetch full text for the explicitly labelled playlist archive."""
    seen = set()
    for label in ("Friday's Playlist", "Playlist", "Playlists"):
        for page in range(max_pages):
            url = BLOG_FEED_URL + "/-/" + urllib.parse.quote(label, safe="") + "?" + urllib.parse.urlencode({
                "alt": "json", "max-results": 100, "start-index": 1 + page * 100,
            })
            entries = json.loads(fetch(url)).get("feed", {}).get("entry", [])
            for entry in entries:
                pid = str(entry.get("id", {}).get("$t", "")).rsplit("post-", 1)[-1]
                if not pid.isdigit() or pid in seen:
                    continue
                seen.add(pid)
                yield {"id": pid, "title": entry.get("title", {}).get("$t", ""),
                       "url": next((x.get("href") for x in entry.get("link", []) if x.get("rel") == "alternate"), ""),
                       "labels": [x.get("term", "") for x in entry.get("category", [])],
                       "content": (entry.get("content") or {}).get("$t", "")}
            if len(entries) < 100:
                break

# Cross-media discovery: independent bounded queue, never replaces LISTEN.
AFFILIATE_TOKEN = "1010lScn"
MEDIA_WORKS = {
    "bob dylan": [("A Complete Unknown", "James Mangold", "Biographical film"), ("I'm Not There", "Todd Haynes", "Film inspired by Bob Dylan")],
    "david bowie": [("The Man Who Fell to Earth", "Nicolas Roeg", "Acting role"), ("Labyrinth", "Jim Henson", "Acting role and songs"), ("Moonage Daydream", "Brett Morgen", "Documentary subject")],
    "talking heads": [("Stop Making Sense", "Jonathan Demme", "Concert film")],
    "the rolling stones": [("Gimme Shelter", "Albert Maysles", "Documentary subject"), ("Shine a Light", "Martin Scorsese", "Concert film")],
    "trent reznor": [("The Social Network", "David Fincher", "Co-composer"), ("Gone Girl", "David Fincher", "Co-composer")],
    "iggy pop": [("Trainspotting", "Danny Boyle", "Soundtrack contribution")],
    "queen": [("Bohemian Rhapsody", "Bryan Singer", "Biographical film")],
    "elton john": [("Rocketman", "Dexter Fletcher", "Biographical film")],
    "the beatles": [("A Hard Day's Night", "Richard Lester", "Performers"), ("Help!", "Richard Lester", "Performers")],
    "prince": [("Purple Rain", "Albert Magnoli", "Acting role and soundtrack")],
    "johnny cash": [("Walk the Line", "James Mangold", "Biographical film")],
    "the doors": [("The Doors", "Oliver Stone", "Biographical film")],
}

# Reviewed French Apple TV product URLs, verified against title and director.
# Product identities corroborated by Apple's catalogue. Non-French
# titles are regional discovery seeds only, never French storefront claims.
REGIONAL_REVIEWED_TV = {"black sabbath": [
    ("umc.cmc.3wuulrk63k7c7q73j2qo8w00l", "The End"),
    ("umc.cmc.6hzlquzqy00oztortsguguem9", "Black Sabbath The End Live"),
    ("umc.cmc.6nywriw0kgnltku45qo2lyabp", "Black Sabbath Live… Gathered In Their Masses"),
    ("umc.cmc.6edyapdrqmyo7cxyvomh81cpa", "Black Sabbath - Paranoid"),
]}
REVIEWED_TV = {
    "black sabbath": [
        ("Black Sabbath - Paranoid", "Black Sabbath", "Documentary portrait of the band's album", "https://tv.apple.com/fr/movie/black-sabbath---paranoid/umc.cmc.6edyapdrqmyo7cxyvomh81cpa"),
    ],
    "eric clapton": [
        ("Eric Clapton: Slowhand at 70 - Live at the Royal Albert Hall", "Eric Clapton", "Concert film", "https://tv.apple.com/fr/movie/eric-clapton--slowhand-at-70---live-at-the-royal-albert-hall/umc.cmc.57x7tgjvpjeesswjdj7tcfz11"),
        ("Eric Clapton: Planes, Trains and Eric", "Eric Clapton", "Tour documentary and concert film", "https://tv.apple.com/fr/movie/eric-clapton-planes-trains-and-eric/umc.cmc.1w7xc7qzk8qnkwxegc84obng3"),
        ("Eric Clapton Unplugged... Over 30 Years Later", "Eric Clapton", "Concert film", "https://tv.apple.com/fr/movie/eric-clapton-unplugged-over-30-years-later/umc.cmc.13gc37i79sviywf0aqfp3et36"),
        ("Eric Clapton: The 1970s Review", "Eric Clapton", "Documentary portrait", "https://tv.apple.com/fr/movie/eric-clapton-the-1970s-review/umc.cmc.pub8u2gbso78ln6ssk3ggosu"),
    ],
    "ac dc": [
        ("AC/DC - Live at Donington", "David Mallet", "Concert film", "https://tv.apple.com/fr/movie/acdc---live-at-donington/umc.cmc.5xo1tp3ogvsskd6lvctxghzk7"),
        ("No Bull", "AC/DC", "Concert film", "https://tv.apple.com/fr/movie/no-bull/umc.cmc.vavufqyl92nlthkv7n4zlc50"),
        ("AC/DC : Forever Young", "AC/DC", "Documentary portrait of the band", "https://tv.apple.com/fr/movie/acdc--forever-young/umc.cmc.1dwnsyujypg1pmbu2lp5568ff"),
    ],
    "iron maiden": [
        ("Iron Maiden: Burning Ambition", "Malcolm Venville", "Documentary portrait of the band", "https://tv.apple.com/fr/movie/iron-maiden--burning-ambition/umc.cmc.7j9exupzbrt1ahsxcray4zmr"),
        ("Iron Maiden: Live After Death", "James Yukich", "Concert film", "https://tv.apple.com/fr/movie/iron-maiden-live-after-death/umc.cmc.5ty8k7wczviwkj9gofe915yc9"),
    ],
    "helloween": [
        ("Helloween: Summer Breeze 2026", "Helloween", "Concert film", "https://tv.apple.com/fr/movie/helloween--summer-breeze-2026/umc.cmc.5calzjj4yjqjghh9wbnpo4q2t"),
    ],
    "madonna": [
        ("Madame X", "Madonna", "Documentary portrait of the 2019–2020 concert tour", "https://tv.apple.com/fr/movie/madame-x/umc.cmc.6mvsrddp8okldc8mcd4s5shwa"),
        ("Rebel Heart Tour", "Madonna", "Full concert film", "https://tv.apple.com/fr/movie/rebel-heart-tour/umc.cmc.5hzq9ek3nsa1gi43yy9vv21or"),
        ("Madame X presents: Madame Xtra Q&A", "Madonna", "Documentary companion and artist interview", "https://tv.apple.com/fr/movie/madame-x-presents-madame-xtra-qa/umc.cmc.3wgxlqhovfzrtcajkqz36144e"),
        ("Madonna: The MDNA Tour", "Madonna", "Full concert film", "https://tv.apple.com/fr/movie/madonna-the-mdna-tour/umc.cmc.4c7xyiir52kq11ra3x9y8upw9"),
        ("Recherche, Susan désespérément", "Susan Seidelman", "Cast credit", "https://tv.apple.com/fr/movie/recherche-susan-desesperement/umc.cmc.3945xyl5kcziq44txzssvs0jc"),
        ("Dick Tracy", "Warren Beatty", "Cast credit", "https://tv.apple.com/fr/movie/dick-tracy/umc.cmc.4p5osbh4u04o3e8dgm5rftxzz"),
        ("Une équipe hors du commun", "Penny Marshall", "Cast credit", "https://tv.apple.com/fr/movie/une-equipe-hors-du-commun/umc.cmc.2ep1vwlxkikhdettd106s2qhc"),
    ],
    "miles davis": [("Ascenseur pour l'échafaud", "Louis Malle", "Film composer", "https://tv.apple.com/fr/movie/ascenseur-pour-lechafaud/umc.cmc.6tz16nw8t9qwmcerehh280xns")],
    "herbie hancock": [
        ("Blow Up", "Michelangelo Antonioni", "Film composer", "https://tv.apple.com/fr/movie/blow-up/umc.cmc.6jmno4toih5j4pf6j50k6vbto"),
        ("Colors", "Dennis Hopper", "Film composer", "https://tv.apple.com/fr/movie/colors/umc.cmc.46tu77meuc4fowlontm6ay991"),
        ("Valérian et la Cité des Mille Planètes", "Luc Besson", "Cast credit", "https://tv.apple.com/fr/movie/valerian-et-la-cite-des-mille-planetes/umc.cmc.24ee4hmu56fkncq2gt379m03a"),
    ],
    "bob dylan": [
        ("Un Parfait Inconnu", "James Mangold", "Biographical film", "https://tv.apple.com/fr/movie/un-parfait-inconnu/umc.cmc.we0jdzdewvmgozco5vku821q"),
        ("I'm Not There", "Todd Haynes", "Film inspired by Bob Dylan", "https://tv.apple.com/fr/movie/im-not-there/umc.cmc.5nd1b4gdogmyquvlcc2fawnrf"),
    ],
    "elton john": [("Rocketman", "Dexter Fletcher", "Biographical film", "https://tv.apple.com/fr/movie/rocketman/umc.cmc.38jktgokva0kk0hxrx0zc833f")],
    "iggy pop": [("Trainspotting", "Danny Boyle", "Soundtrack contribution", "https://tv.apple.com/fr/movie/trainspotting/umc.cmc.7h6dams52clx8k350g3qhw1et")],
    "prince": [("Purple Rain", "Albert Magnoli", "Acting role and soundtrack", "https://tv.apple.com/fr/movie/purple-rain/umc.cmc.5t7fv8d17cmaovpitpym25fek")],
}

class _AppleArtwork(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.image = ""

    def handle_starttag(self, tag, attrs):
        if tag != "meta" or self.image:
            return
        attrs = dict(attrs)
        if (attrs.get("property") or attrs.get("name")) == "og:image":
            value = attrs.get("content") or ""
            parsed = urllib.parse.urlsplit(value)
            if parsed.scheme == "https" and (parsed.hostname or "").endswith(".mzstatic.com"):
                self.image = value


def apple_reviewed_artwork(url, state, *, fetch=get_text, now=None):
    """Use Apple's own artwork; cache successful URLs and bound failed retries."""
    now = int(time.time()) if now is None else now
    key = "reviewed-artwork|" + url
    entry = state.get(key, {})
    if entry.get("artworkUrl"):
        return entry["artworkUrl"]
    if now < entry.get("retryAt", 0):
        return ""
    try:
        if fetch is get_text:
            req = urllib.request.Request(url, headers={"Accept": "text/html", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as response:
                html = response.read().decode("utf-8", errors="replace")
        else:
            html = fetch(url)
        parser = _AppleArtwork()
        parser.feed(html)
        state[key] = {"artworkUrl": parser.image, "retryAt": now + (30 * 86400 if parser.image else 3600)}
        return parser.image
    except Exception as exc:
        print("Reviewed Apple artwork unavailable:", url, repr(exc))
        state[key] = {"retryAt": now + 3600}
        return ""


def reviewed_theme_payloads(best, state, *, fetch=get_text, now=None, exclusive_only=False):
    """Merge reviewed theme items; exclusive article themes are final authorities."""
    repaired = {}
    for pid, theme in REVIEWED_THEMES.items():
        exclusive = theme.get("exclusive") is True
        if exclusive_only and not exclusive:
            continue
        if pid not in best and (not exclusive or not theme.get("title")):
            continue
        old = best.get(pid, (None, {"schemaVersion": 1, "postId": pid, "storefront": "FR",
                                   "subject": {"title": theme.get("title"), "people": []}}))[1]
        previous_art = {
            str(item.get("canonicalAppleUrl") or ""): item.get("artworkUrl")
            for group in old.get("categories", []) for item in group.get("items", [])
            if item.get("artworkUrl")
        }
        groups = []
        clean = filter_article_exclusions(old) or {}
        existing = {g["category"]: g["items"] for g in clean.get("categories", [])}
        for category, field in (("LISTEN", "listenItems"), ("WATCH", "watchItems")):
            items = []
            seen = set()
            for work in theme.get(field, []):
                url = str(work.get("url") or "")
                parsed = urllib.parse.urlsplit(url)
                match = (re.fullmatch(r"/fr/(?:movie/[^/]+/(umc\.cmc\.[a-z0-9]+)|movie-bundle/[^/]+/(umc\.cmr\.its\.bun\.[a-z0-9]+))", parsed.path)
                         if category == "WATCH" and parsed.hostname == "tv.apple.com" else
                         re.fullmatch(r"/fr/album/[^/]+/(\d+)", parsed.path)
                         if category == "LISTEN" and parsed.hostname == "music.apple.com" else None)
                if not match or parsed.scheme != "https" or parsed.username or parsed.password or not work.get("title"):
                    continue
                stable = next(v for v in match.groups() if v)
                if stable in seen:
                    continue
                seen.add(stable)
                artwork = work.get("artworkUrl") or previous_art.get(url) or ""
                if category == "WATCH" and not artwork:
                    artwork = apple_reviewed_artwork(url, state, fetch=fetch, now=now)
                reason = "Reviewed editorial theme: " + theme["label"]
                items.append({"stableId": stable, "category": category, "title": work["title"],
                              "creator": work.get("creator", ""), "mediaType": work.get("mediaType") or ("Film" if category == "WATCH" else "Album"),
                              "canonicalAppleUrl": url, "url": affiliate_link(url, category),
                              "artworkUrl": artwork, "releaseDate": str(work.get("year") or ""),
                              "storefront": "FR", "relevanceTier": "DIRECT", "relevanceScore": 130,
                              "relevanceReason": reason, "relationshipContext": reason,
                              "recommendationProvenance": "THEME_" + category, "discoverySource": "REVIEWED_THEME"})
            retained = [i for i in existing.get(category, [])
                        if i.get("recommendationProvenance") not in {"THEME_LISTEN", "THEME_WATCH"}
                        and (category != "LISTEN" or str(i.get("appleArtistId") or "") in set(verified_artist_ids(clean).values())
                             or i.get("recommendationProvenance") == "GENRE_LISTEN")]
            merged = merge_cards(items, [] if exclusive else retained)
            if merged:
                groups.append({"category": category, "items": merged})
        if not exclusive:
            groups.extend(g for g in clean.get("categories", []) if g.get("category") not in {"LISTEN", "WATCH"})
        if groups:
            title = (old.get("subject") or {}).get("title") or old.get("title") or ""
            identity = dict(clean.get("identity") or {})
            if exclusive or not verified_artist_ids(clean):
                identity = {"level": "THEME_VERIFIED", "artistId": None}
            identity["editorialTheme"] = theme["label"]
            repaired[pid] = dict(old, subject=dict(clean.get("subject") or {}, title=title,
                                 primaryArtists=theme.get("primaryArtists", []) if exclusive else (clean.get("subject") or {}).get("primaryArtists", [])),
                                 identity=identity, categories=groups)
    return repaired


def watch_relevance_kind(card):
    """Classify evidence, independently of the card's original ranking score."""
    sources = {card.get("discoverySource"), card.get("recommendationProvenance")}
    if sources & {"GENRE_ARTIST_FILM", "REVIEWED_GENRE"}:
        return "genre"
    if "RELATED_ARTIST_FILM" in sources:
        return "related"
    reason = str(card.get("relevanceReason") or "")
    if ("Soundtrack performer" in reason and not any(role in reason for role in
            ("Film subject", "Performance", "Film composer", "Cast credit"))):
        return "incidental"
    if "REPERTOIRE_ARTIST" in sources:
        return "repertoire"
    if card.get("relevanceTier") == "DIRECT" or sources & {
            "VERIFIED_ARTIST_MUSIC_VIDEO", "VERIFIED_FILM_SUBJECT", "REVIEWED_APPLE_TV",
            "VERIFIED_FILM_GRAPH", "VERIFIED_APPLE_TV_CREDIT", "EDITORIAL_THEME", "REVIEWED_THEME"}:
        return "direct"
    return "other"


def valid_related_watch(card):
    """Allow a direct member or ONE shared-member band, never a band chain.
    A related artist must be the film subject/performer, not incidental credit.
    The arrow-delimited provenance is also checked on historical cards.
    """
    context = str(card.get("relationshipContext") or card.get("relevanceReason") or "")
    trail, _, role = context.partition(" — ")
    if " → " not in trail or trail.count(" → ") > 2:
        return False
    if card.get("relationshipDepth", 1) != 1:
        return False
    return bool(re.search(r"film subject|\bperformance\b|concert|documentar|biograph|live on stage", role, re.I))


def named_watch_subject(payload):
    subject = payload.get("subject") or {}
    return bool(verified_artist_ids(payload) and
                (not subject.get("playlistArtists") or playlist_focus_ids(payload)))


def filter_watch_relevance(payload, cards):
    """Own and editorial content wins; genuine genre peers are a fallback.
    Keep direct film credits, but never let a soundtrack song displace music
    videos. Limit genre/related fallback per artist to avoid one peer taking
    over the entire shelf. Unfocused playlists and reviewed themes retain
    their editorial discovery logic.
    """
    named = named_watch_subject(payload)
    rows = [c for c in cards if watch_relevance_kind(c) != "related" or valid_related_watch(c)]
    if not named:
        return rows
    subject = payload.get("subject") or {}
    labels = {normalize(g) for g in subject.get("genres", []) + subject.get("readGenres", [])}
    if "glam metal" in labels:
        rows = [c for c in rows if not (watch_relevance_kind(c) == "genre" and
                "shared musical genre glam rock" in normalize(c.get("relevanceReason")))]
    direct = [c for c in rows if watch_relevance_kind(c) in {"direct", "repertoire"}]
    if direct:
        return [c for c in rows if watch_relevance_kind(c) not in {"genre", "related"}]
    # A verified concert/biography by a genuine genre peer is preferable to
    # a chain of unrelated band members. Retain up to 8 varied fallback cards.
    preferred = [c for c in rows if watch_relevance_kind(c) in {"related", "genre"}]
    preferred.sort(key=lambda c:(watch_relevance_kind(c) != "related", -float(c.get("relevanceScore") or 0)))
    counts = {}
    fallback = []
    for c in preferred:
        key = normalize(c.get("creator"))
        if counts.get(key, 0) >= 3 or len(fallback) >= 8:
            continue
        counts[key] = counts.get(key, 0) + 1
        fallback.append(c)
    return fallback + [c for c in rows if watch_relevance_kind(c) not in {"genre", "related"}]


def watch_priority(card):
    return {"direct":0,"repertoire":1,"related":2,"genre":3,"other":4,"incidental":5}[watch_relevance_kind(card)]


def filter_structural_genre_fallback(payload):
    """Clean unsafe graph associations and rank relevant WATCH first."""
    revised = []
    changed = False
    for group in payload.get("categories", []):
        if group.get("category") == "WATCH":
            items = group.get("items", [])
            kept = filter_watch_relevance(payload, items)
            if named_watch_subject(payload):
                kept = sorted(kept, key=watch_priority)
            changed |= kept != items
            if kept:
                revised.append(dict(group, items=kept))
        else:
            revised.append(group)
    if changed:
        payload = dict(payload, categories=revised)
    payload=rank_reviewed_collaboration(payload)
    names = {normalize(n) for n in (payload.get("subject") or {}).get("primaryArtists", [])}
    if not names or not names <= {"film", "movie", "movies", "films", "cinema", "soundtrack"}:
        return payload
    if verified_artist_ids(payload):
        return payload
    groups = []
    for group in payload.get("categories", []):
        items = [i for i in group.get("items", [])
                 if group.get("category") != "LISTEN" or not (
                     i.get("relevanceTier") == "CONTENT_GENRE_FALLBACK"
                     or i.get("discoverySource") == "ARTICLE_CONTENT_GENRE"
                     or i.get("recommendationProvenance") == "GENRE_NEIGHBOR")]
        if items:
            groups.append(dict(group, items=items))
    return dict(payload, categories=groups)


def reviewed_tv_items(name, *, state=None, fetch=get_text, now=None):
    result = []
    for title, director, reason, url in REVIEWED_TV.get(normalize(name), []):
        result.append({"stableId": url.rsplit("/", 1)[-1], "category": "WATCH",
                       "title": title, "creator": director, "mediaType": "Film",
                       "canonicalAppleUrl": url, "url": affiliate_link(url, "WATCH"),
                       "artworkUrl": apple_reviewed_artwork(url, state, fetch=fetch, now=now) if state is not None else "", "storefront": "FR", "relevanceTier": "DIRECT",
                       "relevanceScore": 123 if re.search(r"concert|documentary|biographical", reason, re.I) else 102, "relevanceReason": reason,
                       "relationshipContext": name + ": " + reason,
                       "discoverySource": "REVIEWED_APPLE_TV"})
    return result


def affiliate_link(url, category):
    parsed = urllib.parse.urlsplit(str(url or ""))
    host = parsed.hostname or ""
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return None
    if category == "READ":
        if host not in {"books.apple.com", "itunes.apple.com"}:
            return None
        # Books requires Toolbox-generated links. Do not invent attribution.
        return url if dict(urllib.parse.parse_qsl(parsed.query)).get("at") == AFFILIATE_TOKEN else None
    if host not in {"music.apple.com", "geo.music.apple.com", "tv.apple.com", "itunes.apple.com"}:
        return None
    if category == "LISTEN" and host not in {"music.apple.com", "geo.music.apple.com", "itunes.apple.com"}:
        return None
    params = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    params.update(at=AFFILIATE_TOKEN, ct="ee-related")
    if host in {"music.apple.com", "geo.music.apple.com"}:
        params.update(app="music", ls="1")
        host = "geo.music.apple.com"
    return urllib.parse.urlunsplit(("https", host, parsed.path, urllib.parse.urlencode(params), parsed.fragment))


def distinctive_short_artist(name):
    """Short names such as AC/DC and U2 are distinctive, unlike Yes or Air."""
    key = normalize(name)
    return 2 <= len(key) < 6 and bool(
        re.search(r"[A-Za-z][/+&][A-Za-z]", name)
        or (re.search(r"[A-Za-z]", name) and re.search(r"[0-9]", name)))


def synopsis_is_film_subject(name, synopsis):
    """Match explicit subject language, not a mere artist-name mention.

    The external film-subject discovery additionally requires an identity-
    resolved Wikipedia film backlink and a verified French Apple product.
    """
    key = normalize(name)
    if not key:
        return False
    n = r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])"
    text = normalize(synopsis)
    band = r"(?:(?:the|his|her|their|a|le|la|les|son|sa|un|une) )?(?:(?:norwegian|british|american|cult|notorious|legendary|iconic|progressive|prog|rock|black metal|heavy metal|punk|pop|musical|norvegien|norvegienne|britannique|culte|legendaire|emblematique|progressif) )*(?:band|group|groupe|formation) (?:named |called |nomme |nommee |baptise |baptisee )?"
    determiner = r"(?:(?:the|le|la|les|du|des|de la|de l) )?"
    subject = r"(?:story|history|life|career|rise|portrait|biopic|documentary|biography|movie|film|histoire|vie|carriere|parcours|ascension|documentaire|biographie) (?:of |about |on |de |d |du |des |sur )" + determiner + r"(?:" + band + r")?" + n
    founding = r"(?:forms?|founds?|starts?|creates?|formed|founded|creating|forming|fonde|forme|cree|monte|lance) " + band + n
    follows = r"(?:follows|chronicles|portrays|retraces|retrace|raconte|suit) " + determiner + r"(?:" + band + r")?" + n
    return any(re.search(p, text) for p in (subject, founding, follows))


def cross_media_item(row, name, entity, reviewed=None):
    title = str(row.get("trackName") or row.get("collectionName") or "")
    creator = str(row.get("artistName") or "")
    description = str(row.get("longDescription") or row.get("description") or "")
    url = row.get("trackViewUrl") or row.get("collectionViewUrl") or ""
    category = "WATCH" if entity == "movie" else "READ"
    kind = row.get("kind") or row.get("wrapperType") or ""
    if entity == "movie" and kind != "feature-movie":
        return None
    if entity != "movie" and kind not in {"ebook", "audiobook"}:
        return None
    key = normalize(name)
    if not key or not title:
        return None
    def has(text, term):
        return bool(re.search(r"(?:^| )" + re.escape(normalize(term)) + r"(?: |$)", normalize(text)))
    film_subject = (entity == "movie" and not reviewed and len(key) >= 6
                    and synopsis_is_film_subject(name, description)
                    and bool(re.search(r"(?i)\b(?:band|group|groupe|musician|musicien|singer|chanteur|music|musique|concert|rock|metal|rapper|rappeur|artist|artiste)\b", description)))
    if reviewed:
        work, director, reason = reviewed
        aliases = {"a complete unknown": {"un parfait inconnu"}, "the man who fell to earth": {"l homme qui venait d ailleurs"}, "walk the line": {"walk the line"}}
        if normalize(title) not in ({normalize(work)} | aliases.get(normalize(work), set())) or not has(creator, director):
            return None
    elif film_subject:
        reason = "Film subject — " + name
    elif entity == "movie":
        # Require explicit musical/film context, not a coincidental title.
        if len(key) < 6:
            literal = r"(?<![\w])" + re.escape(name) + r"(?![\w])"
            if (not distinctive_short_artist(name) or not re.search(literal, title, re.I)
                    or not re.search(literal, description, re.I)
                    or not re.search(r"(?i)documentar|biograph|concert|live performance|spectacle", description)):
                return None
        elif not has(description, name):
            return None
        if not re.search(r"(?i)documentar|biograph|concert|musician|musicien|chanteur|singer|soundtrack|bande originale|compos|starring|interprete|interprète", description):
            return None
        reason = "Apple film synopsis explicitly mentions " + name
    else:
        if normalize(creator) == key and len(key) >= 6:
            reason = "Book by " + name
        elif len(key) >= 6 and has(title, name) and has(description, name) and re.search(r"(?i)music|musique|biograph|rock|album|musician", description):
            reason = "Book about " + name
        else:
            return None
    tracked = affiliate_link(url, category)
    if not tracked:
        return None
    stable = row.get("trackId") or row.get("collectionId")
    if not stable:
        return None
    return {"stableId": str(stable), "category": category, "title": title, "creator": name if film_subject else creator,
            **({"director": creator, "filmSubjectArtist": name} if film_subject else {}),
            "mediaType": "Film" if category == "WATCH" else ("Audiobook" if entity == "audiobook" else "Book"),
            "url": tracked, "canonicalAppleUrl": url, "artworkUrl": row.get("artworkUrl100") or "",
            "storefront": "FR", "relevanceTier": "DIRECT" if reviewed or film_subject else "CLOSELY_RELATED",
            "relevanceScore": 120 if film_subject else 98 if reviewed else 85, "relevanceReason": reason,
            "relationshipContext": name + ": " + reason,
            "discoverySource": "VERIFIED_FILM_SUBJECT" if film_subject else "CROSS_MEDIA"}


# Verified film relationships keyed by Apple Music artist ID, rather than a
# potentially ambiguous artist-name search. The French Apple TV product page
# must also resolve and supply artwork before a film is eligible.
FILM_ROLE_RANK = {"Film subject": 120, "Performance": 116, "Film composer": 105, "Soundtrack performer": 103, "Cast credit": 100}
GENRE_TV = {
    "jazz": [
        ("Blue Note Records: Beyond the Notes", "Sophie Huber", "Jazz label documentary", "https://tv.apple.com/fr/movie/blue-note-records/umc.cmc.2z4g3qsntd81m01sk5yf5mol7"),
        ("Marcus", "Patrick Savey", "Jazz and fusion documentary", "https://tv.apple.com/fr/movie/marcus/umc.cmc.4s041cdjuehmz7xlucyj522bp"),
    ],
    "punk": [("StreetPunk: The Movie", "Stuart Newman", "British punk scene documentary", "https://tv.apple.com/fr/movie/streetpunk-the-movie/umc.cmc.a2shqfo6m15xxlicmox5lbbs")],
    "hip hop": [("Mixtape", "", "Hip-hop documentary", "https://tv.apple.com/fr/movie/mixtape/umc.cmc.c2rxrj1r12u0dcdu6xhzmbrg"),
                ("808", "", "Hip-hop and electronic music documentary", "https://tv.apple.com/fr/movie/808/umc.cmc.5tsjwlv888qfbelx9hcq8tufg")],
    "electronic": [("808", "", "Electronic music documentary", "https://tv.apple.com/fr/movie/808/umc.cmc.5tsjwlv888qfbelx9hcq8tufg")],
    "blues": [("Carlos", "", "Film about a pioneer of blues, jazz and rock fusion", "https://tv.apple.com/fr/movie/carlos/umc.cmc.qn4rge8ukpyv5454u6t5mpm2")],
}


def query_film_graph(ids, genres, *, fetch=get_text):
    ids = list(dict.fromkeys(str(i) for i in ids if str(i).isdigit()))
    genres = list(dict.fromkeys(g for g in genres if g in GENRE_ALIASES))
    values = " ".join(json.dumps(i) for i in ids)
    gvalues = " ".join(json.dumps(g) + "@en" for g in genres)
    branches = []
    if ids:
        branches.append('''{ VALUES ?key { ''' + values + ''' }
          ?artist wdt:P2850 ?key .
          VALUES (?relation ?role) { (wdt:P161 "Cast credit") (wdt:P86 "Film composer")
                  (wdt:P921 "Film subject") (wdt:P175 "Performance") }
          ?film ?relation ?artist ; wdt:P9586 ?tv . }''')
    if genres:
        branches.append('''{ VALUES ?genreLabel { ''' + gvalues + ''' }
          ?genre rdfs:label ?genreLabel .
          ?film wdt:P921 ?genre ; wdt:P9586 ?tv .
          BIND(CONCAT("genre:", STR(?genreLabel)) AS ?key)
          BIND("Film subject" AS ?role) }''')
    if not branches:
        return []
    query = "SELECT DISTINCT ?key ?tv ?role WHERE { " + " UNION ".join(branches) + " }"
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    if fetch is get_text:
        request = urllib.request.Request(url, headers={"Accept": "application/sparql-results+json",
                    "User-Agent": "ElectricEyeMusicRecommendations/1.0 (https://www.electriceyerock.com)"})
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.load(response)
    else:
        data = json.loads(fetch(url))
    # Soundtrack-release credits are a separate optional query, so a slow
    # soundtrack join cannot discard the already retrieved direct film roles.
    bindings = data["results"]["bindings"]
    if ids and (fetch is get_text or getattr(fetch, "include_soundtracks", False)):
        soundtrack = """SELECT DISTINCT ?key ?tv ?role WHERE {
          VALUES ?key { """ + " ".join(json.dumps(i) for i in ids) + """ }
          ?artist wdt:P2850 ?key .
          ?soundtrack wdt:P175 ?artist .
          ?film wdt:P406 ?soundtrack ; wdt:P9586 ?tv .
          BIND("Soundtrack performer" AS ?role) }"""
        try:
            soundtrack_url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode(
                {"query": soundtrack, "format": "json"})
            if fetch is get_text:
                request = urllib.request.Request(soundtrack_url, headers={"Accept": "application/sparql-results+json",
                    "User-Agent": "ElectricEyeMusicRecommendations/1.0 (https://www.electriceyerock.com)"})
                with urllib.request.urlopen(request, timeout=8) as response:
                    bindings.extend(json.load(response)["results"]["bindings"])
            else:
                bindings.extend(json.loads(fetch(soundtrack_url))["results"]["bindings"])
        except Exception as exc:
            print("Optional soundtrack graph unavailable:", repr(exc))
    valid_keys = set(ids) | {"genre:" + g for g in genres}
    return [(row["key"]["value"], row["tv"]["value"], row["role"]["value"])
            for row in bindings
            if row["key"]["value"] in valid_keys and row["role"]["value"] in FILM_ROLE_RANK
            and re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}", row["tv"]["value"])]


def verify_french_film(tv_id, *, fetch=get_text, subject_name=None):
    if not re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}", tv_id):
        return None
    url = "https://tv.apple.com/fr/movie/" + tv_id
    if fetch is get_text:
        request = urllib.request.Request(url, headers={"Accept": "text/html", "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=12) as response:
            url = response.geturl()
            html = response.read(4 * 1024 * 1024).decode("utf-8", errors="replace")
    else:
        html = fetch(url)
    parsed = urllib.parse.urlsplit(url)
    if parsed.hostname != "tv.apple.com" or not parsed.path.startswith("/fr/movie/") or not parsed.path.endswith("/" + tv_id):
        return None
    class Metadata(_AppleArtwork):
        def __init__(self):
            super().__init__()
            self.title = ""
            self.descriptions = []
        def handle_starttag(self, tag, attrs):
            super().handle_starttag(tag, attrs)
            if tag == "meta" and dict(attrs).get("property") == "og:title":
                self.title = (dict(attrs).get("content") or "").split(" - Apple")[0].strip()
            if tag == "meta" and (dict(attrs).get("property") == "og:description" or dict(attrs).get("name") == "description"):
                self.descriptions.append(dict(attrs).get("content") or "")
    parser = Metadata()
    parser.feed(html)
    if not parser.title or not parser.image or normalize(parser.title) in {"apple tv", "apple"}:
        return None
    if subject_name and not any(synopsis_is_film_subject(subject_name, d) for d in parser.descriptions):
        return None
    return {"stableId": tv_id, "category": "WATCH", "title": parser.title, "mediaType": "Film",
            "canonicalAppleUrl": url, "url": affiliate_link(url, "WATCH"), "artworkUrl": parser.image,
            "storefront": "FR", "relevanceTier": "DIRECT", "discoverySource": "VERIFIED_FILM_GRAPH"}


def enrich_genre_music(best, limit=6):
    pools = {}
    for pid, (_, payload) in best.items():
        genres = (payload.get("subject") or {}).get("genres") or []
        if not genres:
            continue
        tracks = [i for g in payload.get("categories", []) if g.get("category") == "LISTEN"
                  for i in g.get("items", []) if i.get("recommendationProvenance") == "PLAYLIST_TRACKLIST"]
        for genre in genres:
            pools.setdefault(genre, []).extend((pid, i) for i in tracks)
    repairs = {}
    for pid, (_, payload) in best.items():
        genres = (payload.get("subject") or {}).get("genres") or playlist_genres(payload)
        current = [i for g in payload.get("categories", []) if g.get("category") == "LISTEN"
                   for i in g.get("items", []) if i.get("recommendationProvenance") != "GENRE_LISTEN"]
        keys = {card_key(i) for i in current}
        used_artists = {normalize(i.get("creator")) for i in current}
        additions = []
        for genre in genres:
            for source, item in pools.get(genre, []):
                name = normalize(item.get("creator"))
                if source == pid or card_key(item) in keys or name in used_artists or name in article_excluded_names(pid):
                    continue
                additions.append(dict(item, recommendationProvenance="GENRE_LISTEN",
                                      relevanceTier="CLOSELY_RELATED", relevanceScore=65,
                                      relevanceReason="Featured in another verified " + genre + " playlist",
                                      relationshipContext="Shared musical genre"))
                keys.add(card_key(item))
                used_artists.add(name)
                if len(additions) >= limit:
                    break
            if len(additions) >= limit:
                break
        if additions:
            rows = merge_cards(current, additions)
            repairs[pid] = dict(payload, categories=[{"category": "LISTEN", "items": rows}] +
                                [g for g in payload.get("categories", []) if g.get("category") != "LISTEN"])
    return repairs


def _wd_sparql(query, *, fetch=get_text, timeout=10):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    if fetch is get_text:
        request = urllib.request.Request(url, headers={"Accept": "application/sparql-results+json",
                    "User-Agent": "ElectricEyeMusicRecommendations/1.0 (https://www.electriceyerock.com)"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    else:
        data = json.loads(fetch(url))
    return data["results"]["bindings"]


def _wd_entities(qids, *, fetch=get_text):
    result = {}
    qids = sorted(set(q for q in qids if re.fullmatch(r"Q[0-9]+", q)))
    for i in range(0, len(qids), 50):
        url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "wbgetentities", "ids": "|".join(qids[i:i+50]), "props": "claims|labels",
             "languages": "en", "format": "json"})
        if fetch is get_text:
            request = urllib.request.Request(url, headers={"User-Agent": "ElectricEyeMusicRecommendations/1.0 (https://www.electriceyerock.com)"})
            with urllib.request.urlopen(request, timeout=10) as response:
                data = json.load(response)
        else:
            data = json.loads(fetch(url))
        result.update(data.get("entities", {}))
    return result


def _claim_values(entity, prop):
    return [s.get("mainsnak", {}).get("datavalue", {}).get("value")
            for s in entity.get("claims", {}).get(prop, [])
            if s.get("rank") != "deprecated" and s.get("mainsnak", {}).get("snaktype") == "value"]


def _claim_qids(entity, prop):
    return {v["id"] for v in _claim_values(entity, prop) if isinstance(v, dict) and re.fullmatch(r"Q[0-9]+", v.get("id", ""))}


def query_artist_relationships(ids, *, fetch=get_text):
    """One membership hop using exact Apple IDs, no name matching or MusicBrainz."""
    ids = list(dict.fromkeys(str(i) for i in ids if str(i).isdigit()))
    if not ids:
        return {}
    values = " ".join(json.dumps(i) for i in ids)
    rows = _wd_sparql("SELECT ?key ?artist WHERE { VALUES ?key { " + values +
                      " } ?artist wdt:P2850 ?key . }", fetch=fetch)
    matches = {}
    for row in rows:
        key = row["key"]["value"]
        q = row["artist"]["value"].rsplit("/", 1)[-1]
        if key in ids and re.fullmatch(r"Q[0-9]+", q):
            matches.setdefault(key, set()).add(q)
    roots = {k: next(iter(qs)) for k, qs in matches.items() if len(qs) == 1}
    entities = _wd_entities(roots.values(), fetch=fetch)
    member_map = {q: _claim_qids(entities.get(q, {}), "P527") for q in roots.values()}
    if roots:
        # Inverse memberships cover bands that do not enumerate their members.
        # A temporarily unavailable inverse query cannot invalidate explicit
        # memberships already present in the entity's own claims.
        try:
            qvalues = " ".join("wd:" + q for q in set(roots.values()))
            for row in _wd_sparql("SELECT DISTINCT ?band ?member WHERE { VALUES ?band { " + qvalues +
                                   " } ?member wdt:P463 ?band . }", fetch=fetch):
                band = row["band"]["value"].rsplit("/", 1)[-1]
                member = row["member"]["value"].rsplit("/", 1)[-1]
                if band in member_map and re.fullmatch(r"Q[0-9]+", member):
                    member_map[band].add(member)
        except Exception as exc:
            print("Inverse band memberships temporarily unavailable:", repr(exc))
    members = set().union(*member_map.values()) if member_map else set()
    entities.update(_wd_entities(members, fetch=fetch))
    # Only humans are accepted as band members; generic part-of edges are
    # not musical relationships without independently typed member evidence.
    groups = set()
    for q in set(roots.values()) | members:
        entity = entities.get(q, {})
        if "Q5" in _claim_qids(entity, "P31"):
            groups.update(_claim_qids(entity, "P463"))
    entities.update(_wd_entities(groups, fetch=fetch))
    def artist(q):
        e = entities.get(q, {})
        name = (e.get("labels") or {}).get("en", {}).get("value", "")
        aid = REVIEWED_ARTIST_IDS.get(normalize(name))
        ids = {str(v) for v in _claim_values(e, "P2850") if str(v).isdigit()}
        if not aid and len(ids) == 1:
            aid = next(iter(ids))
        return (name, aid)
    result = {}
    for key, q in roots.items():
        edges = []
        people = {m for m in member_map[q] if "Q5" in _claim_qids(entities.get(m, {}), "P31")}
        if "Q5" in _claim_qids(entities.get(q, {}), "P31"):
            people.add(q)
        for person in people:
            member_name, member_id = artist(person)
            if member_name and member_id and person != q:
                edges.append({"name": member_name, "id": member_id, "kind": "member", "via": member_name})
            for group in _claim_qids(entities.get(person, {}), "P463"):
                name, aid = artist(group)
                if group == q or not name or not aid or aid == key:
                    continue
                # Require a musical artist ID; generic organizational
                # memberships (political parties, labels) cannot qualify.
                edges.append({"name": name, "id": aid, "kind": "band", "via": member_name})
        result[key] = edges
    return result


def reviewed_membership_edges(name, ids_by_name):
    """Use only the reviewed member/former-member registry, never co-billings."""
    key = normalize(name)
    bands = {}
    for band, record in REVIEWED_ARTISTS.items():
        people = [m for m in record.get("members", []) + record.get("formerMembers", []) if isinstance(m, str)]
        if people:
            bands[band] = people
    own = next((people for band, people in bands.items() if normalize(band) == key), [])
    edges = []
    def add(n, kind, via):
        if normalize(n) != key:
            edges.append({"name": n, "id": ids_by_name.get(normalize(n)) or REVIEWED_ARTIST_IDS.get(normalize(n)),
                          "kind": kind, "via": via})
    for person in own:
        add(person, "member", person)
        for band, members in bands.items():
            if normalize(person) in {normalize(m) for m in members}:
                add(band, "band", person)
    if not own:
        for band, members in bands.items():
            if key in {normalize(m) for m in members}:
                add(band, "band", name)
    return edges


def discover_related_artists(best, state, *, fetch=get_text, now=None, max_ids=3):
    now = int(time.time()) if now is None else now
    name_ids = {}
    for _, payload in best.values():
        for n, aid in verified_artist_ids(payload).items():
            name_ids.setdefault(normalize(n), set()).add(aid)
    ids_by_name = {n: next(iter(ids)) for n, ids in name_ids.items() if len(ids) == 1}
    ids_by_name.update(REVIEWED_ARTIST_IDS)
    direct = {pid: verified_artist_ids(p) for pid, (_, p) in best.items()}
    roots = {}
    for pid, (_, p) in sorted(best.items(), key=lambda p: p[1][1].get("url") or "", reverse=True):
        for name, aid in direct[pid].items():
            roots.setdefault(aid, name)
    neighbor_cache = {}
    def neighbors(name, aid):
        key = (normalize(name), aid)
        if key in neighbor_cache:
            return neighbor_cache[key]
        local = reviewed_membership_edges(name, ids_by_name) if ids_by_name.get(normalize(name)) == aid and aid else []
        rows = local + state.get("artistrelations|" + str(aid), {}).get("edges", [])
        neighbor_cache[key] = rows
        return rows
    # Only the actual verified article artist is a discovery root.
    candidates = roots
    due = sorted((aid for aid in candidates if now >= state.get("artistrelations|" + aid, {}).get("retryAt", 0)),
                 key=lambda aid: state.get("artistrelations|" + aid, {}).get("retryAt", 0))[:max_ids]
    if due and fetch is not None:
        try:
            graph = query_artist_relationships(due, fetch=fetch)
            for aid in due:
                state["artistrelations|" + aid] = {"edges": graph.get(aid, []), "retryAt": now + 30*86400}
            neighbor_cache.clear()
        except Exception as exc:
            print("Artist relationship discovery unavailable:", repr(exc))
            for aid in due:
                k = "artistrelations|" + aid
                state[k] = dict(state.get(k, {}), retryAt=now + 3600)
    related = {}
    for pid, artists in direct.items():
        blocked = article_excluded_names(pid)
        primary = {normalize(n) for n in artists}
        primary_ids = set(artists.values())
        found = {}
        for name, aid in artists.items():
            if normalize(name) in blocked:
                continue
            frontier = [(name, aid, 0, [name])]
            visited = {normalize(name)}
            while frontier:
                n, ident, depth, path = frontier.pop(0)
                if depth >= 1:
                    continue
                for edge in neighbors(n, ident):
                    other, oid, via = edge.get("name"), edge.get("id"), edge.get("via")
                    key = normalize(other)
                    if not key or key in blocked or normalize(via) in blocked or key in visited or oid == aid:
                        continue
                    visited.add(key)
                    trail = path + ([via] if via and normalize(via) not in {normalize(n), key} else []) + [other]
                    next_depth = depth + 1
                    if key not in primary and oid not in primary_ids:
                        existing = found.get(key)
                        if existing is None or next_depth < existing["depth"]:
                            found[key] = {"name": other, "id": oid, "depth": next_depth, "path": trail}

        if found:
            related[pid] = list(found.values())
    print(json.dumps({"artistRelationshipLookups": len(due) if fetch is not None else 0,
                      "artistRelationshipArticles": len(related)}))
    return related


def enrich_film_graph(best, state, *, graph_fetch=get_text, film_fetch=get_text, relationship_fetch=None, now=None, max_ids=8, max_films=14, max_relationship_ids=3):
    from concurrent.futures import ThreadPoolExecutor
    now = int(time.time()) if now is None else now
    associations = {}
    priorities = {}
    related = discover_related_artists(best, state, fetch=(get_text if relationship_fetch is None and graph_fetch is get_text else relationship_fetch), now=now, max_ids=max_relationship_ids)
    for pid, (_, payload) in sorted(best.items(), key=lambda p: p[1][1].get("url") or "", reverse=True):
        identities = verified_artist_ids(payload)
        excluded = article_excluded_names(pid)
        identities = {n: a for n, a in identities.items() if normalize(n) not in excluded}
        genre_names = (payload.get("subject") or {}).get("genres") or playlist_genres(payload)
        keys = {a: n for n, a in identities.items()}
        for edge in related.get(pid, []):
            if edge.get("id"):
                keys.setdefault(str(edge["id"]), edge["name"])
        keys.update({"genre:" + g: g for g in genre_names if g in GENRE_ALIASES})
        if not keys:
            continue
        associations[pid] = keys
        for key, name in keys.items():
            priority = 0 if normalize(name) in {"madonna", "miles davis", "herbie hancock", "donald byrd", "roy ayers", "helloween"} else 1 if key in identities.values() else 2
            old_priority = priorities.get(key)
            if old_priority is None or priority < old_priority[0]:
                priorities[key] = (priority, len(priorities))
    eligible = [k for k in sorted(priorities, key=priorities.get)
                if now >= state.get("filmgraph|" + k, {}).get("retryAt", 0)]
    # Exact Apple-ID join is fast; genre label joins on the public endpoint
    # are too slow for scheduled production. Genre discovery instead uses
    # reviewed documentaries and verified albums from genre-matched playlists.
    selected = [k for k in eligible if k.isdigit()][:max_ids]
    if selected:
        try:
            rows = query_film_graph([k for k in selected if not k.startswith("genre:")],
                                    [k.split(":", 1)[1] for k in selected if k.startswith("genre:")], fetch=graph_fetch)
            for key in selected:
                film_roles = {}
                for k, tv, role in rows:
                    if k == key:
                        film_roles.setdefault(tv, []).append(role)
                state["filmgraph|" + key] = {"retryAt": now + 30*86400, "films": film_roles}
        except Exception as exc:
            print("Film graph temporarily unavailable:", repr(exc))
            for key in selected:
                cache_key = "filmgraph|" + key
                state[cache_key] = dict(state.get(cache_key, {}), retryAt=now + 3600)
    # Verify a bounded number of products, with per-film caches shared by every article.
    pending = {}
    for keys in associations.values():
        for key in keys:
            for tv, roles in state.get("filmgraph|" + key, {}).get("films", {}).items():
                if now >= state.get("filmcard|" + tv, {}).get("retryAt", 0):
                    rank = max(FILM_ROLE_RANK.get(r, 0) for r in roles)
                    order = priorities.get(key, (1, 999999))
                    pending[tv] = min(pending.get(tv, (9, 0, 999999)), (order[0], -rank, order[1]))
    def validate(tv):
        try:
            card = verify_french_film(tv, fetch=film_fetch)
            return tv, {"retryAt": now + (30 if card else 7)*86400, "card": card}
        except Exception as exc:
            print("French Apple TV page unavailable:", tv, repr(exc))
            # A definitive HTTP 404 is not a transient service outage.
            delay = 7*86400 if getattr(exc, "code", None) == 404 else 3600
            return tv, dict(state.get("filmcard|" + tv, {}), retryAt=now+delay)
    verify = sorted(pending, key=pending.get)[:max_films]
    with ThreadPoolExecutor(max_workers=4) as executor:
        for tv, entry in executor.map(validate, verify):
            state["filmcard|" + tv] = entry
    repairs = {}
    for pid, keys in associations.items():
        old = best[pid][1]
        existing = {g["category"]: g["items"] for g in old.get("categories", [])}
        found = []
        direct_ids = set(verified_artist_ids(old).values())
        related_by_id = {str(e["id"]): e for e in related.get(pid, []) if e.get("id") and str(e["id"]) not in direct_ids}
        for key, name in keys.items():
            for tv, roles in state.get("filmgraph|" + key, {}).get("films", {}).items():
                card = state.get("filmcard|" + tv, {}).get("card")
                if not card:
                    continue
                rank = max(FILM_ROLE_RANK.get(r, 0) for r in roles)
                reason = "Film about " + name if key.startswith("genre:") else name + " — " + ", ".join(sorted(set(roles)))
                edge = related_by_id.get(key)
                if edge:
                    if not set(roles) & {"Film subject", "Performance"}: continue
                    context = " → ".join(edge["path"]) + " — " + reason
                    found.append(dict(card, creator=name, relevanceScore=min(79, rank-20*edge["depth"]),
                                      relevanceTier="CLOSELY_RELATED", relevanceReason=context,
                                      relationshipContext=context, discoverySource="RELATED_ARTIST_FILM", relationshipDepth=edge["depth"]))
                else:
                    found.append(dict(card, creator=name, relevanceScore=(80 if key.startswith("genre:") else rank),
                                      relevanceReason=reason, relationshipContext=reason))
        for edge in related.get(pid, []):
            for card in reviewed_tv_items(edge["name"], state=state, fetch=film_fetch, now=now):
                if not card.get("artworkUrl"):
                    continue
                context = " → ".join(edge["path"]) + " — " + card["relevanceReason"]
                found.append(dict(card, relevanceScore=min(79, card.get("relevanceScore", 100)-20*edge["depth"]),
                                  relevanceTier="CLOSELY_RELATED", discoverySource="RELATED_ARTIST_FILM",
                                  relevanceReason=context, relationshipContext=context, relationshipDepth=edge["depth"]))
        for genre in [k.split(":", 1)[1] for k in keys if k.startswith("genre:")]:
            for title, creator, reason, url in GENRE_TV.get(genre, []):
                art = apple_reviewed_artwork(url, state, fetch=film_fetch, now=now)
                if art:
                    found.append({"stableId": url.rsplit("/", 1)[-1], "category": "WATCH", "title": title,
                                  "creator": creator, "mediaType": "Film", "canonicalAppleUrl": url,
                                  "url": affiliate_link(url, "WATCH"), "artworkUrl": art,
                                  "relevanceScore": 82, "relevanceTier": "CLOSELY_RELATED", "relevanceReason": reason,
                                  "relationshipContext": reason, "discoverySource": "REVIEWED_GENRE"})
        if not found:
            continue
        # Theme and reviewed concert/documentary items stay prominent; enrich
        # with other artist roles and genre context without replacing them.
        rows = merge_cards(sorted(existing.get("WATCH", []) + found,
                                  key=lambda i: -i.get("relevanceScore", 90)))
        groups = [g for g in old.get("categories", []) if g.get("category") != "WATCH"] + [{"category": "WATCH", "items": rows}]
        if groups != old.get("categories"):
            repairs[pid] = dict(old, categories=groups)
    print(json.dumps({"filmGraphKeys": len(selected), "filmGraphPagesVerified": len(verify), "filmGraphArticles": len(repairs)}))
    return repairs


# Genre peer discovery uses the same canonical taxonomy as Electric Eye's
# genre pages. Only exact, corroborated genre labels qualify: a substring
# such as "rap" in "trap" or the word "metal" in a headline cannot create a
# peer relationship. Genre peers never become primary artist identities.
_BROAD_PEER_GENRES = {"heavy metal", "hard rock", "classic rock", "alternative rock",
                      "indie rock", "pop rock", "singer songwriter", "indie pop"}


def _genre_taxonomy(taxonomy):
    aliases, parents = {}, {}
    roots = {normalize(v) for v in taxonomy.get("roots", [])}
    for genre in taxonomy.get("genres", []):
        name = normalize(genre["name"])
        parents[name] = normalize(genre.get("parent"))
        for term in [genre["name"], *genre.get("aliases", [])]:
            aliases.setdefault(normalize(term), set()).add(name)
    # This is a genre-name alias, not a manually linked artist pair.
    if "nwobhm" in parents:
        aliases.setdefault("new wave of british heavy metal", set()).add("nwobhm")
    return ({k: next(iter(v)) for k, v in aliases.items() if len(v) == 1}, parents, roots)


def _specific_genres(genres, parents, roots):
    genres = set(genres) - roots
    ancestors = set()
    for genre in genres:
        parent = parents.get(genre)
        visited = set()
        while parent and parent not in visited:
            visited.add(parent)
            ancestors.add(parent)
            parent = parents.get(parent)
    genres -= ancestors
    narrow = genres - _BROAD_PEER_GENRES
    return narrow or genres


def query_genre_profiles(ids, *, fetch=get_text):
    """External corroboration through exact Apple artist ID, never name search."""
    ids = list(dict.fromkeys(str(i) for i in ids if str(i).isdigit()))
    if not ids:
        return {}
    values = " ".join(json.dumps(i) for i in ids)
    rows = _wd_sparql("SELECT DISTINCT ?key ?artist ?genreLabel WHERE { VALUES ?key { " + values +
                      ' } ?artist wdt:P2850 ?key . OPTIONAL { ?artist wdt:P136 ?genre . '
                      '?genre rdfs:label ?genreLabel . FILTER(LANG(?genreLabel)="en") } }', fetch=fetch)
    matches = {}
    for row in rows:
        key = row.get("key", {}).get("value")
        artist = row.get("artist", {}).get("value", "").rsplit("/", 1)[-1]
        genre = row.get("genreLabel", {}).get("value")
        if key in ids and re.fullmatch(r"Q[0-9]+", artist):
            matches.setdefault(key, {}).setdefault(artist, set())
            if genre:
                matches[key][artist].add(genre)
    return {key: sorted(next(iter(artists.values()))) for key, artists in matches.items()
            if len(artists) == 1}


_ARTIST_FILM_CONTEXT = re.compile(r"concert|documentar|biograph|live performance|film subject|performance", re.I)


def has_artist_centred_film(key, cards, pools):
    """Direct musical film evidence, not an incidental cast/song credit."""
    if pools.get(key):
        return True
    # Reviewed French product IDs are already checked by an editor. A slow
    # artwork refresh must not cause unrelated genre substitutes to appear.
    if any(_ARTIST_FILM_CONTEXT.search(reason) for _, _, reason, _ in REVIEWED_TV.get(key, [])):
        return True
    for card in cards:
        if normalize(card.get("mediaType")) not in {"film", "movie", "documentary", "concert film", "movie bundle"}:
            continue
        if card.get("discoverySource") in {"RELATED_ARTIST_FILM", "GENRE_ARTIST_FILM", "REVIEWED_THEME"}:
            continue
        title = normalize(card.get("title"))
        context = normalize(card.get("relationshipContext"))
        reason = card.get("relevanceReason") or ""
        creator = normalize(card.get("creator"))
        named = bool(re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", title))
        if named or (creator == key and _ARTIST_FILM_CONTEXT.search(reason)) or (
                context.startswith(key + " ") and _ARTIST_FILM_CONTEXT.search(reason)):
            return True
    return False


def enrich_genre_artist_films(best, state, content_index, *, taxonomy=None, profile_fetch=get_text,
                             now=None, max_profile_ids=8):
    """Transfer verified musical films between artists sharing a specific genre.

    Source pool is built from direct film credits only (no genre-to-genre
    recursion, artist-name coincidences, unrelated cast/soundtrack films or
    music videos). Profile evidence comes from direct-subject article labels,
    reviewed artist metadata and exact-ID Wikidata P136 claims.
    """
    now = int(time.time()) if now is None else now
    for key in list(state):
        if key.startswith("watch-genre-fallback|") and key.split("|",1)[1] not in best:
            state.pop(key)
    if taxonomy is None:
        taxonomy = json.loads((Path(__file__).resolve().parents[1] / "concert_calendar" /
                               "genre_taxonomy.json").read_text(encoding="utf-8"))
    aliases, parents, roots = _genre_taxonomy(taxonomy)
    display = {normalize(g["name"]): g["name"] for g in taxonomy["genres"]}
    def canonical(labels):
        return {aliases[normalize(g)] for g in labels if normalize(g) in aliases}
    def exact_name(name, text):
        n = normalize(name)
        return bool(n and re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", normalize(text)))
    articles = content_index.get("articles", [])
    by_pid = {str(a.get("pi")): a for a in articles}
    # Require unique Apple identity across archive. A reviewed pin wins over
    # ambiguous homonyms, which otherwise do not enter the peer pool.
    sightings = {}
    for pid, (_, payload) in best.items():
        for name, aid in verified_artist_ids(payload).items():
            if normalize(name) not in article_excluded_names(pid):
                sightings.setdefault(normalize(name), {}).setdefault(aid, name)
    identities = {n: (next(iter(ids)), next(iter(ids.values()))) for n, ids in sightings.items() if len(ids) == 1}
    profiles = {n: set() for n in identities}
    reviewed_genres = {}
    editorial_genres = {}
    # Use the same artist name with/without an initial "The" only when
    # the archive has a unique identity for that spelling.
    by_alias = {}
    for key in identities:
        by_alias.setdefault(key.removeprefix("the "), set()).add(key)

    def profile_key(name):
        key = normalize(name)
        if key in identities:
            return key
        candidates = by_alias.get(key.removeprefix("the "), set())
        return next(iter(candidates)) if len(candidates) == 1 else None

    for n, record in REVIEWED_ARTISTS.items():
        key = profile_key(n)
        if key:
            reviewed_genres.setdefault(key, set()).update(canonical(record.get("genres", [])) - roots)
    # Repeated, directly attributed editorial labels establish the primary
    # genre profile. Never inflate it by unioning every external genre claim,
    # one-off article tag, incidental supporting act or genre ancestor.
    observations = {}
    for slug, record in content_index.get("artists", {}).items():
        name = record.get("n", "")
        key = profile_key(name)
        if not key:
            continue
        for offset in record.get("da", []):
            if not isinstance(offset, int) or not 0 <= offset < len(articles):
                continue
            article = articles[offset]
            if article.get("a") != [slug] or not (exact_name(name, article.get("t")) or
                    exact_name(name.removeprefix("The "), article.get("t"))):
                continue
            if key.removeprefix("the ") not in {normalize(label).removeprefix("the ") for label in article.get("l", [])}:
                continue
            genres = canonical(article.get("l", [])) - roots
            if genres:
                observations.setdefault(key, {})[offset] = genres
    for key, rows in observations.items():
        counts = {}
        for genres in rows.values():
            for genre in genres:
                counts[genre] = counts.get(genre, 0) + 1
        # A consensus genre appears on at least half the eligible articles.
        # If labels disagree, fail closed rather than use the union.
        editorial_genres[key] = {g for g, count in counts.items() if count * 2 >= len(rows)}

    authoritative = set()
    for key in identities:
        if reviewed_genres.get(key):
            profiles[key] = reviewed_genres[key]
            authoritative.add(key)
        elif key in observations:
            profiles[key] = editorial_genres.get(key, set())
            authoritative.add(key)

    # External metadata is a last-resort source, only for artists with no
    # usable editorial/reviewed profile at all. It cannot broaden Hard Rock
    # into Blues Rock, or silently change an existing classification.
    due = []
    movie_names = {k.split("|", 1)[0] for k, v in state.items()
                   if "|movie|" in k and v.get("items")}
    def external_profile(labels):
        narrow = _specific_genres(canonical(labels), parents, roots) - _BROAD_PEER_GENRES
        return narrow if len(narrow) == 1 else set()
    for key, (aid, name) in identities.items():
        if key in authoritative:
            continue
        entry = state.get("genreprofile|" + aid, {})
        profiles[key] = external_profile(entry.get("genres", []))
        if now >= entry.get("retryAt", 0):
            priority = 0 if (state.get("filmgraph|" + aid, {}).get("films")
                             or key in movie_names or key in REVIEWED_TV) else 1
            due.append((priority, entry.get("retryAt", 0), aid))
    selected = list(dict.fromkeys(aid for _, _, aid in sorted(due)))[:max_profile_ids]
    if selected and profile_fetch is not None:
        try:
            external = query_genre_profiles(selected, fetch=profile_fetch)
            for aid in selected:
                state["genreprofile|" + aid] = {"genres": external.get(aid, []), "retryAt": now + 30*86400}
            for key, (aid, _) in identities.items():
                if key not in authoritative and aid in external:
                    profiles[key] = external_profile(external[aid])
        except Exception as exc:
            print("Genre profile discovery unavailable:", repr(exc))
            for aid in selected:
                key = "genreprofile|" + aid
                state[key] = dict(state.get(key, {}), retryAt=now + 3600)

    # Hard Rock is eligible only as a mutually explicit, core classification,
    # never as a secondary tag for a more specific style. Other generic genres
    # remain ineligible.
    def peer_genres(values, allow_hard_rock=False):
        specific = _specific_genres(values, parents, roots)
        narrow = specific - _BROAD_PEER_GENRES
        return narrow or ({"hard rock"} if allow_hard_rock and "hard rock" in specific else set())

    film_pools = {}
    def add_film(key, card):
        if (key not in profiles or not profiles[key] or card.get("category") != "WATCH"
                or card.get("mediaType") != "Film" or not card.get("artworkUrl")
                or not affiliate_link(card.get("url") or card.get("canonicalAppleUrl"), "WATCH")):
            return
        url = urllib.parse.urlsplit(card.get("canonicalAppleUrl") or card.get("url") or "")
        if url.hostname not in {"tv.apple.com", "itunes.apple.com"} or not url.path.startswith("/fr/"):
            return
        film_pools.setdefault(key, {}).setdefault(card_key(card), card)

    movie_cache = {}
    for cache_key, entry in state.items():
        parts = cache_key.split("|")
        if len(parts) >= 3 and parts[1] == "movie":
            movie_cache.setdefault(parts[0], []).extend(entry.get("items", []))
    for key, (aid, name) in identities.items():
        for tv, roles in state.get("filmgraph|" + aid, {}).get("films", {}).items():
            # A film about the artist or a performance is germane to genre
            # discovery; an incidental acting/soundtrack credit alone is not.
            if not set(roles) & {"Film subject", "Performance"}:
                continue
            card = state.get("filmcard|" + tv, {}).get("card")
            if card:
                add_film(key, dict(card, creator=name))
        # Search API discoveries are only reusable if the film title itself
        # identifies the artist, not just a passing mention in its synopsis.
        for card in movie_cache.get(key, []):
            if card.get("discoverySource") == "CROSS_MEDIA" and exact_name(name, card.get("title")):
                add_film(key, card)

    for pid, (_, payload) in best.items():
        primary = verified_artist_ids(payload)
        for group in payload.get("categories", []):
            if group.get("category") != "WATCH":
                continue
            for card in group.get("items", []):
                source = card.get("discoverySource")
                if source not in {"REVIEWED_APPLE_TV", "VERIFIED_FILM_GRAPH", "CROSS_MEDIA", "VERIFIED_FILM_SUBJECT", "VERIFIED_APPLE_TV_CREDIT"}:
                    continue
                for name, aid in primary.items():
                    key = normalize(name)
                    if key not in identities or identities[key][0] != aid or key in article_excluded_names(pid):
                        continue
                    reason = card.get("relevanceReason") or ""
                    context = card.get("relationshipContext") or ""
                    if source == "REVIEWED_APPLE_TV":
                        matched = (normalize(context).startswith(key + " ") and
                                   bool(re.search(r"concert|documentary|biograph|live performance|film subject", reason, re.I)))
                    elif source in {"VERIFIED_FILM_SUBJECT", "VERIFIED_APPLE_TV_CREDIT"}:
                        matched = normalize(context).startswith(key + " ") and "Film subject" in reason
                    elif source == "VERIFIED_FILM_GRAPH":
                        matched = normalize(card.get("creator")) == key and any(
                            r in reason for r in ("Film subject", "Performance"))
                    else:
                        matched = exact_name(name, card.get("title")) and exact_name(name, reason)
                    if matched:
                        add_film(key, card)

    # Inverted genre index; build once, reuse across all relevant articles.
    by_genre = {}
    for key, cards in film_pools.items():
        for genre in peer_genres(profiles[key], allow_hard_rock=key in authoritative):
            by_genre.setdefault(genre, []).append((key, cards))
    repairs = {}
    for pid, (_, old) in best.items():
        primary = {normalize(n): aid for n, aid in verified_artist_ids(old).items()}
        article = by_pid.get(pid, {})
        # Article editorial labels beat inferred body tags. If the article
        # explicitly has a narrow genre, never expand it into another style.
        editorial = canonical(article.get("l", [])) - roots
        subject = old.get("subject") or {}
        inferred = set()
        for n, aid in primary.items():
            if n in identities and identities[n][0] == aid:
                inferred.update(peer_genres(profiles[n], allow_hard_rock=n in authoritative))
        if editorial:
            genres = peer_genres(editorial, allow_hard_rock=True)
            # Do not let a generic Hard Rock tag bypass a verified narrower
            # identity (e.g. NWOBHM or Blues Rock).
            if genres == {"hard rock"} and inferred - {"hard rock"}:
                genres = set()
        else:
            body = canonical(subject.get("genres", [])) - roots
            genres = peer_genres(body) if body else set()
            if not genres:
                genres = inferred
        # Hard Rock requires two-sided editorial/reviewed evidence, or an
        # explicitly Hard Rock thematic article with no direct artist.
        if "hard rock" in genres and ("hard rock" not in editorial or
                (primary and "hard rock" not in inferred)):
            genres.discard("hard rock")
        # Glam metal is not synonymous with glam rock: prefer the specific
        # metal classification when both are attached to a metal artist.
        if "glam metal" in editorial or "glam metal" in inferred:
            genres.discard("glam rock")
        excluded = article_excluded_names(pid)
        old_watch = [i for g in old.get("categories", []) if g.get("category") == "WATCH" for i in g.get("items", [])]
        # Remove stale genre cards even when an article loses eligibility.
        direct = [i for i in old_watch if i.get("discoverySource") != "GENRE_ARTIST_FILM"
                  and i.get("recommendationProvenance") != "GENRE_ARTIST_FILM"]
        # Generate the same bounded peer candidates even if France has
        # direct films: a different storefront may not carry those titles.
        # Keep the reserve in the proof queue, never in the French shelf.
        if pid in REVIEWED_THEMES or (subject.get("primaryArtists") and not primary):
            genres = set()
        suppress_french = any(has_artist_centred_film(n, direct, film_pools) for n in primary)
        seen = {card_key(i) for i in direct}
        found = {}
        for genre in sorted(genres):
            for key, cards in by_genre.get(genre, []):
                aid, name = identities[key]
                if key in primary or key in excluded or aid in primary.values():
                    continue
                for cid, card in cards.items():
                    if cid in seen:
                        continue
                    score = 55 if genre == "hard rock" else 68
                    reason = "Shared musical genre: " + display.get(genre, genre) + " — " + name
                    candidate = dict(card, creator=name, relevanceScore=score, relevanceTier="CLOSELY_RELATED",
                                     relevanceReason=reason, relationshipContext=reason,
                                     discoverySource="GENRE_ARTIST_FILM", genrePeerArtistId=aid,
                                     recommendationProvenance="GENRE_ARTIST_FILM")
                    if cid not in found or found[cid]["relevanceScore"] < score:
                        found[cid] = candidate
        # Primary and editorial films first, then documented relationships,
        # then specific genre fallback, then original music videos.
        films = [i for i in direct if normalize(i.get("mediaType")) in {"film", "movie", "documentary", "movie bundle", "concert film"}]
        videos = [i for i in direct if i not in films]
        contextual = [i for i in films if i.get("discoverySource") in {"RELATED_ARTIST_FILM", "REVIEWED_GENRE"}]
        own = [i for i in films if i not in contextual]
        candidates = sorted(found.values(), key=lambda c: (-c["relevanceScore"], c.get("creator", ""), c.get("title", "")))
        reserve = filter_watch_relevance(old, candidates)[:8]
        reserve_key = "watch-genre-fallback|" + str(pid)
        if reserve:
            previous = state.get(reserve_key,{})
            ids = verified_artist_ids(old)
            if previous.get("artistIds") != ids or previous.get("items") != reserve or previous.get("retryAt",0) < now+15*86400:
                state[reserve_key] = {"artistIds": ids, "items": reserve, "retryAt": now+30*86400}
        else:
            state.pop(reserve_key, None)
        rows = merge_cards(own, videos, contextual, [] if suppress_french else candidates)
        if rows == old_watch:
            continue
        groups = [g for g in old.get("categories", []) if g.get("category") != "WATCH"]
        if rows:
            groups.append({"category": "WATCH", "items": rows})
        if groups != old.get("categories"):
            repairs[pid] = dict(old, categories=groups)
    print(json.dumps({"genrePeerProfiles": sum(bool(g) for g in profiles.values()), "genrePeerFilmArtists": len(film_pools),
                      "genrePeerArticles": len(repairs), "genreProfileLookups": len(selected) if profile_fetch is not None else 0}))
    return repairs


def enrich_direct_music_videos(best, state, *, fetch=get_text, now=None, max_lookups=8):
    """Discover official music videos independently of albums and films.

    Search the French store by artist name, but only accept music-video
    products with the already verified Apple artist ID and matching credit.
    Cache positive and negative results per artist, not per article.
    """
    now = int(time.time()) if now is None else now
    associations, roots, names_by_id, ids_by_name = {}, {}, {}, {}
    needs_direct, fallback_only = set(), set()
    loose_sources = {"GENRE_ARTIST_FILM", "RELATED_ARTIST_FILM", "REVIEWED_GENRE"}

    def name_key(name):
        return normalize(name).removeprefix("the ")

    def is_video(card):
        return normalize(card.get("mediaType")).replace(" ", "") == "musicvideo"

    def matches(card, name, aid):
        return (is_video(card) and str(card.get("appleArtistId") or "") == aid
                and name_key(card.get("creator")) == name_key(name))

    for pid, (_, payload) in sorted(best.items(), key=lambda p: p[1][1].get("url") or "", reverse=True):
        ids = {n: a for n, a in verified_artist_ids(payload).items()
               if normalize(n) not in article_excluded_names(pid)
               and not REVIEWED_ARTISTS.get(n, {}).get("appleRecordingFallback")}
        if not ids:
            continue
        associations[pid] = ids
        watch = [i for g in payload.get("categories", []) if g.get("category") == "WATCH"
                 for i in g.get("items", [])]
        for name, aid in ids.items():
            roots.setdefault(aid, name)
            names_by_id.setdefault(aid, set()).add(name_key(name))
            ids_by_name.setdefault(name_key(name), set()).add(aid)
            if not any(matches(i, name, aid) for i in watch):
                needs_direct.add(aid)
                if watch and all(i.get("discoverySource") in loose_sources
                                 or i.get("recommendationProvenance") in loose_sources for i in watch):
                    fallback_only.add(aid)
    eligible = {aid for aid in roots if len(names_by_id[aid]) == 1
                and len(ids_by_name[next(iter(names_by_id[aid]))]) == 1}
    pending = [aid for aid in roots if aid in eligible
               and now >= state.get("musicvideo|" + aid, {}).get("retryAt", 0)]
    pending.sort(key=lambda aid: (aid not in {"809772445","165907","462585"}, state.get("musicvideo|" + aid, {}).get("retryAt", 0),
                                  aid not in fallback_only, aid not in needs_direct))
    for aid in pending[:max_lookups]:
        name, key = roots[aid], "musicvideo|" + aid
        try:
            # Search complements Apps Script's ID-based lookup. Some videos
            # are indexed by search but absent from the artist lookup response.
            params = {"term": name, "country": "fr", "entity": "musicVideo", "limit": 200}
            response = json.loads(fetch(ITUNES_URL + "?" + urllib.parse.urlencode(params)))
            rows = response.get("results")
            if not isinstance(rows, list):
                raise ValueError("Invalid Apple music-video response")
            found = []
            for row in rows:
                artist_id = str(row.get("artistId") or row.get("collectionArtistId") or "")
                video_id = str(row.get("trackId") or "")
                title, url, art = row.get("trackName"), row.get("trackViewUrl"), row.get("artworkUrl100")
                if (normalize(row.get("kind")) != "music video" or artist_id != aid
                        or name_key(row.get("artistName")) != name_key(name)
                        or not video_id.isdigit() or not title or not art
                        or not affiliate_link(url, "WATCH")):
                    continue
                parsed = urllib.parse.urlsplit(url)
                if (parsed.hostname not in {"music.apple.com", "geo.music.apple.com", "itunes.apple.com"}
                        or not re.search(r"/(?:music-video)/", parsed.path)
                        or parsed.path.rstrip("/").rsplit("/", 1)[-1].removeprefix("id") != video_id):
                    continue
                found.append({"stableId": video_id, "category": "WATCH", "title": title,
                              "creator": row["artistName"], "mediaType": "music-video",
                              "url": affiliate_link(url, "WATCH"), "canonicalAppleUrl": url,
                              "artworkUrl": art.replace("100x100bb", "300x300bb"),
                              "appleArtistId": aid, "storefront": "FR",
                              "relevanceTier": "DIRECT", "relevanceScore": 99,
                              "relevanceReason": "Official music video by the article's verified artist.",
                              "relationshipContext": "Official music video by the article's verified artist.",
                              "discoverySource": "VERIFIED_ARTIST_MUSIC_VIDEO"})
            state[key] = {"retryAt": now + (30 if found else 7)*86400,
                          "items": merge_cards(found) if found else state.get(key, {}).get("items", [])}
        except Exception as exc:
            print("Direct music-video catalogue unavailable:", name, repr(exc))
            state[key] = dict(state.get(key, {}), retryAt=now + 3600)

    repairs = {}
    for pid, ids in associations.items():
        old = best[pid][1]
        watch = [i for g in old.get("categories", []) if g.get("category") == "WATCH"
                 for i in g.get("items", [])]
        direct = [i for i in watch if any(matches(i, n, aid) for n, aid in ids.items())]
        added = [i for n, aid in ids.items() if aid in eligible
                 for i in state.get("musicvideo|" + aid, {}).get("items", []) if matches(i, n, aid)]
        if not direct and not added:
            continue
        films = [i for i in watch if not is_video(i) and i.get("relevanceTier") == "DIRECT"
                 and i.get("discoverySource") not in loose_sources
                 and i.get("recommendationProvenance") not in loose_sources]
        # Keep artist-centred films first. Put verified own videos before
        # related artists, genre suggestions and all other weaker evidence.
        merged = merge_cards(films, added, direct, [i for i in watch if i not in films and i not in direct])
        if merged != watch:
            groups = [g for g in old.get("categories", []) if g.get("category") != "WATCH"]
            groups.append({"category": "WATCH", "items": merged})
            repairs[pid] = dict(old, categories=groups)
    print(json.dumps({"directMusicVideoLookups": min(len(pending), max_lookups),
                      "directMusicVideoArticles": len(repairs)}))
    return repairs


def enrich_repertoire_catalogues(best, state):
    """Reuse independently verified source-act catalogues for documented repertoire projects.
    Do not copy genre peers, recursively transferred cards or incidental soundtrack credits.
    Keep the source artist's identity separate from the article artist.
    """
    identities = {}
    pools = {}
    for _, payload in best.values():
        for name, aid in verified_artist_ids(payload).items():
            identities.setdefault(normalize(name), set()).add(aid)
            pool = pools.setdefault((normalize(name), aid), {"LISTEN": [], "WATCH": []})
            for group in payload.get("categories", []):
                cat = group.get("category")
                if cat not in pool:
                    continue
                for item in group.get("items", []):
                    film_subject=(cat=="WATCH" and item.get("discoverySource")=="VERIFIED_FILM_SUBJECT"
                                  and (normalize(item.get("filmSubjectArtist"))==normalize(name)
                                       or normalize(item.get("relevanceReason"))==normalize("Film subject — "+name)))
                    if normalize(item.get("creator")) != normalize(name) and not film_subject:
                        continue
                    if item.get("relevanceTier") != "DIRECT":
                        continue
                    if item.get("recommendationProvenance") == "PLAYLIST_TRACKLIST":
                        continue
                    if item.get("discoverySource") in {"GENRE_ARTIST_FILM", "RELATED_ARTIST_FILM", "REVIEWED_GENRE", "REPERTOIRE_ARTIST"}:
                        continue
                    owner = str(item.get("appleArtistId") or "")
                    if owner == aid or (cat == "WATCH" and item.get("discoverySource") in
                            {"VERIFIED_FILM_GRAPH", "VERIFIED_FILM_SUBJECT", "VERIFIED_APPLE_TV_CREDIT", "REVIEWED_APPLE_TV", "CROSS_MEDIA"}
                            and ("Film subject" in (item.get("relevanceReason") or "") or
                                 "Performance" in (item.get("relevanceReason") or "") or
                                 (item.get("discoverySource")=="REVIEWED_APPLE_TV" and
                                  re.search(r"concert|documentary|biographical",item.get("relevanceReason") or "",re.I)) or
                                 synopsis_is_film_subject(name, item.get("relevanceReason") or ""))):
                        pool[cat].append(dict(item,creator=name) if film_subject else item)
    repairs = {}
    for pid, (_, payload) in best.items():
        subjects = verified_artist_ids(payload)
        links = {}
        for project in subjects:
            for name in REVIEWED_ARTISTS.get(project, {}).get("repertoireArtists", []):
                if normalize(name) in article_excluded_names(pid) or normalize(name) in {normalize(n) for n in subjects}:
                    continue
                ids = identities.get(normalize(name), set())
                aid = REVIEWED_ARTIST_IDS.get(normalize(name)) or (next(iter(ids)) if len(ids) == 1 else None)
                if aid:
                    links[name] = (aid, project)
        if not links:
            continue
        groups = {g["category"]: g["items"] for g in payload.get("categories", [])}
        for cat in ("LISTEN", "WATCH"):
            added = []
            for name, (aid, project) in links.items():
                pool = pools.get((normalize(name), aid), {}).get(cat, [])
                cached = state.get(("catalogue|" if cat == "LISTEN" else "musicvideo|") + aid, {}).get("items", [])
                reason = project + " performs the repertoire of " + name
                for item in merge_cards(pool, cached, [i for i in groups.get(cat, []) if str(i.get("appleArtistId")) == aid]):
                    if normalize(item.get("creator")) != normalize(name) or not item.get("artworkUrl"):
                        continue
                    if not affiliate_link(item.get("url") or item.get("canonicalAppleUrl"), cat):
                        continue
                    added.append(dict(item, relevanceTier="CLOSELY_RELATED", relevanceScore=85,
                                      relevanceReason=reason, relationshipContext=reason,
                                      discoverySource="REPERTOIRE_ARTIST", recommendationProvenance="REPERTOIRE_ARTIST"))
            old = groups.get(cat, [])
            own = [i for i in old if i.get("relevanceTier") == "DIRECT" and normalize(i.get("creator")) not in {normalize(n) for n in links}]
            other = [i for i in old if i not in own and i.get("discoverySource") != "REPERTOIRE_ARTIST"
                     and (not added or i.get("discoverySource") != "GENRE_ARTIST_FILM")]
            rows = merge_cards(own, added, other)
            if rows:
                groups[cat] = rows
        identity = dict(payload.get("identity", {}), repertoireArtistIds={n:a for n,(a,_) in links.items()})
        result = dict(payload, identity=identity, categories=[{"category":cat,"items":items} for cat,items in groups.items() if items])
        if result != payload:
            repairs[pid] = result
    return repairs


def enrich_direct_catalogues(best, state, *, fetch=get_text, now=None, max_lookups=8):
    now = int(time.time()) if now is None else now
    roots, names_by_id, pools = {}, {}, {}
    ids_by_name = {}
    associations = {}
    sparse_articles = {}
    for pid, (_, payload) in sorted(best.items(), key=lambda p: p[1][1].get("url") or "", reverse=True):
        subject = payload.get("subject") or {}
        # A track is evidence for its own album, not for the artist's entire
        # discography. Playlist discovery/cited artists and the editorial
        # theme pipeline remain additive and uncapped on their own evidence.
        if pid in REVIEWED_THEMES:
            continue
        # A tribute's verified subject is eligible for its own discography.
        # All other playlists retain track-level discovery only.
        ids = playlist_focus_ids(payload) if is_playlist_payload(payload) else verified_artist_ids(payload)
        excluded = article_excluded_names(pid)
        ids = {n: a for n, a in ids.items() if normalize(n) not in excluded
               and not REVIEWED_ARTISTS.get(n, {}).get("appleRecordingFallback")}
        if not ids:
            continue
        associations[pid] = ids
        for n, aid in ids.items():
            roots.setdefault(aid, n)
            names_by_id.setdefault(aid, set()).add(catalogue_name_key(n))
            ids_by_name.setdefault(catalogue_name_key(n), set()).add(aid)
        direct_counts = {aid: set() for aid in ids.values()}
        for group in payload.get("categories", []):
            if group.get("category") != "LISTEN":
                continue
            for card in group.get("items", []):
                aid = str(card.get("appleArtistId") or "")
                creator = catalogue_name_key(card.get("creator"))
                if (aid in ids.values() and creator in {catalogue_name_key(n) for n,a in ids.items() if a == aid}
                        and card.get("relevanceTier") == "DIRECT" and card.get("recommendationProvenance") != "PLAYLIST_TRACKLIST"
                        and card.get("artworkUrl") and affiliate_link(card.get("url") or card.get("canonicalAppleUrl"), "LISTEN")):
                    pools.setdefault(aid, {})[card_key(card)] = card
                    if normalize(card.get("mediaType")) == "album":
                        direct_counts[aid].add(card_key(card))
        for aid, cards in direct_counts.items():
            if len(cards) < 3:
                sparse_articles[aid] = sparse_articles.get(aid, 0) + 1
    # Prefer unqueried IDs, then oldest due. A busy artist cannot starve the archive.
    eligible_ids = {aid for aid in roots if len(names_by_id[aid]) == 1
                    and len(ids_by_name[next(iter(names_by_id[aid]))]) == 1}
    def due(aid):
        entry = state.get("catalogue|" + aid, {})
        return (now >= entry.get("retryAt", 0)
                or (entry.get("lookupVersion", 0) < 2 and len(entry.get("items", [])) < 3
                    and bool(sparse_articles.get(aid))))

    eligible = [aid for aid in roots if aid in eligible_ids and due(aid)]
    eligible.sort(key=lambda aid: state.get("catalogue|" + aid, {}).get("retryAt", 0))
    # Reserve a portion of the budget for artists with the most underfilled
    # articles, while the normal age-ordered queue keeps progressing.
    sparse = [aid for aid in eligible if sparse_articles.get(aid)
              and len(state.get("catalogue|" + aid, {}).get("items", [])) < 3]
    sparse.sort(key=lambda aid: (-sparse_articles[aid],
                                state.get("catalogue|" + aid, {}).get("retryAt", 0)))
    priority = sparse[:(max_lookups + 1) // 2] if max_lookups > 0 else []
    selected = priority + [aid for aid in eligible if aid not in priority][:max(0, max_lookups - len(priority))]
    for aid in selected:
        key = "catalogue|" + aid
        name = roots[aid]
        try:
            payload = generate_artist_payload({"id": "0", "title": name}, name, fetch,
                                              minimum_albums=1, exact_artist_id=aid, search_when_sparse=True)
            if payload:
                rows = merge_cards(payload["categories"][0]["items"], state.get(key, {}).get("items", []))
                state[key] = {"retryAt": now + (30 if len(rows) >= 3 else 7)*86400, "items": rows, "lookupVersion": 2}
            else:
                state[key] = dict(state.get(key, {}), retryAt=now + 7*86400, lookupVersion=2)
        except Exception as exc:
            print("Direct catalogue unavailable:", name, repr(exc))
            state[key] = dict(state.get(key, {}), retryAt=now + 3600, lookupVersion=2)
    repairs = {}
    for pid, ids in associations.items():
        old = best[pid][1]
        rows = [i for g in old.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])]
        additions = []
        for name, aid in ids.items():
            if aid not in eligible_ids:
                continue
            all_rows = list(pools.get(aid, {}).values()) + state.get("catalogue|" + aid, {}).get("items", [])
            valid = [i for i in all_rows if str(i.get("appleArtistId")) == aid
                     and catalogue_name_key(i.get("creator")) == catalogue_name_key(name)]
            additions.append(merge_cards(valid))
        # Round-robin all verified subjects, preserve existing relevant releases,
        # and place generic genre cards after direct music rather than above it.
        balanced = [a[n] for n in range(max(map(len, additions), default=0)) for a in additions if n < len(a)]
        if not balanced:
            continue
        preferred = [i for i in rows if i.get("relevanceTier") == "DIRECT" or i.get("recommendationProvenance") in {"PLAYLIST_TRACKLIST", "THEME_LISTEN", "RELATIONSHIP_BACKFILL"}]
        supplement = [i for i in rows if i not in preferred]
        merged = merge_cards(preferred, balanced, supplement)
        if merged != rows:
            repairs[pid] = dict(old, categories=[{"category": "LISTEN", "items": merged}] +
                                [g for g in old.get("categories", []) if g.get("category") != "LISTEN"])
    print(json.dumps({"directCatalogueLookups": len(selected), "directCatalogueArticles": len(repairs)}))
    return repairs


def enrich_cross_media(best, state, *, fetch=get_text, max_lookups=12, now=None, movies_first=False):
    now = int(time.time()) if now is None else now
    calls = 0
    changed = {}
    # Reviewed works first, then all other eligible artists.
    names = {}
    name_ids = {}
    for pid, (_, payload) in best.items():
        for name, aid in verified_artist_ids(payload).items():
            if normalize(name) in article_excluded_names(pid):
                continue
            if len(normalize(name)) >= 5 or distinctive_short_artist(name) or normalize(name) in MEDIA_WORKS or normalize(name) in REVIEWED_TV:
                names.setdefault(normalize(name), name)
                name_ids.setdefault(normalize(name), set()).add(aid)
    names = {key: name for key, name in names.items() if len(name_ids[key]) == 1}
    repertoire_names={normalize(n) for _,p in best.values()
                      for a in verified_artist_ids(p) for n in REVIEWED_ARTISTS.get(a,{}).get("repertoireArtists",[])}
    pending_queries = []
    for key, name in sorted(names.items(), key=lambda pair: (pair[0] != "madonna", pair[0] not in MEDIA_WORKS, pair[0])):
        specs = [(name, "movie", None), (name, "ebook", None), (name, "audiobook", None)]
        specs = [(work[0], "movie", work) for work in MEDIA_WORKS.get(key, [])] + specs
        for term, entity, reviewed in specs:
            qkey = "|".join((key, entity, normalize(term)))
            if entity == "movie":
                qkey += "|v4-short" if distinctive_short_artist(name) else "|v3"
                if key in repertoire_names:
                    qkey += "|subject-v2"
            entry = state.get(qkey, {})
            if now >= entry.get("retryAt", 0):
                pending_queries.append((entry.get("retryAt", 0), key, name, term, entity, reviewed, qkey))
    # Unqueried artists and media types first; older retries cannot permanently
    # consume the budget ahead of the historical archive.
    pending_queries.sort(key=lambda q: (not (q[1] in repertoire_names and q[4]=="movie"), q[0], q[4] != "movie" if movies_first else False))
    for _, key, name, term, entity, reviewed, qkey in pending_queries[:max_lookups]:
        entry = state.get(qkey, {})
        calls += 1
        try:
            query_term = {"A Complete Unknown": "Un Parfait Inconnu", "The Man Who Fell to Earth": "L homme qui venait d ailleurs"}.get(term, term)
            url = ITUNES_URL + "?" + urllib.parse.urlencode({"term": query_term, "country": "fr", "media": entity, "entity": entity, "limit": 200})
            rows = json.loads(fetch(url)).get("results") or []
            items = [i for row in rows if (i := cross_media_item(row, name, entity, reviewed))
                     and (i.get("category") != "WATCH" or i.get("artworkUrl"))]
            state[qkey] = {"retryAt": now + (30 if items else 7) * 86400, "items": items}
        except Exception as exc:
            print("Cross-media lookup unavailable:", name, entity, repr(exc))
            state[qkey] = dict(entry, retryAt=now + 3600)
    by_name = {}
    for key, entry in state.items():
        by_name.setdefault(key.split("|", 1)[0], []).extend(entry.get("items", []))
    for pid, (_, payload) in best.items():
        subject = payload.get("subject") or {}
        identity = payload.get("identity") or {}
        direct_names = [name for name in verified_artist_ids(payload)
                        if normalize(name) in names and normalize(name) not in article_excluded_names(pid)]
        if not direct_names:
            continue
        items = [i for name in direct_names for i in (reviewed_tv_items(name, state=state, fetch=fetch, now=now) + by_name.get(normalize(name), []))]
        categories = []
        existing = {g.get("category"): list(g.get("items", [])) for g in payload.get("categories", [])}
        for category in ("LISTEN", "WATCH", "READ"):
            rows = existing.get(category, [])
            seen = {str(i.get("canonicalAppleUrl") or i.get("url") or "").split("?")[0] for i in rows}
            additions = []
            for item in sorted(items, key=lambda x: -x.get("relevanceScore", 0)):
                if item.get("category") != category:
                    continue
                if category == "WATCH" and not item.get("artworkUrl") and item.get("discoverySource") != "REVIEWED_APPLE_TV":
                    continue
                link = str(item.get("canonicalAppleUrl") or "").split("?")[0]
                if not link or link in seen or not affiliate_link(item.get("url"), category):
                    continue
                seen.add(link)
                additions.append(item)
            # Put films ahead of music videos without deleting existing items.
            merged = merge_cards(additions, rows)
            if merged:
                categories.append({"category": category, "items": merged})
        if categories != payload.get("categories"):
            changed[pid] = dict(payload, categories=categories)
    print(json.dumps({"crossMediaLookups": calls, "crossMediaQueue": len(state), "crossMediaArticles": len(changed)}))
    return changed


def _subject_json(base, params, fetch):
    url = base + "?" + urllib.parse.urlencode(params)
    if fetch is get_text:
        request = urllib.request.Request(url,headers={"Accept":"application/json",
            "User-Agent":"ElectricEyeFilmSubjectDiscovery/1.0 (https://www.electriceyerock.com)"})
        with urllib.request.urlopen(request,timeout=20) as response:
            data=json.load(response)
    else:
        data=json.loads(fetch(url))
    if not isinstance(data, dict) or data.get("error"):
        raise ValueError("Film subject source returned an error")
    return data


def query_artist_wiki_pages(ids, *, fetch=get_text):
    """Exact Apple artist ID -> uniquely resolved English Wikipedia sitelink."""
    ids = list(dict.fromkeys(str(i) for i in ids if str(i).isdigit()))
    if not ids:
        return {}
    query = """SELECT DISTINCT ?key ?artist ?page WHERE {
        VALUES ?key { """ + " ".join(json.dumps(i) for i in ids) + """ }
        ?artist wdt:P2850 ?key .
        ?page schema:about ?artist ; schema:isPartOf <https://en.wikipedia.org/> .
    }"""
    data = _subject_json("https://query.wikidata.org/sparql", {"query":query,"format":"json"}, fetch)
    matches = {}
    for row in data["results"]["bindings"]:
        key, artist, page = (row[k]["value"] for k in ("key","artist","page"))
        parsed = urllib.parse.urlsplit(page)
        if key in ids and parsed.hostname == "en.wikipedia.org" and parsed.path.startswith("/wiki/"):
            title = urllib.parse.unquote(parsed.path[6:]).replace("_"," ")
            if title and not any(c in title for c in ('"', '\n', '\r')):
                matches.setdefault(key,set()).add((artist,title))
    return {key: next(iter(pairs))[1] for key,pairs in matches.items() if len(pairs)==1}


def query_wiki_subject_candidates(title, *, fetch=get_text, offset=0):
    """Find film articles linking to this exact artist page, not name search."""
    result = _subject_json("https://en.wikipedia.org/w/api.php", {
        "action":"query","generator":"search","gsrsearch":f'linksto:"{title}" hastemplate:"Infobox film"',
        "gsrnamespace":0,"gsrlimit":50,"gsroffset":offset,"prop":"pageprops",
        "ppprop":"wikibase_item","format":"json","formatversion":2,
    }, fetch)
    ids = sorted({p.get("pageprops",{}).get("wikibase_item","")
                  for p in result.get("query",{}).get("pages",[])
                  if re.fullmatch(r"Q[1-9][0-9]*",p.get("pageprops",{}).get("wikibase_item",""))})
    movies = set()
    if ids:
        entities = _subject_json("https://www.wikidata.org/w/api.php",{
            "action":"wbgetentities","ids":"|".join(ids),"props":"claims","format":"json",
        },fetch).get("entities",{})
        for qid, entity in entities.items():
            if qid not in ids:
                continue
            for claim in entity.get("claims",{}).get("P9586",[]):
                value=claim.get("mainsnak",{}).get("datavalue",{}).get("value")
                if claim.get("rank") != "deprecated" and isinstance(value,str) and re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}",value):
                    movies.add(value)
    next_offset=result.get("continue",{}).get("gsroffset")
    return sorted(movies), next_offset if isinstance(next_offset,int) and next_offset>offset else None


# Reviewed crosswalks are optional starting points, not article exceptions.
# The same exact-ID and artwork-verified discovery logic applies to every artist.
REVIEWED_FILM_SUBJECT_SEEDS = {
    "48820563": [("Mayhem", "Lords of Chaos", "Jonas Åkerlund",
                  "https://tv.apple.com/fr/movie/lords-of-chaos/umc.cmc.6owwtik57zo2swi3k764k4fdb")],
}


def enrich_film_subjects(best, state, *, fetch=get_text, film_fetch=get_text, now=None,
                         max_lookups=3, max_films=8):
    """Find dramatized/biographical artist films without manual title mappings.

    A candidate must link to the exact artist's identity-resolved Wikipedia
    article, have a Wikidata Apple TV movie identifier and pass the French
    Apple synopsis and artwork check. Cache by artist ID, never by name.
    """
    now=int(time.time()) if now is None else now
    artists={}
    associations={}
    for pid,(_,payload) in sorted(best.items(),key=lambda pair:pair[1][1].get("url") or "",reverse=True):
        direct={n:aid for n,aid in verified_artist_ids(payload).items() if normalize(n) not in article_excluded_names(pid)}
        associations[pid]=direct
        for n,aid in direct.items():
            artists.setdefault(aid,set()).add(n)
    artists={aid:next(iter(names)) for aid,names in artists.items()
             if len({normalize(n) for n in names})==1}
    due=sorted((aid for aid in artists if now>=state.get("filmsubject|"+aid,{}).get("retryAt",0)),
               key=lambda aid:state.get("filmsubject|"+aid,{}).get("retryAt",0))[:max_lookups]
    unknown=[aid for aid in due if not state.get("filmsubject|"+aid,{}).get("wiki")]
    pages={}
    try:
        if unknown:
            pages=query_artist_wiki_pages(unknown,fetch=fetch)
    except Exception as exc:
        print("Film-subject identity discovery unavailable:",repr(exc))
        for aid in unknown:
            key="filmsubject|"+aid
            state[key]=dict(state.get(key,{}),retryAt=now+3600)
        due=[aid for aid in due if aid not in unknown]
    for aid in due:
        key="filmsubject|"+aid
        old=state.get(key,{})
        title=old.get("wiki") or pages.get(aid)
        if not title:
            state[key]=dict(old,retryAt=now+30*86400)
            continue
        try:
            movies,offset=query_wiki_subject_candidates(title,fetch=fetch,offset=old.get("offset") or 0)
            candidates=sorted(set(old.get("candidates",[]))|set(movies))
            state[key]=dict(old,wiki=title,candidates=candidates,offset=offset,
                            retryAt=now+30*86400 if offset is None else now)
        except Exception as exc:
            print("Film-subject candidate discovery unavailable:",aid,repr(exc))
            state[key]=dict(old,wiki=title,retryAt=now+3600)
    pending=[]
    for aid,name in artists.items():
        entry=state.get("filmsubject|"+aid,{})
        for tv in entry.get("candidates",[]):
            key="filmsubjectcard|"+aid+"|"+tv
            if now>=state.get(key,{}).get("retryAt",0):
                pending.append((state.get(key,{}).get("retryAt",0),aid,tv,name))
    for _,aid,tv,name in sorted(pending)[:max_films]:
        key="filmsubjectcard|"+aid+"|"+tv
        try:
            card=verify_french_film(tv,fetch=film_fetch,subject_name=name)
            if card:
                reason="Film subject — "+name
                card=dict(card,creator=name,relevanceTier="DIRECT",relevanceScore=120,
                          relevanceReason=reason,relationshipContext=name+": "+reason,
                          discoverySource="VERIFIED_FILM_SUBJECT")
            state[key]={"retryAt":now+(30 if card else 7)*86400,"card":card}
        except Exception as exc:
            print("French film-subject page unavailable:",tv,repr(exc))
            state[key]=dict(state.get(key,{}),retryAt=now+(7*86400 if getattr(exc,"code",None)==404 else 3600))
    seeds = {}
    for aid,name in artists.items():
        for seed_name,title,director,url in REVIEWED_FILM_SUBJECT_SEEDS.get(aid,[]):
            if normalize(seed_name)!=normalize(name):
                continue
            artwork=apple_reviewed_artwork(url,state,fetch=film_fetch,now=now)
            if artwork:
                reason="Film subject — "+name
                seeds.setdefault(aid,[]).append({
                    "stableId":url.rsplit("/",1)[-1],"category":"WATCH","mediaType":"Film",
                    "title":title,"creator":name,"canonicalAppleUrl":url,"url":affiliate_link(url,"WATCH"),
                    "artworkUrl":artwork,"storefront":"FR","relevanceTier":"DIRECT","relevanceScore":120,
                    "relevanceReason":reason,"relationshipContext":name+": "+reason,
                    "discoverySource":"VERIFIED_FILM_SUBJECT",
                })
    repairs={}
    for pid,direct in associations.items():
        old=best[pid][1]
        cards=[]
        for name,aid in direct.items():
            if aid not in artists:
                continue
            cards.extend(seeds.get(aid, []))
            for tv in state.get("filmsubject|"+aid,{}).get("candidates",[]):
                card=state.get("filmsubjectcard|"+aid+"|"+tv,{}).get("card")
                if card and normalize(card.get("creator"))==normalize(name):
                    cards.append(card)
        if not cards:
            continue
        watch=[i for g in old.get("categories",[]) if g.get("category")=="WATCH" for i in g.get("items",[])]
        rows=merge_cards(sorted(cards+watch,key=lambda i:-i.get("relevanceScore",90)))
        if rows!=watch:
            repairs[pid]=dict(old,categories=[g for g in old.get("categories",[]) if g.get("category")!="WATCH"]+
                             [{"category":"WATCH","items":rows}])
    print(json.dumps({"filmSubjectArtistsQueried":len(due),"filmSubjectCandidatesChecked":min(len(pending),max_films),
                      "filmSubjectArticles":len(repairs)}))
    return repairs


def query_apple_tv_people(ids, *, fetch=get_text):
    ids=list(dict.fromkeys(str(i) for i in ids if str(i).isdigit()))
    if not ids:
        return {}
    rows=_wd_sparql("SELECT DISTINCT ?key ?artist ?person WHERE { VALUES ?key { " +
                     " ".join(json.dumps(i) for i in ids) +
                     " } ?artist wdt:P2850 ?key . OPTIONAL { ?artist wdt:P14436 ?person . } }",fetch=fetch)
    entities={}
    for row in rows:
        key=row.get("key",{}).get("value")
        artist=row.get("artist",{}).get("value")
        person=row.get("person",{}).get("value","")
        if key in ids and artist:
            options=entities.setdefault(key,{}).setdefault(artist,set())
            if re.fullmatch(r"umc\.cpc\.[a-z0-9]{15,32}",person):
                options.add(person)
    return {aid:next(iter(next(iter(records.values())))) for aid,records in entities.items()
            if len(records)==1 and len(next(iter(records.values())))==1}


class _TVLinks(_AppleArtwork):
    def __init__(self):
        super().__init__()
        self.title=""
        self.descriptions=[]
        self.people={}
        self.movies=set()
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        a=dict(attrs)
        if tag=="meta":
            if a.get("property")=="og:title":
                self.title=(a.get("content") or "").split(" - Apple")[0].strip()
            if a.get("property")=="og:description" or a.get("name")=="description":
                self.descriptions.append(a.get("content") or "")
        if tag!="a":
            return
        link=urllib.parse.urlsplit(urllib.parse.urljoin("https://tv.apple.com",a.get("href") or ""))
        if link.hostname!="tv.apple.com" or not link.path.startswith("/fr/"):
            return
        parts=link.path.strip("/").split("/")
        if len(parts)<4:
            return
        if parts[1]=="person" and re.fullmatch(r"umc\.cpc\.[a-z0-9]{15,32}",parts[-1]):
            self.people[parts[-1]]=normalize(urllib.parse.unquote(parts[-2]))
        if parts[1]=="movie" and re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}",parts[-1]):
            self.movies.add(parts[-1])


def _tv_catalogue_page(kind, ident, fetch):
    url="https://tv.apple.com/fr/"+kind+"/"+ident
    if fetch is get_text:
        request=urllib.request.Request(url,headers={"Accept":"text/html","User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(request,timeout=12) as response:
            final=urllib.parse.urlsplit(response.geturl())
            if final.hostname!="tv.apple.com" or not final.path.startswith("/fr/"+kind+"/") or not final.path.endswith("/"+ident):
                raise ValueError("Unexpected Apple TV storefront/product redirect")
            html=response.read(12*1024*1024).decode("utf-8",errors="replace")
    else:
        html=fetch(url)
    parser=_TVLinks()
    parser.feed(html)
    return parser


class _ArtistBirthPage(HTMLParser):
    """Public Apple page title, exact service links and visible birth date."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.document_title = []
        self.heading = []
        self.text = []
        self.links = []
        self.hidden = 0
        self.in_title = False
        self.in_heading = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag == "title":
            self.in_title = True
        if tag == "h1":
            self.in_heading = True
        a = dict(attrs)
        if tag == "meta" and a.get("property") == "og:title":
            self.title = a.get("content") or ""
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "title":
            self.in_title = False
        if tag == "h1":
            self.in_heading = False

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data.strip())
            if self.in_title:
                self.document_title.append(data.strip())
            if self.in_heading:
                self.heading.append(data.strip())


def _public_apple_identity_page(url, host, path_suffix, *, fetch=get_text):
    if fetch is get_text:
        request = urllib.request.Request(url, headers={"Accept":"text/html","User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=12) as response:
            final = urllib.parse.urlsplit(response.geturl())
            if final.hostname != host or not final.path.rstrip("/").endswith(path_suffix):
                return None
            html = response.read(8*1024*1024).decode("utf-8", errors="replace")
    else:
        html = fetch(url)
    parser = _ArtistBirthPage()
    parser.feed(html)
    return parser


def apple_artist_public_identity(aid, name, *, fetch=get_text):
    if not str(aid).isdigit():
        return {}
    # Use English metadata only for identity; all recommendations remain FR.
    url = "https://music.apple.com/us/artist/" + str(aid)
    parser = _public_apple_identity_page(url, "music.apple.com", "/"+str(aid), fetch=fetch)
    if parser is None:
        return {}
    key = normalize(name)
    titles = {normalize(parser.title), normalize(" ".join(parser.document_title)),
              normalize(" ".join(parser.heading))}
    if not titles.intersection({key, key+" apple music", key+" on apple music"}):
        return {}
    from datetime import datetime
    text = " ".join(parser.text)
    dates = set()
    for match in re.finditer(r"\bborn\s*:?\s*([A-Za-z]+\s+[0-9]{1,2},\s*[0-9]{4})\b", text, re.I):
        try:
            dates.add(datetime.strptime(match.group(1), "%B %d, %Y").date().isoformat())
        except ValueError:
            continue
    snapshot_ids = set()
    for href in parser.links:
        link = urllib.parse.urlsplit(href)
        if link.scheme == "https" and link.hostname == "snapshot.apple.com" and not link.username and not link.password:
            match = re.fullmatch(r"/[a-z]{2}/person/([0-9]+)/?", link.path)
            if match:
                snapshot_ids.add(match[1])
    return {"birthDate": next(iter(dates)) if len(dates) == 1 else None,
            "snapshotId": next(iter(snapshot_ids)) if len(snapshot_ids) == 1 else None}


def apple_artist_birthdate(aid, name, *, fetch=get_text):
    return apple_artist_public_identity(aid, name, fetch=fetch).get("birthDate")


def apple_snapshot_person(snapshot_id, aid, name, *, fetch=get_text):
    """Apple's cross-service person page must link back to the exact music
    artist ID and to exactly one Apple TV person. Reject homonyms/conflicts."""
    if not str(snapshot_id).isdigit() or not str(aid).isdigit():
        return None
    url = "https://snapshot.apple.com/us/person/" + str(snapshot_id)
    page = _public_apple_identity_page(url, "snapshot.apple.com", "/"+str(snapshot_id), fetch=fetch)
    if not page:
        return None
    key = normalize(name)
    titles = {normalize(page.title), normalize(" ".join(page.document_title))}
    if normalize(" ".join(page.heading)) != key and not any(
            t.startswith(key+" ") and t.endswith(" apple snapshot") for t in titles):
        return None
    music_ids, tv_ids = set(), set()
    for href in page.links:
        link = urllib.parse.urlsplit(href)
        if link.scheme != "https" or link.username or link.password:
            continue
        if link.hostname == "music.apple.com":
            m = re.fullmatch(r"/[a-z]{2}/artist/(?:[^/]+/)?([0-9]+)/?", link.path)
            if m:
                music_ids.add(m[1])
        elif link.hostname == "tv.apple.com":
            m = re.fullmatch(r"/[a-z]{2}/person/(?:[^/]+/)?(umc\.cpc\.[a-z0-9]{15,32})/?", link.path)
            if m:
                tv_ids.add(m[1])
    return next(iter(tv_ids)) if music_ids == {str(aid)} and len(tv_ids) == 1 else None


def query_birth_identity(name, aid, born, *, fetch=get_text):
    """Exact public artist name + full date of birth, uniquely human.
    A conflicting Apple ID or multiple same-name/same-date humans fail closed."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", born):
        return None
    year, month, day = map(int, born.split("-"))
    labels = " ".join(json.dumps(name, ensure_ascii=False) + "@" + lang for lang in ("en", "fr"))
    rows = _wd_sparql("SELECT DISTINCT ?person ?apple WHERE { VALUES ?label { " + labels +
        " } ?person wdt:P31 wd:Q5 ; rdfs:label ?label ; wdt:P569 ?born . "
        + f"FILTER(YEAR(?born) = {year} && MONTH(?born) = {month} && DAY(?born) = {day}) "
        + "OPTIONAL { ?person wdt:P2850 ?apple . } }", fetch=fetch)
    entities = {}
    for row in rows:
        q = row.get("person", {}).get("value", "").rsplit("/", 1)[-1]
        if re.fullmatch(r"Q[0-9]+", q):
            ids = entities.setdefault(q, set())
            apple = row.get("apple", {}).get("value")
            if apple:
                ids.add(apple)
    if len(entities) != 1:
        return None
    q, ids = next(iter(entities.items()))
    return q if not ids or ids == {str(aid)} else None


def query_person_film_seeds(q, *, fetch=get_text):
    """Use a corroborated human QID rather than a missing Apple-ID crosswalk."""
    if not re.fullmatch(r"Q[0-9]+", q):
        return []
    rows = _wd_sparql("SELECT DISTINCT ?tv WHERE { VALUES ?role { wdt:P161 wdt:P57 "
        "wdt:P86 wdt:P175 wdt:P921 } ?film ?role wd:" + q +
        " ; wdt:P9586 ?tv . } LIMIT 40", fetch=fetch)
    return list(dict.fromkeys(tv for r in rows if re.fullmatch(
        r"umc\.cmc\.[a-z0-9]{15,32}", tv := r.get("tv", {}).get("value", ""))))


def enrich_apple_tv_catalogues(best, state, *, graph_fetch=get_text, film_fetch=get_text,
                               now=None, max_people=3, max_movies=10, max_identity_lookups=3):
    """Expand actual Apple TV artist filmographies, not manually listed movies.

    Identity is corroborated by an exact Wikidata Apple ID crosswalk, Apple's
    reciprocal Snapshot profile, a previously verified film credit, or Apple's
    public birth date matched to a unique Wikidata human and verified film credit.
    Every movie is checked individually for that exact person credit.
    """
    now=int(time.time()) if now is None else now
    artists={}
    associations={}
    seeds={}
    corroborated=set()
    for pid,(_,payload) in best.items():
        direct={n:aid for n,aid in verified_artist_ids(payload).items() if normalize(n) not in article_excluded_names(pid)}
        associations[pid]=direct
        for n,aid in direct.items():
            artists.setdefault(aid,set()).add(n)
            if (payload.get("identity") or {}).get("verificationSource") == "CONTENT_INDEX_CATALOGUE":
                corroborated.add(aid)
            key=normalize(n)
            for group in payload.get("categories",[]):
                if group.get("category")!="WATCH":
                    continue
                for c in group.get("items",[]):
                    if c.get("discoverySource") not in {"VERIFIED_FILM_GRAPH","VERIFIED_FILM_SUBJECT","REVIEWED_APPLE_TV","VERIFIED_APPLE_TV_CREDIT"}:
                        continue
                    if not (normalize(c.get("relationshipContext")).startswith(key+" ") or normalize(c.get("creator"))==key):
                        continue
                    tv=card_key(c)
                    if isinstance(tv,str) and re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}",tv):
                        seeds.setdefault(aid,set()).add(tv)
    artists={aid:next(iter(names)) for aid,names in artists.items() if len({normalize(n) for n in names})==1}
    due=sorted((aid for aid in artists if now>=state.get("tvperson|"+aid,{}).get("retryAt",0)
                or (not state.get("tvperson|"+aid,{}).get("person")
                    and state.get("tvperson|"+aid,{}).get("identityVersion",0)<2)),
               key=lambda a:(state.get("tvperson|"+a,{}).get("retryAt",0),
                             0 if a in corroborated else 1, 0 if seeds.get(a) else 1, artists[a]))[:max_people]
    missing=[aid for aid in due if not state.get("tvperson|"+aid,{}).get("person")]
    try:
        people=query_apple_tv_people(missing,fetch=graph_fetch) if missing else {}
    except Exception as exc:
        print("Apple TV artist crosswalk unavailable:",repr(exc))
        people={}
    identity_lookups=0
    for aid in due:
        key="tvperson|"+aid
        old=state.get(key,{})
        person=old.get("person") or people.get(aid)
        try:
            if not person and not seeds.get(aid):
                # If Wikidata lacks the Apple crosswalk, match a unique human
                # using Apple's own public birth date and exact name; the
                # resulting film IDs are merely candidates until credits agree.
                identity_key = "tvidentity|" + aid
                evidence = state.get(identity_key, {})
                if now >= evidence.get("retryAt", 0) and identity_lookups < max_identity_lookups:
                    identity_lookups += 1
                    bio = apple_artist_public_identity(aid, artists[aid], fetch=film_fetch)
                    born, snapshot_id = bio.get("birthDate"), bio.get("snapshotId")
                    snapshot_person = apple_snapshot_person(snapshot_id, aid, artists[aid], fetch=film_fetch) if snapshot_id else None
                    q = query_birth_identity(artists[aid], aid, born, fetch=graph_fetch) if born and not snapshot_person else None
                    movies = query_person_film_seeds(q, fetch=graph_fetch) if q else []
                    evidence = {"retryAt": now + (30 if movies or snapshot_person else 7)*86400,
                                "personQid": q, "birthDate": born, "movies": movies,
                                "snapshotId": snapshot_id, "person": snapshot_person,
                                "source": "APPLE_SNAPSHOT" if snapshot_person else "BIRTH_DATE_WIKIDATA" if q else None}
                    state[identity_key] = evidence
                person = evidence.get("person")
                seeds.setdefault(aid, set()).update(evidence.get("movies", []))
            if not person:
                # A film already proved to be directly related to this exact
                # Apple Music artist can establish the corresponding TV credit.
                # This is organic catalogue expansion, not a title exception.
                candidates=set()
                seed_movies = sorted(seeds.get(aid,set()))
                seed_offset = int(old.get("seedOffset",0)) % max(1,len(seed_movies))
                selected_seeds = (seed_movies[seed_offset:] + seed_movies[:seed_offset])[:6]
                old = dict(old, seedOffset=(seed_offset+len(selected_seeds)) % max(1,len(seed_movies)))
                for tv in selected_seeds:
                    try:
                        page=_tv_catalogue_page("movie",tv,film_fetch)
                    except Exception as exc:
                        print("Apple TV seed unavailable:", tv, repr(exc))
                        continue
                    candidates.update(p for p,slug in page.people.items() if slug==normalize(artists[aid]))
                    if len(candidates)>1:
                        break
                if len(candidates)==1:
                    person=next(iter(candidates))
            if not person:
                # Revisit quickly when newly verified credits enter the cache.
                state[key]=dict(old,identityVersion=2,retryAt=now+(86400 if seeds.get(aid) else
                               7*86400 if "tvidentity|"+aid in state else 3600))
                continue
            page=_tv_catalogue_page("person",person,film_fetch)
            # Do not accept a wrong person even if a crosswalk has gone stale.
            title=normalize(page.title)
            name=normalize(artists[aid])
            if not re.search(r"(?<![a-z0-9])"+re.escape(name)+r"(?![a-z0-9])",title):
                state[key]=dict(old,identityVersion=2,retryAt=now+7*86400)
                continue
            state[key]={"person":person,"movies":sorted(page.movies),"identityVersion":2,"retryAt":now+30*86400}
        except Exception as exc:
            print("Apple TV filmography unavailable:",aid,repr(exc))
            state[key]=dict(old,identityVersion=2,retryAt=now+3600)
    pending=[]
    for aid,name in artists.items():
        entry=state.get("tvperson|"+aid,{})
        for tv in entry.get("movies",[]):
            key="tvcredit|"+aid+"|"+tv
            if now>=state.get(key,{}).get("retryAt",0):
                pending.append((state.get(key,{}).get("retryAt",0),aid,tv,name,entry["person"]))
    for _,aid,tv,name,person in sorted(pending, key=lambda row: (row[0], row[1] not in corroborated, row[1], row[2]))[:max_movies]:
        key="tvcredit|"+aid+"|"+tv
        try:
            p=_tv_catalogue_page("movie",tv,film_fetch)
            card=None
            if person in p.people and p.title and p.image:
                # Own films first, individual verified credits next. A person
                # appearing in a film is never falsely presented as its subject.
                own=bool(re.search(r"(?<![a-z0-9])"+re.escape(normalize(name))+r"(?![a-z0-9])",normalize(p.title))) or any(synopsis_is_film_subject(name,d) for d in p.descriptions)
                reason=("Film subject" if own else "Apple TV cast or crew credit")+" — "+name
                url="https://tv.apple.com/fr/movie/"+tv
                card={"stableId":tv,"category":"WATCH","mediaType":"Film","title":p.title,
                      "creator":name,"canonicalAppleUrl":url,"url":affiliate_link(url,"WATCH"),
                      "artworkUrl":p.image,"storefront":"FR","relevanceTier":"DIRECT",
                      "relevanceScore":120 if own else 100,"relevanceReason":reason,
                      "relationshipContext":name+": "+reason,"discoverySource":"VERIFIED_APPLE_TV_CREDIT"}
            state[key]={"retryAt":now+(30 if card else 7)*86400,"card":card}
        except Exception as exc:
            print("Apple TV credit unavailable:",tv,repr(exc))
            state[key]=dict(state.get(key,{}),retryAt=now+(7*86400 if getattr(exc,"code",None)==404 else 3600))
    repairs={}
    for pid,direct in associations.items():
        old=best[pid][1]
        cards=[]
        for name,aid in direct.items():
            for tv in state.get("tvperson|"+aid,{}).get("movies",[]):
                card=state.get("tvcredit|"+aid+"|"+tv,{}).get("card")
                if card and normalize(card.get("creator"))==normalize(name):
                    cards.append(card)
        if not cards:
            continue
        watch=[i for g in old.get("categories",[]) if g.get("category")=="WATCH" for i in g.get("items",[])]
        rows=merge_cards(sorted(cards+watch,key=lambda i:-i.get("relevanceScore",90)))
        if rows!=watch:
            repairs[pid]=dict(old,categories=[g for g in old.get("categories",[]) if g.get("category")!="WATCH"]+
                             [{"category":"WATCH","items":rows}])
    print(json.dumps({"appleTvArtistFilmographiesQueried":len(due),"appleTvCreditsChecked":min(len(pending),max_movies),"appleTvCreditArticles":len(repairs), "appleTvIdentityLookups":identity_lookups}))
    return repairs


def linked_apple_albums(content):
    """Exact editorial Apple album links, including iframe embeds, not guesses."""
    class Links(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.refs={}
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            link=a.get("src") if tag=="iframe" else a.get("href") if tag=="a" else None
            if not link: return
            try: u=urllib.parse.urlsplit(link)
            except ValueError: return
            parts=u.path.strip("/").split("/")
            if (u.scheme=="https" and u.netloc in _APPLE_HOSTS and len(parts) in (3,4)
                    and re.fullmatch(r"[a-z]{2}",parts[0]) and parts[1]=="album" and parts[-1].isdigit()):
                self.refs.setdefault(parts[-1],parts[0])
    parser=Links()
    parser.feed(content or "")
    return parser.refs


def linked_album_row(row, ident, country):
    if row.get("wrapperType")!="collection" or row.get("collectionType") not in (None,"Album"):
        return None
    if str(row.get("collectionId"))!=ident or not str(row.get("artistId","")).isdigit():
        return None
    url=row.get("collectionViewUrl") or ""
    art=row.get("artworkUrl100") or ""
    u=urllib.parse.urlsplit(url); a=urllib.parse.urlsplit(art)
    if (u.scheme!="https" or u.netloc not in {"music.apple.com","itunes.apple.com","geo.music.apple.com"}
        or not u.path.startswith("/"+country+"/album/") or u.path.rsplit("/",1)[-1].removeprefix("id")!=ident
        or a.scheme!="https" or not (a.hostname or "").endswith(".mzstatic.com")
        or not row.get("artistName") or not row.get("collectionName")):
        return None
    return {"category":"LISTEN","stableId":ident,"title":row["collectionName"],"creator":row["artistName"],
            "appleArtistId":str(row["artistId"]),"canonicalAppleUrl":url,"url":affiliate_link(url,"LISTEN"),
            "artworkUrl":art,"mediaType":"Album","storefront":country.upper(),
            "relevanceTier":"DIRECT","relevanceScore":125,"relevanceReason":"Release explicitly linked in the article",
            "relationshipContext":"Verified editorial Apple Music release","recommendationProvenance":"EDITORIAL_APPLE_RELEASE"}


def public_linked_album(html, ident, country, *, expected_artist_id=None):
    """Use published Apple Music structured metadata if Search API omits a
    streaming-only album. Require the exact album page, local URL and artist ID."""
    class Metadata(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.canonical=""; self.parts=[]; self.active=False; self.jsonld=[]; self.ld=False
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=="link" and a.get("rel")=="canonical": self.canonical=a.get("href","")
            if tag=="script":
                self.active=a.get("id")=="serialized-server-data"
                self.ld=a.get("type")=="application/ld+json"
                if self.ld: self.jsonld.append("")
        def handle_data(self,data):
            if self.active: self.parts.append(data)
            if self.ld: self.jsonld[-1]+=data
        def handle_endtag(self,tag):
            if tag=="script": self.active=False;self.ld=False
    parser=Metadata();parser.feed(html)
    def row(title,name,artist_url,art,album_url):
        a=urllib.parse.urlsplit(artist_url or "")
        if a.scheme!="https" or a.hostname!="music.apple.com" or "/artist/" not in a.path: return None
        aid=a.path.rstrip("/").rsplit("/",1)[-1]
        if not aid.isdigit() or not title or not name or (expected_artist_id and aid != str(expected_artist_id)): return None
        if isinstance(art,dict): art=art.get("url") or art.get("contentUrl")
        if isinstance(art,list): art=art[0] if art else ""
        if not isinstance(art,str): return None
        art=art.replace("{w}","600").replace("{h}","600").replace("{f}","jpg")
        if "{" in art or "}" in art: return None
        return linked_album_row({"wrapperType":"collection","artistId":aid,"artistName":name,
                                  "collectionId":ident,"collectionName":title,"collectionViewUrl":album_url,
                                  "artworkUrl100":art},ident,country)
    for raw in parser.jsonld:
        try: d=json.loads(raw)
        except (ValueError,TypeError): continue
        nodes=d if isinstance(d,list) else d.get("@graph",[d]) if isinstance(d,dict) else []
        for obj in nodes:
            if not isinstance(obj,dict) or obj.get("@type")!="MusicAlbum": continue
            artist=obj.get("byArtist") or {}
            credits=artist if isinstance(artist,list) else [artist]
            if not all(isinstance(a,dict) for a in credits): continue
            # A multi-artist release is only accepted with a reviewed exact
            # artist ID. Retain all published artist names in its credit.
            if len(credits)!=1 and not expected_artist_id: continue
            names=[a.get("name") for a in credits if a.get("name")]
            for a in credits:
                card=row(obj.get("name"),", ".join(names),a.get("url") or a.get("@id"),obj.get("image"),obj.get("url") or parser.canonical)
                if card: return card
    try: data=json.loads("".join(parser.parts))
    except (ValueError,TypeError): return None
    for page in data.get("data",[]):
        desc=page.get("intent",{}).get("contentDescriptor",{})
        if desc.get("kind")!="album" or str((desc.get("identifiers") or {}).get("storeAdamID"))!=ident: continue
        album_url=desc.get("url") or parser.canonical
        for section in page.get("data",{}).get("sections",[]):
            if section.get("itemKind")!="containerDetailHeaderLockup": continue
            for item in section.get("items",[]):
                title=item.get("title")
                art=(item.get("artwork") or {}).get("dictionary",{}).get("url")
                artist_links=[]
                for link in item.get("subtitleLinks",[]):
                    d=(link.get("segue") or {}).get("destination",{}).get("contentDescriptor",{})
                    if d.get("kind")=="artist":
                        artist_links.append((link.get("title"),d.get("url")))
                for name, url in artist_links:
                    credit=", ".join(n for n, _ in artist_links if n) if expected_artist_id else name
                    card=row(title,credit,url,art,album_url)
                    if card: return card
    return None


def recover_linked_releases(best, state, *, posts=None, fetch=get_text, now=None, max_lookups=12):
    """Discover small discographies from exact release links; confirm creator
    against both headline and artist label before accepting a new identity.
    Non-French metadata may prove identity, but never French availability."""
    now=int(time.time()) if now is None else now
    if posts is None: posts=recent_posts(fetch)
    repairs={}; calls=0
    for post in posts:
        pid=post["id"]
        if pid in REVIEWED_THEMES or pid in REVIEWED_ARTICLE_REPAIRS: continue
        old=best.get(pid,(None,{}))[1]
        known=verified_artist_ids(old)
        direct=[i for g in old.get("categories",[]) if g["category"]=="LISTEN" for i in g["items"]
                if i.get("relevanceTier")=="DIRECT" and str(i.get("appleArtistId")) in known.values()]
        # Rescue unresolved and sparse articles, not every embedded release
        # on already healthy pages.
        if len(direct)>=3 and known: continue
        refs=linked_apple_albums(post.get("content"))
        if not refs: continue
        title=normalize(post.get("title"))
        labels={catalogue_name_key(n) for n in post.get("labels",[])}
        accepted={}; local=[]; linked={}
        for ident,source in refs.items():
            candidates=[]
            for country in dict.fromkeys(["fr",source]):
                key="editorial-album|"+country+"|"+ident
                entry=state.get(key,{})
                if calls<max_lookups and now>=entry.get("retryAt",0):
                    calls+=1
                    try:
                        url="https://itunes.apple.com/lookup?"+urllib.parse.urlencode({"id":ident,"country":country,"entity":"album"})
                        rows=json.loads(fetch(url)).get("results",[])
                        card=next((c for r in rows if (c:=linked_album_row(r,ident,country))),None)
                        if not card and fetch is get_text and calls<max_lookups:
                            calls+=1
                            try:
                                card=public_linked_album(fetch("https://music.apple.com/"+country+"/album/"+ident+"?l=en"),ident,country)
                            except Exception as exc:
                                print("Public editorial album deferred",ident,country,repr(exc))
                        entry={"card":card,"retryAt":now+(30 if card else 2)*86400}
                    except Exception as exc:
                        print("Editorial Apple release deferred",ident,country,repr(exc))
                        entry=dict(entry,retryAt=now+3600)
                    state[key]=entry
                if entry.get("card"): candidates.append(entry["card"])
                if candidates and country=="fr": break
            for card in candidates:
                name=card["creator"]; aid=card["appleArtistId"]; key=catalogue_name_key(name)
                if (key not in labels or normalize(name) in article_excluded_names(pid)
                        or not re.search(r"(?<![a-z0-9])"+re.escape(normalize(name))+r"(?![a-z0-9])",title)
                        or REVIEWED_ARTIST_IDS.get(normalize(name),aid)!=aid): continue
                accepted.setdefault(name,set()).add(aid)
                linked[ident]=aid
                if card["storefront"]=="FR": local.append(card)
        ids={n:next(iter(v)) for n,v in accepted.items() if len(v)==1}
        if not ids: continue
        # Exact editorial release beats unverified names; do not retain
        # ambiguous or unrelated old primary identities.
        ids.update({n:a for n,a in known.items() if catalogue_name_key(n) in labels and n not in ids})
        local=[c for c in local if ids.get(c["creator"])==c["appleArtistId"]]
        current=[i for i in direct if str(i.get("appleArtistId")) in ids.values()]
        rows=merge_cards(local,current)
        groups=[g for g in old.get("categories",[]) if g["category"]!="LISTEN"]
        if rows: groups.insert(0,{"category":"LISTEN","items":rows})
        # The article's label vocabulary is canonicalized later; keep the
        # narrow raw evidence here for genre-aware enrichment.
        aliases,_,_=_genre_taxonomy(json.loads((Path(__file__).resolve().parents[1]/"concert_calendar"/"genre_taxonomy.json").read_text()))
        genres=sorted({aliases[normalize(g)] for g in post.get("labels",[]) if normalize(g) in aliases})
        parser=_PlaylistText(); parser.feed(post.get("content") or "")
        body=" ".join(parser.parts)
        # Keep citations separately from primary artist identities, and
        # restrict to explicitly comparative phrases, never every name.
        comparisons=[match.group(0) for match in re.finditer(r"(?i)\b(?:drawing on|in the vein of|reminiscent of|recall(?:s|ing)?|like|pass for|influenced by|covers (?:of|by)|covers tells you)[^.!?]{0,180}",body)]
        repairs[pid]=dict(old, schemaVersion=1,postId=pid,title=post["title"],url=post["url"],storefront="FR",
                          identity={"level":"INDEX_VERIFIED","source":"EDITORIAL_APPLE_RELEASE","artistIds":ids,
                                    "linkedAlbumIds":{i:a for i,a in linked.items() if a in ids.values()}},
                          subject=dict(old.get("subject") or {},title=post["title"],primaryArtists=list(ids),genres=genres,
                                       musicalComparisons=comparisons),categories=groups)
    print(json.dumps({"editorialReleaseLookups":calls,"editorialReleaseArticles":len(repairs)}))
    return repairs


def enrich_linked_article_context(best, index, limit=6):
    """Supplement a sparse, link-verified article with credible comparative
    artists or narrow shared editorial labels; never replace direct albums."""
    taxonomy=json.loads((Path(__file__).resolve().parents[1]/"concert_calendar"/"genre_taxonomy.json").read_text())
    aliases,parents,roots=_genre_taxonomy(taxonomy)
    articles={str(a.get("pi")):a for a in index.get("articles",[])}
    pools={}; by_genre={}
    for pid,(_,p) in best.items():
        ids=verified_artist_ids(p)
        labels={aliases[normalize(g)] for g in articles.get(pid,{}).get("l",[]) if normalize(g) in aliases}
        narrow=_specific_genres(labels,parents,roots)-_BROAD_PEER_GENRES
        for n,aid in ids.items():
            rows=[c for g in p.get("categories",[]) for c in g["items"] if c.get("relevanceTier")=="DIRECT"
                  and normalize(c.get("creator"))==normalize(n) and c.get("artworkUrl")
                  and c.get("recommendationProvenance")!="PLAYLIST_TRACKLIST"
                  and (g["category"]=="LISTEN" and str(c.get("appleArtistId"))==aid or
                       g["category"]=="WATCH" and c.get("mediaType")=="Film" and
                       ("Film subject" in c.get("relevanceReason","") or "Performance" in c.get("relevanceReason","")))]
            if rows:
                pools.setdefault((n,aid),[]).extend(rows)
                for genre in narrow: by_genre.setdefault(genre,set()).add((n,aid))
    out={}
    for pid,(_,p) in best.items():
        if (p.get("identity") or {}).get("source")!="EDITORIAL_APPLE_RELEASE": continue
        ids=verified_artist_ids(p)
        current={g["category"]:g["items"] for g in p.get("categories",[])}
        if len(current.get("LISTEN",[]))>=6: continue
        subject=p.get("subject",{})
        text=normalize(" ".join(subject.get("musicalComparisons",[])))
        excluded=article_excluded_names(pid)
        genres=_specific_genres(set(subject.get("genres",[])),parents,roots)-_BROAD_PEER_GENRES
        peers={k for genre in genres for k in by_genre.get(genre,set())}
        comparisons={k for k in pools if len(normalize(k[0]))>=5 and re.search(r"(?<![a-z0-9])"+re.escape(normalize(k[0]))+r"(?![a-z0-9])",text)}
        for category in ("LISTEN","WATCH"):
            existing=current.get(category,[])
            if category=="WATCH" and any(c.get("relevanceTier")=="DIRECT" for c in existing): continue
            adds=[]
            for n,aid in sorted(comparisons|peers,key=lambda k:(k not in comparisons,k)):
                if aid in ids.values() or normalize(n) in excluded: continue
                reason="Artist explicitly compared in the review" if (n,aid) in comparisons else "Shared specific editorial genre"
                row=next((c for c in pools[(n,aid)] if c["category"]==category),None)
                if row: adds.append(dict(row,relevanceTier="CLOSELY_RELATED",relevanceScore=60,
                                         relevanceReason=reason,relationshipContext=reason,
                                         discoverySource="ARTICLE_MUSICAL_CONTEXT",recommendationProvenance="ARTICLE_MUSICAL_CONTEXT"))
                if len(adds)>=limit: break
            if adds: current[category]=merge_cards(existing,adds)
        if current: out[pid]=dict(p,categories=[{"category":cat,"items":rows} for cat,rows in current.items() if rows])
    return out


def is_playlist_payload(payload):
    subject=payload.get("subject") or {}
    return bool(subject.get("playlistArtists") or (payload.get("identity") or {}).get("source")=="PLAYLIST_TRACKLIST"
                or "playlist" in normalize(subject.get("title") or payload.get("title"))
                or "fridays-playlist" in str(payload.get("url") or "").lower())


def playlist_focus_ids(payload):
    """The editorial subject is a distinct role, not a replacement identity.
    Preserve the verified performer map and historical queue fingerprints."""
    if not is_playlist_payload(payload):
        return {}
    wanted={catalogue_name_key(n) for n in (payload.get("subject") or {}).get("editorialPrimaryArtists",[])}
    return {n:a for n,a in verified_artist_ids(payload).items() if catalogue_name_key(n) in wanted}


def playlist_focus_names(article, verified_names):
    """Recognize the explicit honoree in an introductory tribute/repertoire
    clause. A cover performer or a passing name mention is not a subject."""
    parser=_PlaylistText()
    parser.feed(article.get("content") or "")
    lead=normalize(" ".join(parser.parts)[:600])
    labels={catalogue_name_key(n) for n in article.get("labels",[])}
    cues=r"(?:pays? tribute to|(?:is|was) (?:a tribute to|dedicated to)|celebrates? (?:the (?:music|work|songs|catalogue|legacy) of)|(?:consists of|features exclusively|brings together only) (?:covers? of|versions? of) songs (?:written|recorded|made famous) by)"
    matches=[]
    for name in verified_names:
        key=normalize(name)
        if not key or (len(key.split())==1 and catalogue_name_key(name) not in labels):
            continue
        pattern=r"\b"+cues+r" (?:the late )?"+re.escape(key)+r"\b"
        for m in re.finditer(pattern,lead):
            # Only a framing cue near the start, or tied to the playlist
            # itself, qualifies. A later incidental tribute does not.
            before=lead[:m.start()]
            if len(before)>35 and not re.search(r"\b(?:playlist|selection|collection|issue)\b",before[-90:]):
                continue
            # Avoid inferring a sole honoree from an explicitly joined list.
            if not re.match(r"\s+(?:and|et)\b",lead[m.end():]):
                matches.append(name)
    return list(dict.fromkeys(matches)) if len(set(matches))==1 else []


def annotate_playlist_focus(best,posts,state):
    """Opt in only with a reviewed editorial identity or unambiguous lead
    evidence corroborated by the existing exact Apple artist mapping."""
    articles={str(a["id"]):a for a in posts}
    repairs={}
    for pid,(_,p) in best.items():
        if not is_playlist_payload(p):
            continue
        subject=p.get("subject") or {}
        ids=verified_artist_ids(p)
        key="playlist-editorial-focus|"+pid
        reviewed=IDENTITY_OVERRIDES.get("articleOverrides",{}).get(pid,{}).get("primaryArtists",[])
        if reviewed:
            wanted=reviewed
        elif pid in articles:
            wanted=playlist_focus_names(articles[pid],ids)
            if wanted or key in state or subject.get("editorialPrimaryArtists"):
                state[key]={"names":wanted}
        else:
            wanted=state.get(key,{}).get("names",subject.get("editorialPrimaryArtists",[]))
        names=[n for n in ids if catalogue_name_key(n) in {catalogue_name_key(w) for w in wanted}
               and normalize(n) not in article_excluded_names(pid)]
        new=dict(subject)
        if names:
            new["editorialPrimaryArtists"]=names
        else:
            new.pop("editorialPrimaryArtists",None)
        if new!=subject:
            repairs[pid]=dict(p,subject=new)
    return repairs


def is_playlist_focus_card(card,focus,category):
    if not focus:
        return False
    ids=set(focus.values())
    names={catalogue_name_key(n) for n in focus}
    if category=="READ":
        if card.get("discoverySource")!="APPLE_BOOKS_READ_PILOT":
            return False
        return any(normalize(card.get("relevanceReason"))==normalize(prefix+n)
                   for n in focus for prefix in ("Book about ","Book by ","Biography or study of ","Memoir connected to ","Sheet music or instruction by "))
    if str(card.get("appleArtistId") or "") in ids and catalogue_name_key(card.get("creator")) in names:
        return True
    if category=="WATCH" and card.get("discoverySource") in {"VERIFIED_FILM_GRAPH","VERIFIED_FILM_SUBJECT","VERIFIED_APPLE_TV_CREDIT","REVIEWED_APPLE_TV","CROSS_MEDIA","VERIFIED_DRAMATIZED_FILM_SUBJECT"}:
        return catalogue_name_key(card.get("filmSubjectArtist") or card.get("creator")) in names
    return False


def rank_reviewed_collaboration(payload):
    """For reviewed co-headliners, lead with a joint release and mix both catalogues.
    Stable within each artist; never remove a recommendation or invent local availability.
    """
    meta=REVIEWED_ARTICLE_REPAIRS.get(str(payload.get("postId")),{}).get("appleRecommendationRepair",{})
    if not meta.get("balanceArtistRecommendations"): return payload
    ids=verified_artist_ids(payload)
    order=[ids[n] for n in meta.get("recommendationArtists",[]) if n in ids]
    if len(order)<2: return payload
    groups=[]
    for group in payload.get("categories",[]):
        cat=group.get("category")
        if cat not in {"LISTEN","WATCH"}:
            groups.append(group); continue
        lead=[]; pools={aid:[] for aid in order}; tail=[]
        for c in group.get("items",[]):
            aid=str(c.get("appleArtistId") or "")
            if cat=="LISTEN" and card_key(c) in meta.get("sharedReleaseIds",[]) and aid in pools and c.get("relevanceTier")=="DIRECT":
                lead.append(c)
            elif aid in pools and c.get("relevanceTier")=="DIRECT":
                pools[aid].append(c)
            else:
                tail.append(c)
        # One shared album up front, then both individual artists. Other
        # joint singles/releases remain available after that first mixed row.
        lead.sort(key=lambda i:meta["sharedReleaseIds"].index(card_key(i)))
        mixed=[pool[n] for n in range(max(map(len,pools.values()),default=0)) for pool in pools.values() if n<len(pool)]
        rows=lead[:1]+mixed[:min(3,len(mixed))]+lead[1:]+mixed[min(3,len(mixed)):]+tail
        groups.append(dict(group,items=rows))
    return dict(payload,categories=groups) if groups!=payload.get("categories") else payload


def rank_playlist_focus(payload):
    """Stable partition only. Every pre-existing recommendation survives."""
    payload=rank_reviewed_collaboration(payload)
    focus=playlist_focus_ids(payload)
    if not focus:
        return payload
    groups=[]
    for g in payload.get("categories",[]):
        items=g.get("items",[])
        rows=sorted(items,key=lambda c:not is_playlist_focus_card(c,focus,g.get("category")))
        groups.append(dict(g,items=rows))
    return dict(payload,categories=groups) if groups!=payload.get("categories") else payload
