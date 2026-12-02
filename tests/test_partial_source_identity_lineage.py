"""A partial venue fallback must not reset a verified performance's public route."""
import unittest
from datetime import datetime, timedelta, timezone

from concert_calendar.deduplication import deduplicate_events, merge_events
from concert_calendar.event_state import reconcile_state
from concert_calendar.models import ConcertEvent
from concert_calendar.source_retention import (
    build_source_state, hydrate_failed_sources, validate_retained_identities,
)

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
VENUE = "La Maroquinerie"
DATE = "2027-04-11"


def concert(title, *, venue=VENUE, date=DATE, ticket="https://tickets.test/now"):
    return ConcertEvent(
        date=date, headliner=title, venue=venue, city="Paris",
        department="75", ticket_url=ticket, start_time="20:00",
        source_names=[VENUE],
    )


class PartialSourceIdentityLineageTests(unittest.TestCase):
    def previous(self):
        old = concert("Jack Kays and his band", ticket="https://tickets.test/old")
        old.openers = ["Former opener"]
        old_state = reconcile_state([old], None, now=NOW)
        previous_source = build_source_state(
            [old], [{"source_name": VENUE, "status": "ok"}],
            None, now=NOW, retained_snapshots={},
        )
        return old, old_state, previous_source

    def health(self):
        return [{
            "source_name": VENUE, "status": "partial", "load_path": "fallback",
            "fresh_event_count": 1,
        }]

    def test_title_variant_keeps_prior_id_and_first_seen(self):
        old, old_state, previous_source = self.previous()
        live = concert("Jack Kays")
        # These are reviewed aliases for the same date and physical venue.
        self.assertEqual(len(deduplicate_events([
            concert("Jack Kays"), concert("Jack Kays and his band"),
        ])), 1)
        restored, retained, _ = hydrate_failed_sources(
            previous_source, self.health(), [live], now=NOW + timedelta(hours=1),
        )
        self.assertEqual(restored, [])
        self.assertEqual(
            getattr(live, "_retained_predecessor_identities", []),
            [old._state_identity],
        )
        self.assertEqual(live.ticket_url, "https://tickets.test/now")
        self.assertIsNone(live.openers)
        candidate = reconcile_state([live], old_state, now=NOW + timedelta(hours=1))
        self.assertEqual(live._public_id, old._public_id)
        self.assertEqual(live.first_seen, old.first_seen)
        validate_retained_identities([live], candidate, retained)

    def test_other_artist_or_venue_cannot_claim_old_id(self):
        old, _, prior = self.previous()
        for live in (
            concert("Different Artist"),
            concert("Jack Kays", venue="Bataclan"),
            concert("Jack Kays", date="2027-04-12"),
        ):
            with self.subTest(live=(live.headliner, live.venue, live.date)):
                restored, _, _ = hydrate_failed_sources(
                    prior, self.health(), [live], now=NOW + timedelta(hours=1),
                )
                self.assertEqual(len(restored), 1)
                self.assertFalse(
                    getattr(live, "_retained_predecessor_identities", None),
                )

    def test_merge_carries_internal_lineage_without_stale_metadata(self):
        old, _, _ = self.previous()
        original = concert("Jack Kays")
        original._retained_predecessor_identities = [old._state_identity]
        alternate = concert("Jack Kays")
        merged = merge_events(alternate, original)
        self.assertEqual(
            merged._retained_predecessor_identities,
            [old._state_identity],
        )
        self.assertIsNone(merged.openers)


if __name__ == "__main__":
    unittest.main()
