"""Regression cases for duplicated venue suffixes, tribute artists and magic shows."""
import unittest

from concert_calendar.deduplication import deduplicate_events
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data
from concert_calendar.scrapers import olympia
from concert_calendar.sources import classify_event_eligibility


def event(name, source, venue, date, **changes):
    return ConcertEvent(
        date=date, headliner=name, venue=venue, city="Paris", department="75",
        source_names=[source], **changes
    )


class VenueTitleAndProgrammeTests(unittest.TestCase):
    def test_paco_versailles_venue_suffix_is_one_concert(self):
        official = event(
            "Paco Versailles", "Petit Bain", "Petit Bain", "2027-04-24",
            ticket_url="https://petitbain.org/evenement/paco-versailles/",
        )
        producer = event(
            "Paco Versailles au Petit bain", "Los Production",
            "Petit Bain", "2027-04-24",
            performers=["Paco Versailles au Petit bain"],
            event_type="concert",
            ticket_url="https://bit.ly/PacoVersailles-Paris27",
        )
        result = deduplicate_events([official, producer])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].headliner, "Paco Versailles")
        self.assertNotIn(
            "Paco Versailles au Petit bain", result[0].performers or []
        )

    def test_venue_suffix_never_licenses_different_date_or_venue(self):
        for date, venue in (
            ("2027-04-25", "Petit Bain"),
            ("2027-04-24", "Le Trabendo"),
        ):
            with self.subTest(date=date, venue=venue):
                plain = event("Paco Versailles", "Petit Bain",
                              "Petit Bain", "2027-04-24")
                decorated = event(
                    "Paco Versailles au Petit bain", "Los Production",
                    venue, date,
                )
                self.assertEqual(
                    len(deduplicate_events([plain, decorated])), 2
                )

    def test_arbitrary_suffix_or_same_source_not_reconciled(self):
        plain = event("Paco Versailles", "Petit Bain",
                      "Petit Bain", "2027-04-24")
        decorated = event(
            "Paco Versailles au festival d'été", "Los Production",
            "Petit Bain", "2027-04-24",
        )
        self.assertEqual(len(deduplicate_events([plain, decorated])), 2)

    def test_olympia_tribute_has_artist_and_programme_roles(self):
        item = {
            "post_title": "A Rory Gallagher Celebration starring Joe Bonamassa",
            "permalink": "https://www.olympiahall.com/agenda/"
                         "a-rory-gallagher-celebration-starring-joe-bonamassa/",
            "terms": {"genre": [{"name": "Rock"}, {"name": "Blues"}]},
            "meta": {
                "begin_date_ymd": "2027-06-14",
                "end_date_ymd": "2027-06-14",
                "show_statuses": ["open"],
            },
        }
        shows = olympia.parse_item(item)
        self.assertEqual(len(shows), 1)
        self.assertEqual(shows[0].headliner, "Joe Bonamassa")
        self.assertEqual(shows[0].event_title, "A Rory Gallagher Celebration")
        public = event_to_data(shows[0])
        self.assertEqual(public["h"], "Joe Bonamassa")
        self.assertEqual(public["et"], "A Rory Gallagher Celebration")

    def test_ordinary_starring_artist_name_is_not_split(self):
        title = "The Stars starring George"
        self.assertEqual(
            olympia.separate_tribute_starring(title),
            (title, None),
        )

    def test_both_lucy_darling_sources_excluded_despite_music_labels(self):
        for name, source in (
            ("Lucy Darling", "L’Olympia Bruno Coquatrix"),
            ("Lucy Darling à l’Olympia", "Los Production"),
        ):
            with self.subTest(name=name):
                row = event(name, source, "L'Olympia Bruno Coquatrix",
                            "2027-06-06", genre="Pop",
                            event_type="concert", performers=[name])
                eligible, reason = classify_event_eligibility(row)
                self.assertFalse(eligible)
                self.assertEqual(reason, "magic_comedy")

    def test_magic_show_explicit_description_and_safe_artist_names(self):
        magic = event(
            "An Unrelated Performer", "Venue", "Petit Bain", "2027-06-06",
            description="An evening of magic show and comedy",
            genre="Pop",
        )
        self.assertEqual(
            classify_event_eligibility(magic),
            (False, "non_music_show_description"),
        )
        for name in ("Magic", "Lucy Darlingness", "The Magic Show"):
            with self.subTest(name=name):
                row = event(name, "Venue", "Petit Bain", "2027-06-06")
                self.assertTrue(classify_event_eligibility(row)[0])


if __name__ == "__main__":
    unittest.main()
