from unittest import TestCase
from unittest.mock import Mock

from concert_calendar.corroboration import (
    corroborate_bandsintown_event,
    corroborate_facebook_event,
)
from concert_calendar.models import ConcertEvent


class Response:
    def __init__(self, text="", payload=None):
        self.text = text
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def event():
    return ConcertEvent(
        date="2026-11-24", headliner="L.A. GUNS", venue="Bal Chavaux",
        city="Montreuil", department="93",
        facebook_event_url="https://www.facebook.com/events/1467918094982117/",
        ticket_url="https://official.example/tickets",
    )


class CorroborationTests(TestCase):
    def test_facebook_cannot_overwrite_stronger_canonical_evidence(self):
        html = """<script type="application/ld+json">{
          "@type":"Event","name":"L.A. GUNS plus a longer title",
          "startDate":"2026-11-24T21:00:00+01:00",
          "location":{"name":"Different Venue","address":{"addressLocality":"Paris"}}
        }</script>"""
        session = Mock()
        session.get.return_value = Response(html)
        current = event()
        result = corroborate_facebook_event(current, session=session, enabled=True)
        self.assertEqual("not_applied", result["status"])
        self.assertEqual("L.A. GUNS", current.headliner)
        self.assertEqual("Bal Chavaux", current.venue)
        self.assertIsNone(current.start_time)
        self.assertEqual("https://official.example/tickets", current.ticket_url)

    def test_matching_external_roster_is_observed_without_mutating_billing(self):
        from concert_calendar.corroboration import apply_corroboration, parse_public_event_metadata
        html = """<script type="application/ld+json">{
          "@type":"Event","name":"First Artist + Second Artist",
          "performer":[{"name":"First Artist"},{"name":"Second Artist"}],
          "startDate":"2026-11-24T21:00:00+01:00",
          "location":{"name":"Bal Chavaux","address":{"addressLocality":"Montreuil"}}
        }</script>"""
        current = event()
        current.headliner = "First Artist + Second Artist"
        metadata = parse_public_event_metadata(html)
        result = apply_corroboration(current, metadata, source="Facebook Events")
        self.assertEqual(["First Artist", "Second Artist"], result["roster_evidence"]["artists"])
        self.assertEqual("observed_not_promoted", result["roster_evidence"]["status"])
        self.assertEqual("First Artist + Second Artist", current.headliner)
        self.assertFalse(current.co_headliners)

    def test_music_event_promotional_title_does_not_discard_exact_roster(self):
        from concert_calendar.corroboration import apply_corroboration, parse_public_event_metadata
        html = """<script type="application/ld+json">{
          "@type":["Event","MusicEvent"],"name":"Festival Showcase",
          "performer":[{"name":"First Artist"},{"name":"Second Artist"}],
          "startDate":"2026-11-24T21:00:00+01:00",
          "location":{"name":"Bal Chavaux","address":{"addressLocality":"Montreuil"}}
        }</script>"""
        current = event()
        current.headliner = "First Artist + Second Artist"
        result = apply_corroboration(current, parse_public_event_metadata(html), source="Facebook Events")
        self.assertEqual("not_applied", result["status"])
        self.assertEqual(["First Artist", "Second Artist"], result["roster_evidence"]["artists"])
        self.assertIsNone(current.start_time)
        self.assertEqual("First Artist + Second Artist", current.headliner)

    def test_partial_or_wrong_time_external_roster_is_not_evidence(self):
        from concert_calendar.corroboration import apply_corroboration
        for roster, time in ((["First Artist", "Other Artist"], "21:00"),
                             (["First Artist", "Second Artist"], "19:00")):
            with self.subTest(roster=roster, time=time):
                current = event()
                current.headliner = "First Artist + Second Artist"
                current.start_time = "21:00"
                result = apply_corroboration(current, {
                    "artist": current.headliner, "performers": roster,
                    "date": current.date, "venue": current.venue, "start_time": time,
                }, source="Facebook Events")
                self.assertNotIn("roster_evidence", result)
                self.assertEqual("21:00", current.start_time)

    def test_facebook_failure_is_non_fatal(self):
        session = Mock()
        session.get.side_effect = RuntimeError("login wall")
        current = event()
        result = corroborate_facebook_event(current, session=session, enabled=True)
        self.assertEqual("unavailable", result["status"])
        self.assertEqual("L.A. GUNS", current.headliner)

    def test_bandsintown_exact_match_only_fills_blank_time(self):
        session = Mock()
        session.get.return_value = Response(payload=[{
            "datetime": "2026-11-24T19:30:00+01:00",
            "venue": {"name": "Bal Chavaux", "city": "Montreuil"},
            "url": "https://bandsintown.example/event",
        }])
        current = event()
        result = corroborate_bandsintown_event(
            current, session=session, app_id="authorized-test-app",
        )
        self.assertEqual("applied", result["status"])
        self.assertEqual("19:30", current.start_time)
        self.assertEqual("https://official.example/tickets", current.ticket_url)
        self.assertEqual("L.A. GUNS", current.headliner)

    def test_bandsintown_lineup_observed_without_changing_artist_roles(self):
        session = Mock()
        session.get.return_value = Response(payload=[{
            "datetime": "2026-11-24T19:30:00+01:00",
            "venue": {"name": "Bal Chavaux", "city": "Montreuil"},
            "lineup": ["First Artist", "Second Artist"],
        }])
        current = event()
        current.headliner = "First Artist + Second Artist"
        result = corroborate_bandsintown_event(
            current, session=session, app_id="authorized-test-app",
        )
        self.assertEqual(["First Artist", "Second Artist"], result["roster_evidence"]["artists"])
        self.assertEqual("observed_not_promoted", result["roster_evidence"]["status"])
        self.assertEqual("First Artist + Second Artist", current.headliner)
        self.assertFalse(current.co_headliners)

    def test_bandsintown_unavailable_or_uncredentialed_is_non_fatal(self):
        current = event()
        self.assertEqual(
            "disabled", corroborate_bandsintown_event(current, app_id=None)["status"],
        )
        session = Mock()
        session.get.side_effect = TimeoutError("offline")
        result = corroborate_bandsintown_event(
            current, session=session, app_id="authorized-test-app",
        )
        self.assertEqual("unavailable", result["status"])
        self.assertEqual("L.A. GUNS", current.headliner)
