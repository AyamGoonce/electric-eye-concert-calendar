from datetime import datetime, timedelta, timezone
from unittest import TestCase

from concert_calendar.lineup_research import research, apply_evidence, feed_rows
from concert_calendar.models import ConcertEvent


NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)


def row(**kw):
    return dict({"d": "2027-03-14", "v": "L'Olympia Bruno Coquatrix", "c": "Paris",
                 "h": "Mastodon", "i": "stable-id", "o": [], "st": "19:00"}, **kw)


def feed(**kw):
    return dict({"eventId": "123", "primaryEventUrl": "https://www.ticketmaster.fr/event/123?tracking=foo",
                 "classificationSegment": "Music", "eventStartLocalDate": "2027-03-14",
                 "eventStartLocalTime": "19:00", "eventStatus": "onsale",
                 "venue": {"venueName": "Olympia", "venueCity": "Paris", "venueCountryCode": "FR"},
                 "attractions": [{"attraction": {"attractionName": name, "attractionId": str(i),
                                                  "classificationSegment": "Music"}}
                                 for i, name in enumerate(["Mastodon", "Monolord", "A & B"])],
                 "eventInfo": "<p>Première partie : Monolord + A &amp; B</p>"}, **kw)


def event(**kw):
    return ConcertEvent(**dict({"date": "2027-03-14", "venue": "L’Olympia Bruno Coquatrix",
                               "city": "Paris", "headliner": "Mastodon", "department": "75",
                               "start_time": "19:00"}, **kw))


class LineupResearchTests(TestCase):
    def research(self, rows, feeds):
        return research(rows, feeds, now=NOW, identities={})

    def test_exact_individual_openers_and_compound_name_preserved(self):
        report = self.research([row()], [feed()])
        self.assertEqual(["Monolord", "A & B"], report["evidence"][0]["openers"])
        e = event()
        self.assertEqual(1, len(apply_evidence([e], report, now=NOW, identities={})))
        self.assertEqual(["Monolord", "A & B"], e.openers)
        self.assertEqual(["Mastodon", "Monolord", "A & B"], e.performers)
        self.assertEqual("Mastodon", e.headliner)
        self.assertIsNone(e.co_headliners)
        self.assertEqual("2027-03-14", e.date)
        self.assertEqual("https://www.ticketmaster.fr/event/123", report["evidence"][0]["source_url"])

    def test_neutral_roster_and_unstructured_prose_are_review_only(self):
        for text in ("Mastodon with Monolord", "Support: Green Lung"):
            report = self.research([row()], [feed(eventInfo=text)])
            self.assertEqual([], report["evidence"])
            self.assertEqual(["Monolord", "A & B"], [a["name"] for a in report["events"][0]["additional_artists"]])
            self.assertTrue(all(a["role"] == "unverified" for a in report["events"][0]["additional_artists"]))

    def test_existing_partial_bill_is_enriched(self):
        report = self.research([row(o=["Monolord"])], [feed()])
        self.assertEqual(["Monolord", "A & B"], report["evidence"][0]["openers"])
        e = event(openers=["Monolord"])
        apply_evidence([e], report, now=NOW, identities={})
        self.assertEqual(["Monolord", "A & B"], e.openers)

    def test_repeated_research_keeps_still_confirmed_support(self):
        report = self.research([row(o=["Monolord", "A & B"])], [feed()])
        self.assertEqual("no_additional_artist", report["events"][0]["status"])
        self.assertEqual(["Monolord", "A & B"], report["evidence"][0]["openers"])
        e = event()
        apply_evidence([e], report, now=NOW, identities={})
        self.assertEqual(["Monolord", "A & B"], e.openers)

    def test_mismatch_and_ambiguous_instances_not_applied(self):
        for rows, feeds in (([row()], [feed(eventStartLocalDate="2027-03-15")]),
                            ([row()], [feed(eventStartLocalTime="21:00")]),
                            ([row(), row(i="second")], [feed()]),
                            ([row()], [feed(), feed(eventId="456")]),
                            ([row(f=True)], [feed()]),
                            ([row(o=["Different Artist"])], [feed()]),
                            ([row()], [feed(eventStatus="cancelled")])):
            self.assertEqual([], self.research(rows, feeds)["evidence"])

    def test_stale_evidence_and_official_changes_never_override(self):
        report = self.research([row()], [feed()])
        for e, time in ((event(), NOW + timedelta(hours=37)),
                        (event(openers=["New Official Guest"]), NOW),
                        (event(co_headliners=["Monolord"]), NOW),
                        (event(start_time="20:00"), NOW),
                        (event(authoritative_billing=True), NOW),
                        (event(date="2027-03-15"), NOW),
                        (event(city="Lyon"), NOW)):
            before = list(e.openers or [])
            self.assertEqual([], apply_evidence([e], report, now=time, identities={}))
            self.assertEqual(before, e.openers or [])

    def test_disabled_provider_still_audits_every_event(self):
        report = self.research([row(), row(d="2027-04-04", h="Another", i="other")], [])
        self.assertEqual({"no_provider_match": 2}, report["coverage"])
        self.assertEqual([], report["evidence"])

    def test_feed_schema(self):
        self.assertEqual([feed()], feed_rows({"events": [feed()]}))
        with self.assertRaises(ValueError):
            feed_rows({"error": "bad credential"})

