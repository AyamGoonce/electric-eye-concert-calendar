import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_archive_social_embeds import extract, reference, audit


class TestArchiveSocialEmbeds(unittest.TestCase):
    def test_typed_references(self):
        html = '''<blockquote class="instagram-media" data-instgrm-permalink="https://www.instagram.com/p/ABC123/?utm_source=ig_embed"></blockquote>
        <iframe src="https://www.facebook.com/plugins/post.php?href=https%3A%2F%2Fwww.facebook.com%2Fsomeband%2Fposts%2F123"></iframe>
        <iframe src="https://www.youtube-nocookie.com/embed/ABC123abc45"></iframe>
        <a href="https://www.youtube.com/@someband">Official</a>'''
        self.assertEqual(set(extract(html)), {
            ("facebook", "post_owner_hint", "https://www.facebook.com/someband"),
            ("instagram", "post_needs_owner", "https://www.instagram.com/p/ABC123/"),
            ("youtube", "video_needs_channel", "https://www.youtube.com/watch?v=ABC123abc45"),
            ("youtube", "profile_reference", "https://www.youtube.com/@someband")})

    def test_invalid_and_non_profile(self):
        for value in ("https://instagram.com.evil.example/band", "https://instagram.com/accounts/",
                      "https://youtube.com/watch?v=bad", "https://facebook.com/groups/123",
                      "https://user@instagram.com/band", "http://instagram.com/band"):
            self.assertIsNone(reference(value), value)

    def test_direct_author_only_unresolved(self):
        article = {"t": "Example Band at Paris", "u": "https://www.electriceyerock.com/example",
                   "l": ["Example Band"]}
        registry = {"example-band": {"name": "Example Band", "links": {}},
                    "resolved": {"name": "Resolved", "links": {"website": {}}}}
        authored = {"example-band": ("Example Band", {"123": article})}
        entry = {"title": {"$t": article["t"]}, "category": [{"term": "Example Band"}],
                 "content": {"$t": '<a href="https://instagram.com/venue">venue</a>'}}
        rows, stats = audit(registry, authored, [("123", entry), ("456", entry)])
        self.assertEqual(stats["archive_entries"], 2)
        self.assertEqual(stats["artists_with_social_references"], 1)
        self.assertTrue(rows[0]["candidateOnly"])
        self.assertEqual(rows[0]["refs"][0]["kind"], "profile_reference")
        entry["category"] = [{"term": "Unrelated"}]
        rows, stats = audit(registry, authored, [("123", entry)])
        self.assertEqual(rows, [])
        self.assertEqual(stats["stale_title_or_label"], 1)


if __name__ == "__main__":
    unittest.main()
