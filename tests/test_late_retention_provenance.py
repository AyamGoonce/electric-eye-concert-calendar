"""Late-stage provenance safety regressions for independently covered events."""

import unittest
from copy import deepcopy

from concert_calendar.event_state import canonical_event_identity
from concert_calendar.models import ConcertEvent
from concert_calendar.deduplication import deduplicate_events
from concert_calendar.sources import (
    reconcile_late_retention_collisions,
)
from concert_calendar.source_retention import SourceStateError


def concert(artist, source, venue="Le Zénith Paris – La Villette",
            date="2027-03-17", **fields):
    return ConcertEvent(
        date=date, headliner=artist, venue=venue,
        city="Paris", department="75", source_names=[source],
        **fields,
    )


class LateRetentionProvenanceTests(unittest.TestCase):
    def test_waxx_three_source_merge_rebuilt_without_alias_stale_metadata(self):
        fresh_aeg = concert(
            "Waxx", "AEG Presents France",
            ticket_url="https://aeg.example/waxx",
            genre="Rock",
        )
        fresh_venue = concert(
            "Waxx", "Le Zénith Paris – La Villette",
            image_url="https://images.example/new.jpg",
        )
        stale_alias = concert(
            "Waxx", "Alias Production",
            ticket_url="https://alias.example/stale",
            openers=["Old and incorrect support"],
        )
        unrelated = concert(
            "Another Act", "Alias Production", date="2027-04-04",
        )
        records = [fresh_aeg, fresh_venue, stale_alias, unrelated]
        before = deepcopy(records)
        canonical_fresh = deduplicate_events(
            [deepcopy(fresh_aeg), deepcopy(fresh_venue)]
        )
        merged = deduplicate_events([deepcopy(row) for row in records])
        self.assertTrue(any(
            "Alias Production" in (x.source_names or [])
            and "AEG Presents France" in (x.source_names or [])
            for x in merged
        ))
        health = [
            {"source_name": "AEG Presents France", "status": "ok"},
            {"source_name": "Le Zénith Paris – La Villette", "status": "ok"},
            {"source_name": "Alias Production", "status": "failed",
             "fallback_event_count": 2, "fallback_suppressed_count": 0},
        ]
        fixed, dropped, diagnostics = reconcile_late_retention_collisions(
            records, merged, [stale_alias, unrelated],
            canonical_fresh, health,
        )
        self.assertEqual(records, before)
        self.assertEqual([stale_alias], dropped)
        self.assertEqual(2, len(fixed))
        waxx = next(x for x in fixed if x.headliner == "Waxx")
        self.assertEqual(
            {"AEG Presents France", "Le Zénith Paris – La Villette"},
            set(waxx.source_names),
        )
        self.assertNotEqual(waxx.ticket_url, stale_alias.ticket_url)
        self.assertNotIn("Old and incorrect support", waxx.openers or [])
        self.assertIn("Another Act", [x.headliner for x in fixed])
        self.assertEqual(1, health[-1]["fallback_suppressed_count"])
        self.assertEqual(1, health[-1]["fallback_event_count"])

    def test_stale_waxx_removed_even_when_preliminary_fresh_evidence_is_not_unique(self):
        # The preliminary pass is advisory. Only the complete fresh rebuild
        # can authorize suppression, after verifying the same venue/date,
        # exact artist identity and current source provenance.
        live = concert(
            "Waxx", "Le Zénith Paris – La Villette",
            ticket_url="https://le-zenith.com/shows/Waxx-22354",
        )
        stale = concert(
            "Waxx", "Alias Production",
            ticket_url="https://alias.example/old-url",
        )
        combined = deduplicate_events([deepcopy(live), deepcopy(stale)])
        health = [
            {"source_name": "Le Zénith Paris – La Villette", "status": "ok"},
            {"source_name": "Alias Production", "status": "failed",
             "fallback_event_count": 1, "fallback_suppressed_count": 0},
        ]
        fixed, dropped, _ = reconcile_late_retention_collisions(
            [live, stale], combined, [stale], [], health,
        )
        self.assertEqual([stale], dropped)
        self.assertEqual(1, len(fixed))
        self.assertEqual(["Le Zénith Paris – La Villette"], fixed[0].source_names)
        self.assertEqual("https://le-zenith.com/shows/Waxx-22354", fixed[0].ticket_url)
        self.assertEqual(1, health[1]["fallback_suppressed_count"])

    def test_no_suppression_when_original_current_source_disappears(self):
        live = concert("Waxx", "AEG Presents France")
        stale = concert("Waxx", "Alias Production")
        merged = concert("Waxx", "Le Zénith Paris – La Villette")
        merged.source_names = ["Alias Production", "Le Zénith Paris – La Villette"]
        health = [
            {"source_name": "Le Zénith Paris – La Villette", "status": "ok"},
            {"source_name": "AEG Presents France", "status": "ok"},
            {"source_name": "Alias Production", "status": "failed"},
        ]
        with self.assertRaises(SourceStateError):
            reconcile_late_retention_collisions(
                [live, stale], [merged], [stale], [], health,
            )

    def test_no_mixed_provenance_no_change(self):
        row = concert("Waxx", "AEG Presents France")
        health = [{"source_name": "AEG Presents France", "status": "ok"}]
        result, dropped, diagnostics = reconcile_late_retention_collisions(
            [row], [row], [], [row], health,
        )
        self.assertEqual([row], result)
        self.assertEqual([], dropped)
        self.assertIsNone(diagnostics)

    def test_reject_ambiguous_stale_inputs(self):
        live = concert("Waxx", "AEG Presents France")
        stale_one = concert("Waxx", "Alias Production")
        stale_two = concert("Waxx", "Alias Production",
                            ticket_url="https://other.example/show")
        merged = concert("Waxx", "AEG Presents France")
        merged.source_names = ["Alias Production", "AEG Presents France"]
        health = [
            {"source_name": "AEG Presents France", "status": "ok"},
            {"source_name": "Alias Production", "status": "failed"},
        ]
        with self.assertRaises(SourceStateError):
            reconcile_late_retention_collisions(
                [live, stale_one, stale_two], [merged],
                [stale_one, stale_two], [live], health,
            )

    def test_reject_no_independent_fresh_identity(self):
        live = concert("Different Act", "AEG Presents France")
        stale = concert("Waxx", "Alias Production")
        merged = concert("Waxx", "Alias Production")
        merged.source_names = ["Alias Production", "AEG Presents France"]
        health = [
            {"source_name": "AEG Presents France", "status": "ok"},
            {"source_name": "Alias Production", "status": "failed"},
        ]
        with self.assertRaises(SourceStateError):
            reconcile_late_retention_collisions(
                [live, stale], [merged], [stale], [live], health,
            )

    def test_venue_and_date_mismatch_never_suppressed(self):
        live = concert("Waxx", "AEG Presents France")
        stale = concert(
            "Waxx", "Alias Production", date="2027-03-18",
        )
        mixed = concert("Waxx", "AEG Presents France")
        mixed.source_names = ["Alias Production", "AEG Presents France"]
        with self.assertRaises(SourceStateError):
            reconcile_late_retention_collisions(
                [live, stale], [mixed], [stale], [live],
                [{"source_name": "Alias Production", "status": "failed"},
                 {"source_name": "AEG Presents France", "status": "ok"}],
            )


if __name__ == "__main__":
    unittest.main()
