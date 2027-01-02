"""Owner-reviewed artist genre rules and bounded historical evidence migration."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from concert_calendar.content_index import normalize_artist

DECISIONS_PATH = Path(__file__).with_name("genre_review_decisions.json")
CONTINUITY_PATH = Path(__file__).with_name("genre_audit_continuity.json")


def load_review(path=DECISIONS_PATH):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("version") != 1 or not isinstance(data.get("artists"), dict):
        raise ValueError(f"Invalid reviewed genre file: {path}")
    return data


def unique_content_identities(content_index):
    entries = (content_index or {}).get("artists") or {}
    counts = Counter(normalize_artist(row.get("n") or "") for row in entries.values())
    return {
        normalize_artist(row.get("n") or ""): (slug, row)
        for slug, row in entries.items()
        if normalize_artist(row.get("n") or "") and counts[normalize_artist(row.get("n") or "")] == 1
    }


def reviewed_rules(content_index, taxonomy):
    known = {row["name"] for row in taxonomy["genres"]}
    by_slug = load_review()["artists"]
    rules = {}
    for key, (slug, record) in unique_content_identities(content_index).items():
        if slug not in by_slug:
            continue
        row = by_slug[slug]
        if normalize_artist(row["artist"]) != key:
            raise ValueError(f"Reviewed genre identity changed: {slug}")
        keep, remove = set(row["keep"]), set(row["remove"])
        if keep & remove or (keep | remove) - known:
            raise ValueError(f"Invalid or conflicting genre review for {slug}")
        rules[key] = {"slug": slug, "keep": keep, "remove": remove}
    return rules


def verified_anchors(record):
    identity = record.get("identity") or {}
    # Reviewed identity fields are separate from speculative catalog searches.
    result = {}
    for key in ("musicBrainzId", "wikidataId"):
        if identity.get(key):
            result[key] = str(identity[key])
    if identity.get("appleArtistId") and identity.get("appleIdentityConfidence") == "HIGH":
        result["appleArtistId"] = str(identity["appleArtistId"])
    return result


def historical_genres(slug, record, continuity):
    """Only the exact historical subject, with surviving article evidence and unchanged anchors."""
    old = continuity.get("artists", {}).get(slug)
    if not old or normalize_artist(old["artist"]) != normalize_artist(record.get("n") or ""):
        return {}
    identity = record.get("identity") or {}
    current_urls = set(identity.get("articleUrls") or [])
    if not current_urls.intersection(old["articleUrls"]):
        return {}
    if verified_anchors(record) != old["anchors"]:
        return {}
    return old["genres"]

EDITORIAL_CONTINUITY_PATH = Path(__file__).with_name("genre_editorial_continuity.json")


def other_artist_labels(article, slug, label_to_slugs, genre_terms):
    """Flat labels that identify another indexed artist, not a genre homonym."""
    others = set()
    for raw in article.get("l") or []:
        key = normalize_artist(raw)
        if key and key not in genre_terms:
            others.update(label_to_slugs.get(key, set()) - {slug})
    return others


def approved_historical_label(continuity, slug, article_url, raw):
    return raw in continuity.get("artists", {}).get(slug, {}).get(article_url, [])


def reviewed_corrections(content_index, taxonomy):
    known = {row["name"] for row in taxonomy["genres"]}
    corrections = load_review().get("evidenceBackedCorrections", {})
    by_key = {}
    for key, (slug, record) in unique_content_identities(content_index).items():
        row = corrections.get(slug)
        if not row:
            continue
        if normalize_artist(row["artist"]) != key or set(row["genres"]) - known or not row["evidence"]:
            raise ValueError(f"Invalid evidence-backed correction: {slug}")
        by_key[key] = row
    return by_key
