import json
import unittest
from datetime import datetime, timezone

from newsletter.schedule_watchdog import due_editions, needs_recovery, busy_or_cooling_down


class NewsletterWatchdogTests(unittest.TestCase):
    def test_due_after_grace_period_paris(self):
        self.assertEqual(due_editions(datetime(2026, 12, 14, 6, tzinfo=timezone.utc)), [])
        due = due_editions(datetime(2026, 12, 14, 7, tzinfo=timezone.utc))
        self.assertEqual([p["identifier"] for p in due], ["2026-W50"])
        self.assertEqual(due_editions(datetime(2026, 12, 15, 9, tzinfo=timezone.utc)), [])

    def test_both_due(self):
        due = due_editions(datetime(2027, 2, 1, 8, tzinfo=timezone.utc))
        self.assertEqual([p["frequency"] for p in due], ["weekly", "monthly"])

    def test_publication_and_approval_required(self):
        period = {"frequency": "weekly", "identifier": "2026-W50"}
        path = "weekly/2026-W50.html"
        approval = "approvals/weekly/2026-W50.json"
        files = {
            path: b"<html>edition</html>",
            approval: json.dumps(dict(period, campaign_id="123", notified_at="2026-12-14")),
            "latest.json": json.dumps({"editions": {"weekly": dict(period, path=path)}}),
        }
        self.assertFalse(needs_recovery(period, files.get))
        for key in list(files):
            value = files.pop(key)
            self.assertTrue(needs_recovery(period, files.get))
            files[key] = value

    def test_invalid_approval_fails_closed(self):
        with self.assertRaises(ValueError):
            needs_recovery({"frequency": "weekly", "identifier": "2026-W50"},
                           lambda path: b"{}" if path.startswith("approvals/") else None)

    def test_active_and_recent_runs(self):
        now = datetime(2026, 12, 14, 9, tzinfo=timezone.utc)
        self.assertTrue(busy_or_cooling_down([{"status": "queued"}], now))
        self.assertTrue(busy_or_cooling_down([{"status": "completed", "created_at": "2026-12-14T08:30:00Z"}], now))
        self.assertFalse(busy_or_cooling_down([{"status": "completed", "created_at": "2026-12-14T08:00:00Z"}], now))
