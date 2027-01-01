"""Conservative exact-event reviewed genre evidence; no global name inference."""
from collections import Counter
import json
from pathlib import Path
from urllib.parse import urlparse

from concert_calendar.genres import (
    PUBLIC_GENRES, genre_coverage_breakdowns, genre_lookup_artist_identity,
    load_reviewed_mappings, mapping_for_artist, map_raw_genres,
)
from concert_calendar.deduplication import normalize_artist_component
from concert_calendar.production_export import event_to_data

METHOD = "reviewed_event_bill"
DATA_PATH = Path(__file__).with_name("genre_reviewed_bills.json")
BILL_KEYS = ("i", "d", "h", "v", "c", "st", "et", "sn", "ch", "o")


def _name(value):
    return " ".join((value or "").casefold().split())


def bill_signature(row):
    return tuple(
        tuple(_name(v) for v in (row.get(key) or [])) if key in ("ch", "o")
        else row.get(key) if key in ("i", "d", "st")
        else _name(row.get(key))
        for key in BILL_KEYS
    )


def roster(row):
    return list(dict.fromkeys(_name(n) for n in
        [row.get("h"), *(row.get("ch") or []), *(row.get("o") or [])]
        if _name(n)))


def _url(value):
    parsed = urlparse(value or "")
    return parsed.scheme == "https" and bool(parsed.netloc)


def _valid_genres(values):
    return (isinstance(values, list) and bool(values)
            and all(isinstance(v, str) and v in PUBLIC_GENRES for v in values)
            and len(set(values)) == len(values))


def _validate_artist(artist, *, component=False):
    if not isinstance(artist, dict):
        raise ValueError("Malformed reviewed bill artist")
    name = _name(artist.get("artist"))
    evidence = artist.get("evidence", [])
    scope = artist.get("scope", "artist")
    if (not name or not artist.get("identity")
        or artist.get("confidence") != "high"
        or scope not in ("artist", "event_programme", "composite_billing")
        or not _valid_genres(artist.get("genres"))
        or not isinstance(evidence, list) or not evidence
        or any(not isinstance(e, dict) or not _url(e.get("url"))
               or not e.get("type") or not e.get("fact") for e in evidence)):
        raise ValueError("Malformed reviewed bill artist")
    members = artist.get("components", [])
    if scope == "composite_billing":
        if component or not isinstance(members, list) or len(members) < 2:
            raise ValueError("Malformed reviewed composite billing")
        for member in members:
            _validate_artist(member, component=True)
        if (len({_name(m["artist"]) for m in members}) != len(members)
            or set(artist["genres"]) != {g for m in members for g in m["genres"]}):
            raise ValueError("Composite genres must derive from verified distinct members")
    elif members or (component and scope != "artist"):
        raise ValueError("Unexpected component or programme scope")
    return name


def _raw_signature(genre, evidence):
    if not isinstance(genre, str) or not genre or not isinstance(evidence, list) or not evidence:
        return None
    if any(not isinstance(x, dict) or not x.get("raw") or not x.get("source") for x in evidence):
        return None
    return (genre, tuple(sorted(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in evidence)))


def _mapped_conflict(evidence):
    if any(x.get("classification") == "official_multi_select_taxonomy"
           or x.get("source") == "La Seine Musicale" for x in evidence):
        return set()
    sets = [set(map_raw_genres(x["raw"])) for x in evidence]
    if not sets or not all(sets):
        return set()
    mapped = set().union(*sets)
    return mapped if len(mapped) > 1 and mapped not in sets else set()


def _validate_reconciliation(entry, artists):
    raw = entry.get("reconcile_raw")
    if raw is None:
        return
    if not isinstance(raw, dict) or not raw.get("reason") or len(artists) != 1:
        raise ValueError("Malformed reviewed raw conflict")
    evidence = raw.get("evidence")
    if not _raw_signature(raw.get("genre"), evidence):
        raise ValueError("Invalid reviewed raw evidence")
    only = next(iter(artists.values()))
    if only.get("scope", "artist") != "artist" or set(only["genres"]) != _mapped_conflict(evidence):
        raise ValueError("Reviewed raw conflict must be explained exactly by verified artist genres")


def load_reviewed_bills(path=None):
    """Fail closed on malformed or duplicate evidence instead of guessing."""
    path = path or DATA_PATH
    if not path.exists():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("version") != 1 or not isinstance(doc.get("events"), list):
        raise ValueError("Invalid reviewed event bill format")
    result = {}
    for entry in doc["events"]:
        bill = entry.get("bill", {})
        artists = entry.get("artists", [])
        if (not all(isinstance(bill.get(k), str) and bill[k]
                    for k in ("i", "d", "h", "v", "c"))
            or bill.get("f") or not _url(entry.get("event_source"))
            or not entry.get("review_date") or bill["i"] in result
            or not isinstance(artists, list)):
            raise ValueError("Malformed/duplicate reviewed event bill")
        reviewed = {}
        for artist in artists:
            name = _validate_artist(artist)
            if name in reviewed:
                raise ValueError("Duplicate reviewed bill artist")
            reviewed[name] = artist
        if set(reviewed) != set(roster(bill)):
            raise ValueError("Reviewed artist evidence does not cover the full bill")
        _validate_reconciliation(entry, reviewed)
        result[bill["i"]] = (entry, reviewed)
    return result


def reviewed_genres_for_row(row, records, mappings, raw_event=None):
    """Public preview and production share exact identity and evidence guards."""
    if row.get("x") or row.get("f"):
        return []
    found = records.get(row.get("i"))
    if not found:
        return []
    entry, artists = found
    if bill_signature(row) != bill_signature(entry["bill"]):
        return []
    raw = entry.get("reconcile_raw")
    if raw is not None:
        if not raw_event or _raw_signature(raw_event.get("genre"), raw_event.get("genre_evidence")) != _raw_signature(raw["genre"],raw["evidence"]):
            return []
        if any(mapping_for_artist(a["artist"], mappings) for a in artists.values()):
            return []
    elif raw_event and (raw_event.get("genre") or raw_event.get("genre_evidence")):
        return []
    genres = []
    for name in roster(row):
        artist = artists[name]
        for member in [artist, *artist.get("components", [])]:
            old = mapping_for_artist(member["artist"], mappings)
            if old and set(member["genres"]) != {old["genre"], *old.get("secondary_genres", [])}:
                return []
        for g in artist["genres"]:
            if g not in genres:
                genres.append(g)
    return genres


def enrich_from_reviewed_bills(events, report, candidate_state, path=None):
    """Fill still unclassified exact events after source/manual/continuity stages."""
    records = load_reviewed_bills(path)
    mappings = load_reviewed_mappings()
    resolved = Counter()
    resolved_conflicts = Counter()
    assignments = []
    for event in events:
        if event.genre_public or event.genres_public or event.festival_name:
            continue
        identifier = getattr(event, "_public_id", None)
        state_row = candidate_state.get("events", {}).get(getattr(event, "_state_identity", None))
        if not state_row or state_row.get("public_id") != identifier:
            continue
        genres = reviewed_genres_for_row(
            event_to_data(event), records, mappings,
            raw_event={"genre":event.genre,"genre_evidence":event.genre_evidence},
        )
        if not genres:
            continue
        raw_reconciled = bool(records[identifier][0].get("reconcile_raw"))
        if raw_reconciled:
            resolved_conflicts[(event.headliner,event.date[:10],tuple(sorted(genres)))] += 1
        event.genre_public = genres[0]
        event.genres_public = list(genres)
        event.genre_method = METHOD
        event.genre_source = f"Reviewed exact event bill: {records[identifier][0]['event_source']}"
        state_row["genre"] = genres[0]
        resolved[normalize_artist_component(genre_lookup_artist_identity(event.headliner))] += 1
        if len(assignments) < 100:
            assignments.append({"id": identifier, "artist": event.headliner, "genres": genres,
                                "raw_conflict_reconciled": raw_reconciled})
    count = sum(resolved.values())
    if count:
        report["populated"] += count
        report["blank"] -= count
        conflicts = sum(resolved_conflicts.values())
        report["blank_no_raw"] -= count - conflicts
        if conflicts:
            report["conflict_count"] -= conflicts
            retained = []
            for conflict in report.get("conflicts", []):
                key = (conflict["event"],conflict["date"][:10],tuple(sorted(conflict["genres"])))
                if resolved_conflicts[key]:
                    resolved_conflicts[key] -= 1
                else:
                    retained.append(conflict)
            report["conflicts"] = retained
        report["coverage_percentage"] = round(100 * report["populated"] / report["total"], 2)
        report["unresolved_artists"] = [
            {**row, "affected_events": row["affected_events"] -
             resolved[normalize_artist_component(genre_lookup_artist_identity(row["artist"]))]}
            for row in report.get("unresolved_artists", [])
            if row["affected_events"] >
            resolved[normalize_artist_component(genre_lookup_artist_identity(row["artist"]))]
        ]
        report.update(genre_coverage_breakdowns(events))
    report[METHOD] = count
    report["genre_reviewed_bills"] = {"resolved_events": count, "assignments": assignments}
    return report
