import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from concert_calendar.manual_events import (
    SubmissionError, assert_public_host, canonical_url, event_metadata, read_registry,
    registry_events, update_registry, validate_record,
)
from concert_calendar.scraper_loader import discover_scrapers_with_issues
from concert_calendar.scrapers import manual_submissions


TODAY = date(2026, 12, 29)
URL = "https://shotgun.live/fr/events/example-concert"
MANUAL = {
    "artist": "Example Artist", "date": "2027-01-21", "venue": "La Cave",
    "city": "Argenteuil", "postcode": "95100", "time": "20:30",
    "support": "Support A | Support B", "genre": "Indie Rock",
}


def page(*events):
    return '<script type="application/ld+json">' + json.dumps(
        {"@context": "https://schema.org", "@graph": list(events)}
    ) + "</script>"


def music_event(**updates):
    return {
        "@type": "MusicEvent", "name": "Example presents a concert",
        "startDate": "2027-01-21T19:30:00Z",
        "performer": [{"@type": "MusicGroup", "name": "Example Artist"}],
        "location": {"@type": "Place", "name": "La Cave", "address": {
            "addressLocality": "Argenteuil", "postalCode": "95100",
            "addressCountry": "FR",
        }},
        **updates,
    }


class ManualEventTests(unittest.TestCase):
    def submit(self, rows=(), action="add-or-update", url=URL, fields=None, fetch=None):
        return update_registry(list(rows), action, url, fields or {},
                               today=TODAY, fetch=fetch or Mock(side_effect=AssertionError("unexpected network")))

    def test_complete_manual_shotgun_submission_never_fetches(self):
        fetch = Mock(side_effect=SubmissionError("HTTP 429"))
        result = self.submit(fields=MANUAL, fetch=fetch)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["department"], "95")
        self.assertEqual(result[0]["artist"], "Example Artist")
        fetch.assert_not_called()

    def test_link_only_with_unambiguous_music_event(self):
        result = self.submit(fetch=Mock(return_value=page(music_event())))
        self.assertEqual(result[0]["artist"], "Example Artist")
        self.assertEqual(result[0]["city"], "Argenteuil")
        self.assertEqual(result[0]["date"], "2027-01-21")
        self.assertEqual(result[0]["time"], "20:30")
        self.assertEqual(result[0]["event_title"], "Example presents a concert")

    def test_multiple_performers_preserve_neutral_billing(self):
        result = self.submit(fetch=Mock(return_value=page(music_event(
            performer=[{"name": "Artist A"}, {"name": "Artist B"}]
        ))))
        self.assertEqual(result[0]["artist"], "Artist A + Artist B")
        self.assertEqual(result[0]["performers"], ["Artist A", "Artist B"])
        self.assertEqual(result[0]["support"], "")

    def registry_row_event(self, rows):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            events = registry_events(path, today=TODAY)
        self.assertEqual(len(events), 1)
        return events[0]

    def test_manual_pipe_billing_has_separate_co_headliners_and_support(self):
        rows = self.submit(fields={**MANUAL,
            "artist": "SamSam Soom | Filantes | Capitaine Sky | CERO"})
        self.assertEqual(rows[0]["artist"], "SamSam Soom + Filantes + Capitaine Sky + CERO")
        self.assertEqual(rows[0]["performers"], ["SamSam Soom", "Filantes", "Capitaine Sky", "CERO"])
        event = self.registry_row_event(rows)
        self.assertEqual(event.headliner, "SamSam Soom")
        self.assertEqual(event.co_headliners, ["Filantes", "Capitaine Sky", "CERO"])
        self.assertEqual(event.openers, ["Support A", "Support B"])
        self.assertEqual(event.performers, ["SamSam Soom", "Filantes", "Capitaine Sky", "CERO",
                                          "Support A", "Support B"])
        self.assertEqual(event.identity_aliases, [rows[0]["artist"]])
        self.assertEqual(event.ticket_url, URL)
        self.assertEqual(event.start_time, "20:30")

    def test_literal_plus_preserved_in_single_or_co_billed_artist(self):
        single = self.submit(fields={**MANUAL, "artist": "Florence + The Machine"})
        event = self.registry_row_event(single)
        self.assertEqual(event.headliner, "Florence + The Machine")
        self.assertIsNone(event.co_headliners)
        pair = self.submit(fields={**MANUAL, "artist": "Florence + The Machine | Artist B"})
        event = self.registry_row_event(pair)
        self.assertEqual(event.headliner, "Florence + The Machine")
        self.assertEqual(event.co_headliners, ["Artist B"])

    def test_owned_bill_updates_keep_or_replace_explicit_roster(self):
        rows = self.submit(fields={**MANUAL, "artist": "Artist A | Artist B"})
        rows = self.submit(rows, fields={"time": "21:00"})
        self.assertEqual(self.registry_row_event(rows).co_headliners, ["Artist B"])
        rows = self.submit(rows, fields={"artist": "Artist C"})
        event = self.registry_row_event(rows)
        self.assertEqual(event.headliner, "Artist C")
        self.assertIsNone(event.co_headliners)

    def test_automatic_structured_roster_exports_separate_performers(self):
        rows = self.submit(fetch=Mock(return_value=page(music_event(
            performer=[{"name": "Artist A"}, {"name": "Artist B"}]
        ))))
        event = self.registry_row_event(rows)
        self.assertEqual(event.headliner, "Artist A")
        self.assertEqual(event.co_headliners, ["Artist B"])
        self.assertIsNone(event.openers)

    def test_explicit_support_not_promoted_by_co_billing(self):
        rows = self.submit(fields={**MANUAL,
            "artist": "Artist A | Support A | Artist B"})
        event = self.registry_row_event(rows)
        self.assertEqual(event.co_headliners, ["Artist B"])
        self.assertEqual(event.openers, ["Support A", "Support B"])

    def test_invalid_manual_delimiter_rejected(self):
        for artist in ["Artist A |", "| Artist B", "Artist A || Artist B", "Artist A | Artist A"]:
            with self.subTest(artist=artist), self.assertRaises(SubmissionError):
                self.submit(fields={**MANUAL, "artist": artist})

    def test_explicit_artwork_url_saved_without_fetch_and_can_be_cleared(self):
        image = "https://assets.example.com/artwork/poster.jpg"
        fetch = Mock(side_effect=SubmissionError("HTTP 429"))
        rows = self.submit(fields={**MANUAL, "image_url": image}, fetch=fetch)
        fetch.assert_not_called()
        event = self.registry_row_event(rows)
        self.assertEqual(event.image_url, image)
        self.assertEqual(event.image_source, "Manual submissions")
        from concert_calendar.production_export import event_to_data
        public = event_to_data(event)
        self.assertEqual(public["im"], image)
        self.assertEqual(public["is"], "Manual submissions")
        rows = self.submit(rows, fields={"time": "21:00"})
        self.assertEqual(self.registry_row_event(rows).image_url, image)
        rows = self.submit(rows, fields={"image_url": "-"})
        self.assertIsNone(self.registry_row_event(rows).image_url)
        self.assertIsNone(self.registry_row_event(rows).image_source)

    def test_auto_artwork_opt_in_reuses_listing_response(self):
        image = "https://assets.example.com/artwork/poster.jpg"
        fetch = Mock(return_value=page(music_event(image={"url": image, "width": 600, "height": 400})))
        rows = self.submit(fields={"image_url": "auto"}, fetch=fetch)
        fetch.assert_called_once_with(URL)
        self.assertEqual(self.registry_row_event(rows).image_url, image)
        # Without explicit opt-in, a listing's image is not published.
        rows = self.submit(fetch=fetch)
        self.assertIsNone(self.registry_row_event(rows).image_url)

    def test_auto_artwork_blocked_or_ineligible_does_not_block_complete_submission(self):
        image = "https://assets.example.com/artwork/poster.jpg"
        rows = self.submit(fields={**MANUAL, "image_url": image})
        blocked = Mock(side_effect=SubmissionError("HTTP 429"))
        rows = self.submit(rows, fields={"image_url": "auto"}, fetch=blocked)
        blocked.assert_called_once_with(URL)
        self.assertEqual(self.registry_row_event(rows).image_url, image)
        mismatch = Mock(return_value=page(music_event(startDate="2027-01-22", image=image)))
        rows = self.submit(rows, fields={"image_url": "auto"}, fetch=mismatch)
        self.assertEqual(self.registry_row_event(rows).image_url, image)
        rows = self.submit(fields={**MANUAL, "image_url": "auto"}, fetch=blocked)
        self.assertIsNone(self.registry_row_event(rows).image_url)

    def test_auto_artwork_rejects_small_generic_or_signed_images(self):
        for image in [
            {"url": "https://assets.example.com/artwork/poster.jpg", "width": 20, "height": 20},
            "https://assets.example.com/site-logo.png",
            "https://assets.example.com/artwork/poster.jpg?token=private",
        ]:
            with self.subTest(image=image):
                rows = self.submit(fields={"image_url": "auto"}, fetch=Mock(return_value=page(music_event(image=image))))
                self.assertIsNone(self.registry_row_event(rows).image_url)

    def test_direct_artwork_rejects_unsafe_urls(self):
        for image in [
            "http://assets.example.com/poster.jpg",
            "https://127.0.0.1/poster.jpg",
            "https://assets.example.com/poster.jpg?signature=private",
            "https://assets.example.com/logo.svg",
        ]:
            with self.subTest(image=image), self.assertRaises(SubmissionError):
                self.submit(fields={**MANUAL, "image_url": image})

    def test_manual_artwork_does_not_replace_official_artwork(self):
        from concert_calendar.deduplication import merge_events
        from concert_calendar.models import ConcertEvent
        manual = self.registry_row_event(self.submit(fields={**MANUAL,
            "image_url": "https://assets.example.com/artwork/poster.jpg"}))
        official = ConcertEvent(date=manual.date, headliner=manual.headliner,
            venue=manual.venue, city=manual.city, department=manual.department,
            image_url="https://venue.example.com/artwork.jpg", image_source="Petit Bain")
        merge_events(official, manual)
        self.assertEqual(official.image_url, "https://venue.example.com/artwork.jpg")
        official.image_url = None
        official.image_source = None
        merge_events(official, manual)
        self.assertEqual(official.image_url, manual.image_url)

    def test_blocked_page_fails_without_mutating_previous_rows(self):
        rows = self.submit(fields=MANUAL)
        copy = json.loads(json.dumps(rows))
        with self.assertRaisesRegex(SubmissionError, "Run the form again"):
            self.submit(rows, url="https://shotgun.live/fr/events/new", fetch=Mock(
                side_effect=SubmissionError("HTTP 429")
            ))
        self.assertEqual(rows, copy)

    def test_ambiguous_multiple_events_rejected(self):
        with self.assertRaisesRegex(SubmissionError, "exactly one"):
            event_metadata(page(music_event(), music_event(startDate="2027-01-22")))

    def test_generic_event_requires_explicit_artist(self):
        html = page(music_event(**{"@type": "Event"}))
        with self.assertRaisesRegex(SubmissionError, "Missing required"):
            self.submit(fetch=Mock(return_value=html))
        result = self.submit(fields={"artist": "Verified Concert"}, fetch=Mock(return_value=html))
        self.assertEqual(result[0]["artist"], "Verified Concert")
        self.assertEqual(result[0]["performers"], [])

    def test_no_performer_does_not_invent_artist(self):
        with self.assertRaisesRegex(SubmissionError, "Missing required"):
            self.submit(fetch=Mock(return_value=page(music_event(performer=[]))))

    def test_date_only_does_not_invent_time(self):
        result = self.submit(fetch=Mock(return_value=page(music_event(startDate="2027-01-21"))))
        self.assertEqual(result[0]["time"], "")

    def test_cancelled_and_online_events_not_imported(self):
        for updates in [
            {"eventStatus": "https://schema.org/EventCancelled"},
            {"eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode"},
        ]:
            with self.subTest(updates=updates), self.assertRaises(SubmissionError):
                self.submit(fetch=Mock(return_value=page(music_event(**updates))))

    def test_dedup_and_update_by_exact_url_and_date(self):
        rows = self.submit(fields=MANUAL)
        rows = self.submit(rows, url=URL + "?utm_source=test", fields={"date": MANUAL["date"], "time": "21:00"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["time"], "21:00")
        self.assertEqual(rows[0]["venue"], MANUAL["venue"])
        self.assertEqual(rows[0]["support"], MANUAL["support"])
        rows = self.submit(rows, fields={"genre": "-"})
        self.assertEqual(rows[0]["genre"], "")

    def test_remove_and_multi_date_guard(self):
        rows = self.submit(fields=MANUAL)
        rows = self.submit(rows, fields={**MANUAL, "date": "2027-01-22"})
        self.assertEqual(len(rows), 2)
        with self.assertRaisesRegex(SubmissionError, "multiple dates"):
            self.submit(rows, action="remove")
        removed = self.submit(rows, action="remove", fields={"date": "2027-01-21"})
        self.assertEqual([row["date"] for row in removed], ["2027-01-22"])
        self.assertEqual(self.submit(removed, action="remove"), [])

    def test_invalid_date_non_idf_and_conflicting_postcode(self):
        for changes in [
            {"date": "2027-02-31"}, {"date": "2026-01-01"},
            {"city": "Lyon", "postcode": "69000"}, {"postcode": "75011"},
            {"time": "25:00"}, {"artist": "<script>bad</script>"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(SubmissionError):
                self.submit(fields={**MANUAL, **changes})

    def test_unknown_city_can_use_valid_postcode(self):
        result = self.submit(fields={**MANUAL, "city": "Other IDF Town", "postcode": "78200"})
        self.assertEqual(result[0]["department"], "78")

    def test_url_rejects_nonpublic_or_signed_forms(self):
        for url in ["http://shotgun.live/events/x", "file:///etc/passwd",
                    "https://user:pass@shotgun.live/event/x", "https://127.0.0.1/event/x",
                    "https://example.internal/event/x", "https://shotgun.live:8080/event/x",
                    "https://shotgun.live/events/x?token=private"]:
            with self.subTest(url=url), self.assertRaises(SubmissionError):
                canonical_url(url)

    def test_network_resolution_must_be_public(self):
        with patch("concert_calendar.manual_events.socket.getaddrinfo",
                   return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
            with self.assertRaisesRegex(SubmissionError, "public addresses"):
                assert_public_host("https://example.com/event")

    def test_registry_read_validation_and_scraper_expiry(self):
        rows = self.submit(fields=MANUAL)
        rows = self.submit(rows, url="https://example.com/other-ticket", fields=MANUAL)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "registry.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            self.assertEqual(len(read_registry(path)), 2)
            events = registry_events(path, today=TODAY)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0].headliner, "Example Artist")
            self.assertEqual(events[0].openers, ["Support A", "Support B"])
            self.assertIsNone(events[0].promoters)
            self.assertIsNone(events[0].ticket_status)
            self.assertEqual(registry_events(path, today=date(2027, 1, 22)), [])
            path.write_text("invalid", encoding="utf-8")
            with self.assertRaises(SubmissionError):
                registry_events(path, today=TODAY)

    def test_healthy_empty_and_discovery(self):
        with patch.object(manual_submissions, "registry_events", return_value=[]):
            self.assertEqual(manual_submissions.load_events(), [])
        self.assertTrue(manual_submissions.ALLOW_EMPTY)
        scrapers, issues = discover_scrapers_with_issues()
        self.assertIn(manual_submissions, scrapers)
        self.assertNotIn("manual_submissions", issues)


if __name__ == "__main__":
    unittest.main()
