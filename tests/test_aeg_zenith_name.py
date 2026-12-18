"""AEG must not mistake part of a Paris venue name for a municipality."""
import unittest

from concert_calendar.scrapers.aeg import split_venue_city
from concert_calendar.venues import resolve_venue_name


class AegZenithNameTests(unittest.TestCase):
    def test_zenith_paris_villette_is_one_venue_in_paris(self):
        for text in (
            "Zénith Paris - La Villette",
            "Zénith Paris – La Villette",
            "Le Zénith de Paris - La Villette",
        ):
            with self.subTest(text=text):
                venue, city = split_venue_city(text)
                self.assertEqual((venue, city), ("Le Zénith Paris – La Villette", "Paris"))
                self.assertEqual(resolve_venue_name(venue, city), venue)

    def test_other_venue_city_delimiters_still_work(self):
        self.assertEqual(
            split_venue_city("La Maroquinerie - Paris"),
            ("La Maroquinerie", "Paris"),
        )
        self.assertEqual(
            split_venue_city("Fête de l'Humanité - Brétigny-sur-Orge"),
            ("Fête de l'Humanité", "Brétigny-sur-Orge"),
        )

    def test_organik_festival_corrected_on_fresh_and_retained_rows(self):
        from concert_calendar.models import ConcertEvent
        from concert_calendar.scrapers.aeg import normalize_reviewed_festival
        from concert_calendar.deduplication import deduplicate_events
        def row():
            return ConcertEvent(date="2026-12-19", headliner="TODIEFOR",
                venue="Organïk XXL", city="Paris", department="75",
                source_names=["AEG Presents France"],
                ticket_url="https://shotgun.live/fr/festivals/organik-xxl-2026-indoor")
        for item in (normalize_reviewed_festival(row()), row()):
            result = deduplicate_events([item])
            self.assertEqual(len(result), 1)
            event = result[0]
            self.assertEqual(event.venue, "Parc des Expositions Paris Nord Villepinte")
            self.assertEqual((event.city, event.department), ("Villepinte", "93"))
            self.assertEqual(event.festival_name, "Organïk XXL 2026 – Indoor")
            self.assertEqual(event.start_time, "18:00")
            self.assertIn("Todiefor", event.performers)
            self.assertIn("NØNAME", event.performers)
            self.assertEqual(len(event.performers), 19)

    def test_unrelated_festival_ticket_not_rewritten(self):
        from concert_calendar.models import ConcertEvent
        from concert_calendar.scrapers.aeg import normalize_reviewed_festival
        event = ConcertEvent(date="2026-12-19", headliner="Other Artist",
            venue="Other Venue", city="Paris", department="75",
            ticket_url="https://shotgun.live/fr/festivals/other")
        normalize_reviewed_festival(event)
        self.assertEqual(event.headliner, "Other Artist")
        self.assertEqual(event.venue, "Other Venue")


if __name__ == "__main__":
    unittest.main()
