import unittest
from copy import deepcopy

from concert_calendar.models import ConcertEvent
from concert_calendar.quality_diagnostics import programme_variant_report, reconciliation_quality_report


def event(title, **kwargs):
    values = dict(date="2027-05-15", headliner="Artist A", venue="Bataclan",
                  city="Paris", department="75", event_title=title,
                  source_names=["Venue"])
    values.update(kwargs)
    return ConcertEvent(**values)


class ProgrammeVariantTests(unittest.TestCase):
    def test_equivalent_and_read_only(self):
        events = [event("The Reconstruction Tour"), event("Reconstruction Tour")]
        original = deepcopy(events)
        report = reconciliation_quality_report(events)["programme_variants"]
        self.assertEqual(report["by_classification"], {"PROGRAMME_TITLE_EQUIVALENT": 1})
        self.assertEqual(events, original)

    def test_missing_year_and_reordered_translation(self):
        for a, b in [
            ("Reconstruction Tour", "Reconstruction Tour 2027"),
            ("Hommage à David Bowie", "David Bowie Tribute"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertEqual(programme_variant_report([event(a), event(b)])["by_classification"],
                                 {"PROGRAMME_TITLE_VARIANT": 1})

    def test_numbers_and_sessions_preserved(self):
        report = programme_variant_report([
            event("Beethoven Symphonie 5"), event("Beethoven Symphonie 9")])
        self.assertEqual(report["by_classification"], {"PROGRAMME_TITLE_CONFLICT": 1})
        report = programme_variant_report([
            event("Reconstruction Tour", performance_marker="first set"),
            event("Reconstruction Tour", performance_marker="second set")])
        self.assertEqual(report["by_classification"], {"PROGRAMME_PERFORMANCE_CONFLICT": 1})

    def test_no_cross_date_venue_or_series_only_matches(self):
        base = event("Reconstruction Tour")
        for other in [event("Reconstruction Tour", date="2027-05-16"),
                      event("Reconstruction Tour", venue="Olympia"),
                      event(None, headliner="Other Artist", series_name="Reconstruction Tour")]:
            self.assertEqual(programme_variant_report([base, other])["count"], 0)

    def test_generic_titles_do_not_match(self):
        self.assertEqual(programme_variant_report([
            event("Live Concert"), event("Live Concert")])["count"], 0)

    def test_raw_title_fallback_and_bounded_examples(self):
        events = [event(None, raw_title="Reconstruction Tour"),
                  event("Reconstruction Tour 2027")]
        report = programme_variant_report(events, example_limit=0)
        self.assertEqual(report["count"], 1)
        self.assertEqual(report["examples"], [])


if __name__ == "__main__":
    unittest.main()
