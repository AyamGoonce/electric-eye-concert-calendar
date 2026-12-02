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


if __name__ == "__main__":
    unittest.main()
