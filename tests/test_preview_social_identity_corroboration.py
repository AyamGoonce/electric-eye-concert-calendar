import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_social_identity_corroboration import preview, account_key


class SocialCorroborationTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(slug="example", name="Example Band", postId="123", title="Example Band in Paris",
                        articleUrl="https://www.electriceyerock.com/example", candidateOnly=True,
                        refs=[dict(platform="facebook", kind="post_owner_hint", url="https://www.facebook.com/ExampleBand")])
        self.registry = {"artists": {"example": {"name": "Example Band", "links": {}, "anchors": {}}}}
        self.authored = {"example": ("Example Band", {"123": dict(t=self.row["title"], u=self.row["articleUrl"], l=["Example Band"])})}
        self.mb = {"id1": {"name": "Example Band", "links": {"facebook": {"https://facebook.com/exampleband/"}}}}

    def evaluate(self):
        return preview(self.registry, self.authored, [self.row], self.mb)

    def test_exact_typed_account_and_direct_article(self):
        rows, stats = self.evaluate()
        self.assertEqual(stats["corroborated_candidate_artists"], 1)
        self.assertTrue(rows[0]["previewOnly"])
        self.assertEqual(self.registry["artists"]["example"]["links"], {})

    def test_reject_unrelated_owner(self):
        self.mb["id1"]["name"] = "Example Venue"
        self.assertEqual(self.evaluate()[0], [])

    def test_reject_shared_account(self):
        self.mb["id2"] = self.mb["id1"]
        self.assertEqual(self.evaluate()[0], [])

    def test_reject_existing_owner(self):
        self.registry["artists"]["another"] = {"name": "Another", "links": {"facebook": {"url": "https://facebook.com/ExampleBand"}}}
        self.assertEqual(self.evaluate()[0], [])

    def test_reject_post_without_account_and_stale_title(self):
        self.row["refs"][0]["kind"] = "post_needs_owner"
        self.assertEqual(self.evaluate()[0], [])
        self.row["refs"][0]["kind"] = "post_owner_hint"
        self.row["title"] = "Changed title"
        self.assertEqual(self.evaluate()[0], [])

    def test_preserve_youtube_channel_case(self):
        self.assertNotEqual(account_key("youtube","https://youtube.com/channel/UCabcdefghijklmnopqrstuv"),
                            account_key("youtube","https://youtube.com/channel/UCAbcdefghijklmnopqrstuv"))


if __name__ == "__main__":
    unittest.main()
