"""Conservative continuity for previously published event-level genres.

Reuse only the immediately preceding verified public row, never infer an
artist-wide genre from a single performance or override current evidence.
"""
from collections import Counter

from concert_calendar.genres import PUBLIC_GENRES, genre_coverage_breakdowns
from concert_calendar.production_export import event_to_data

METHOD = "prior_publication_genre"


def _same_bill(before, after):
    # The exported spelling, including accents, is significant. Allow case and
    # whitespace changes, but not aliases, punctuation changes or new artists.
    def name(value):
        return " ".join((value or "").casefold().split())

    return (
        all(name(before.get(key)) == name(after.get(key))
            for key in ("h", "v", "c", "et", "sn", "fn"))
        and before.get("d") == after.get("d")
        and bool(before.get("f")) == bool(after.get("f"))
        and all([name(n) for n in before.get(role, []) or []] ==
                [name(n) for n in after.get(role, []) or []]
                for role in ("ch", "o"))
        and before.get("st") == after.get("st")
    )


def retain_prior_genres(events, report, prior_rows, candidate_state):
    """Update event and candidate state together, without changing public IDs."""
    prior_rows = prior_rows or []
    counts = Counter(row.get("i") for row in prior_rows)
    prior = {row["i"]: row for row in prior_rows
             if row.get("i") and counts[row["i"]] == 1}
    assignments = []
    resolved = Counter()
    from concert_calendar.deduplication import normalize_artist_component
    from concert_calendar.genres import genre_lookup_artist_identity

    for event in events:
        # Only missing evidence is eligible, never unresolved/conflicting
        # taxonomy, fresh raw labels, or a festival's changed programme.
        if (event.genre_public or event.genres_public or event.genre
            or event.genre_evidence or event.festival_name):
            continue
        identifier = getattr(event, "_public_id", None)
        before = prior.get(identifier)
        if not before or before.get("f"):
            continue
        genres = before.get("x")
        if (not isinstance(genres, list) or not genres
            or any(not isinstance(g, str) or g not in PUBLIC_GENRES for g in genres)
            or len(set(genres)) != len(genres)):
            continue
        after = event_to_data(event)
        if not _same_bill(before, after):
            continue
        # Require a matching persistent record as well as an unchanged public
        # row. Never invent state or write outside the assigned event identity.
        state_key = getattr(event, "_state_identity", None)
        state_row = candidate_state.get("events", {}).get(state_key)
        if not state_row or state_row.get("public_id") != identifier:
            continue
        event.genre_public = genres[0]
        event.genres_public = list(genres)
        event.genre_method = METHOD
        event.genre_source = f"Immediately preceding verified public event {identifier}"
        state_row["genre"] = genres[0]
        key = normalize_artist_component(genre_lookup_artist_identity(event.headliner))
        resolved[key] += 1
        if len(assignments) < 100:
            assignments.append({"id": identifier, "artist": event.headliner,
                                "genres": genres})

    count = sum(resolved.values())
    if count:
        report["populated"] += count
        report["blank"] -= count
        report["blank_no_raw"] -= count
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
    report["genre_continuity"] = {"retained_events": count, "assignments": assignments}
    return report
