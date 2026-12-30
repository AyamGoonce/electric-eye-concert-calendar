"""Reviewed admission policies where ticket inventory is not venue admission."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import unquote, urlparse

from concert_calendar.models import ConcertEvent
from concert_calendar.venues import normalize_venue_key

# Venue FAQ (reviewed 2026-12-30): Club concerts are free; DICE's
# limited inventory is for priority entry only. Late nights and festivals
# can be paid. Records is a separate, paid room.
SUPERSONIC_POLICY_URL = "https://supersonic-club.fr/infos-pratiques/"
_FESTIVAL_MARKER = re.compile(
    r"\b(?:fest(?:ival)?s?|la buche|block party|restons serieux|"
    r"they[' ]?re gonna be big|tgbb)\b"
)
_NIGHT_FORMAT = re.compile(r"\b(?:nuit|club night|nightclub|soiree club)\b")


def _match_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[-_\s]+", " ", value.casefold()).strip()


def apply_supersonic_admission_policy(event: ConcertEvent) -> dict | None:
    """Correct ordinary official Club concerts after all source merges.

    Keep event identity, ticket link and other metadata. Ambiguous formats
    are left alone, as are the paid Records venue and cancellation statuses.
    The returned record is diagnostic, not another public ticket status.
    """
    if (
        normalize_venue_key(event.venue) not in {"supersonic", "supersonic club"}
        or normalize_venue_key(event.city) != "paris"
        or "Supersonic" not in (event.source_names or [])
        or event.ticket_status in {"cancelled", "postponed"}
    ):
        return None

    listing = urlparse(event.ticket_url or "")
    if (
        listing.scheme not in {"http", "https"}
        or listing.hostname not in {"supersonic-club.fr", "www.supersonic-club.fr"}
        or not listing.path.startswith("/evenement/")
    ):
        return None

    # Festival passes and night formats may be paid. Use all available
    # context, including known named festival brands (from /festivals/).
    context = _match_text(" ".join(filter(None, [
        event.raw_title, event.headliner, event.event_title, event.series_name,
        event.category, event.event_type, *(event.tags or []),
        unquote(listing.path),
    ])))
    if event.festival_name or _FESTIVAL_MARKER.search(context) or _NIGHT_FORMAT.search(context):
        return None
    clock = re.fullmatch(r"([01]?\d|2[0-3])[:h][0-5]\d", event.start_time or "")
    if clock and (int(clock[1]) >= 23 or int(clock[1]) < 6):
        return None

    if event.ticket_status == "free" and not event.sold_out:
        return None
    previous_status = event.ticket_status
    priority_pass_exhaustion = event.sold_out or previous_status == "sold_out"
    event.ticket_status = "free"
    event.sold_out = False
    return {
        "source_name": "Supersonic",
        "kind": "priority_pass_exhaustion_not_admission" if priority_pass_exhaustion
                else "free_club_admission",
        "date": event.date[:10],
        "headliner": event.headliner,
        "previous_status": previous_status,
        "ticket_status": event.ticket_status,
        "source_url": SUPERSONIC_POLICY_URL,
        "listing_url": event.ticket_url,
    }
