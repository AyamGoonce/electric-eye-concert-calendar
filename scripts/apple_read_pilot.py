"""Bounded French Apple Books pilot; no hardcoded book products.

The URL format mirrors the official Toolbox's observed long content link for
both an ebook and an audiobook. Attribution is experimental until confirmed
in Partnerize. Never widen the article scope without an explicit decision.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

try:
    from .apple_index_recovery import AFFILIATE_TOKEN, ITUNES_URL, get_text, normalize
except ImportError:
    from apple_index_recovery import AFFILIATE_TOKEN, ITUNES_URL, get_text, normalize

PILOT_CAMPAIGN = "ee-read-pilot"
# Only article scope / independently reviewed editorial subjects. Titles and
# Apple Books product IDs are discovered from the catalogue, never pinned.
PILOT_SUBJECTS = {
    "4762478676979091786": (("Keith Richards", "artist"), ("The Rolling Stones", "artist")),
    "5790701607339442535": (("Madonna", "artist"),),
    "4868829360120189881": (("Eric Clapton", "artist"),),
    "2073130613575012966": (("jazz", "genre"), ("funk", "genre")),
}
PILOT_QUERY_PREFIX = "readpilot-v1|"
PRODUCT_PATH = re.compile(r"^/fr/(book|audiobook)/(?:[^/?#]+/)?id([0-9]+)$")
MUSIC_CONTEXT = re.compile(r"\b(?:music|musique|musical|musician|musicien|musicienne|rock|jazz|funk|singer|chanteur|chanteuse|guitarist|guitariste|composer|compositeur|songwriter|song|songs|album|concert|band|groupe|discography|discographie|bassist|bassiste|drummer|batteur)\b")


def product_identity(url):
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        if p.scheme != "https" or p.netloc != "books.apple.com":
            return None
        match = PRODUCT_PATH.fullmatch(p.path)
        return (p, *match.groups()) if match else None
    except ValueError:
        return None


def toolbox_book_link(url, product_id):
    """Replicate the two observed Apple Toolbox long-link examples exactly."""
    found = product_identity(url)
    if not found or found[2] != str(product_id):
        return None
    p, _, identifier = found
    params = [("itscg", "30200"), ("itsct", "books_box_link"),
              ("mttnsubad", identifier), ("campaign_id", "books_box"),
              ("at", AFFILIATE_TOKEN), ("ct", PILOT_CAMPAIGN)]
    return urllib.parse.urlunsplit(("https", p.netloc, p.path, urllib.parse.urlencode(params), ""))


def is_pilot_link(url):
    found = product_identity(url)
    return bool(found and url == toolbox_book_link(url, found[2]))


def _contains(value, name):
    key = normalize(name)
    return bool(key and re.search(r"(?:^| )" + re.escape(key) + r"(?: |$)", normalize(value)))


def _artist_mentions(value, name):
    return _contains(value, name) or (normalize(name).startswith("the ") and _contains(value, normalize(name)[4:]))


def _text(value):
    return html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))


def _metadata(row):
    title = _text(row.get("trackName") or row.get("collectionName"))
    creator = _text(row.get("artistName"))
    desc = _text(row.get("description") or row.get("longDescription"))
    genres = " ".join(str(x) for x in (row.get("genres") or []))
    genres += " " + str(row.get("primaryGenreName") or "")
    return title, creator, desc, genres


def _book_evidence(row, name, mode):
    title, creator, desc, genres = _metadata(row)
    if not title or not creator:
        return None
    music = bool(MUSIC_CONTEXT.search(normalize(" ".join((title, desc, genres)))))
    if mode == "genre":
        # Genre must be foregrounded in the title and backed by subject
        # metadata; reject a fiction title mentioning a musical style.
        topic = _contains(title, name)
        specific = re.search(r"\b(?:music|musique|history|histoire|musician|musicien|musiciens|jazz|funk|recordings|album|guitar|piano|improvisation|genre|style)\b",
                             normalize(desc + " " + genres))
        if topic and music and specific and not re.search(r"\b(?:fiction|romance|thriller|fantasy|roman)\b", normalize(genres)):
            return 65, "CONTEXTUAL", "Book about " + name + " music"
        return None
    if music and _artist_mentions(creator, name):
        return 120, "DIRECT", "Book by " + name
    # Exact name in title and meaningful supporting musical metadata.
    if music and _artist_mentions(title, name) and _artist_mentions(desc, name):
        return 110, "DIRECT", "Book about " + name
    # A biography can use an unrelated title; require explicit biographical
    # subject wording rather than a passing mention.
    key = normalize(name).removeprefix("the ")
    subject = re.escape(key)
    if music and re.search(r"\b(?:biography|biographie|memoir|memoirs|memoires|life|vie|career|carriere|story|histoire|portrait) (?:of |about |de |d |du |des )?(?:the )?" + subject + r"\b", normalize(desc)):
        return 100, "DIRECT", "Biography or study of " + name
    return None


def book_card(row, name, mode, entity):
    evidence = _book_evidence(row, name, mode)
    if evidence is None:
        return None
    kind = row.get("kind") or row.get("wrapperType") or ""
    if kind != entity:
        return None
    title, creator, _, _ = _metadata(row)
    canonical = row.get("trackViewUrl") or row.get("collectionViewUrl") or ""
    match = product_identity(canonical)
    identifier = str(row.get("trackId") or row.get("collectionId") or "")
    expected = "book" if entity == "ebook" else "audiobook"
    if not match or match[1] != expected or match[2] != identifier:
        return None
    url = toolbox_book_link(canonical, identifier)
    art = str(row.get("artworkUrl100") or row.get("artworkUrl60") or "")
    try:
        artwork = urllib.parse.urlsplit(art)
        if artwork.scheme != "https" or not artwork.hostname or not artwork.hostname.endswith(".mzstatic.com") or artwork.username or artwork.password:
            return None
    except ValueError:
        return None
    if not url:
        return None
    score, tier, reason = evidence
    return {"stableId": identifier, "title": title, "creator": creator,
            "category": "READ", "mediaType": "Book" if entity == "ebook" else "Audiobook",
            "canonicalAppleUrl": urllib.parse.urlunsplit(("https", match[0].netloc, match[0].path, "", "")),
            "url": url, "artworkUrl": art, "storefront": "FR",
            "relevanceScore": score, "relevanceTier": tier, "relevanceReason": reason,
            "relationshipContext": reason, "discoverySource": "APPLE_BOOKS_READ_PILOT",
            "affiliateStatus": "PILOT_TOOLBOX_FORMAT"}


def enrich_read_pilot(best, state, *, fetch=get_text, now=None):
    """Use a separate cache namespace and only touch the four scoped articles."""
    now = int(time.time()) if now is None else now
    scoped = {pid: subjects for pid, subjects in PILOT_SUBJECTS.items() if pid in best}
    queries = {}
    for subjects in scoped.values():
        for name, mode in subjects:
            for entity in ("ebook", "audiobook"):
                key = PILOT_QUERY_PREFIX + "|".join((mode, normalize(name), entity))
                queries[key] = (name, mode, entity)
    pending = [(key, spec) for key, spec in queries.items() if now >= state.get(key, {}).get("retryAt", 0)]

    def lookup(pair):
        key, (name, mode, entity) = pair
        old = state.get(key, {})
        try:
            term = name.removeprefix("The ") if mode == "artist" else name + " music"
            url = ITUNES_URL + "?" + urllib.parse.urlencode({"term": term, "country": "fr", "media": entity, "entity": entity, "limit": 200})
            response = json.loads(fetch(url))
            if not isinstance(response.get("results"), list):
                raise ValueError("Invalid catalogue response")
            cards = [card for row in response["results"] if isinstance(row, dict)
                     and (card := book_card(row, name, mode, entity))]
            return key, {"retryAt": now + (30 if cards else 2) * 86400, "items": cards}
        except Exception as exc:
            print("READ pilot search deferred:", name, entity, repr(exc))
            return key, dict(old, retryAt=now + 3600)

    # Low concurrency to avoid rate pressure on the shared Apple endpoint.
    with ThreadPoolExecutor(max_workers=2) as pool:
        for key, entry in pool.map(lookup, pending):
            state[key] = entry
    repairs = {}
    counts = {}
    for pid, subjects in scoped.items():
        payload = best[pid][1]
        items = []
        for priority, (name, mode) in enumerate(subjects):
            for entity in ("ebook", "audiobook"):
                key = PILOT_QUERY_PREFIX + "|".join((mode, normalize(name), entity))
                for card in state.get(key, {}).get("items", []):
                    if is_pilot_link(card.get("url")):
                        items.append((priority, card))
        items.sort(key=lambda pair: (-pair[1]["relevanceScore"], pair[0], normalize(pair[1]["title"])))
        seen = set()
        rows = []
        for _, item in items:
            if item["stableId"] not in seen:
                seen.add(item["stableId"])
                rows.append(item)
        counts[pid] = len(rows)
        if rows:
            groups = [g for g in payload.get("categories", []) if g["category"] != "READ"]
            repairs[pid] = dict(payload, categories=groups + [{"category": "READ", "items": rows}])
    print(json.dumps({"readPilotLookups": len(pending), "readPilotArticles": counts}))
    return repairs


def enforce_read_tracking(payload):
    """Legacy untracked books must not be published as affiliate cards."""
    groups = []
    for group in payload.get("categories", []):
        if group.get("category") != "READ":
            groups.append(group)
            continue
        rows = [item for item in group.get("items", [])
                if is_pilot_link(item.get("url"))]
        if rows:
            groups.append(dict(group, items=rows))
    return dict(payload, categories=groups) if groups != payload.get("categories") else payload
