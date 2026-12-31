"""Regression cases for partially resolved and decorated calendar billings."""
import unittest

from concert_calendar.artist_billings import resolve_artist_billings
from concert_calendar.deduplication import deduplicate_events
from concert_calendar.models import ConcertEvent
from concert_calendar.venues import normalize_event_venue


def event(title, date="2027-01-09", venue="Example Venue", **kwargs):
    return ConcertEvent(date, title, venue, "Paris", "75", **kwargs)


class PartialBillingAndFormatTests(unittest.TestCase):
    def test_composite_headline_with_separate_support(self):
        item = event("First Band & Second Band",
                     performers=["First Band & Second Band", "Opening Act"],
                     openers=["Opening Act"])
        resolve_artist_billings([item], identity_catalog={
            "first band": "First Band", "second band": "Second Band",
        })
        self.assertEqual("First Band", item.headliner)
        self.assertEqual(["Second Band"], item.co_headliners)
        self.assertEqual(["Opening Act"], item.openers)
        self.assertEqual(["First Band", "Second Band", "Opening Act"], item.performers)

    def test_independent_project_identity_protects_compound_name(self):
        item = event("First Band & Second Band",
                     performers=["First Band & Second Band", "Opening Act"],
                     openers=["Opening Act"])
        resolve_artist_billings([item], identity_catalog={
            "first band": "First Band", "second band": "Second Band",
            "first band second band": "First Band & Second Band",
        })
        self.assertEqual("First Band & Second Band", item.headliner)
        self.assertEqual(["Opening Act"], item.openers)

    def test_unknown_headline_is_not_split_because_support_is_known(self):
        item = event("Unknown A & Unknown B",
                     performers=["Unknown A & Unknown B", "Opening Act"],
                     openers=["Opening Act"])
        resolve_artist_billings([item], identity_catalog={"opening act": "Opening Act"})
        self.assertEqual("Unknown A & Unknown B", item.headliner)

    def test_source_verified_calendar_examples(self):
        cases = [
            ("Enslaved & Sólstafir", "2027-02-16", "Élysée Montmartre",
             ["Enslaved", "Sólstafir"], ["Gaahls Wyrd"]),
            ("Maman J'Ai Peur + No Bitches + Monster Mash", "2027-01-06", "Le Chinois",
             ["Maman ! J'ai Peur", "No Bitches", "Monster Mash"], []),
            ("Tosca, Maïa Bloom & Moïzo", "2027-01-09", "La Java",
             ["Tosca", "Maïa Bloom", "Moïzo"], []),
            ("Basma & Temir Alcy", "2027-01-14", "Point Éphémère",
             ["Basma", "Temir Alcy"], []),
            ("Ziggy Zeitgeist Trio + SHIBUUYA!", "2027-01-14", "New Morning",
             ["Ziggy Zeitgeist Trio", "SHIBUUYA!"], []),
            ("TISS + au Consulat", "2027-01-09", "Le Consulat Voltaire",
             ["TISS+"], []),
            ("Blue Katrice + Anaysa", "2027-01-20", "La Boule Noire",
             ["Blue Katrice", "Anaysa"], []),
        ]
        for title, day, venue, principals, support in cases:
            with self.subTest(title=title):
                item = event(title, day, venue, source_names=[venue],
                             co_headliners=["Gaahls Wyrd"] if support else None)
                result = deduplicate_events([normalize_event_venue(item)])
                self.assertEqual(1, len(result))
                item = result[0]
                self.assertEqual(principals[0], item.headliner)
                self.assertEqual(principals[1:], item.co_headliners or [])
                self.assertEqual(support, item.openers or [])

    def test_graveyard_blues_pills_spiders_are_one_scoped_concert(self):
        from concert_calendar.content_index import enrich_events
        from concert_calendar.event_state import canonical_event_identity

        day, venue = "2027-03-09", "Élysée Montmartre"
        ticket = "https://www.elyseemontmartre.com/fr/programmation/graveyard-blues-pills/"
        previously_published = event("Graveyard", day, venue, co_headliners=["Blues Pills"])
        items = [
            event("Graveyard & Blues Pills", day, venue,
                  ticket_url=ticket, source_names=[venue]),
            event("Graveyard", day, venue, co_headliners=["Blues Pills"],
                  performers=["Graveyard", "Blues Pills"],
                  ticket_url=ticket, source_names=["Garmonbozia"]),
            event("Graveyard + Blues Pills + Spiders", day, venue,
                  ticket_url=ticket, source_names=["Ticketing"]),
        ]
        result = deduplicate_events(items, billing_identity_catalog={
            "graveyard": "Graveyard", "blues pills": "Blues Pills", "spiders": "Spiders",
        })
        self.assertEqual(1, len(result))
        item = result[0]
        self.assertEqual("Graveyard", item.headliner)
        self.assertEqual(["Blues Pills"], item.co_headliners)
        self.assertEqual(["Spiders"], item.openers)
        self.assertEqual(["Graveyard", "Blues Pills", "Spiders"], item.performers)
        self.assertEqual(canonical_event_identity(previously_published),
                         canonical_event_identity(item))
        enrich_events(result, {"artists": {
            "blues-pills": {"n": "Blues Pills", "ar": [0, 1, 2]},
            "spiders": {"n": "Spiders", "ar": [2, 3]},
        }})
        self.assertEqual([("blues-pills", "co_headliner"), ("spiders", "opener")],
                         [(link["slug"], link["role"]) for link in item.electric_eye_links])
        self.assertEqual(4, item.electric_eye_links[0]["total"])

        for other_day, other_venue in (("2027-03-10", venue), (day, "Other Venue")):
            unrelated = event("Graveyard", other_day, other_venue,
                              co_headliners=["Blues Pills"],
                              performers=["Graveyard", "Blues Pills"])
            resolve_artist_billings([unrelated], identity_catalog={})
            self.assertNotIn("Spiders", unrelated.openers or [])

    def test_mathieu_format_variants_and_venue_alias_merge(self):
        ticket = "https://balchavaux.fr/agenda/mathieu-boogaerts-full-band"
        items = [
            ConcertEvent("2027-01-15", "MATHIEU BOOGAERTS (en groupe)",
                         "LE BAL CHAVAUX", "Montreuil", "93",
                         ticket_url=ticket, source_names=["Zouave"]),
            ConcertEvent("2027-01-15", "Mathieu Boogaerts Full Band",
                         "Bal Chavaux", "Montreuil", "93", start_time="19:30",
                         ticket_url=ticket, source_names=["Bal Chavaux"]),
        ]
        result = deduplicate_events([normalize_event_venue(item) for item in items])
        self.assertEqual(1, len(result))
        self.assertEqual("Mathieu Boogaerts", result[0].headliner)
        self.assertEqual("Bal Chavaux", result[0].venue)
        self.assertEqual("19:30", result[0].start_time)
        self.assertEqual("Full Band", result[0].event_title)

    def test_reviewed_tiss_venue_suffix_is_event_scoped(self):
        items = [
            event("TISS + au Consulat", "2027-01-09", "Le Consulat Voltaire"),
            event("TISS + au Consulat", "2027-01-10", "Le Consulat Voltaire"),
        ]
        result = deduplicate_events(items)
        self.assertEqual({"2027-01-09": "TISS+", "2027-01-10": "TISS + au Consulat"},
                         {item.date: item.headliner for item in result})

    def test_unverified_format_name_and_other_venue_are_preserved(self):
        items = [event("Unknown Full Band"), event("Artist au Different Venue")]
        result = deduplicate_events(items, billing_identity_catalog={})
        self.assertEqual({"Unknown Full Band", "Artist au Different Venue"},
                         {item.headliner for item in result})


if __name__ == "__main__":
    unittest.main()
