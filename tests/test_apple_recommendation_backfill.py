import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.apple_recommendation_backfill import (
    SCOPES, STATUS, apply_delta, discover, make_delta, publish, write,
    load_caches, RECOVERY, MEDIA, Pacer, StageStop,
)


def empty():
    return {s: {} for s in SCOPES}


class AppleBackfillTests(unittest.TestCase):
    def test_merge_preserves_concurrent_changes_and_never_deletes(self):
        before = empty()
        before["queries"] = {"filmgraph|1": {"retryAt": 1}, "untouched": {"x": 1}}
        after = copy.deepcopy(before)
        after["queries"].pop("untouched")
        after["queries"]["filmgraph|1"] = {"retryAt": 2, "films": {}}
        after["queries"]["catalogue|2"] = {"items": [{"title": "New"}]}
        latest = copy.deepcopy(before)
        latest["queries"]["filmgraph|1"] = {"retryAt": 3, "films": {"film": ["Cast credit"]}}
        latest["queries"]["normal-publisher"] = {"retryAt": 4}
        self.assertEqual(apply_delta(latest, make_delta(before, after)), (1, 1))
        self.assertEqual(latest["queries"]["filmgraph|1"]["retryAt"], 3)
        self.assertIn("untouched", latest["queries"])
        self.assertIn("normal-publisher", latest["queries"])
        self.assertIn("catalogue|2", latest["queries"])

    def test_publish_checkpoint_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            proof = Path(tmp)
            write(proof / RECOVERY, {"schemaVersion": 1, "artists": {}, "playlistTracklists": {}})
            write(proof / MEDIA, {"schemaVersion": 1, "queries": {}})
            before = load_caches(proof)
            after = copy.deepcopy(before)
            after["queries"]["filmcard|test"] = {"card": {"title": "Film"}}
            artifact = proof / "delta.json"
            write(artifact, {"schemaVersion": 1, "delta": make_delta(before, after),
                             "status": {"state": "FIRST_PASS_COMPLETE", "updatedAt": 1}})
            publish(proof, artifact)
            self.assertEqual(load_caches(proof), after)
            self.assertFalse(discover(proof, artifact, 4))
            self.assertTrue((proof / STATUS).exists())

    def test_deadline_prevents_network_request(self):
        pacer = Pacer()
        with patch("urllib.request.urlopen") as fetch:
            with self.assertRaises(StageStop):
                pacer("https://itunes.apple.com/search")
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
