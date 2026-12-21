from unittest import TestCase

from concert_calendar.billing_semantics import (
    apply_structured_performer_semantics, strip_matching_listing_date,
)
from concert_calendar.models import ConcertEvent


class ListingDateSemanticsTests(TestCase):
    def test_date_stamp_only_if_event_date_agrees(self):
        for separator in ("I", "|", "•", "·", "-"):
            with self.subTest(separator=separator):
                title = f"Artist {separator} 27.12.26"
                self.assertEqual("Artist", strip_matching_listing_date(title, "2026-12-27"))
                self.assertEqual(title, strip_matching_listing_date(title, "2026-12-28"))

    def test_flat_source_performer_and_event_title_do_not_restore_date(self):
        title = "Artist • 27.12.26"
        event = ConcertEvent("2026-12-27", title, "Venue", "Paris", "75",
                             event_title=title, performers=[title])
        apply_structured_performer_semantics([event])
        self.assertEqual("Artist", event.headliner)
        self.assertEqual(["Artist"], event.performers)
        self.assertEqual(title, event.raw_title)
        self.assertIsNone(event.event_title)
