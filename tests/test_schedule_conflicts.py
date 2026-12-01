"""Regression tests for schedule errors originating upstream of scrapers."""
import unittest

from concert_calendar.models import ConcertEvent
from concert_calendar.schedule_conflicts import quarantine_conflicting_series_dates


def event(day, bill, source, ticket=None):
    return ConcertEvent(
        date=day, headliner=bill, venue="La Maroquinerie",
        city="Paris", department="75", source_names=[source],
        ticket_url=ticket,
    )


class CrossSourceDateConflictTests(unittest.TestCase):
    def setUp(self):
        ticket = "https://ticket.example.org/manifestation/123"
        self.rows = [
            event("2027-01-12", "Cherry Pie", "Live Nation", ticket),
            event("2027-01-13", "Cherry Pie", "Live Nation", ticket),
            event("2027-01-14", "Cherry Pie", "Live Nation", ticket),
            event("2027-02-12", "Cherry Pie", "La Maroquinerie"),
            event("2027-02-13", "Cherry Pie", "La Maroquinerie"),
            event("2027-02-12", "Marius", "La Maroquinerie"),
            event("2027-02-13", "Melan", "La Maroquinerie"),
        ]

    def test_conflicting_upstream_nights_excluded_without_rewriting_dates(self):
        kept, diagnostics = quarantine_conflicting_series_dates(self.rows)
        self.assertEqual(
            [("2027-01-12", "Cherry Pie"), ("2027-01-13", "Cherry Pie"),
             ("2027-02-12", "Marius"), ("2027-02-13", "Melan")],
            [(row.date, row.headliner) for row in kept],
        )
        self.assertEqual(3, len(diagnostics))
        self.assertEqual(
            {"conflicting_venue_schedule_date",
             "unconfirmed_shared_ticket_series_date"},
            {item["kind"] for item in diagnostics},
        )
        self.assertEqual(7, len(self.rows))

    def test_no_independent_venue_bookings_preserves_disputed_dates(self):
        without_competing = [
            row for row in self.rows if row.headliner not in {"Marius", "Melan"}
        ]
        kept, diagnostics = quarantine_conflicting_series_dates(without_competing)
        self.assertEqual(without_competing, kept)
        self.assertFalse(diagnostics)

    def test_one_conflicting_date_is_not_enough(self):
        records = [row for row in self.rows if row.date != "2027-02-13"]
        kept, diagnostics = quarantine_conflicting_series_dates(records)
        self.assertEqual(records, kept)
        self.assertFalse(diagnostics)

    def test_distinct_ticket_product_preserves_independent_third_night(self):
        rows = list(self.rows)
        rows[2] = event(
            "2027-01-14", "Cherry Pie", "Live Nation",
            "https://ticket.example.org/manifestation/456",
        )
        kept, diagnostics = quarantine_conflicting_series_dates(rows)
        self.assertIn(rows[2], kept)
        self.assertEqual(2, len(diagnostics))

    def test_unrelated_artists_and_sources_are_not_suppressed(self):
        rows = [
            event("2027-01-12", "Artist A", "Live Nation"),
            event("2027-02-12", "Artist B", "La Maroquinerie"),
            event("2027-02-12", "Artist C", "La Maroquinerie"),
        ]
        kept, diagnostics = quarantine_conflicting_series_dates(rows)
        self.assertEqual(rows, kept)
        self.assertFalse(diagnostics)


if __name__ == "__main__":
    unittest.main()
