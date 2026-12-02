import unittest
from bs4 import BeautifulSoup
from concert_calendar.scrapers.vedettes import parse_date, parse_card

class VedettesTests(unittest.TestCase):
    def test_all_months_in_both_languages(self):
        for i, (fr, en) in enumerate(zip(
            "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
            "January February March April May June July August September October November December".split()
        ), 1):
            for month in (fr, en, fr.upper()):
                with self.subTest(month=month):
                    self.assertEqual(parse_date("3", month, "2027"), f"2027-{i:02d}-03")

    def test_invalid_dates_are_rejected(self):
        for day, month, year in [("31", "février", "2027"), ("1", "unknown", "2027"), ("x", "mars", "2027")]:
            self.assertEqual(parse_date(day, month, year), "")

    def test_french_listing_card(self):
        card = BeautifulSoup("""
        <div class="concert w-dyn-item">
          <a class="artist-name" href="https://example.com/ticket"><span class="heading">CHAT PILE</span></a>
          <div class="concert-month day">14</div>
          <div class="concert-month month">février</div>
          <div class="concert-year">2027</div>
          <div class="concert-city">Elysée Montmartre</div>
          <div class="concert-venue">Paris</div>
          <div class="concert-links"><a href="https://example.com/ticket">Ticket</a></div>
        </div>
        """, "html.parser").select_one(".concert")
        event = parse_card(card)
        self.assertIsNotNone(event)
        self.assertEqual(event.date, "2027-02-14")
        self.assertEqual(event.headliner, "CHAT PILE")
        self.assertEqual(event.city, "Paris")
        self.assertEqual(event.venue, "Elysée Montmartre")
