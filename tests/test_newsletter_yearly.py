"""Annual edition regression and safety tests."""
import sys
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from newsletter.periods import reporting_period
from newsletter.run import generate, is_publication_day, main
from newsletter.snapshot import build_snapshot
from newsletter.render import render_newsletter
from newsletter.publishing import edition_path
from newsletter.github_publish import publish_edition
from newsletter.archive import build_archive
from tests.test_newsletter_snapshot import article

PARIS = ZoneInfo("Europe/Paris")

class YearlyTests(unittest.TestCase):
    def test_calendar_boundaries(self):
        period = reporting_period("yearly", now=datetime(2027, 1, 1, tzinfo=PARIS))
        self.assertEqual(period, {"frequency": "yearly", "identifier": "2026",
                                  "start": "2026-01-01", "end_exclusive": "2027-01-01"})
        self.assertTrue(is_publication_day("yearly", date(2027,1,1)))
        self.assertFalse(is_publication_day("yearly", date(2027,2,1)))
        self.assertEqual(reporting_period("yearly", now=datetime(2026,12,30,tzinfo=PARIS), year=2026)["identifier"], "2026")
        with self.assertRaises(ValueError):
            reporting_period("yearly", now=datetime(2026,12,30,tzinfo=PARIS), year=2027)

    @patch("newsletter.run.fetch_calendar")
    @patch("newsletter.run.fetch_entries")
    def test_complete_html(self, fetch_entries, fetch_calendar):
        entries = [article(str(i), "News") for i in range(1, 12)]
        entries += [article("12", "Unclassified"),
                    article("13", "Interview", "2025-12-31T23:00:00Z"),
                    article("14", "News", "2026-12-31T23:00:00Z"),
                    entries[0]]
        fetch_entries.return_value = entries
        snapshot, html, manifest = generate("yearly", now=datetime(2026,12,30,tzinfo=PARIS), year=2026)
        fetch_calendar.assert_not_called()
        self.assertEqual(snapshot["counts"]["news"], 11)
        self.assertEqual(snapshot["counts"]["other"], 1)
        self.assertEqual(snapshot["counts"]["interview"], 1)
        self.assertEqual(snapshot["concerts"], [])
        doc = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(doc.select(".ee-article")), 13)
        news = doc.select_one("#section-news")
        self.assertEqual(len(news.select(".ee-article-grid > .ee-entry:not(.ee-extra)")), 8)
        self.assertEqual(len(news.select(".ee-extra")), 3)
        button = news.select_one(".ee-expand")
        self.assertEqual(button["aria-expanded"], "false")
        self.assertEqual(button.get_text(strip=True), "Show all 11 articles ↓")
        self.assertIsNone(doc.select_one("#section-interview .ee-expand"))
        self.assertIsNone(doc.select_one("#section-other .ee-expand"))
        self.assertEqual(len(doc.select(".ee-year-nav a")), 3)
        self.assertIn("13 articles", html)
        self.assertIn("year is not yet complete", html)

    def test_annual_editorial_features(self):
        from newsletter.articles import extract_articles
        from newsletter.yearly_features import article_browse_genres
        from collections import Counter
        def labeled(post_id, title, labels):
            row = article(post_id, labels[0])
            row["title"]["$t"] = title
            row["category"] = [{"term": label} for label in labels]
            return row
        entries = [
            labeled("1", "Rock Album of 2026: Example", ["News", "Best of"]),
            labeled("2", "Rock Album of 2025: Example", ["News", "Best of"]),
            labeled("3", "Other Best of article", ["News", "Best of"]),
            labeled("4", "Rock Album of 2026: Unmarked", ["News"]),
            labeled("5", "Band @ Venue, Paris", ["Concert Review", "Blues Rock"]),
            labeled("6", "Unknown @ Venue, Paris", ["Concert Review"]),
        ]
        now = datetime(2026, 12, 30, tzinfo=PARIS)
        # Test fixture timestamps fall within October 2026.
        period = reporting_period("yearly", now=now, year=2026)
        snapshot = build_snapshot(entries, [], period, now.date().isoformat())
        self.assertEqual(len(snapshot["articles"]["albums_of_year"]), 1)
        self.assertEqual(len(snapshot["articles"]["news"]), 3)
        self.assertEqual(sum(len(items) for items in snapshot["articles"].values()), 6)
        genres = article_browse_genres("Band @ Venue", ["Blues Rock"])
        self.assertIn("Rock", genres)
        self.assertIn("Blues", genres)
        self.assertEqual(article_browse_genres("Jungle @ Venue", ["Jungle"]), [])
        doc = BeautifulSoup(render_newsletter(snapshot), "html.parser")
        self.assertEqual(doc.select(".ee-section")[0]["id"], "section-albums_of_year")
        self.assertEqual(len(doc.select("#section-albums_of_year .ee-article")), 1)
        options = [opt["value"] for opt in doc.select("#genre-concert_review option")]
        self.assertIn("Blues", options)
        self.assertIn("Rock", options)
        self.assertIn("Uncategorized", options)
        self.assertEqual(Counter(a["href"] for a in doc.select(".ee-article h3 a")).most_common()[0][1], 1)
        weekly = {"frequency": "weekly", "identifier": "2026-W41", "start": "2026-10-05", "end_exclusive": "2026-10-12"}
        standard = extract_articles(entries, weekly)
        self.assertNotIn("albums_of_year", standard)
        self.assertEqual(len(standard["news"]), 4)
        self.assertNotIn("genres", standard["concert_review"][0])

    def test_annual_path_and_archive(self):
        snapshot = {"frequency": "yearly", "identifier": "2026"}
        self.assertEqual(edition_path(snapshot), "yearly/2026.html")
        archive = build_archive(["yearly/2026.html", "yearly/2025.html", "yearly/0000.html"])
        self.assertEqual([x["identifier"] for x in archive["editions"]["yearly"]], ["2026", "2025"])

    def test_regeneration_requires_explicit_annual_flag(self):
        session = Mock()
        session.get.return_value.status_code = 200
        session.get.return_value.json.return_value = {"sha": "old"}
        session.put.return_value.status_code = 200
        session.put.return_value.json.return_value = {"commit": {"sha": "new"}}
        snapshot = {"frequency": "yearly", "identifier": "2026"}
        self.assertEqual(publish_edition(snapshot, "<html/>", token="test", session=session)["action"], "skip")
        session.put.assert_not_called()
        self.assertEqual(publish_edition(snapshot, "<html/>", regenerate=True, token="test", session=session)["action"], "updated")
        self.assertEqual(session.put.call_args.kwargs["json"]["sha"], "old")
        with self.assertRaises(ValueError):
            publish_edition({"frequency": "weekly", "identifier": "2026-W01"}, "<html/>", regenerate=True, token="test", session=session)

    @patch("newsletter.run.publish_archive")
    @patch("newsletter.run.update_latest_manifest")
    @patch("newsletter.run.publish_edition")
    @patch("newsletter.run.generate")
    def test_annual_publication_does_not_change_email_latest(self, generate_mock, publish, latest, archive):
        generate_mock.return_value = ({"frequency": "yearly", "identifier": "2025", "counts": {}}, "<html/>", {})
        publish.return_value = {"action": "created"}
        archive.return_value = {"counts": {"yearly": 1}}
        with patch.object(sys, "argv", ["newsletter.run", "--frequency", "yearly", "--publish", "--year", "2025"]):
            main()
        publish.assert_called_once()
        latest.assert_not_called()
