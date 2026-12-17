import unittest
from unittest.mock import Mock, patch

from concert_calendar.scrapers import olympia


class OlympiaDiagnosticsTests(unittest.TestCase):
    def test_official_anniversary_tour_is_programme_not_band_name(self):
        from concert_calendar.deduplication import deduplicate_events
        from concert_calendar.production_export import event_to_data
        item = {
            "ID": 5261,
            "post_title": "ACCEPT 50th Anniversary Tour 2026",
            "permalink": "https://www.olympiahall.com/agenda/accept/",
            "terms": {"genre": [{"name": "Metal / Hard Rock"}]},
            "meta": {
                "begin_date_ymd": "2026-11-22",
                "end_date_ymd": "2026-11-22",
                "show_statuses": ["open"],
                "infos_text_status": "",
                "artistes_premiere_partie": "DYNAZTY + ENFORCER",
            },
        }
        parsed = olympia.parse_item(item)
        self.assertEqual(1, len(parsed))
        self.assertEqual("ACCEPT", parsed[0].headliner)
        self.assertEqual("50th Anniversary Tour 2026", parsed[0].event_title)
        self.assertEqual(["DYNAZTY", "ENFORCER"], parsed[0].openers)
        self.assertEqual(item["post_title"], parsed[0].raw_title)
        self.assertIn(item["post_title"], parsed[0].identity_aliases)
        reconciled = deduplicate_events(parsed)
        self.assertEqual(1, len(reconciled))
        exported = event_to_data(reconciled[0])
        self.assertEqual("Accept", exported["h"])
        self.assertEqual("50th Anniversary Tour 2026", exported["et"])
        self.assertEqual(["Dynazty", "Enforcer"], exported["o"])

    def test_late_source_merge_cannot_restore_full_tour_title_as_artist(self):
        from concert_calendar.models import ConcertEvent
        from concert_calendar.deduplication import deduplicate_events
        from concert_calendar.production_export import event_to_data
        row = ConcertEvent(
            "2026-11-22", "ACCEPT 50th Anniversary Tour 2026",
            "L'Olympia Bruno Coquatrix", "Paris", "75",
            raw_title="ACCEPT 50th Anniversary Tour 2026",
            openers=["DYNAZTY", "ENFORCER"],
            performers=["ACCEPT 50th Anniversary Tour 2026"],
            ticket_url="https://www.olympiahall.com/agenda/accept/",
            source_names=["L’Olympia Bruno Coquatrix"],
        )
        public = event_to_data(deduplicate_events([row])[0])
        self.assertEqual("Accept", public["h"])
        self.assertEqual("50th Anniversary Tour 2026", public["et"])
        self.assertEqual(["Dynazty", "Enforcer"], public["o"])

        unrelated = ConcertEvent(
            "2026-11-22", "ACCEPT 50th Anniversary Tour 2026",
            "L'Olympia Bruno Coquatrix", "Paris", "75",
            ticket_url="https://www.olympiahall.com/agenda/another-artist/",
        )
        self.assertNotEqual(
            "Accept", event_to_data(deduplicate_events([unrelated])[0])["h"]
        )

    def test_anniversary_words_do_not_split_without_venue_artist_evidence(self):
        cases = (
            ("Accept 50th Anniversary Tour 2026",
             "https://www.olympiahall.com/agenda/another-artist/"),
            ("The 50th Anniversary Tour",
             "https://www.olympiahall.com/agenda/the-50th-anniversary-tour/"),
            ("Fifty Years of Metal",
             "https://www.olympiahall.com/agenda/fifty-years-of-metal/"),
        )
        for title, url in cases:
            with self.subTest(title=title):
                self.assertEqual(
                    (title, None), olympia.separate_official_tour_suffix(title, url),
                )

    def test_nonmusic_first_page_does_not_hide_later_concerts(self):
        from datetime import date, timedelta
        future = (date.today() + timedelta(days=14)).isoformat()
        nonmusic = {
            "ID": 1, "post_title": "A Comedy Show",
            "permalink": "https://www.olympiahall.com/agenda/comedy/",
            "terms": {"genre": [{"name": "Humour"}]},
            "meta": {"begin_date_ymd": future, "end_date_ymd": future,
                     "show_statuses": ["open"]},
        }
        music = {
            "ID": 2, "post_title": "Example Concert",
            "permalink": "https://www.olympiahall.com/agenda/example/",
            "terms": {"genre": [{"name": "Rock"}]},
            "meta": {"begin_date_ymd": future, "end_date_ymd": future,
                     "show_statuses": ["open"]},
        }
        page_one = Mock()
        page_one.json.return_value = {"items": [nonmusic], "nb_pages": 2}
        page_two = Mock()
        page_two.json.return_value = {"items": [music], "nb_pages": 2}
        session = Mock()
        session.get.side_effect = [page_one, page_two]
        with patch.object(olympia.requests, "Session", return_value=session), patch.object(olympia, "recover_item_support", side_effect=lambda item: item):
            events = olympia.load_events()
        self.assertEqual(["Example Concert"], [event.headliner for event in events])
        self.assertEqual(2, session.get.call_count)

    def test_genuinely_empty_first_api_page_never_creates_inventory(self):
        response = Mock()
        response.json.return_value = {"items": [], "nb_pages": 7}
        session = Mock()
        session.get.return_value = response
        with patch.object(olympia.requests, "Session", return_value=session):
            events = olympia.load_events()
        self.assertEqual([], events)
        self.assertEqual(1, session.get.call_count)

    def test_rejection_diagnostics_distinguish_genre_and_date_failures(self):
        item = {
            "ID": 23, "post_title": "Example Concert",
            "permalink": "https://www.olympiahall.com/agenda/example/",
            "meta": {"begin_date_ymd": "2027-01-03",
                     "end_date_ymd": "2027-01-03"},
            "terms": {"genre": [{"name": "Rock"}]},
        }
        self.assertIsNone(olympia.rejection_reason(item))
        no_genre = {**item, "terms": {}}
        self.assertEqual("missing_genre_terms", olympia.rejection_reason(no_genre))
        nonmusic = {**item, "terms": {"genre": [{"name": "Humour"}]}}
        self.assertEqual("nonmusic_or_unrecognized_genre", olympia.rejection_reason(nonmusic))
        no_dates = {**item, "meta": {"begin_date_ymd": "2027-01-03",
                                     "end_date_ymd": "2027-01-05",
                                     "show_statuses": []}}
        self.assertEqual("unverified_performance_dates",
                         olympia.rejection_reason(no_dates))
        self.assertEqual([], olympia.parse_item(no_dates))

    def test_official_page_taxonomy_recovery(self):
        for title, expected in (
            ("Vincent Delerm | Concert Variété française à L'Olympia, Paris | Billets & places", {"Variété française"}),
            ("Marine Leonardi | Spectacle Humour à L'Olympia, Paris | Billets & places", {"Humour"}),
            ("Unknown | L'Olympia", set()),
        ):
            with self.subTest(title=title):
                self.assertEqual(expected, olympia.official_page_genres(f"<title>{title}</title>"))

    def test_official_header_taxonomy_and_discrete_performance_dates(self):
        html = """<html><title>Artist | Olympia</title><h1>Artist</h1>
        <ul><li>Metal / Hard Rock</li></ul>
        <ul><li>Vendredi 04 déc. 2026 à 20h00 - Complet</li>
        <li>Dimanche 06 déc. 2026 à 20h00 - En vente</li></ul>
        <h2>L'agenda</h2><li>Samedi 05 déc. 2026 à 20h00</li></html>"""
        meta = {"begin_date_ymd": "2026-12-04", "end_date_ymd": "2026-12-06"}
        self.assertEqual({"Metal / Hard Rock"}, olympia.official_page_genres(html))
        self.assertEqual(["2026-12-04", "2026-12-06"],
                         [d.isoformat() for d in olympia.official_page_dates(html, meta)])

    def test_missing_api_taxonomy_recovers_music_but_not_comedy(self):
        item = {"post_title": "Example", "permalink": "https://www.olympiahall.com/agenda/example/",
                "meta": {"begin_date_ymd": "2027-01-03", "end_date_ymd": "2027-01-03"}}
        response = Mock()
        with patch.object(olympia.requests, "get", return_value=response):
            response.text = "<title>Example | Concert Rock à L'Olympia, Paris</title>"
            self.assertEqual(1, len(olympia.parse_item(olympia.recover_item_taxonomy(item))))
            response.text = "<title>Example | Spectacle Humour à L'Olympia, Paris</title>"
            self.assertEqual([], olympia.parse_item(olympia.recover_item_taxonomy(item)))

    def test_partial_taxonomy_returns_fresh_events_with_retention_metadata(self):
        item = {"post_title": "Example Concert", "terms": {"genre": [{"name": "Rock"}]},
                "meta": {"begin_date_ymd": "2027-01-03", "end_date_ymd": "2027-01-03"}}
        unknown = {**item, "post_title": "Unknown", "terms": {}}
        response = Mock()
        response.json.return_value = {"items": [item, unknown], "nb_pages": 1}
        session = Mock()
        session.get.return_value = response
        with patch.object(olympia.requests, "Session", return_value=session):
            events = olympia.load_events()
            self.assertEqual(["Example Concert"], [event.headliner for event in events])
            self.assertTrue(olympia.get_load_metadata()["incomplete"])
            self.assertEqual("fallback", olympia.get_load_metadata()["path"])
            response.json.return_value = {"items": [item], "nb_pages": 1}
            olympia.load_events()
            self.assertEqual("primary", olympia.get_load_metadata()["path"])

    def test_raw_item_diagnostics_do_not_change_parsed_events(self):
        item = {
            "ID": 123,
            "post_title": "Ronnie Wood",
            "permalink": "https://example.test/ronnie-wood",
            "terms": {"genre": [{"name": "Rock"}]},
            "meta": {
                "begin_date_ymd": "2026-09-05",
                "end_date_ymd": "2026-09-06",
                "exclude_dates": "",
                "show_statuses": ["open", "open"],
                "infos_text_status": "",
                "artistes_premiere_partie": "Imelda May",
            },
        }
        response = Mock()
        response.json.return_value = {"items": [item], "nb_pages": 1}
        response.raise_for_status.return_value = None
        session = Mock()
        session.get.return_value = response
        with patch.object(olympia.requests, "Session", return_value=session):
            events = olympia.load_events()

        self.assertEqual(["2026-09-05", "2026-09-06"], [event.date for event in events])
        diagnostic = olympia.get_diagnostics()[0]
        self.assertEqual("Ronnie Wood", diagnostic["raw_event_title"])
        self.assertEqual("2026-09-05", diagnostic["raw_begin_date"])
        self.assertEqual("2026-09-06", diagnostic["raw_end_date"])
        self.assertEqual(["2026-09-05", "2026-09-06"], diagnostic["parsed_dates"])
        self.assertEqual("https://example.test/ronnie-wood", diagnostic["source_url"])
        self.assertEqual(["Rock"], diagnostic["raw_genres"])
        self.assertEqual(["genre"], diagnostic["taxonomy_keys"])
        self.assertIsNone(diagnostic["rejection_reason"])


if __name__ == "__main__":
    unittest.main()
