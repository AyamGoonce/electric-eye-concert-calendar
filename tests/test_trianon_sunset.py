import unittest
from unittest.mock import Mock, patch
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup
from tests.clock_helpers import freeze_date

from concert_calendar.deduplication import _unresolved_candidates, deduplicate_events
from concert_calendar.scrapers.sunset_sunside import (
    parse_detail_payload,
    programme_items,
)
from concert_calendar.scrapers.trianon import parse_card
from concert_calendar.scrapers import trianon


class TrianonScraperTests(unittest.TestCase):
    @freeze_date("concert_calendar.scrapers.trianon")
    def test_billy_cobham_card_retains_official_detail_link_and_time(self):
        card = BeautifulSoup(
            """
            <div class="bloc_extrait evenement sell">
              <div class="date">dimanche 22 novembre 2026</div>
              <div class="titre">BILLY COBHAM</div>
              <a class="link" href="https://www.letrianon.fr/fr/programmation/billy-cobham/"></a>
              <img src="https://www.letrianon.fr/uploads/billy.jpg">
            </div>
            """,
            "html.parser",
        ).div
        response = Mock(text="<main>Dimanche 22 novembre 2026, à 19h00</main>")
        response.raise_for_status = Mock()
        session = Mock()
        session.get.return_value = response

        event = parse_card(card, session)

        self.assertEqual(event.date, "2026-11-22")
        self.assertEqual(event.headliner, "BILLY COBHAM")
        self.assertEqual(event.venue, "Le Trianon")
        self.assertEqual(event.start_time, "19:00")
        self.assertEqual(
            event.ticket_url,
            "https://www.letrianon.fr/fr/programmation/billy-cobham/",
        )

    @freeze_date("concert_calendar.scrapers.trianon")
    def test_reviewed_hasan_ronny_title_preserves_explicit_co_headliner(self):
        card = BeautifulSoup(
            """
            <div class="bloc_extrait evenement sell">
              <div class="date">dimanche 11 octobre 2026</div>
              <div class="titre">HASAN HATES RONNY | RONNY HATES HASAN</div>
              <a class="link" href="https://www.letrianon.fr/fr/programmation/hasan/"></a>
            </div>
            """, "html.parser",
        ).div
        response = Mock(text="<main>à 17h00</main>")
        response.raise_for_status = Mock()
        session = Mock(); session.get.return_value = response
        event = parse_card(card, session)
        self.assertEqual(event.headliner, "Hasan Minhaj")
        self.assertEqual(event.co_headliners, ["Ronny Chieng"])
        self.assertEqual(event.event_title, "HASAN HATES RONNY | RONNY HATES HASAN")


class TrianonCacheTests(unittest.TestCase):
    def test_requests_are_spaced_even_after_failure(self):
        session = Mock()
        session.get.side_effect = [trianon.requests.Timeout(), Mock()]
        wrapped = trianon.ThrottledSession(session)
        with patch.object(trianon, "_LAST_REQUEST_FINISHED", None), patch.object(trianon.time, "monotonic", side_effect=[100, 103, 113]), patch.object(trianon.time, "sleep") as sleep:
            with self.assertRaises(trianon.requests.Timeout):
                wrapped.get("first")
            trianon.ThrottledSession(session).get("second")
        sleep.assert_called_once_with(7)

    def test_fresh_entry_avoids_request_and_does_not_extend_age(self):
        entry = {"fetched_at": 100, "start_time": "19:30"}
        output = {}
        session = Mock()
        with patch.object(trianon.time, "time", return_value=200):
            result = trianon.cached_detail(session, "url", "key", trianon.date.today() + timedelta(days=10), {"key": entry}, output)
        self.assertEqual(result, {"start_time": "19:30"})
        self.assertEqual(output, {"key": entry})
        session.get.assert_not_called()

    def test_expired_or_invalid_entry_is_refetched(self):
        for entry in ({"fetched_at": 100, "start_time": "19:30"}, {"fetched_at": 100000, "start_time": "99:99"}):
            with self.subTest(entry=entry):
                output = {}
                with patch.object(trianon.time, "time", return_value=100000), patch.object(trianon, "parse_detail", return_value={"start_time": "20:00"}) as fetch:
                    result = trianon.cached_detail(Mock(), "url", "key", trianon.date.today() + timedelta(days=10), {"key": entry}, output)
                fetch.assert_called_once()
                self.assertEqual(result["start_time"], "20:00")
                self.assertEqual(output["key"]["fetched_at"], 100000)

    def test_near_event_refreshes_after_three_hours(self):
        with patch.object(trianon.time, "time", return_value=12000), patch.object(trianon, "parse_detail", return_value={"start_time": None}) as fetch:
            output = {}
            trianon.cached_detail(Mock(), "url", "key", trianon.date.today(), {"key": {"fetched_at": 100, "start_time": "19:30"}}, output)
        fetch.assert_called_once()
        self.assertEqual(output, {})

    def test_scheduled_refresh_budget_defers_only_bounded_far_future_times(self):
        entry = {"fetched_at": 100, "start_time": "19:30"}
        stats = dict(hits=0, deferred=0, requests=0,
                     scheduled_refreshes=trianon.DETAIL_REFRESH_BUDGET)
        output = {}
        with patch.object(trianon.time, "time", return_value=60000), patch.object(trianon, "parse_detail") as fetch:
            result = trianon.cached_detail(
                Mock(), "url", "key", trianon.date.today() + timedelta(days=10),
                {"key": entry}, output, stats=stats)
            fetch.assert_not_called()
        self.assertEqual(result, {"start_time": "19:30"})
        self.assertEqual(output["key"]["fetched_at"], 100)
        self.assertEqual(stats["deferred"], 1)

    def test_hard_expiry_and_near_events_override_budget(self):
        for day_offset, now in [(10, 200000), (0, 12000)]:
            stats = dict(hits=0, deferred=0, requests=0,
                         scheduled_refreshes=trianon.DETAIL_REFRESH_BUDGET)
            with patch.object(trianon.time, "time", return_value=now), patch.object(
                    trianon, "parse_detail", return_value={"start_time": "20:00"}) as fetch:
                result = trianon.cached_detail(
                    Mock(), "url", "key", trianon.date.today() + timedelta(days=day_offset),
                    {"key": {"fetched_at": 100, "start_time": "19:30"}}, {}, stats=stats)
            fetch.assert_called_once()
            self.assertEqual(result["start_time"], "20:00")
            self.assertEqual(stats["requests"], 1)

    def test_corrupt_cache_is_optional(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            path.write_text("invalid json")
            self.assertEqual(trianon.read_detail_cache(path), {})
            trianon.write_detail_cache(path, {"key": {"start_time": "19:30"}})
            self.assertEqual(trianon.read_detail_cache(path)["key"]["start_time"], "19:30")


class SunsetSunsideScraperTests(unittest.TestCase):
    def payload(self, sessions, *, room="Sunset", title="Example Trio"):
        return {
            "props": {"pageProps": {"entities": {
                "ticketing": {
                    "title": title,
                    "venue": {
                        "name": "Sunset Sunside", "seatingName": room,
                        "city": "Paris",
                    },
                    "ticketingCategory": {"name": "Jazz actuel"},
                    "mediaList": [{"path": "2026/8/example.jpeg"}],
                },
                "eventDates": {
                    "hydra:totalItems": len(sessions),
                    "hydra:member": sessions,
                },
            }}}
        }

    def test_programme_requires_complete_structured_listing(self):
        payload = {
            "props": {"pageProps": {"entities": {"ticketings": {
                "hydra:totalItems": 2,
                "hydra:member": [{"type": "dated_events", "slug": "one"}],
            }}}}
        }
        html = f'<script id="__NEXT_DATA__" type="application/json">{__import__("json").dumps(payload)}</script>'
        with self.assertRaises(RuntimeError):
            programme_items(html)

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_room_distinction_and_same_day_sets_are_preserved(self):
        sessions = [
            {"startDate": "2026-10-10T19:00:00+02:00", "status": "opened", "onSale": True},
            {"startDate": "2026-10-10T21:30:00+02:00", "status": "opened", "onSale": True},
        ]
        events = parse_detail_payload(
            self.payload(sessions, room="Sunset"),
            "https://billetterie.sunset-sunside.com/event/example",
            {"ticketingCategory": {"name": "Jazz actuel"}},
        )

        self.assertEqual({event.venue for event in events}, {"Sunset/Sunside — Sunset"})
        self.assertEqual({event.start_time for event in events}, {"19:00", "21:30"})
        self.assertEqual(len(deduplicate_events(events)), 2)
        self.assertTrue(all(event.headliner == "Example Trio" for event in events))
        self.assertEqual(_unresolved_candidates(events), [])
        self.assertEqual({event.genre for event in events}, {"Jazz actuel"})

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_sunside_room_is_not_flattened(self):
        events = parse_detail_payload(
            self.payload([
                {"startDate": "2026-10-11T21:30:00+02:00", "status": "opened", "onSale": True},
            ], room="Sunside"),
            "https://billetterie.sunset-sunside.com/event/example",
        )
        self.assertEqual(events[0].venue, "Sunset/Sunside — Sunside")

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_entree_libre_category_is_explicitly_free(self):
        payload = self.payload([
            {"startDate": "2026-10-11T21:30:00+02:00", "status": "opened", "onSale": True},
        ])
        payload["props"]["pageProps"]["entities"]["ticketing"]["ticketingCategory"] = {
            "name": "Jazz actuel (Entrée libre)",
        }
        events = parse_detail_payload(payload, "https://example.test/event")
        self.assertEqual(events[0].ticket_status, "free")

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_quoted_programme_separated_when_official_ticket_slug_corroborates(self):
        payload = self.payload([
            {"startDate": "2026-12-08T19:00:00+01:00",
             "status": "opened", "onSale": True},
        ], room="Sunside", title='Alicia Witt "Christmas Songs"')
        payload["props"]["pageProps"]["entities"]["ticketing"]["description"] = (
            "Billets VIP pour la rencontre avec l'artiste"
        )
        events = parse_detail_payload(
            payload,
            "https://billetterie.sunset-sunside.com/event/"
            "871032-alicia-witt-christmas-songs",
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].headliner, "Alicia Witt")
        self.assertEqual(events[0].event_title, "Christmas Songs")
        self.assertEqual(events[0].raw_title, 'Alicia Witt "Christmas Songs"')
        self.assertEqual(events[0].date, "2026-12-08")
        self.assertEqual(events[0].start_time, "19:00")
        self.assertEqual(events[0].venue, "Sunset/Sunside — Sunside")

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_quoted_names_not_split_without_corroborating_slug(self):
        for title, slug in (
            ('Mystery Band "Christmas Songs"', "different-programme"),
            ('Xeno "Oaklander"', "some-other-artist"),
        ):
            with self.subTest(title=title):
                events = parse_detail_payload(
                    self.payload([
                        {"startDate": "2026-12-08T19:00:00+01:00",
                         "status": "opened", "onSale": True},
                    ], title=title),
                    f"https://billetterie.sunset-sunside.com/event/{slug}",
                )
                self.assertEqual(events[0].headliner, title)
                self.assertEqual(events[0].event_title, title)

    @freeze_date("concert_calendar.scrapers.sunset_sunside")
    def test_incomplete_detail_pagination_fails_loudly(self):
        payload = self.payload([
            {"startDate": "2026-10-11T21:30:00+02:00", "status": "opened", "onSale": True},
        ])
        payload["props"]["pageProps"]["entities"]["eventDates"]["hydra:totalItems"] = 2
        with self.assertRaises(RuntimeError):
            parse_detail_payload(payload, "https://example.test/event")


if __name__ == "__main__":
    unittest.main()
