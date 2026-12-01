"""Conservative cross-source schedule conflict quarantine.

Venue programmes and promoters can each carry stale dates. Never move a show
on the strength of matching day numbers alone. Quarantine only a multi-night
month-offset contradiction where the venue has separately booked those nights,
and keep a diagnostic for every suppressed record.
"""
from collections import defaultdict
from datetime import date

from concert_calendar.deduplication import normalize_headliner
from concert_calendar.venues import normalize_venue_key


def _venue_owned(event):
    venue = normalize_venue_key(event.venue)
    return any(normalize_venue_key(source) == venue
               for source in (event.source_names or []))


def quarantine_conflicting_series_dates(events):
    """Return (publishable, diagnostics) without changing source snapshots.

    Require at least two aligned day-of-month disagreements in different
    months, with unrelated official venue bills occupying every disputed
    venue night. A promoter's extra same-ticket night is also quarantined
    when contiguous to the corroborated sequence, since it is not present
    in the other source's two-night run. No generic single-date disagreement
    is automatically corrected or deleted.
    """
    by_bill = defaultdict(list)
    venue_bookings = defaultdict(list)
    for event in events:
        venue = normalize_venue_key(event.venue)
        by_bill[(venue, normalize_headliner(event.headliner))].append(event)
        if _venue_owned(event):
            venue_bookings[(venue, event.date[:10])].append(event)

    suppressed = {}
    diagnostics = []
    for (venue, bill), records in by_bill.items():
        venue_rows = [r for r in records if _venue_owned(r)]
        external_rows = [r for r in records if not _venue_owned(r)]
        if len(venue_rows) < 2 or len(external_rows) < 2:
            continue

        by_month_venue = defaultdict(list)
        by_month_external = defaultdict(list)
        for row in venue_rows:
            by_month_venue[row.date[:7]].append(row)
        for row in external_rows:
            by_month_external[row.date[:7]].append(row)

        for month_v, wrong_rows in by_month_venue.items():
            for month_e, ext_rows in by_month_external.items():
                if month_v == month_e or month_v[:4] != month_e[:4]:
                    continue
                ext_by_day = {int(r.date[8:10]): r for r in ext_rows}
                aligned = [(r, ext_by_day.get(int(r.date[8:10])))
                           for r in wrong_rows]
                aligned = [(v, e) for v, e in aligned if e is not None]
                if len({v.date for v, _ in aligned}) < 2:
                    continue

                # The venue cannot simultaneously sell unrelated full bills
                # on each affected night. This is stronger than an absence
                # of a matching concert on the promoter's calendar.
                conflicting = all(
                    any(normalize_headliner(other.headliner) != bill
                        for other in venue_bookings[(venue, v.date[:10])])
                    for v, _ in aligned
                )
                if not conflicting:
                    continue
                if len(aligned) != len(wrong_rows):
                    continue

                matched_external = {id(e) for _, e in aligned}
                for v, e in aligned:
                    suppressed[id(v)] = v
                    diagnostics.append({
                        "kind": "conflicting_venue_schedule_date",
                        "venue": v.venue, "headliner": v.headliner,
                        "excluded_date": v.date,
                        "alternative_source_date": e.date,
                        "sources": v.source_names or [],
                    })

                # A shared ticket product is often repeated on every row of
                # an event series. Do not treat an unsupported adjoining date
                # as another performance in this particular contradictory
                # series; independent URLs and non-adjacent dates stay intact.
                matched_urls = {
                    e.ticket_url for _, e in aligned if e.ticket_url
                }
                matched_days = {
                    date.fromisoformat(e.date[:10]) for _, e in aligned
                }
                for extra in ext_rows:
                    if id(extra) in matched_external or not extra.ticket_url:
                        continue
                    if extra.ticket_url not in matched_urls:
                        continue
                    extra_day = date.fromisoformat(extra.date[:10])
                    if min(abs((extra_day - day).days)
                           for day in matched_days) != 1:
                        continue
                    suppressed[id(extra)] = extra
                    diagnostics.append({
                        "kind": "unconfirmed_shared_ticket_series_date",
                        "venue": extra.venue, "headliner": extra.headliner,
                        "excluded_date": extra.date,
                        "alternative_source_date": None,
                        "sources": extra.source_names or [],
                    })

    return [r for r in events if id(r) not in suppressed], diagnostics
