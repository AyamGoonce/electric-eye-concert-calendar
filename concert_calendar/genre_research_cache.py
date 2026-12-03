"""Offline, additive genre enrichment from independently researched identities.

Provider caches are optional and untrusted input. Never perform network requests
here, overwrite primary evidence, or modify the reviewed mapping dictionary.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re

from concert_calendar.deduplication import normalize_artist_component
from concert_calendar.genre_editorial import _safe_standalone_name
from concert_calendar.genres import (
    PUBLIC_GENRES, genre_coverage_breakdowns, genre_lookup_artist_identity,
    load_reviewed_mappings, mapping_for_artist,
)

CACHE_DIR = Path("output/independent-genre-cache")
PROVIDERS = ("musicbrainz", "apple", "wikidata")
METHOD = "external_corroborated_identity"


def _identity(name):
    return normalize_artist_component(genre_lookup_artist_identity(name or ""))


def _read_cache(path):
    try:
        if path.stat().st_size > 20_000_000:
            return {}
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def _provider_id(provider, record, identity):
    if provider == "musicbrainz":
        value = record.get("musicbrainz_id")
        if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value):
            return value
    elif provider == "wikidata":
        value = record.get("wikidata_id")
        if isinstance(value, str) and re.fullmatch(r"Q[1-9]\d*", value) and _identity(record.get("label")) == identity:
            return value
    elif provider == "apple":
        evidence = record.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            return None
        ids = set()
        for item in evidence:
            if not isinstance(item, dict) or _identity(item.get("artistName")) != identity:
                return None
            value = item.get("artistId")
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                return None
            ids.add(value)
        if len(ids) == 1:
            return str(next(iter(ids)))
    return None


def load_corroborated_cache(cache_dir=CACHE_DIR, *, diagnostics=None):
    rejected = Counter()
    caches = {provider: _read_cache(Path(cache_dir) / f"{provider}.json")
              for provider in PROVIDERS}
    identities = set().union(*(cache.keys() for cache in caches.values()))
    accepted = {}
    for identity in identities:
        # Distinctive, exact names only. Short/common single words need
        # stronger identity linkage than independent genre agreement.
        if not isinstance(identity, str) or not _safe_standalone_name(identity):
            rejected['unsafe_identity'] += 1
            continue
        if len(identity) < 6 or len(identity.split()) < 2:
            rejected['insufficient_name_distinctiveness'] += 1
            continue
        records = {p: cache.get(identity) for p, cache in caches.items()}
        votes = {}
        conflict = False
        for provider, record in records.items():
            if record is None:
                continue
            if not isinstance(record, dict):
                conflict = True
                break
            name = record.get("artist")
            if not isinstance(name, str) or _identity(name) != identity:
                conflict = True
                break
            status = record.get("status")
            if status in {"ambiguous", "ambiguous_identity"}:
                conflict = True
                break
            if status != "resolved":
                continue
            genre = record.get("genre")
            if not isinstance(genre, str) or genre not in PUBLIC_GENRES:
                conflict = True
                break
            provider_id = _provider_id(provider, record, identity)
            if not provider_id:
                conflict = True
                break
            votes[provider] = {"genre": genre, "id": provider_id}
        if conflict:
            rejected['invalid_or_ambiguous_evidence'] += 1
            continue
        if len(votes) < 2:
            rejected['insufficient_provider_votes'] += 1
            continue
        if len({v['genre'] for v in votes.values()}) != 1:
            rejected['provider_genre_disagreement'] += 1
            continue
        accepted[identity] = {"genre": next(iter(votes.values()))["genre"],
                              "providers": votes}
    if diagnostics is not None:
        diagnostics.update(candidate_identities=len(identities),
                           provider_records={p: len(c) for p, c in caches.items()},
                           rejected_identities=dict(sorted(rejected.items())))
    return accepted


def enrich_from_research_cache(events, report, cache_dir=CACHE_DIR):
    """Fill only genuine no-evidence standalone rows; keep audit accounting exact."""
    diagnostics = {}
    records = load_corroborated_cache(cache_dir, diagnostics=diagnostics)
    event_rejections = Counter()
    reviewed = load_reviewed_mappings() if records else None
    assignments = []
    counts = Counter()
    for event in events:
        key = _identity(event.headliner)
        record = records.get(key)
        if not record:
            continue
        if event.genre_public or event.genre or event.genre_evidence:
            event_rejections['existing_genre_evidence'] += 1
            continue
        if event.festival_name or event.co_headliners or event.openers:
            event_rejections['multiartist_or_festival'] += 1
            continue
        if not _safe_standalone_name(event.headliner):
            event_rejections['unsafe_headliner'] += 1
            continue
        if event.event_title and _identity(event.event_title) != key:
            event_rejections['different_event_title'] += 1
            continue
        if mapping_for_artist(event.headliner, reviewed):
            event_rejections['reviewed_mapping'] += 1
            continue
        event.genre_public = record["genre"]
        event.genre_method = METHOD
        event.genre_source = "Independent cached evidence: " + ", ".join(
            f"{p}:{v['id']}" for p, v in sorted(record["providers"].items()))
        counts[key] += 1
        if len(assignments) < 100:
            assignments.append({"artist": event.headliner, "date": event.date,
                                "genre": record["genre"], "providers": record["providers"]})
    count = sum(counts.values())
    if count:
        report["populated"] += count
        report["blank"] -= count
        report["blank_no_raw"] -= count
        report["coverage_percentage"] = round(100 * report["populated"] / report["total"], 2)
        report["unresolved_artists"] = [
            {**row, "affected_events": row["affected_events"] - counts[_identity(row["artist"])]}
            for row in report.get("unresolved_artists", [])
            if row["affected_events"] > counts[_identity(row["artist"])]
        ]
        report.update(genre_coverage_breakdowns(events))
    report[METHOD] = count
    report["external_research_cache"] = {
        **diagnostics,
        "eligible_identities": len(records), "assigned_events": count,
        "matched_event_rejections": dict(sorted(event_rejections.items())),
        "assignments": assignments,
        "policy": "exact distinctive multiword identity; two agreeing provider IDs; no ambiguity or existing evidence",
    }
    return report
