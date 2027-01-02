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
    data = load_review()
    by_slug = {slug: {**row, "keep": list(row["keep"]), "remove": list(row["remove"])}
               for slug, row in data["artists"].items()}
    for slug, row in data.get("stage2", {}).get("artists", {}).items():
        target = by_slug.setdefault(slug, {"artist": row["artist"], "keep": [], "remove": []})
        if normalize_artist(target["artist"]) != normalize_artist(row["artist"]):
            raise ValueError(f"Stage 2 identity conflicts with prior owner review: {slug}")
        for action in ("keep", "remove"):
            target[action] = sorted(set(target[action]) | set(row[action]))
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
    data = load_review()
    corrections = data.get("evidenceBackedCorrections", {})
    stage2 = data.get("stage2", {}).get("evidenceBackedCorrections", {})
    by_key = {}
    for key, (slug, record) in unique_content_identities(content_index).items():
        row = corrections.get(slug)
        additional = stage2.get(slug)
        # Bind newly reviewed facts to surviving editorial subject evidence, not
        # merely identical spelling or a recycled canonical slug.
        if additional and set(additional.get("articleUrls", [])) & set((record.get("identity") or {}).get("articleUrls", [])):
            if row:
                if normalize_artist(row["artist"]) != normalize_artist(additional["artist"]):
                    raise ValueError(f"Stage 2 evidence identity conflict: {slug}")
                row = {**row, **additional,
                       "genres": sorted(set(row["genres"]) | set(additional["genres"])),
                       "evidence": list(dict.fromkeys(row["evidence"] + additional["evidence"])),
                       "note": row.get("note", "") + " " + additional.get("note", "")}
            else:
                row = additional
        if not row:
            continue
        if normalize_artist(row["artist"]) != key or set(row["genres"]) - known or not row["evidence"]:
            raise ValueError(f"Invalid evidence-backed correction: {slug}")
        by_key[key] = row
    return by_key

def principal_bill_matches(slug, record, article, associated_slugs, other_labels, registry):
    """Match an explicitly reviewed principal billing, not a title substring.

    Only concert reviews, the complete billing before @, the canonical identity,
    and an approved set of other credited identities qualify. The caller must
    additionally require independent repeated article evidence for each genre.
    """
    rule = registry.get(slug)
    if not rule or normalize_artist(rule["artist"]) != normalize_artist(record.get("n") or ""):
        return False
    if article.get("y") != "concert_review" or " @ " not in (article.get("t") or ""):
        return False
    billing = normalize_artist(article["t"].split(" @ ", 1)[0])
    if billing not in {normalize_artist(name) for name in rule["billings"]}:
        return False
    if slug not in associated_slugs or len(associated_slugs) < 2:
        return False
    approved = set(rule["companions"])
    return (associated_slugs - {slug}) <= approved and other_labels <= approved
