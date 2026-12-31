import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_authored_release_identity import inventory, preview
from apple_index_recovery import linked_album_row
import json


class ReleaseTitlePreviewTests(unittest.TestCase):
    def setUp(self):
        self.registry = {"artists": {"example": {"name": "Example Band", "links": {}, "anchors": {}}}}
        self.article = {"t": "Album Review: Example Band - Long Release", "u": "https://example.com/review",
                        "y": "album_review", "l": ["Example Band", "Long Release"]}
        self.authored = {"example": ("Example Band", {"123": self.article})}

    def test_exact_primary_artist(self):
        rows = inventory(self.registry, self.authored)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["releaseTitle"], "Long Release")
        self.article["t"] = "Album Review: Example Band & Another - Long Release"
        self.assertEqual(inventory(self.registry, self.authored), [])

    def test_no_eponymous_or_unlabelled_short_titles(self):
        self.article["t"] = "Album Review: Example Band - Example Band"
        self.assertEqual(inventory(self.registry, self.authored), [])
        self.article["t"] = "Album Review: Example Band - II"
        self.assertEqual(inventory(self.registry, self.authored), [])

    def test_exact_two_storefronts_conflicts_and_pending(self):
        rows = inventory(self.registry, self.authored)
        cache = {}
        for country in ("fr","us"):
            key = json.dumps(["example","123","Example Band","Long Release",country],ensure_ascii=False)
            raw = dict(wrapperType="collection",collectionId=1234,artistId=4567,artistName="Example Band",
                       collectionName="Long Release",collectionViewUrl=f"https://music.apple.com/{country}/album/long-release/1234",
                       artworkUrl100="https://is1-ssl.mzstatic.com/image/test.jpg")
            cache[key] = [linked_album_row(raw, "1234", country)]
        self.assertEqual(preview(self.registry,rows,cache)[1]["candidate_artists"],1)
        cache[key][0]["appleArtistId"] = "9876"
        self.assertEqual(preview(self.registry,rows,cache)[1]["conflicting_or_shared_id"],1)
        del cache[key]
        self.assertEqual(preview(self.registry,rows,cache)[1]["pending"],1)

if __name__ == "__main__":
    unittest.main()
