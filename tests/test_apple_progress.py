import csv,json,tempfile,unittest
from pathlib import Path
from scripts.apple_progress import build
class ProgressTests(unittest.TestCase):
    def test_baseline_and_actual_changes(self):
        with tempfile.TemporaryDirectory() as d:
            proof=Path(d)
            with (proof/"apple-publication-status.csv").open("w") as f:
                w=csv.writer(f);w.writerow(["Blogger post ID","Article title","Article URL","Recovery / correction method"]);w.writerow(["post-1","Example","https://www.electriceyerock.com/example","test"])
            path=proof/"apple-payload-1.js"
            p={"postId":"1","categories":[{"category":"LISTEN","items":[{"stableId":"A","title":"A"}]}]}
            def save(): path.write_text("window.__EE_APPLE_STATIC_PAYLOAD__="+json.dumps(p)+";")
            save()
            one=build(proof,"2026-01-01T00:00:00Z")
            self.assertEqual(one["history"],[])
            (proof/"apple-progress.json").write_text(json.dumps(one))
            p["generatedAt"]="2026-01-02";save()
            two=build(proof,"2026-01-02T00:00:00Z")
            self.assertEqual(two["history"],[])
            p["categories"][0]["items"][0]["stableId"]="B";save()
            three=build(proof,"2026-01-03T00:00:00Z")
            self.assertEqual(len(three["history"]),1)
            self.assertEqual(three["history"][0]["before"],[1,0,0])
            self.assertEqual(three["history"][0]["after"],[1,0,0])
            self.assertEqual(three["totals"]["us"]["pending"],1)
if __name__=="__main__":unittest.main()
