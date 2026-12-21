from datetime import date
from pathlib import Path
from unittest import TestCase

from bs4 import BeautifulSoup

from concert_calendar.scrapers.cabaret_sauvage import parse_events


FIXTURE = Path(__file__).parent / "fixtures" / "cabaret_sauvage" / "programme.html"


class CabaretSauvageTests(TestCase):
    def setUp(self):
        self.events = parse_events(BeautifulSoup(FIXTURE.read_text(), "html.parser"), today=date(2026, 9, 1))

    def test_uses_all_pane_once_and_accepts_only_concerts(self):
        self.assertEqual(["Ruggero", "JONY"], [event.headliner for event in self.events])

    def test_extracts_status_artwork_and_detail_url(self):
        event = self.events[0]
        self.assertEqual("2026-09-06", event.date)
        self.assertEqual("sold_out", event.ticket_status)
        self.assertEqual("https://www.cabaretsauvage.com/work/ruggero", event.ticket_url)
        self.assertEqual("https://cdn.test/ruggero.webp", event.image_url)


    def test_date_stamped_cobill_requires_complete_detail_evidence(self):
        agenda = BeautifulSoup("""
          <div data-w-tab="Tab 1 (ALL)">
            <div class="post-item-3 w-dyn-item">
              <a href="/work/cobill"></a><a class="category-link">Concert</a>
              <div class="post-date">DIM 27.12.26</div>
              <a class="work-title">Dendana I Lilya • 27.12.26</a>
            </div>
          </div>
        """, "html.parser")
        for detail, expected in (
            ("<p>• DENDANA</p><p>Biography.</p><p>• <strong>LILYA</strong></p>",
             ["Dendana", "Lilya"]),
            ("<p>• DENDANA</p><p>Biography mentions Lilya.</p>", []),
        ):
            with self.subTest(detail=detail):
                event = parse_events(
                    agenda, today=date(2026, 12, 21),
                    detail_loader=lambda url: BeautifulSoup(detail, "html.parser"),
                )[0]
                self.assertEqual("2026-12-27", event.date)
                self.assertEqual("Dendana I Lilya • 27.12.26", event.raw_title)
                self.assertEqual(expected or None, event.performers)
                self.assertEqual(expected[1:] or None, event.co_headliners)
                self.assertEqual(expected[0] if expected else "Dendana I Lilya", event.headliner)
                self.assertIsNone(event.event_title)
