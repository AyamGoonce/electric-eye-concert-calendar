"""Supersonic Club's priority-pass inventory is not admission inventory."""
from copy import deepcopy
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from concert_calendar.admission_policy import apply_supersonic_admission_policy
from concert_calendar.deduplication import merge_events
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data


def club(**changes):
    values = dict(
        date="2027-01-18", headliner="Blou Feet",
        venue="Supersonic", city="Paris", department="75",
        source_names=["Supersonic"],
        ticket_url="https://supersonic-club.fr/evenement/blou-feet-outcycle/",
        raw_title="Blou Feet + Outcycle + Dora Surleau",
        start_time="19:00", sold_out=True, ticket_status="sold_out",
    )
    values.update(changes)
    return ConcertEvent(**values)


class SupersonicAdmissionTests(unittest.TestCase):
    def test_examples_are_free_even_when_priority_passes_gone(self):
        for artist, date in (
            ("Sunday Tribute - David Bowie", "2027-01-10"),
            ("Sunday Tribute - Classic Hard Rock", "2027-01-17"),
            ("Blou Feet", "2027-01-18"),
        ):
            with self.subTest(artist=artist):
                event = club(headliner=artist, raw_title=artist, date=date)
                original = deepcopy(event)
                diagnostic = apply_supersonic_admission_policy(event)
                assert diagnostic is not None
                self.assertEqual(diagnostic["kind"], "priority_pass_exhaustion_not_admission")
                self.assertEqual(event.ticket_status, "free")
                self.assertFalse(event.sold_out)
                payload = event_to_data(event)
                self.assertEqual(payload["ts"], "free")
                self.assertFalse(payload["so"])
                original.ticket_status, original.sold_out = "free", False
                self.assertEqual(event, original)
                self.assertIsNone(apply_supersonic_admission_policy(event))

    def test_ordinary_available_priority_pass_or_no_ticket_status(self):
        for state in ("tickets", "not_on_sale", None):
            event = club(ticket_status=state, sold_out=False, start_time=None)
            self.assertIsNotNone(apply_supersonic_admission_policy(event))
            self.assertEqual(event.ticket_status, "free")

    def test_after_merging_dice_sold_out_preserves_free_admission(self):
        official = club(sold_out=False, ticket_status=None)
        ticket = club(source_names=["DICE"],
                      ticket_url="https://dice.fm/event/example",
                      sold_out=True, ticket_status="sold_out")
        merged = merge_events(official, ticket)
        self.assertTrue(merged.sold_out)
        apply_supersonic_admission_policy(merged)
        self.assertFalse(merged.sold_out)
        self.assertEqual(merged.ticket_status, "free")
        self.assertEqual(merged.ticket_url, official.ticket_url)

    def test_pipeline_corrects_fresh_and_retained_records(self):
        from concert_calendar.sources import load_events_with_report
        from concert_calendar.event_state import reconcile_state
        from concert_calendar.source_retention import build_source_state

        now = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
        old = club()
        reconcile_state([old], None, now=now)
        prior = build_source_state(
            [old], [{"source_name": "Supersonic", "status": "ok"}], None,
            now=now, retained_snapshots={},
        )
        for retained in (False, True):
            with self.subTest(retained=retained):
                load = Mock(side_effect=RuntimeError("source offline")) if retained else (
                    Mock(return_value=[club()])
                )
                scraper = SimpleNamespace(SOURCE_NAME="Supersonic",
                                          __name__="supersonic", load_events=load)
                with patch("concert_calendar.sources.discover_scrapers_with_issues",
                           return_value=([scraper], {})), patch(
                               "concert_calendar.sources.corroborate_events", return_value=[]
                           ), patch(
                               "concert_calendar.sources.enrich_event_genres", return_value={}
                           ):
                    events, report = load_events_with_report(
                        scraper_attempts=1, retry_delay_seconds=0,
                        prior_source_state=prior if retained else None, now=now,
                    )
                self.assertEqual(len(events), 1)
                self.assertEqual(event_to_data(events[0])["ts"], "free")
                self.assertFalse(events[0].sold_out)
                self.assertTrue(any(
                    item.get("kind") == "priority_pass_exhaustion_not_admission"
                    for item in report.source_diagnostics
                ))

    def test_paid_or_ambiguous_formats_unchanged(self):
        for fields in (
            {"venue": "Supersonic Records"},
            {"venue": "Supersonic Club", "city": "Lyon"},
            {"venue": "Other Venue"},
            {"festival_name": "A festival"},
            {"raw_title": "TGBB Fest: A Band"},
            {"series_name": "Block Party"},
            {"ticket_url": "https://supersonic-club.fr/evenement/la-buche-a-band/"},
            {"raw_title": "Nuit Pop Rock"},
            {"start_time": "23:00"},
            {"start_time": "02:00"},
            {"source_names": ["DICE"]},
            {"ticket_url": "https://dice.fm/event/example"},
            {"ticket_url": "https://supersonic-club.fr.example.org/evenement/fake/"},
            {"ticket_status": "postponed"},
            {"ticket_status": "cancelled"},
        ):
            with self.subTest(fields=fields):
                event = club(**fields)
                original = deepcopy(event)
                self.assertIsNone(apply_supersonic_admission_policy(event))
                self.assertEqual(event, original)

    def test_artist_name_with_night_not_a_night_format(self):
        event = club(headliner="Night Nail", raw_title="Night Nail", sold_out=False)
        self.assertIsNotNone(apply_supersonic_admission_policy(event))
        self.assertEqual(event.ticket_status, "free")


if __name__ == "__main__":
    unittest.main()
