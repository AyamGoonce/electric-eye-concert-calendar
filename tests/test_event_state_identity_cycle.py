import unittest
from datetime import datetime, timedelta, timezone

from concert_calendar.event_state import (
    EventStateError,
    canonical_event_identity,
    reconcile_state,
)
from concert_calendar.models import ConcertEvent


def event():
    return ConcertEvent(
        date="2026-10-26",
        headliner="Example Artist",
        venue="Petit Bain",
        city="Paris",
        department="75",
    )


class HistoricalStateKeyReclaimTests(unittest.TestCase):
    def test_event_can_reclaim_exact_historical_key_when_base_cycles_back(self):
        now = datetime(2026, 9, 20, tzinfo=timezone.utc)

        original = event()
        previous = reconcile_state([original], None, now=now)

        stable_key = original._state_identity
        public_id = original._public_id
        first_seen = original.first_seen

        # Reproduce a legitimate historical state transition:
        # the stable state key remains A while a later representation
        # records a different canonical base B.
        alternate_base = "f" * 64
        self.assertNotEqual(stable_key, alternate_base)
        previous["events"][stable_key]["base_identity"] = alternate_base

        current = event()
        candidate = reconcile_state(
            [current],
            previous,
            now=now + timedelta(days=1),
        )

        self.assertEqual(stable_key, canonical_event_identity(current))
        self.assertEqual(stable_key, current._state_identity)
        self.assertEqual(public_id, current._public_id)
        self.assertEqual(first_seen, current.first_seen)
        self.assertEqual(
            stable_key,
            candidate["events"][stable_key]["base_identity"],
        )

    def test_historical_key_reclaim_does_not_allow_true_duplicate(self):
        now = datetime(2026, 9, 20, tzinfo=timezone.utc)

        original = event()
        previous = reconcile_state([original], None, now=now)

        stable_key = original._state_identity
        previous["events"][stable_key]["base_identity"] = "f" * 64

        with self.assertRaisesRegex(
            EventStateError,
            "Unresolved duplicate without a performance discriminator",
        ):
            reconcile_state(
                [event(), event()],
                previous,
                now=now + timedelta(days=1),
            )


class RetainedRoutePriorityTests(unittest.TestCase):
    def test_explicit_retained_lineage_wins_over_competing_alias(self):
        now = datetime(2026, 12, 13, tzinfo=timezone.utc)
        def row(name):
            return ConcertEvent(date="2027-03-03", headliner=name,
                                venue="Le Trianon", city="Paris", department="75")
        original = row("Cult of Luna")
        previous = reconcile_state([original], None, now=now)
        retained = row("Cult of Luna")
        retained._retained_predecessor_identities = [original._state_identity]
        competitor = row("BRUIT ≤")
        competitor.identity_aliases = ["Cult of Luna"]
        reconcile_state([competitor, retained], previous, now=now + timedelta(hours=3))
        self.assertEqual(retained._public_id, original._public_id)
        self.assertNotEqual(competitor._public_id, original._public_id)


if __name__ == "__main__":
    unittest.main()
