import unittest
from unittest.mock import Mock, patch

import requests
from concert_calendar.support_billing import extract_support_from_blocks, support_from_soup
from concert_calendar.scrapers import aeg, gdp, olympia, trabendo
from concert_calendar.models import ConcertEvent
from bs4 import BeautifulSoup


class OfficialSupportBillingTests(unittest.TestCase):
    def test_gdp_card_support_is_separate_and_explicit(self):
        html = """<div class="gdpEvtCardCtnt">
        <div class="gdpEvtCardName"><a href="/fr/catalogue/mastodon">Mastodon</a></div>
        <time class="gdpEvtCardDate" datetime="2027-03-14"></time>
        <div class="gdpEvtCardCity">Paris</div>
        <div class="gdpEvtCardVenue">Olympia</div>
        <p>Première partie : Monolord + A &amp; B</p>
        <p>Le groupe a joué avec Anthrax en première partie.</p>
        </div>"""
        event = gdp.parse_card(BeautifulSoup(html, "html.parser").div)
        self.assertEqual("Mastodon", event.headliner)
        self.assertEqual(["Monolord", "A & B"], event.openers)

    def test_explicit_label_and_prose(self):
        blocks = [
            "Première partie : Hopsydian",
            "Pilier de la scène rock moderne, Daughtry sera en concert à Paris le 29 juin 2027 sur la scène du Trabendo, avec Hopsydian en première partie !",
            "Support: A & B + C",
            "Première partie : TBA",
            "Daughtry + Unspecified",
        ]
        self.assertEqual(["Hopsydian", "A & B", "C"], extract_support_from_blocks(blocks, "Daughtry"))

    def test_verified_olympia_prose_with_inline_markup(self):
        html = "<main><p>Ils seront rejoints par des invités d’exception, les poids lourds australiens <strong>Ocean Alley</strong>, qui viendront enrichir cette belle affiche.</p></main>"
        self.assertEqual(["Ocean Alley"], support_from_soup(BeautifulSoup(html, "html.parser"), "The Teskey Brothers"))

    def test_avoid_unlabelled_mentions_and_navigation(self):
        html = "<nav><p>Support: Unrelated</p></nav><p>Influencé par Artist X et Artist Y.</p><p>Première partie : à annoncer</p><p>Il a joué avec Artist Z en première partie.</p>"
        self.assertEqual([], support_from_soup(BeautifulSoup(html, "html.parser"), "Artist X"))

    def test_aeg_row_specific_support_not_copied_to_other_dates(self):
        html = '''<script type="application/ld+json">{"@type":"Event","startDate":"2027-06-29"}</script>
        <div class="event-details"><span class="event-date">29 juin</span><span class="event-venue">Trabendo - Paris</span><li>Première partie: Hopsydian</li></div>
        <div class="event-details"><span class="event-date">30 juin</span><span class="event-venue">Other venue - Lyon</span></div>'''
        response = Mock(text=html)
        with patch.object(aeg.requests, "get", return_value=response):
            events = aeg.parse_detail_page("https://www.aegpresents.fr/event/example/", "Daughtry")
        self.assertEqual(["Hopsydian"], events[0].openers)
        self.assertIsNone(events[1].openers)

    def test_aeg_single_performance_recovers_page_copy(self):
        html = '''<script type="application/ld+json">{"@type":"Event","startDate":"2027-06-29"}</script>
        <div class="event-details"><span class="event-date">29 juin</span><span class="event-venue">Trabendo - Paris</span></div>
        <p>En concert avec Hopsydian en première partie !</p>'''
        response = Mock(text=html)
        with patch.object(aeg.requests, "get", return_value=response):
            events = aeg.parse_detail_page("https://www.aegpresents.fr/event/example/", "Daughtry")
        self.assertEqual(["Hopsydian"], events[0].openers)

    def test_trabendo_detail_and_failure_preserve_event(self):
        row = ConcertEvent(date="2027-06-29", headliner="Daughtry", venue="Le Trabendo", city="Paris", department="75", ticket_url="https://www.letrabendo.net/programmation/daughtry/")
        response = Mock(text="<main><p>Daughtry sera en concert à Paris, avec Hopsydian en première partie !</p></main>")
        with patch.object(trabendo.requests, "get", return_value=response):
            self.assertIs(row, trabendo.enrich_detail_support(row))
        self.assertEqual(["Hopsydian"], row.openers)
        with patch.object(trabendo.requests, "get", side_effect=requests.ConnectionError):
            self.assertIs(row, trabendo.enrich_detail_support(row))
        self.assertEqual(["Hopsydian"], row.openers)

    def test_olympia_fallback_uses_own_detail_and_keeps_structured_billing(self):
        item = {"post_title": "The Teskey Brothers",
                "permalink": "https://www.olympiahall.com/agenda/the-teskey-brothers/",
                "terms": {"genre": [{"name": "Rock"}]},
                "meta": {"begin_date_ymd": "2027-09-21", "end_date_ymd": "2027-09-21"}}
        response = Mock(text="<main><p>Ils seront rejoints par des invités d’exception, les poids lourds australiens Ocean Alley, qui viendront enrichir cette belle affiche.</p></main>")
        with patch.object(olympia.requests, "get", return_value=response) as get:
            repaired = olympia.recover_item_support(item)
            self.assertEqual(["Ocean Alley"], olympia.parse_item(repaired)[0].openers)
            structured = {**item, "meta": {**item["meta"], "artistes_premiere_partie": "Guest"}}
            self.assertEqual(["Guest"], olympia.parse_item(olympia.recover_item_support(structured))[0].openers)
            self.assertEqual(1, get.call_count)

    def test_olympia_multiple_dates_dont_inherit_unscoped_support(self):
        item = {"post_title": "Artist", "permalink": "https://www.olympiahall.com/agenda/artist/",
                "terms": {"genre": [{"name": "Rock"}]},
                "meta": {"begin_date_ymd": "2027-09-21", "end_date_ymd": "2027-09-22", "show_statuses": ["open", "open"]}}
        with patch.object(olympia.requests, "get") as get:
            self.assertEqual(item, olympia.recover_item_support(item))
            get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
