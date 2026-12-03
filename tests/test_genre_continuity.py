import unittest

from concert_calendar.genre_continuity import retain_prior_genres, METHOD
from concert_calendar.genre_release_audit import genre_release_audit
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data


class GenreContinuityTests(unittest.TestCase):
    def setup_event(self, **kwargs):
        event = ConcertEvent("2028-01-01", "Example Artist", "Venue", "Paris", "75", **kwargs)
        event._public_id = "1234567890abcdef"
        event._state_identity = "a" * 64
        before = event_to_data(event)
        before["x"] = ["Pop", "Electronic"]
        report = {"total": 1, "populated": 0, "blank": 1, "blank_no_raw": 1}
        state = {"events": {event._state_identity: {"public_id": event._public_id, "genre": ""}}}
        return event, before, report, state

    def test_exact_event_retains_multiple_genres_and_state(self):
        event, before, report, state = self.setup_event()
        retain_prior_genres([event], report, [before], state)
        self.assertEqual(["Pop", "Electronic"], event.genres_public)
        self.assertEqual(METHOD, event.genre_method)
        self.assertEqual("Pop", state["events"][event._state_identity]["genre"])
        self.assertEqual(0, report["blank"])
        audit = genre_release_audit([event], report, [event_to_data(event)], [before])
        self.assertEqual([], audit["provenance_defects"])
        self.assertEqual([], audit["genre_losses_on_retained_ids"])

    def test_fresh_unresolved_raw_evidence_blocks_retention(self):
        event, before, report, state = self.setup_event(genre="Unknown taxonomy")
        retain_prior_genres([event], report, [before], state)
        self.assertIsNone(event.genre_public)

    def test_billing_or_performance_change_blocks_retention(self):
        for field, value in (("openers", ["New Support"]), ("co_headliners", ["Other Artist"]),
                             ("start_time", "20:00"), ("headliner", "Different Artist"),
                             ("event_title", "Different Programme"), ("venue", "Other Venue")):
            with self.subTest(field=field):
                event, before, report, state = self.setup_event()
                setattr(event, field, value)
                retain_prior_genres([event], report, [before], state)
                self.assertIsNone(event.genre_public)

    def test_no_prior_id_or_invalid_genre_cannot_be_promoted(self):
        event, before, report, state = self.setup_event()
        before["i"] = "0000000000000000"
        retain_prior_genres([event], report, [before], state)
        self.assertIsNone(event.genre_public)
        before["i"] = event._public_id
        before["x"] = ["Unknown"]
        retain_prior_genres([event], report, [before], state)
        self.assertIsNone(event.genre_public)

    def test_current_genre_is_never_overwritten(self):
        event, before, report, state = self.setup_event(genre_public="Jazz / Blues")
        retain_prior_genres([event], report, [before], state)
        self.assertEqual("Jazz / Blues", event.genre_public)
