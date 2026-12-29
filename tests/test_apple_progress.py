import csv,json,tempfile,unittest,subprocess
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
            self.assertEqual(one["totals"]["fr"]["watchArticles"],0)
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
    def test_retired_records_cannot_reappear_from_stale_csv_or_payload(self):
        from scripts.apple_retired_posts import RETIRED_POST_IDS
        pid="9187717512217792694"
        self.assertIn(pid,RETIRED_POST_IDS)
        with tempfile.TemporaryDirectory() as d:
            proof=Path(d)
            with (proof/"apple-publication-status.csv").open("w") as f:
                w=csv.writer(f)
                w.writerow(["Blogger post ID","Article title","Article URL","Recovery / correction method"])
                w.writerow(["post-"+pid,"Retired","","test"])
                w.writerow(["post-1","Active","","test"])
            for ident in (pid,"1"):
                (proof/("apple-payload-"+ident+".js")).write_text("window.__EE_APPLE_STATIC_PAYLOAD__="+json.dumps({"postId":ident,"categories":[]})+";")
            (proof/"apple-progress.json").write_text(json.dumps({"history":[{"id":pid,"country":"fr"}]}))
            result=build(proof)
            self.assertEqual([r["id"] for r in result["articles"]],["1"])
            self.assertFalse(any(e["id"]==pid for e in result["history"]))
    def test_refresh_visible_feedback_and_cache_busting(self):
        html=(Path(__file__).resolve().parents[1]/"dashboard/apple-progress.html").read_text()
        start=html.index("function updatePublicationDelay(){")
        end=html.index("for(const c of countries)",start)
        refresh=html[start:end]
        harness=r"""
const assert=require("assert");
const controls=Object.fromEntries(["refresh","refresh-feedback","updated","publication-delay"].map(k=>[k,{}]));
const $=k=>controls[k],date=x=>x;
let data=null,draws=0,calls=[],next={updatedAt:"one",articles:[],totals:{},static:{},regional:{},read:{},discovery:{},history:[]};
let fail=false;
const draw=()=>draws++;
const fetch=async (url,opts)=>{
  calls.push(url);assert(url.startsWith("apple-progress.json?refresh="));assert.equal(opts.cache,"no-store");
  if(fail)throw Error("offline");
  return {ok:true,json:async()=>next};
};
"""
        checks=r"""
(async()=>{
 const task=refresh();assert.equal(controls.refresh.disabled,true);assert.match(controls["refresh-feedback"].textContent,/Checking/);
 await refresh();await task;assert.equal(calls.length,1);assert.equal(draws,1);
 assert.match(controls["refresh-feedback"].textContent,/Latest published snapshot loaded/);
 await refresh();assert.equal(draws,1);assert.match(controls["refresh-feedback"].textContent,/Already up to date/);
 next={...next,updatedAt:"two"};await refresh();assert.equal(draws,2);assert.equal(data.updatedAt,"two");
 fail=true;await refresh();assert.equal(data.updatedAt,"two");assert.match(controls["refresh-feedback"].textContent,/keeping the last loaded snapshot/);
 fail=false;await refresh();assert.equal(controls.refresh.disabled,false);assert.equal(controls.refresh.textContent,"Refresh now");assert.equal(controls["refresh-feedback"].className,"refresh-feedback");
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
        subprocess.run(["node","-e",harness+refresh+checks],check=True)
if __name__=="__main__":unittest.main()

