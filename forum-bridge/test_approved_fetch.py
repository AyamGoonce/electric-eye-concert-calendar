import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("approved_fetch", Path(__file__).with_name("approved-fetch.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ApprovedFetchTests(unittest.TestCase):
    def test_default_denies_before_any_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(m, "build_opener") as opener:
            with self.assertRaises(PermissionError):
                m.get(m.FEED, "application/rss+xml")
            opener.assert_not_called()

    def test_both_approval_fields_required(self):
        with patch.dict(os.environ, {"EE_FORUM_BRIDGE_MODE":"live-rss-and-public-thread-metadata"}, clear=True):
            with self.assertRaises(PermissionError):
                m.require_authorization()

    def test_public_board_metadata_only(self):
        page = b'<html><head><title>Black Sabbath | Electric Eye</title></head><body><div id="navigation-tree"><a href="/board/11/general-music-discussion">Music</a></div><div class="message">Do not retain this body</div></body></html>'
        row = {"title":"Black Sabbath"}
        self.assertEqual(m.verify_html(page,row),11)
        self.assertIsNone(m.verify_html(page.replace(b'/board/11/',b'/board/12/'),row))
        self.assertIsNone(m.verify_html(page.replace(b'class="message"',b'class="login"'),row))
        self.assertIsNone(m.verify_html(page,{"title":"Another artist"}))
        self.assertIsNone(m.verify_html(page.replace(b'id="navigation-tree"',b'id="unrelated"'),row))

    def test_feed_minimal_fields(self):
        data = b'<rss version="2.0"><channel><item><title>Black Sabbath</title><link>https://electriceye.freeforums.net/thread/1/topic</link><description>Do not retain</description></item></channel></rss>'
        self.assertEqual(m.parse_feed(data),[{"title":"Black Sabbath","url":"https://electriceye.freeforums.net/thread/1/topic"}])


if __name__ == "__main__":
    unittest.main()
