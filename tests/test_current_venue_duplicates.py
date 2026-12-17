import unittest
from concert_calendar.deduplication import deduplicate_events
from concert_calendar.models import ConcertEvent


VENUE = "Jessica93 + Maria Violenza + La Scroafa Emputecida + Noir Boy George"
DICE_OLD = "Jessica 93, Noir Boy George, Maria Violenza, Badaboum"
DICE_NOW = "Jessica 93, Noir Boy George, Maria Violenza"
POPUP_TITLE = "ObsessionsMoon: A Night Of Synth au Popup!"


def jessica_rows(title=DICE_OLD, *, source="Persona Grata", time="19:00", marker=None):
    official = ConcertEvent(date="2026-12-18", headliner=VENUE,
        venue="Bal Chavaux", city="Montreuil", department="93",
        source_names=["Bal Chavaux"], start_time="19:30", raw_title=VENUE,
        ticket_url="https://balchavaux.fr/agenda/jessica93-maria-violenza-la-scroafa-emputecida-noir-boy-george",
        ticket_status="tickets")
    external = ConcertEvent(date=official.date, headliner=title,
        venue=official.venue, city=official.city, department=official.department,
        source_names=[source], start_time=time, raw_title=title, performers=[title],
        identity_aliases=[DICE_NOW] if title == DICE_OLD else None,
        ticket_url="https://dice.fm/event/6a6c97387f53ef0001879b54",
        performance_marker=marker, sold_out=True, ticket_status="sold_out")
    return [official, external]


def popup_rows(title=POPUP_TITLE, *, time=None, marker=None):
    official = ConcertEvent(date="2026-12-19", headliner="Obsessions Moon",
        venue="Le Pop-Up du Label", city="Paris", department="75",
        source_names=["Le Pop-Up du Label"], start_time=time,
        openers=["Polyphone", "Bleue", "BUBS", "Yamajoy", "Dorian Flagrant"],
        ticket_url="https://shotgun.live/events/obsessions-moon-popup-groover-4")
    external = ConcertEvent(date=official.date, headliner=title,
        venue=official.venue, city=official.city, department=official.department,
        source_names=["DICE"], start_time="20:00", raw_title=title, performers=[title],
        ticket_url="https://dice.fm/event/6b1ff69ceb8bae000169d4bb", performance_marker=marker)
    return [official, external]


class CurrentVenueDuplicateTests(unittest.TestCase):
    def test_published_jessica_bill_and_retained_promoter_variant(self):
        for title in (DICE_OLD, DICE_NOW):
            for source in ("DICE", "Persona Grata"):
                with self.subTest(title=title, source=source):
                    rows = jessica_rows(title, source=source)
                    audit = {}
                    result = deduplicate_events(rows[::-1], diagnostics=audit)
                    self.assertEqual(1, len(result))
                    event = result[0]
                    self.assertEqual("Jessica93", event.headliner)
                    self.assertEqual(["Maria Violenza", "La Scroafa Emputecida", "Noir Boy George"], event.co_headliners)
                    self.assertEqual(["Jessica93", *event.co_headliners], event.performers)
                    self.assertEqual("19:30", event.start_time)
                    self.assertEqual("sold_out", event.ticket_status)
                    self.assertTrue(event.sold_out)
                    self.assertTrue(event.ticket_url.startswith("https://balchavaux.fr/"))
                    self.assertEqual(1, audit["unique_subset_venue_bills_merged"])

    def test_conflicting_clocks_or_markers_stay_separate(self):
        self.assertEqual(2, len(deduplicate_events(jessica_rows(time="21:00"))))
        self.assertEqual(2, len(deduplicate_events(jessica_rows(marker="late show"))))

    def test_only_two_common_artist_names_are_insufficient(self):
        self.assertEqual(2, len(deduplicate_events(jessica_rows(
            "Jessica 93, Noir Boy George, Other Act, Another Act"))))

    def test_multiple_candidates_are_not_collapsed(self):
        rows = jessica_rows()
        extra = jessica_rows(time="22:00")[1]
        self.assertGreaterEqual(len(deduplicate_events([*rows, extra])), 2)

    def test_popup_subtitle_is_one_programme_with_full_roster(self):
        rows = popup_rows()
        audit = {}
        result = deduplicate_events(rows[::-1], diagnostics=audit)
        self.assertEqual(1, len(result))
        event = result[0]
        self.assertEqual("Obsessions Moon", event.headliner)
        self.assertEqual(["Polyphone", "Bleue", "BUBS", "Yamajoy", "Dorian Flagrant"], event.openers)
        self.assertEqual("20:00", event.start_time)
        self.assertEqual("https://shotgun.live/events/obsessions-moon-popup-groover-4", event.ticket_url)
        self.assertEqual(1, audit["unique_venue_subtitle_programmes_merged"])

    def test_popup_wrong_venue_or_different_title_or_performance_not_merged(self):
        for rows in (
            popup_rows("ObsessionsMoon: A Night Of Synth au Supersonic!"),
            popup_rows("OtherMoon: A Night Of Synth au Popup!"),
            popup_rows(time="23:00"),
            popup_rows(marker="late show"),
        ):
            with self.subTest(title=rows[1].headliner, time=rows[0].start_time):
                self.assertEqual(2, len(deduplicate_events(rows)))
