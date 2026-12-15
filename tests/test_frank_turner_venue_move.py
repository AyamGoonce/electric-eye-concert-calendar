"""The same Frank Turner show must not survive at two Paris venues."""
import unittest

from concert_calendar.deduplication import deduplicate_events
from concert_calendar.models import ConcertEvent


def event(*, date="2027-10-26", venue="L'Alhambra", bill="FRANK TURNER & THE SLEEPING SOULS", source="Gérard Drouot Productions", ticket=None):
    return ConcertEvent(
        date=date, headliner=bill, venue=venue, city="Paris", department="75",
        source_names=[source], ticket_url=ticket,
    )


class VenueMoveTests(unittest.TestCase):
    def test_old_producer_and_new_venue_merge_to_single_bataclan_show(self):
        old = event(ticket="https://www.gdp.fr/fr/catalogue/frank-turner-the-sleeping-souls-paris-2027-10-26")
        new = event(venue="Bataclan", bill="Frank Turner & The Sleeping Souls",
                    source="Bataclan", ticket="https://www.bataclan.fr/evenement/example")
        for rows in ([old, new], [new, old]):
            with self.subTest(order=[x.venue for x in rows]):
                result = deduplicate_events([
                    event(venue=x.venue, bill=x.headliner,
                          source=x.source_names[0], ticket=x.ticket_url)
                    for x in rows
                ])
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].venue, "Bataclan")
                self.assertEqual(
                    set(result[0].source_names),
                    {"Gérard Drouot Productions", "Bataclan"},
                )

    def test_new_venue_short_billing_merges_into_full_billing(self):
        results = deduplicate_events([
            event(), event(venue="Bataclan", bill="Frank Turner", source="Bataclan"),
        ])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].venue, "Bataclan")
        self.assertEqual(results[0].headliner.lower(), "frank turner & the sleeping souls")

    def test_old_venue_only_is_relocated_even_before_new_source_updates(self):
        result = deduplicate_events([event()])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].venue, "Bataclan")

    def test_other_dates_and_bills_are_not_moved_or_suppressed(self):
        rows = [
            event(),
            event(date="2027-10-27"),
            event(bill="Someone Else"),
            event(venue="Bataclan", bill="Different Artist", source="Bataclan"),
        ]
        result = deduplicate_events(rows)
        self.assertEqual(len(result), 4)
        self.assertEqual(
            {(x.date, x.headliner.lower(), x.venue) for x in result},
            {
                ("2027-10-26", "frank turner & the sleeping souls", "Bataclan"),
                ("2027-10-27", "frank turner & the sleeping souls", "L'Alhambra"),
                ("2027-10-26", "someone else", "L'Alhambra"),
                ("2027-10-26", "different artist", "Bataclan"),
            },
        )

    def test_reviewed_same_day_venue_duplicates(self):
        for date, bill, old, new in (
            ("2026-12-17", "Bragolin + Carrellee", "Le Chinois", "Point Éphémère"),
            ("2027-03-07", "Sasha Keable", "Élysée Montmartre", "L'Olympia Bruno Coquatrix"),
            ("2027-03-27", "Brooke Combe", "Supersonic Records", "La Bellevilloise"),
            ("2027-01-21", "You Said Strange", "Le Bal Chavaux", "Bal Chavaux"),
            ("2027-06-06", "Phoebe Bridgers", "Festival We Love Green", "We Love Green"),
            ("2027-07-15", "The Strokes", "OFF TRACK - Hippodrome ParisLongchamp", "Hippodrome de Longchamp"),
        ):
            with self.subTest(bill=bill):
                rows = [event(date=date, bill=bill, venue=old, source="DICE"),
                        event(date=date, bill=bill, venue=new, source=new)]
                result = deduplicate_events(rows)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].venue, new)

    def test_reviewed_tommy_lefroy_venue_conflict(self):
        rows = [event(date="2027-02-06", bill="Tommy Lefroy", venue=venue)
                for venue in ("Les Étoiles", "Le Hasard Ludique")]
        result = deduplicate_events(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].venue, "Le Hasard Ludique")

    def test_unverified_cross_venue_pair_remains_separate(self):
        rows = [event(date="2027-02-07", bill="Tommy Lefroy", venue=venue)
                for venue in ("Les Étoiles", "Le Hasard Ludique")]
        self.assertEqual(len(deduplicate_events(rows)), 2)

    def test_reviewed_title_and_clock_duplicates(self):
        for day, venue, first, second, clock in (
            ("2026-12-19", "Le Pop-Up du Label", "Obsessions Moon", "ObsessionsMoon: A Night Of Synth au Popup!", "20:00"),
            ("2026-12-18", "Le Pop-Up du Label", "mstrklsh #1", "MSTRKLSH #1 avec The Velvet Brothers + Ppin Platine", "23:00"),
            ("2027-02-15", "La Gaîté Lyrique", "The Tallest Man On Earth", "The Tallest Man On Earth (Just Beyond Endless Mountain)", "19:30"),
            ("2027-12-11", "Le Trianon", "Camel Power Club", "Camel Power Club in Paris", "20:00"),
            ("2027-03-20", "La Maroquinerie", "Burning Heads", "Burning Heads", "20:00"),
        ):
            with self.subTest(bill=first):
                a = event(date=day, venue=venue, bill=first, source=venue)
                b = event(date=day, venue=venue, bill=second, source="DICE")
                a.start_time, b.start_time = "19:30", "20:00"
                result = deduplicate_events([a,b])
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].start_time, clock)

    def test_repeat_runs_and_duplicate_stale_sources_are_idempotent(self):
        result = deduplicate_events([
            event(), event(source="Alhambra"), event(venue="Bataclan", source="Bataclan"),
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].venue, "Bataclan")
        repeated = deduplicate_events(result)
        self.assertEqual(len(repeated), 1)
        self.assertEqual(repeated[0].venue, "Bataclan")


if __name__ == "__main__":
    unittest.main()
