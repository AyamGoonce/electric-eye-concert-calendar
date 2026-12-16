import unittest

from concert_calendar.genres import (
    build_browse_genre_groups, event_detail_genres, genre_parent_chain,
    load_genre_taxonomy,
)
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data


class GenreBrowsingTests(unittest.TestCase):
    def test_complete_taxonomy_and_unique_members(self):
        taxonomy = load_genre_taxonomy()
        groups = build_browse_genre_groups(taxonomy)
        self.assertEqual(
            {row["name"] for row in taxonomy["genres"]},
            {name for members in groups.values() for name in members},
        )
        self.assertTrue(all(len(members) == len(set(members)) for members in groups.values()))

    def test_hybrids_and_transitive_membership_without_reclassification(self):
        groups = build_browse_genre_groups()
        for family, genre in [
            ("Rock", "Blues Rock"), ("Blues", "Blues Rock"),
            ("Metal", "Industrial Metal"), ("Electronic", "Industrial Metal"),
            ("Punk", "Ska Punk"), ("Reggae / Dub / Ska", "Ska Punk"),
            ("Metal", "Symphonic Death Metal"), ("Electronic", "Trip Hop"),
            ("Punk", "Riot Grrrl"), ("Country / Americana", "Alt-Country"),
        ]:
            self.assertIn(genre, groups[family])
        self.assertEqual(["Blues Rock", "Rock"], genre_parent_chain("Blues Rock"))
        self.assertNotIn("Trap", groups["Rock"])

    def test_calendar_details_only_from_accepted_exact_source_labels(self):
        event = ConcertEvent(
            date="2027-01-01", headliner="Example Band", venue="Venue",
            city="Paris", department="75", genre_public="Metal / Hard Rock",
            genre_method="source_mapping",
            genre_evidence=[{"raw": "Symphonic Death Metal", "source": "official"}],
        )
        keys = event_detail_genres(event)
        self.assertIn("Symphonic Death Metal", keys)
        self.assertIn("Death Metal", keys)
        self.assertIn("Metal", keys)
        payload = event_to_data(event)
        self.assertEqual(["Metal / Hard Rock"], payload["x"])
        self.assertEqual(keys, payload["gx"])
        event.genre_evidence = [{"raw": "Trip Hop", "source": "official"}]
        self.assertEqual([], event_detail_genres(event))
        event.genre_evidence = [{"raw": "Symphonic Death Metal", "source": "official"}]
        event.genre_method = "artist_mapping"
        self.assertNotIn("gx", event_to_data(event))
        event.genre_method = "source_mapping"
        event.festival_name = "Example Festival"
        self.assertNotIn("gx", event_to_data(event))

    def test_unordered_source_taxonomy_not_used(self):
        event = ConcertEvent(
            date="2027-01-01", headliner="Example", venue="Venue", city="Paris",
            department="75", genre_public="Electronic", genre_method="source_mapping",
            genre_evidence=[{"raw": "Trip Hop", "source": "La Seine Musicale"}],
        )
        self.assertEqual([], event_detail_genres(event))


if __name__ == "__main__":
    unittest.main()
