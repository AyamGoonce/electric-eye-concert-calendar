import json
from datetime import date
from unittest import TestCase

from concert_calendar.scrapers import bal_chavaux


class BalChavauxIncompleteBillingTests(TestCase):
    def test_missing_headliner_is_restored_from_official_heading(self):
        listing = {
            "date": "2027-01-14",
            "headliner": "Komodor + Fatima + Red Cloud",
            "start_time": "20:00",
            "category": "Rock",
            "detail_url": "https://balchavaux.fr/agenda/komodor-fatima-red-cloud",
        }
        payload = {
            "@type": "Event",
            "name": "Fatima + Red Cloud",
            "performer": [{"name": "Fatima"}, {"name": "Red Cloud"}],
            "startDate": "2027-01-14T19:00:00+01:00",
        }
        html = '<script type="application/ld+json">' + json.dumps(payload) + '</script>'
        event = bal_chavaux.parse_detail_page(html, listing, today=date(2026, 12, 17))
        self.assertEqual("Komodor", event.headliner)
        self.assertEqual(["Fatima", "Red Cloud"], event.co_headliners)
        self.assertEqual(["Komodor", "Fatima", "Red Cloud"], event.performers)
        self.assertEqual(listing["headliner"], event.raw_title)
        self.assertEqual(listing["detail_url"], event.ticket_url)

    def test_partial_billing_can_omit_first_middle_or_last_artist(self):
        for structured in (["Beta", "Gamma"], ["Alpha", "Gamma"], ["Beta", "Alpha"]):
            with self.subTest(structured=structured):
                self.assertEqual(
                    ["Alpha", "Beta", "Gamma"],
                    bal_chavaux.corroborated_official_lineup("Alpha + Beta + Gamma", structured),
                )

    def test_presenter_prefix_is_not_promoted_to_headliner(self):
        self.assertEqual(
            ["Alpha", "Beta", "Gamma"],
            bal_chavaux.corroborated_official_lineup(
                "Example présentent : Alpha + Beta + Gamma", ["Beta", "Gamma"]
            ),
        )

    def test_nonmatching_and_single_artist_metadata_do_not_split_title(self):
        for structured in (None, ["Gamma"], ["Beta", "Different"], ["Beta", "Gamma Extra"]):
            with self.subTest(structured=structured):
                self.assertEqual(
                    structured,
                    bal_chavaux.corroborated_official_lineup("Alpha + Beta + Gamma", structured),
                )

    def test_repeated_heading_components_do_not_create_fuller_bill(self):
        self.assertEqual(
            ["Beta", "Gamma"],
            bal_chavaux.corroborated_official_lineup("Beta + Gamma + Beta", ["Beta", "Gamma"]),
        )
