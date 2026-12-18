import json
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import sys
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "apple-related"
THEME = OUT / "Electric-Eye-Theme.xml"
CODE = OUT / "Code.gs"
FIXTURE = ROOT / "tests" / "fixtures" / "apple-related" / "2026-06-12--keb-mo-bataclan-paris-june-12th-2026.html"


def run_javascript(source):
    node = shutil.which("node")
    if node:
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "harness.js"
            source_path.write_text(source, encoding="utf-8")
            runner = (
                "const fs=require('fs'),vm=require('vm');"
                "const source=fs.readFileSync(process.argv[1],'utf8');"
                "const value=vm.runInNewContext(source,{console:{log:()=>{}}});"
                "if(value!==undefined)process.stdout.write(String(value));"
            )
            result = subprocess.run(
                [node, "-e", runner, str(source_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        return result.stdout.strip()

    osascript = shutil.which("osascript")
    if osascript:
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "harness.js"
            source_path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [osascript, "-l", "JavaScript", str(source_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        return result.stdout.strip()

    raise RuntimeError("JavaScript tests require Node.js or macOS JavaScript for Automation")


def check_javascript_syntax(source, label):
    node = shutil.which("node")
    if node:
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / f"{label}.js"
            source_path.write_text(source, encoding="utf-8")
            subprocess.run(
                [node, "--check", str(source_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        return

    osacompile = shutil.which("osacompile")
    if osacompile:
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / f"{label}.js"
            output_path = Path(directory) / f"{label}.scpt"
            source_path.write_text(source, encoding="utf-8")
            subprocess.run(
                [osacompile, "-l", "JavaScript", "-o", str(output_path), str(source_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        return

    raise RuntimeError("JavaScript syntax checks require Node.js or macOS osacompile")


class AppleRelatedDeliverableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(
            [sys.executable, str(ROOT / "tools/build_apple_related_deliverables.py")],
            cwd=ROOT,
            check=True,
        )
        cls.theme = THEME.read_text(encoding="utf-8")
        cls.code = CODE.read_text(encoding="utf-8")

    def run_apps_script(self, suffix):
        return run_javascript(self.code + "\n" + suffix)

    def test_theme_is_valid_xml_and_exposes_every_post_id(self):
        ET.parse(THEME)
        self.assertIn("expr:data-ee-post-id='data:post.id'", self.theme)
        self.assertNotIn("allowedPost", self.theme)

    def test_ready_payload_uses_positive_legacy_markers(self):
        self.assertIn('data-ee-legacy-apple-source', self.theme)
        self.assertIn('data-ee-legacy-apple-row', self.theme)
        self.assertIn('removeLegacySafeAffiliate();', self.theme)
        self.assertIn('if(!categories.length)return;', self.theme)
        self.assertIn('if(hasExistingSection())return;', self.theme)
        self.assertNotIn('querySelectorAll("[class*=sponsored]', self.theme)

    def test_keb_mo_fixture_contains_both_preserved_and_replaceable_apple_content(self):
        soup = BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "html.parser")
        legacy = [
            anchor
            for anchor in soup.select('a[href*="tv.apple.com"],a[href*="books.apple.com"]')
            if anchor.find("img")
        ]
        inline_music = [anchor for anchor in soup.select('a[href*="music.apple.com"]') if not anchor.find("img")]
        music_embeds = soup.select('iframe[src*="music.apple.com"],iframe[src*="embed.music.apple.com"]')
        unrelated_images = [
            image for image in soup.find_all("img")
            if not image.find_parent("a", href=re.compile(r"(?:tv|books)\.apple\.com"))
        ]
        self.assertGreater(len(legacy), 0)
        self.assertGreater(len(inline_music), 0)
        self.assertGreater(len(music_embeds), 0)
        self.assertGreater(len(unrelated_images), 0)
        self.assertIn('a[href*="tv.apple.com"],a[href*="books.apple.com"]', self.theme)
        self.assertNotIn('a[href*="music.apple.com"] img', self.theme)
        self.assertIn("ee-apple-music-embed-enhancer", self.theme)

    def test_keb_mo_positive_marker_replacement_preserves_editorial_content(self):
        soup = BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "html.parser")
        before_inline = len([a for a in soup.select('a[href*="music.apple.com"]') if not a.find("img")])
        before_embeds = len(soup.select('iframe[src*="music.apple.com"],iframe[src*="embed.music.apple.com"]'))
        before_photos = len([
            image for image in soup.find_all("img")
            if not image.find_parent("a", href=re.compile(r"(?:tv|books)\.apple\.com"))
        ])

        rows = []
        for anchor in soup.select('a[href*="tv.apple.com"],a[href*="books.apple.com"]'):
            if not anchor.find("img"):
                continue
            row = anchor.find_parent(class_="separator")
            if row is not None and row not in rows:
                rows.append(row)

        utilities = {
            "sponsored content",
            "sponsored item",
            "sponsored items",
            "click here to subscribe to apple tv",
            "subscribe to apple tv",
            "",
        }
        for row in rows:
            for direction in ("previous_sibling", "next_sibling"):
                node = getattr(row, direction)
                guard = 0
                while node is not None and guard < 6:
                    guard += 1
                    next_node = getattr(node, direction)
                    if not getattr(node, "name", None):
                        node = next_node
                        continue
                    has_media = node.select_one("img,iframe,video,audio,object,embed,form,table,ins.adsbygoogle")
                    text = " ".join(node.get_text(" ", strip=True).lower().split()).removesuffix(":")
                    if has_media or text not in utilities:
                        break
                    node.decompose()
                    node = next_node
            row.decompose()

        self.assertEqual(0, len(soup.select('a[href*="tv.apple.com"] img,a[href*="books.apple.com"] img')))
        self.assertNotIn("Sponsored content", soup.get_text(" ", strip=True))
        self.assertEqual(before_inline, len([a for a in soup.select('a[href*="music.apple.com"]') if not a.find("img")]))
        self.assertEqual(before_embeds, len(soup.select('iframe[src*="music.apple.com"],iframe[src*="embed.music.apple.com"]')))
        self.assertEqual(before_photos, len([
            image for image in soup.find_all("img")
            if not image.find_parent("a", href=re.compile(r"(?:tv|books)\.apple\.com"))
        ]))

    def test_empty_or_disabled_response_leaves_legacy_fallback(self):
        self.assertRegex(self.theme, r"if\(!CONFIG\.enabled\|\|!context\|\|!postBody\|\|hasExistingSection\(\)\)return")
        self.assertRegex(self.theme, r"if\(!categories\.length\)return;\s*removeLegacySafeAffiliate\(\);")
        self.assertIn('var page=eePublicPayloadPage_(eeGetPayload_(postId),category,offset,limit);', self.code)
        self.assertIn('if(page){', self.code)
        self.assertIn('settings.enabled && /^[0-9]+$/.test', self.code)

    def test_reader_endpoint_only_serves_stored_ready_payloads(self):
        start = self.code.index("function doGet(")
        do_get = self.code[start : self.code.index("function eeDiagnoseAppleArtistResolution", start)]
        self.assertIn("eeGetPayload_", do_get)
        self.assertNotIn("eeAppleSearch_", do_get)
        self.assertNotIn("eeGeneratePayload_", do_get)

    def test_worker_is_bounded_resumable_and_has_no_trigger_api(self):
        self.assertIn("function eeBackfillWorker()", self.code)
        self.assertIn("safeStartCutoff=started+180000", self.code)
        self.assertIn('EE_APPLE_BACKFILL_INDEX', self.code)
        self.assertIn("if(stalled>=2)break", self.code)
        self.assertIn("function eeBackfillStatus()", self.code)
        self.assertIn("retryCount>=2", self.code)
        self.assertNotIn("ScriptApp.newTrigger", self.code)
        self.assertNotIn("ScriptApp.getProjectTriggers", self.code)

    def test_ready_repair_worker_is_manual_and_does_not_own_a_trigger(self):
        self.assertIn("function eeReadyRepairContinuation_()", self.code)
        self.assertIn('productionTrigger:"eeDiscoverArtistsWorker"', self.code)
        self.assertIn("nextRunScheduled:false", self.code)
        self.assertNotIn("eeScheduleReadyRepairWorker_", self.code)
        self.assertNotIn("eeDeleteReadyRepairWorkerTriggers_", self.code)

    def test_live_single_trigger_orchestrator_rotates_all_maintenance_stages(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_PRODUCTION_GENERATION:"3",EE_APPLE_PRODUCTION_INDEX:"1",EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"0"},calls=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAppleSettings_=function(){return {enabled:true};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeProductionPayloadState_=function(){return {ready:{status:"READY",generationVersion:3,hasRecommendations:true}};};
eeFetchPosts_=function(start,size){return size===12?[{id:"ready"}]:[];};
eeDiscoverArtistsMaintenanceWorker_=function(){calls.push("DISCOVERY");return {status:"OK"};};
eeRefreshStaleArtistsMaintenanceWorker_=function(){calls.push("ENRICHMENT");return {status:"ENRICHMENT_REFRESHED"};};
eeAssembleArticlePayloadsMaintenanceWorker_=function(){calls.push("ASSEMBLY");return {status:"OK",readyWritten:1};};
var first=eeDiscoverArtistsWorker(),second=eeDiscoverArtistsWorker(),third=eeDiscoverArtistsWorker();
JSON.stringify({calls:calls,phases:[first.maintenance.phase,second.maintenance.phase,third.maintenance.phase],next:props.EE_APPLE_PRODUCTION_MAINTENANCE_PHASE,attempted:[first.attempted,second.attempted,third.attempted]});
''')
        self.assertEqual(
            '{"calls":["DISCOVERY","ENRICHMENT","ASSEMBLY"],'
            '"phases":["DISCOVERY","ENRICHMENT","ASSEMBLY"],"next":"0",'
            '"attempted":[0,0,0]}',
            result,
        )
    def test_production_batches_four_new_articles_without_parallel_workers(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_PRODUCTION_GENERATION:"3",EE_APPLE_PRODUCTION_INDEX:"1",EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"0"},processed=[],maintenance=[],leases=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAppleSettings_=function(){return {enabled:true};};
eeAcquireWorkerLease_=function(name){leases.push("acquire:"+name);return true;};
eeReleaseWorkerLease_=function(name){leases.push("release:"+name);};
eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeProductionPayloadState_=function(){return {};};
eeFetchPosts_=function(start,size){return size===12?[{id:"one"},{id:"two"},{id:"three"},{id:"four"},{id:"five"}]:[];};
eeProcessPost_=function(post){processed.push(post.id);return {categories:[{category:"LISTEN",items:[{stableId:post.id}]}]};};
eeDiscoverArtistsMaintenanceWorker_=function(){maintenance.push("DISCOVERY");return {status:"OK"};};
var result=eeDiscoverArtistsWorker();
JSON.stringify({attempted:result.attempted,ready:result.ready,newest:result.newestAttempted,processed:processed,maintenance:maintenance,leases:leases});
''')
        self.assertEqual(
            '{"attempted":4,"ready":4,"newest":4,'
            '"processed":["one","two","three","four"],'
            '"maintenance":["DISCOVERY"],'
            '"leases":["acquire:PRODUCTION","release:PRODUCTION"]}',
            result,
        )

    def test_production_batch_stops_when_headroom_is_insufficient(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_PRODUCTION_GENERATION:"3",EE_APPLE_PRODUCTION_INDEX:"1"},processed=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAppleSettings_=function(){return {enabled:true};};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeProductionPayloadState_=function(){return {};};
eeFetchPosts_=function(start,size){return size===12?[{id:"one"},{id:"two"}]:[];};
eeProcessPost_=function(post){processed.push(post.id);EE_APPLE_PRODUCTION_POST_HEADROOM_MS=EE_APPLE_PRODUCTION_TIME_LIMIT_MS;return {categories:[{category:"LISTEN",items:[{stableId:post.id}]}]};};
eeDiscoverArtistsMaintenanceWorker_=function(){return {status:"OK"};};
var result=eeDiscoverArtistsWorker();
JSON.stringify({attempted:result.attempted,processed:processed,maintenance:result.maintenance.phase});
''')
        self.assertEqual('{"attempted":1,"processed":["one"],"maintenance":"DISCOVERY"}', result)

    def test_production_maintenance_headroom_is_a_graceful_checkpoint(self):
        result=self.run_apps_script(r''' 
var props={EE_APPLE_PRODUCTION_GENERATION:String(EE_APPLE_CONFIG.generationVersion),EE_APPLE_PRODUCTION_INDEX:"37",EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"1"},released=false;
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;}};}};
eeAppleSettings_=function(){return {enabled:true};};
eeAcquireWorkerLease_=function(){return true;};
eeReleaseWorkerLease_=function(){released=true;};
eeProductionPayloadState_=function(){return {};};
eeFetchPosts_=function(cursor){return cursor===1?[]:[{id:"ready"}];};
eeProductionNeedsPost_=function(){return false;};
eeProductionCanStartPost_=function(){return false;};
eeRefreshStaleArtistsMaintenanceWorker_=function(){var e=new Error("APPLE_SEARCH_EXECUTION_HEADROOM");e.code="APPLE_SEARCH_EXECUTION_HEADROOM";e.retryable=true;throw e;};
var result=eeAppleRecommendationsProductionWorker();
JSON.stringify({status:result.status,cursor:props.EE_APPLE_PRODUCTION_INDEX,phase:props.EE_APPLE_PRODUCTION_MAINTENANCE_PHASE,released:released,retryLater:result.retryLater});
''')
        self.assertEqual('{"status":"TIME_LIMIT","cursor":"37","phase":"1","released":true,"retryLater":0}',result)

    def test_headroom_result_keeps_maintenance_phase(self):
        result=self.run_apps_script(r'''
var props={EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"1"};
var properties={getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;}};
eeRefreshStaleArtistsMaintenanceWorker_=function(){return {status:"HEADROOM",cursor:42};};
var result=eeProductionMaintenanceStep_(properties,Date.now()+60000);
JSON.stringify({status:result.status,phase:props.EE_APPLE_PRODUCTION_MAINTENANCE_PHASE,cursor:result.result.cursor});
''')
        self.assertEqual('{"status":"HEADROOM","phase":"1","cursor":42}',result)

    def test_maintenance_quota_exhaustion_preserves_phase_until_success(self):
        result = self.run_apps_script(r'''
var props = {EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"1"};
var calls = [];
var deadline = Date.now() + 60000;

var properties = {
  getProperty:function(key){return props[key]||"";},
  setProperty:function(key,value){props[key]=value;}
};

eeSetExecutionDeadline_=function(){};
eeDiscoverArtistsMaintenanceWorker_=function(){
  calls.push("DISCOVERY");
  return {status:"OK"};
};
eeRefreshStaleArtistsMaintenanceWorker_=function(){
  calls.push("ENRICHMENT");
  return {status:calls.length===1?"QUOTA_EXHAUSTED":"ENRICHMENT_REFRESHED"};
};
eeAssembleArticlePayloadsMaintenanceWorker_=function(){
  calls.push("ASSEMBLY");
  return {status:"OK"};
};

var first=eeProductionMaintenanceStep_(properties,deadline);
var afterFirst=props.EE_APPLE_PRODUCTION_MAINTENANCE_PHASE;
var second=eeProductionMaintenanceStep_(properties,deadline);
var afterSecond=props.EE_APPLE_PRODUCTION_MAINTENANCE_PHASE;

JSON.stringify({
  phases:[first.phase,second.phase],
  statuses:[first.status,second.status],
  afterFirst:afterFirst,
  afterSecond:afterSecond,
  calls:calls
});
''')
        self.assertEqual(
            '{"phases":["ENRICHMENT","ENRICHMENT"],'
            '"statuses":["QUOTA_EXHAUSTED","ENRICHMENT_REFRESHED"],'
            '"afterFirst":"1","afterSecond":"2",'
            '"calls":["ENRICHMENT","ENRICHMENT"]}',
            result,
        )

    def test_production_orchestrator_prioritizes_new_article_then_advances_enrichment(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_PRODUCTION_GENERATION:"3",EE_APPLE_PRODUCTION_INDEX:"1",EE_APPLE_PRODUCTION_MAINTENANCE_PHASE:"1"},processed=[],maintenance=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAppleSettings_=function(){return {enabled:true};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeProductionPayloadState_=function(){return {};};eeFetchPosts_=function(start,size){return size===12?[{id:"new",title:"New Artist"}]:[];};
eeProcessPost_=function(post){processed.push(post.id);return {categories:[{category:"LISTEN",items:[{stableId:"album"}]}]};};
eeRefreshStaleArtistsMaintenanceWorker_=function(){maintenance.push("ENRICHMENT");return {status:"ENRICHMENT_REFRESHED",artistKey:"new-artist"};};
var result=eeDiscoverArtistsWorker();JSON.stringify({attempted:result.attempted,ready:result.ready,newest:result.newestAttempted,processed:processed,maintenance:maintenance,phase:result.maintenance.phase});
''')
        self.assertEqual(
            '{"attempted":1,"ready":1,"newest":1,"processed":["new"],'
            '"maintenance":["ENRICHMENT"],"phase":"ENRICHMENT"}',
            result,
        )

    def test_legacy_trigger_names_are_idle_and_production_entry_is_unique(self):
        result = self.run_apps_script(
            'JSON.stringify({refresh:eeRefreshStaleArtistsWorker(),assembly:eeAssembleArticlePayloadsWorker()});'
        )
        self.assertEqual(
            '{"refresh":{"status":"LEGACY_TRIGGER_IDLE","productionTrigger":"eeDiscoverArtistsWorker"},'
            '"assembly":{"status":"LEGACY_TRIGGER_IDLE","productionTrigger":"eeDiscoverArtistsWorker"}}',
            result,
        )
        self.assertIn(
            "function eeDiscoverArtistsWorker() {return eeAppleRecommendationsProductionWorker();}",
            self.code,
        )

    def test_schema_upgrade_is_backward_compatible_and_debug_debris_removed(self):
        self.assertIn('sheet.getLastColumn() < 8', self.code)
        self.assertIn('setValue("retryCount")', self.code)
        for name in (
            "eeRetryBackfillFrom9",
            "eeDebugBackfill9",
            "eeDebugSignals9",
            "eeDebugAnalysis9",
            "eeFinalTest9",
        ):
            self.assertNotIn(name, self.code)

    def test_multi_artist_query_plan_guard_remains(self):
        self.assertIn("if ((analysis.primaryArtists || []).length > 1)", self.code)
        self.assertIn('query.intent === "ARTIST"', self.code)
        self.assertIn("primarySet[eeNorm_(query.term || \"\")]", self.code)

        harness = self.code + r'''
eeCachedEntityProfile_=function(){return null;};
eeAcquireEntityProfile_=function(){return null;};
eeAppleLabelFallbackArtists_=function(){return ["in flames","trivium"];};
var regressionPost={id:"1",title:"In Flames & Trivium Join Forces for Massive European Tour — Paris Date Announced",labels:["In Flames","Trivium"],content:"",url:""};
JSON.stringify(eeEntityHints_(regressionPost).primaryArtists);
'''
        self.assertEqual('["In Flames","Trivium"]', run_javascript(harness))

    def test_reviewed_floor_and_dolly_subjects_are_exact(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,artists:[
  {canonicalName:"Floor Jansen",slug:"floor-jansen",articleIds:[]},
  {canonicalName:"Dolly Parton",slug:"dolly-parton",articleIds:[]}
],articleOverrides:{
  "3124541008960499514":{primaryArtists:["Floor Jansen"],identityEvidence:["reviewed"]},
  "4579274501673632187":{primaryArtists:["Dolly Parton"],identityEvidence:["reviewed"]}
}};
JSON.stringify([
  eeFastArticleIdentity_({id:"3124541008960499514",title:"Floor Jansen releases new video + tour dates including Paris!"},registry).primaryArtists,
  eeFastArticleIdentity_({id:"4579274501673632187",title:"Friday's Playlist: Dolly Rocks"},registry).primaryArtists
]);
''')
        self.assertEqual('[["Floor Jansen"],["Dolly Parton"]]', result)

    def test_album_review_prefix_cannot_survive_as_pseudo_artist(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:["album review","concert review","news","obituary"],articleOverrides:{},artists:[
 {canonicalName:"Album Review",slug:"album-review",articleIds:["2600498605111547283","475473061760068991"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Alter Bridge",slug:"alter-bridge",articleIds:["2600498605111547283"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Kreator",slug:"kreator",articleIds:["475473061760068991"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"The Hellacopters",slug:"the-hellacopters",articleIds:["legacy-dash"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Obituary",slug:"obituary",articleIds:["obituary-band","death"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"BEAT",slug:"beat",articleIds:["beat"],reviewedArticleIds:[],ambiguityClass:"common_word",members:["Adrian Belew"]}
]};
function names(post){return eeFastArticleIdentity_(post,registry).primaryArtists;}
JSON.stringify({
 alter:names({id:"2600498605111547283",title:"Album Review: Alter Bridge - Alter Bridge",labels:["Album Review","Alter Bridge"],content:""}),
 kreator:names({id:"475473061760068991",title:"Album Review: Kreator - Krushers Of The World",labels:["Album Review","Kreator"],content:""}),
 legacyDash:names({id:"legacy-dash",title:"Album Review - The Hellacopters - Overdriver",labels:["Album Review","The Hellacopters"],content:""}),
 obituaryDeath:names({id:"death",title:"Frank Beard, ZZ Top drummer, dies aged 76",labels:["News","Obituary"],content:""}),
 obituaryBand:names({id:"obituary-band",title:"Obituary announce a new album",labels:["News","Obituary"],content:""}),
 beat:names({id:"beat",title:"BEAT announce Paris",labels:["BEAT"],content:"Adrian Belew discusses BEAT twice. BEAT."})
});
''')
        self.assertEqual(
            '{"alter":["Alter Bridge"],"kreator":["Kreator"],"legacyDash":["The Hellacopters"],'
            '"obituaryDeath":[],"obituaryBand":["Obituary"],"beat":["BEAT"]}',
            result,
        )

    def test_reviewed_structural_named_artist_association_remains_available(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:["obituary"],articleOverrides:{},artists:[
 {canonicalName:"Obituary",slug:"obituary",articleIds:["manual"],reviewedArticleIds:["manual"],ambiguityClass:"distinctive"}
]};
JSON.stringify(eeFastArticleIdentity_({id:"manual",title:"A reviewed feature",labels:[],content:""},registry).primaryArtists);
''')
        self.assertEqual('["Obituary"]', result)

    def test_playlist_identity_supports_multiple_article_local_artists(self):
        code = self.code
        self.assertIn("var playlistHits=[];", code)
        self.assertIn("playlistHits.slice(0,12)", code)
        self.assertIn(
            'evidence:["playlist article-local artist"]',
            code,
        )
        self.assertIn("if(!override&&!playlistArticle)", code)

    def test_unknown_explicit_title_artist_enters_resolution_queue(self):
        code = self.code
        self.assertIn("|bring|brings|headline|headlines)", code)
        self.assertIn("var unresolvedCandidate=", code)
        self.assertIn("!knownCandidate", code)
        self.assertIn(
            'evidence:["unresolved title-derived artist identity"]',
            code,
        )

    def test_named_artist_subject_suppresses_generic_rock_fallback(self):
        code = self.code
        self.assertIn("var hasNamedSubject=", code)
        self.assertIn(
            "if(!categories.length&&!hasNamedSubject)",
            code,
        )
        self.assertIn('"NAMED_SUBJECT_PENDING"', code)
        self.assertIn('"EMPTY_NAMED_SUBJECT_PENDING"', code)

    def test_identity_resolver_version_rewinds_existing_articles(self):
        code = self.code
        self.assertIn(
            'EE_APPLE_ARTICLE_IDENTITY_RESOLVER_VERSION',
            code,
        )
        self.assertIn(
            'properties.setProperty("EE_APPLE_IDENTITY_INDEX","1")',
            code,
        )
        self.assertIn(
            'properties.setProperty("EE_APPLE_ASSEMBLY_INDEX","1")',
            code,
        )
        self.assertIn(
            'properties.deleteProperty("EE_APPLE_IDENTITY_COMPLETE")',
            code,
        )

    def test_article_associations_cannot_define_primary_artist(self):
        code = self.code
        self.assertIn("var EE_APPLE_IDENTITY_RESOLVER_VERSION=7;", code)
        identity = code.split("function eeFastArticleIdentity_", 1)[1].split(
            "function eeArticleType_", 1
        )[0]

        self.assertIn("reviewedKnown ||", identity)
        self.assertNotIn("(!structuralArtist&&articleKnown)", identity)
        self.assertNotIn("articleKnown?120:", identity)
        self.assertNotIn(
            "existing artist-index article association",
            identity,
        )


    def test_exact_title_artist_outranks_shared_article_associations(self):
        self.assertIn(
            "if(titleMatches.length===1)matches=titleMatches;",
            self.code,
        )

    def test_fast_identity_rejects_polluted_paris_registry_entry(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:["concert","rock"],articleOverrides:{},artists:[
 {canonicalName:"Gyasi",slug:"gyasi",articleIds:["gyasi-post"],reviewedArticleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Paris",slug:"paris",articleIds:["gyasi-post"],reviewedArticleIds:[],ambiguityClass:"distinctive"}
]};
function identity(title){var analysis=eeFastArticleIdentity_({id:"gyasi-post",title:title,labels:["Concert","Gyasi","Paris","Rock"],content:"",url:""},registry);return {artists:analysis.primaryArtists,keys:analysis.primaryArtistKeys,parisEvidence:analysis.identityEvidence.some(function(item){return item.artistKey==="paris";})};}
JSON.stringify([
 identity("Gyasi back in Paris next month!"),
 identity("Gyasi returns to Paris in September!"),
 identity("Gyasi @ La Maroquinerie, Paris - October 12th, 2025")
]);
''')
        self.assertEqual(
            '[{"artists":["Gyasi"],"keys":["gyasi"],"parisEvidence":false},'
            '{"artists":["Gyasi"],"keys":["gyasi"],"parisEvidence":false},'
            '{"artists":["Gyasi"],"keys":["gyasi"],"parisEvidence":false}]',
            result,
        )

    def test_fast_identity_regression_matrix_and_ambiguous_names(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:["obituary","news","concert review"],articleOverrides:{},artists:[
 {canonicalName:"Obituary",slug:"obituary",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Sparks",slug:"sparks",aliases:[],articleIds:[],ambiguityClass:"common_word",members:["Ron Mael","Russell Mael"]},
 {canonicalName:"BEAT",slug:"beat",aliases:[],articleIds:[],ambiguityClass:"common_word",members:["Adrian Belew","Tony Levin","Steve Vai","Danny Carey"],associatedActs:["King Crimson"],keywords:["THRAK"]},
 {canonicalName:"Down",slug:"down",aliases:[],articleIds:[],ambiguityClass:"common_word"},
 {canonicalName:"Possessed",slug:"possessed",aliases:[],articleIds:[],ambiguityClass:"common_word"},
 {canonicalName:"The Cure",slug:"the-cure",aliases:[],articleIds:["known-cure"],ambiguityClass:"distinctive"},
 {canonicalName:"Shadow Of Intent",slug:"shadow-of-intent",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Kris Barras Band",slug:"kris-barras-band",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Monty Alexander",slug:"monty-alexander",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Killer Kin",slug:"killer-kin",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"GA-20",slug:"ga-20",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Anthrax",slug:"anthrax",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Hackett & Rothery",slug:"hackett-rothery",aliases:[],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Frank Beard",slug:"frank-beard",aliases:[],articleIds:[],ambiguityClass:"distinctive",associatedActs:["ZZ Top"]}
]};
function keys(post){return eeFastArticleIdentity_(post,registry).primaryArtistKeys;}
JSON.stringify({
  ordinary:keys({id:"1",title:"How to beat the heat",labels:[],content:""}),
  obituaryMetadata:keys({id:"obit-meta",title:"Frank Beard, ZZ Top drummer, dies aged 76",labels:["News","Obituary"],content:""}),
  obituaryBand:keys({id:"obit-band",title:"Obituary announce a new album",labels:["News","Obituary"],content:""}),
 ambiguousTitle:keys({id:"2",title:"BEAT returns",labels:[],content:""}),
 sparks:keys({id:"3",title:"Sparks return",labels:["Sparks"],content:"Ron Mael and Russell Mael discuss the record."}),
 beat:keys({id:"4",title:"BEAT announce Paris",labels:["BEAT","Adrian Belew","Tony Levin"],content:"Steve Vai revisits King Crimson and THRAK."}),
 down:keys({id:"5",title:"Down return",labels:["Down"],content:"Down make a new record. Down tour next year."}),
 possessed:keys({id:"6",title:"Possessed return",labels:["Possessed"],content:"Possessed recorded again. Possessed will tour."}),
 known:keys({id:"known-cure",title:"Festival news",labels:[],content:""}),
 multi:keys({id:"7",title:"Anthrax and GA-20 announce dates",labels:["Anthrax","GA-20"],content:""}),
 distinct:["Shadow Of Intent","Monty Alexander","Killer Kin","Hackett & Rothery"].map(function(name){return keys({id:"d"+name,title:name+" announce dates",labels:[name],content:""})[0];}),
 concert:keys({id:"8",title:"Kris Barras Band @ Le Trianon",labels:["Kris Barras Band"],content:""}),
 obituary:keys({id:"9",title:"R.I.P. Frank Beard",labels:["Frank Beard"],content:"The ZZ Top drummer has died."}),
 festival:keys({id:"10",title:"Full festival lineup announced",labels:["Festival","News"],content:"Many artists play."}),
 provisional:keys({id:"11",title:"New Artist @ La Maroquinerie",labels:["New Artist"],content:""})
});
''')
        self.assertEqual(
            '{"ordinary":[],"obituaryMetadata":["frank-beard"],"obituaryBand":["obituary"],"ambiguousTitle":[],"sparks":["sparks"],"beat":["beat"],'
            '"down":["down"],"possessed":["possessed"],"known":[],'
            '"multi":["anthrax","ga-20"],"distinct":["shadow-of-intent","monty-alexander","killer-kin","hackett-rothery"],"concert":["kris-barras-band"],'
            '"obituary":["frank-beard"],"festival":[],"provisional":["new-artist"]}',
            result,
        )

    def test_colon_title_artist_requires_registry_or_catalogue_evidence(self):
        result = self.run_apps_script(r"""
var registry={
  schemaVersion:1,
  structuralLabels:["news","festival","concert","review"],
  articleOverrides:{},
  artists:[]
};

eeArtistRegistry_=function(){return registry;};
eeAppleSettings_=function(){return {storefront:"FR"};};

eeAppleSearch_=function(query){
  if(query.term==="Sananda Maitreya"){
    return {results:[
      {
        artistName:"Sananda Maitreya",
        artistId:"12345",
        collectionId:"album-1",
        collectionName:"Album One"
      },
      {
        artistName:"Sananda Maitreya",
        artistId:"12345",
        collectionId:"album-2",
        collectionName:"Album Two"
      }
    ]};
  }
  return {results:[]};
};

function artists(title){
  return eeFastArticleIdentity_(
    {id:"test",title:title,labels:[],content:"",url:""},
    registry
  ).primaryArtists;
}

JSON.stringify({
  sananda:artists("Sananda Maitreya: An Intimate Night at Café de la Danse"),
  generic:artists("News: September concert announcements"),
  venue:artists("Bataclan: September concert announcements"),
  context:artists("Live in Paris: September concert announcements")
});
""")
        self.assertEqual(
            '{"sananda":["Sananda Maitreya"],"generic":[],"venue":[],"context":[]}',
            result,
        )
    def test_album_resolver_respects_approved_artist_mapping(self):
        result = self.run_apps_script(r'''
eeIdentityMappings_=function(){
  return [
    {alias:"The Darts",artistId:"1146114068",status:"APPROVED"},
    {alias:"The Darts",artistId:"1438562925",status:"REJECTED"}
  ];
};

var analysis={
  primaryArtists:["The Darts"],
  existingAppleArtistIds:["1523627235"]
};

var wrong=[
  {artistId:1523627235,artistName:"The Darts"},
  {artistId:1523627235,artistName:"The Darts"},
  {artistId:1523627235,artistName:"The Darts"}
];

var withApproved=wrong.concat([
  {artistId:1146114068,artistName:"The Darts"}
]);

var confirmed=eeResolveIdentity_(analysis,withApproved);
var absent=eeResolveIdentity_(analysis,wrong);

JSON.stringify({
  confirmedId:String(confirmed.artistId||""),
  confirmedLevel:confirmed.level,
  absentId:String(absent.artistId||""),
  absentLevel:absent.level,
  absentReason:absent.decisionReason,
  absentHardAmbiguity:absent.hardAmbiguity
});
''')
        self.assertEqual(
            '{"confirmedId":"1146114068",'
            '"confirmedLevel":"HIGH",'
            '"absentId":"",'
            '"absentLevel":"MODERATE",'
            '"absentReason":"APPROVED_IDENTITY_NOT_CONFIRMED",'
            '"absentHardAmbiguity":true}',
            result,
        )
    def test_approved_artist_mapping_overrides_conflicting_existing_id(self):
        result = self.run_apps_script(r'''
var mappings = [
  {alias:"The Darts",artistId:"1146114068",status:"APPROVED"},
  {alias:"The Darts",artistId:"1438562925",status:"REJECTED"}
];

eeIdentityMappings_=function(){return mappings;};

var artist={
  canonicalName:"The Darts",
  slug:"the-darts",
  ambiguityClass:"distinctive"
};

var analysis={
  primaryArtists:["The Darts"],
  existingAppleArtistIds:["1523627235"]
};

var candidates=[
  {artistId:1523627235,artistName:"The Darts"},
  {artistId:1146114068,artistName:"The Darts"}
];

var result=eeResolveDirectArtistIdentity_(
  artist,analysis,candidates,null,false,"","FR"
);

JSON.stringify({
  artistId:String(result.artistId||""),
  level:result.level,
  reason:result.decisionReason
});
''')
        self.assertEqual(
            '{"artistId":"1146114068","level":"HIGH",'
            '"reason":"TRUSTED_IDENTITY_MAPPING"}',
            result,
        )

    def test_artist_catalogue_reuse_avoids_repeat_discovery(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,articleOverrides:{},artists:[{canonicalName:"Sparks",slug:"sparks",aliases:[],articleIds:["1","2"],ambiguityClass:"common_word"}]};
eeArtistRegistry_=function(){return registry;};eePutArticleIdentity_=function(){};
var discovery=0,record={artistKey:"sparks",canonicalName:"Sparks",appleArtistId:"99",identityConfidence:"HIGH",status:"RESOLVED",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"album",title:"Album",relevanceScore:100}]}]}};
eeGetArtistCatalogue_=function(){return record;};eeDiscoverArtistCatalogue_=function(){discovery+=1;return record;};
eeAppleSettings_=function(){return {storefront:"FR"};};
var first=eeGeneratePayload_({id:"1",title:"Sparks",labels:[],content:"",url:"/1"});
var second=eeGeneratePayload_({id:"2",title:"Sparks",labels:[],content:"",url:"/2"});
JSON.stringify({discovery:discovery,first:first.categories[0].items.length,second:second.categories[0].items.length,version:second.generationVersion});
''')
        self.assertEqual('{"discovery":0,"first":1,"second":1,"version":3}', result)

    def test_unresolved_artist_recovery_keeps_identity_and_relationship_provenance_separate(self):
        self.assertIn("function eeTrustedArtistIdentityRecovery_", self.code)
        self.assertIn('"TRUSTED_ALIAS_APPLE_ARTIST"', self.code)
        self.assertIn("function eeRelationshipRecommendationProvenance_", self.code)
        self.assertIn('provenanceOnly&&categories.length?"RELATED"', self.code)
        self.assertIn('record.status==="RESOLVED"||record.status==="RELATED"', self.code)
        self.assertIn("recommendationProvenance", self.code)
        self.assertIn("profile.relatedArtists||[]", self.code)
        self.assertIn("profile.sideProjects||[]", self.code)
        self.assertIn("profile.members||[]", self.code)
        self.assertNotIn(
            "appleArtistId:relationshipProvenance",
            self.code,
        )
    def test_conflicting_approved_artist_id_requires_revalidation(self):
        result = self.run_apps_script(r'''
eeIdentityMappings_=function(){
  return [
    {alias:"The Darts",artistId:"1146114068",status:"APPROVED"},
    {alias:"The Darts",artistId:"1438562925",status:"REJECTED"}
  ];
};

var wrong={
  artistKey:"the-darts",
  canonicalName:"The Darts",
  appleArtistId:"1523627235",
  status:"RESOLVED",
  identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
};

var correct={
  artistKey:"the-darts",
  canonicalName:"The Darts",
  appleArtistId:"1146114068",
  status:"RESOLVED",
  identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
};

var unrelated={
  artistKey:"sparks",
  canonicalName:"Sparks",
  appleArtistId:"99",
  status:"RESOLVED",
  identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
};

JSON.stringify({
  wrongConflict:eeArtistHasConflictingApprovedId_(wrong),
  wrongNeedsResolution:eeArtistNeedsIdentityResolution_(wrong),
  correctConflict:eeArtistHasConflictingApprovedId_(correct),
  correctNeedsResolution:eeArtistNeedsIdentityResolution_(correct),
  unrelatedNeedsResolution:eeArtistNeedsIdentityResolution_(unrelated)
});
''')
        self.assertEqual(
            '{"wrongConflict":true,"wrongNeedsResolution":true,'
            '"correctConflict":false,"correctNeedsResolution":false,'
            '"unrelatedNeedsResolution":false}',
            result,
        )
    def test_registry_artist_id_conflict_requires_revalidation(self):
        result = self.run_apps_script(r'''
var registry={
  schemaVersion:1,
  articleOverrides:{},
  artists:[{
    canonicalName:"Cannibal Corpse",
    slug:"cannibal-corpse",
    appleArtistId:"28692971"
  }]
};
eeArtistRegistry_=function(){return registry;};
eeIdentityMappings_=function(){return [];};

var wrong={
  artistKey:"cannibal-corpse",
  canonicalName:"Cannibal Corpse",
  appleArtistId:"28917807",
  status:"RESOLVED",
  identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
};

var correct={
  artistKey:"cannibal-corpse",
  canonicalName:"Cannibal Corpse",
  appleArtistId:"28692971",
  status:"RESOLVED",
  identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION
};

JSON.stringify({
  wrongConflict:eeArtistHasConflictingApprovedId_(wrong),
  wrongNeedsResolution:eeArtistNeedsIdentityResolution_(wrong),
  correctConflict:eeArtistHasConflictingApprovedId_(correct),
  correctNeedsResolution:eeArtistNeedsIdentityResolution_(correct)
});
''')
        self.assertEqual(
            '{"wrongConflict":true,"wrongNeedsResolution":true,'
            '"correctConflict":false,"correctNeedsResolution":false}',
            result,
        )

    def test_direct_multi_primary_payload_can_replace_stale_single_subject(self):
        result = self.run_apps_script(r'''
var candidate={
  subject:{
    title:"Cannibal Corpse and Deicide at L’Olympia: A Night of Death and Blasphemy",
    primaryArtists:["Cannibal Corpse","Deicide"]
  },
  identity:{level:"HIGH",artistId:null},
  categories:[{
    category:"LISTEN",
    items:[{stableId:"deicide",creator:"Deicide"}]
  }]
};

var existing={
  subject:{
    title:"Cannibal Corpse and Deicide at L’Olympia: A Night of Death and Blasphemy",
    primaryArtists:["Cannibal Corpse"]
  },
  identity:{level:"HIGH",artistId:"28917807"},
  categories:[{
    category:"WATCH",
    items:[{stableId:"six-feet-under",creator:"Six Feet Under"}]
  }]
};

JSON.stringify({
  correction:eePayloadIdentityCorrection_(candidate,existing)
});
''')
        self.assertEqual('{"correction":true}', result)

    def test_direct_multi_primary_generation_is_not_collapsed_to_first_artist(self):
        self.assertIn("function eeDirectMultiPrimaryArticle_", self.code)
        self.assertIn(
            "directMultiPrimary=eeDirectMultiPrimaryArticle_(post,analysis)",
            self.code,
        )
        self.assertIn(
            "!catalogues.length||\n        directMultiPrimary",
            self.code,
        )

    def test_related_and_genre_supplements_are_capped_and_ranked_after_exact_subject(self):
        self.assertIn("function eeSupplementaryRelatedCatalogues_", self.code)
        self.assertIn("function eeAddSupplementaryListenItems_", self.code)
        self.assertIn("maxSupplement=4", self.code)
        self.assertIn('ranked.recommendationProvenance="RELATED_ARTIST"', self.code)
        self.assertIn('ranked.recommendationProvenance="GENRE_NEIGHBOR"', self.code)
        self.assertIn("recommendationExpansionVersion:2", self.code)
        self.assertIn("aSupplement-bSupplement", self.code)

    def test_ready_quality_accepts_explicit_supplement_provenance(self):
        self.assertIn('provenance==="RELATED_ARTIST"', self.code)
        self.assertIn('provenance==="GENRE_NEIGHBOR"', self.code)

    def test_i_am_morbid_and_cancer_are_pinned_to_reviewed_apple_ids(self):
        import json
        from pathlib import Path

        data=json.loads(
            (Path(__file__).parents[1]/
             "concert_calendar"/
             "artist_identity_overrides.json").read_text()
        )

        self.assertEqual(
            "1532401153",
            str(data["artists"]["I Am Morbid"]["appleArtistId"]),
        )
        self.assertEqual(
            "1434563614",
            str(data["artists"]["Cancer"]["appleArtistId"]),
        )
        self.assertIn(
            "Morbid Angel",
            data["artists"]["I Am Morbid"]["associatedActs"],
        )

    def test_theme_only_override_preserves_playlist_discovery_and_excludes_false_artist(self):
        result = self.run_apps_script(r'''
var registry={
  schemaVersion:1,
  structuralLabels:["playlist"],
  articleOverrides:{
    "5991223662652039773":{
      excludedArtists:["Marvel"],
      recommendationTheme:{
        label:"Marvel superheroes",
        mode:"THEME_PRIMARY",
        watchQueries:["Avengers","Iron Man","Black Panther"],
        maxWatchItems:6
      }
    }
  },
  artists:[
    {
      canonicalName:"Black Sabbath",
      slug:"black-sabbath",
      aliases:[],
      alternateSpellings:[],
      ambiguityClass:"distinctive",
      articleIds:[],
      reviewedArticleIds:[]
    },
    {
      canonicalName:"Marvel",
      slug:"marvel",
      aliases:[],
      alternateSpellings:[],
      ambiguityClass:"distinctive",
      articleIds:[],
      reviewedArticleIds:[]
    },
    {
      canonicalName:"Ozzy Osbourne",
      slug:"ozzy-osbourne",
      aliases:[],
      alternateSpellings:[],
      ambiguityClass:"distinctive",
      articleIds:[],
      reviewedArticleIds:[]
    }
  ]
};

var post={
  id:"5991223662652039773",
  title:"Friday's Playlist: With Great Power...",
  labels:["Friday's Playlist"],
  content:"Black Sabbath Marvel Ozzy Osbourne Black Sabbath Ozzy Osbourne"
};

var analysis=eeFastArticleIdentity_(post,registry);

JSON.stringify({
  artists:analysis.primaryArtists,
  type:analysis.articleType
});
''')
        self.assertIn('"Black Sabbath"', result)
        self.assertIn('"Ozzy Osbourne"', result)
        self.assertNotIn('"Marvel"', result)
        self.assertIn('"playlist"', result)

    def test_reviewed_theme_generates_explicit_watch_items(self):
        result = self.run_apps_script(r'''
eeArtistRegistry_=function(){
  return {
    articleOverrides:{
      "5991223662652039773":{
        recommendationTheme:{
          label:"Marvel superheroes",
          mode:"THEME_PRIMARY",
          watchQueries:["Avengers","Iron Man","Black Panther"],
          maxWatchItems:6
        }
      }
    }
  };
};

eeAppleTvSearch_=function(term,storefront){
  return [{
    stableId:"id-"+term,
    title:term,
    canonicalAppleUrl:"https://tv.apple.com/example/"+term,
    url:"https://tv.apple.com/example/"+term,
    recommendationProvenance:"THEME_WATCH",
    relevanceScore:130,
    category:"WATCH"
  }];
};

var items=eeRecommendationThemeWatchItems_({
  id:"5991223662652039773"
});

JSON.stringify(items.map(function(item){
  return {
    title:item.title,
    provenance:item.recommendationProvenance,
    mode:item.recommendationMode
  };
}));
''')
        self.assertIn('"title":"Avengers"', result)
        self.assertIn('"title":"Iron Man"', result)
        self.assertIn('"title":"Black Panther"', result)
        self.assertEqual(3, result.count('"provenance":"THEME_WATCH"'))
        self.assertEqual(3, result.count('"mode":"THEME_WATCH"'))

    def test_with_great_power_override_declares_marvel_theme(self):
        import json
        from pathlib import Path

        data=json.loads(
            (Path(__file__).parents[1]/
             "concert_calendar"/
             "artist_identity_overrides.json").read_text()
        )
        override=data["articleOverrides"]["5991223662652039773"]

        self.assertEqual(
            {"Marvel", "Black Sabbath", "Manowar", "Ozzy Osbourne"},
            set(override["excludedArtists"]),
        )
        self.assertEqual(
            ["Avengers","Iron Man","Black Panther"],
            override["recommendationTheme"]["watchQueries"],
        )
        self.assertEqual(
            "THEME_PRIMARY",
            override["recommendationTheme"]["mode"],
        )

    def test_reviewed_theme_replaces_larger_unrelated_ready_payload(self):
        result = self.run_apps_script(r'''
eeAppleSettings_=function(){return {storefront:"FR"};};
eeThemeFilmArtwork_=function(){return "";};
var post={id:"5991223662652039773",title:"Friday's Playlist: With Great Power...",url:"https://www.electriceyerock.com/2026/12/fridays-playlist-with-great-power.html",content:""};
var analysis={primaryArtists:[],primaryArtistKeys:[],articleType:"playlist",identityConfidence:"NONE"};
var candidate=eeAssemblePayloadFromCatalogues_(post,analysis,[]);
var prior={postId:post.id,storefront:"FR",subject:{primaryArtists:["Black Sabbath"]},
 identity:{level:"HIGH",artistId:"886834"},diagnostics:{ownershipVersion:2},
 categories:[{category:"WATCH",items:Array.from({length:28},function(_,i){return {stableId:"old"+i,title:"Unrelated "+i};})}]};
var incomplete=JSON.parse(JSON.stringify(candidate));incomplete.categories[0].items.pop();
JSON.stringify({mode:candidate.diagnostics.recommendationMode,
 count:candidate.categories[0].items.length,accept:eePayloadAtLeastAsUseful_(candidate,prior),
 complete:eeReviewedThemePayload_(candidate),incomplete:eeReviewedThemePayload_(incomplete),
 issues:eeReadyQualityIssues_(candidate,eeArtistRegistry_())});
''')
        self.assertEqual('{"mode":"THEME_PRIMARY","count":3,"accept":true,"complete":true,"incomplete":false,"issues":[]}', result)

    def test_resolved_catalogue_requires_nonempty_apple_artist_id(self):
        result = self.run_apps_script(r'''
JSON.stringify({
 blank:eeArtistNeedsIdentityResolution_({status:"RESOLVED",appleArtistId:"",identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION}),
 verified:eeArtistNeedsIdentityResolution_({status:"RESOLVED",appleArtistId:"123",identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION})
});
''')
        self.assertEqual('{"blank":true,"verified":false}', result)

    def test_high_confidence_without_apple_id_is_deferred_without_immediate_retry(self):
        result = self.run_apps_script(r'''
var saved=null,properties={};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeGetArtistCatalogue_=function(){return null;};
eePrimaryArtistIdentityPayload_=function(){return {identity:{level:"HIGH",artistId:""},categories:[{category:"LISTEN",items:[{stableId:"wrong",creator:"Example Artist"}]}],diagnostics:{}};};
eeGeneratePayloadLegacy_=eePrimaryArtistIdentityPayload_;eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"example-artist",canonicalName:"Example Artist"},{id:"post"},false,false);
JSON.stringify({status:record.status,savedStatus:saved.status,artistId:record.appleArtistId,error:record.error,categories:record.categories.length,retryAfter:!!record.retryAfter,immediateRetry:eeArtistNeedsIdentityResolution_(record)});
''')
        self.assertEqual('{"status":"DEFERRED","savedStatus":"DEFERRED","artistId":"","error":"APPLE_ARTIST_ID_UNRESOLVED","categories":1,"retryAfter":true,"immediateRetry":false}', result)

    def test_historical_ready_payload_requires_exact_evidence_and_one_agreed_artist_id(self):
        result = self.run_apps_script(r"""
var rows=[
 ["postId","","","","payload","status"],
 ["1","","","",JSON.stringify({subject:{primaryArtists:["Example Artist"]},identity:{level:"HIGH",artistId:"123"},categories:[{category:"LISTEN",items:[{stableId:"a",creator:"Example Artist",appleArtistId:"123"}]}]}),"READY"],
 ["2","","","",JSON.stringify({subject:{primaryArtists:["Example Artist"]},identity:{level:"HIGH",artistId:"123"},categories:[{category:"LISTEN",items:[{stableId:"b",appleArtistId:"123"}]}]}),"READY"],
 ["3","","","",JSON.stringify({subject:{primaryArtists:["Other Artist"]},identity:{level:"HIGH",artistId:"999"},categories:[{category:"LISTEN",items:[{stableId:"c"}]}]}),"READY"]
];
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return rows;}};}};};
eeDecodePayloadCell_=function(value){return JSON.parse(value);};
var agreed=eeHistoricalArtistCatalogueRecovery_({canonicalName:"Example Artist"});
rows.push(["4","","","",JSON.stringify({subject:{primaryArtists:["Example Artist"]},identity:{level:"HIGH",artistId:"456"},categories:[{category:"LISTEN",items:[{stableId:"d",creator:"Example Artist",appleArtistId:"456"}]}]}),"READY"]);
var conflict=eeHistoricalArtistCatalogueRecovery_({canonicalName:"Example Artist"});
JSON.stringify({agreed:agreed&&agreed.appleArtistId||"",conflict:conflict&&conflict.appleArtistId||""});
""")
        self.assertEqual('{"agreed":"123","conflict":""}', result)

    def test_historical_recovery_rejects_one_or_many_circular_contaminated_rows(self):
        result = self.run_apps_script(r'''
function recover(rows){
 eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"]].concat(rows);}};}};};
 eeDecodePayloadCell_=function(value){return JSON.parse(value);};
 var found=eeHistoricalArtistCatalogueRecovery_({canonicalName:"Target Artist"});
 return found&&found.appleArtistId||"";
}
function row(id){return ["post","","","",JSON.stringify({subject:{primaryArtists:["Target Artist"]},identity:{level:"HIGH",artistId:id},categories:[{category:"LISTEN",items:[{stableId:"unrelated",creator:"Different Artist",appleArtistId:"999"}]}]}),"READY"];}
JSON.stringify({one:recover([row("123")]),many:recover([row("123"),row("123"),row("123")])});
''')
        self.assertEqual('{"one":"","many":""}', result)

    def test_archive_repair_eligibility_tiers_require_independent_identity_evidence(self):
        result = self.run_apps_script(r'''
var base={taxonomy:"ORDINARY_SINGLE_SUBJECT",bloggerExists:true,authoritativeSubject:"Anthrax",authoritativeArtistKey:"anthrax",identityConfidence:"HIGH",cataloguePresent:true,catalogueResolved:true,catalogueArtistKey:"anthrax",catalogueArtistName:"Anthrax",catalogueAppleArtistId:"80417",payloadAppleArtistId:"80417",catalogueValid:true,exactSubjectEvidence:true,existingContentValid:true};
function classify(changes){var value={};Object.keys(base).forEach(function(key){value[key]=base[key];});Object.keys(changes||{}).forEach(function(key){value[key]=changes[key];});return eeArchiveRepairEligibility_(value);}
JSON.stringify({
 healthy:classify({}),
 anthraxLegacyContext:classify({contextPromotedAsArtist:true}),
 circular:classify({unprovenHistoricalRecovery:true}),
 matchingWithoutEvidence:classify({exactSubjectEvidence:false}),
 unresolved:classify({catalogueResolved:false,catalogueAppleArtistId:""}),
 playlist:classify({taxonomy:"PLAYLIST_MULTI_ARTIST"})
});
''')
        parsed = json.loads(result)
        self.assertEqual("B", parsed["healthy"]["tier"])
        self.assertTrue(parsed["healthy"]["preserveValidatedContent"])
        self.assertEqual("A", parsed["anthraxLegacyContext"]["tier"])
        self.assertIn("CONTEXT_PROMOTED_AS_ARTIST", parsed["anthraxLegacyContext"]["reasons"])
        self.assertTrue(parsed["anthraxLegacyContext"]["preserveValidatedContent"])
        self.assertEqual("A", parsed["circular"]["tier"])
        self.assertEqual("A", parsed["matchingWithoutEvidence"]["tier"])
        self.assertEqual("C", parsed["unresolved"]["tier"])
        self.assertEqual("D", parsed["playlist"]["tier"])

    def test_tattoo_planetarium_ownership_is_context_isolated_and_order_independent(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:["concert","news"],articleOverrides:{},artists:[
 {canonicalName:"Dopelord",slug:"dopelord",articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"The Varukers",slug:"the-varukers",aliases:["Varukers"],articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Whiplash",slug:"whiplash",articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Mondial du Tatouage",slug:"mondial-du-tatouage",articleIds:[],ambiguityClass:"distinctive"},
 {canonicalName:"Paris",slug:"paris",articleIds:[],ambiguityClass:"distinctive"}
]};
var posts={
 dopelord:{id:"5758447714051230467",title:"Dopelord @ Tattoo Planetarium, Paris",labels:["Dopelord","Concert"],content:"Mondial du Tatouage in Paris"},
 varukers:{id:"5310330220034938391",title:"Varukers @ Tattoo Planetarium, Paris",labels:["Varukers","Concert"],content:"Mondial du Tatouage in Paris"},
 whiplash:{id:"1969525538088714658",title:"Whiplash @ Tattoo Planetarium, Paris",labels:["Whiplash","Concert"],content:"Mondial du Tatouage in Paris"}
};
function processOrder(order){var out={};order.forEach(function(key){var a=eeFastArticleIdentity_(posts[key],registry);out[key]=[a.primaryArtists,a.primaryArtistKeys];});return out;}
JSON.stringify([processOrder(["dopelord","varukers","whiplash"]),processOrder(["whiplash","dopelord","varukers"]),processOrder(["varukers","whiplash","dopelord"])]);
''')
        runs = json.loads(result)
        expected = {
            "dopelord": [["Dopelord"], ["dopelord"]],
            "varukers": [["The Varukers"], ["the-varukers"]],
            "whiplash": [["Whiplash"], ["whiplash"]],
        }
        self.assertEqual([expected, expected, expected], runs)

    def test_anthrax_positive_control_preserves_exact_first_and_related_watch_read(self):
        result = self.run_apps_script(r'''
eeAppleSettings_=function(){return {storefront:"FR"};};
var analysis={primaryArtistKeys:["anthrax"],primaryArtists:["Anthrax"],people:[],identityConfidence:"HIGH",articleType:"video"};
var catalogue={artistKey:"anthrax",canonicalName:"Anthrax",appleArtistId:"80417",catalogue:{categories:[
 {category:"LISTEN",items:[{stableId:"related-listen",title:"Silver Linings",creator:"Charlie Benante",appleArtistId:"34782629",relevanceScore:999},{stableId:"direct-listen",title:"Among the Living",creator:"Anthrax",appleArtistId:"80417",relevanceScore:96}]},
 {category:"WATCH",items:[{stableId:"direct-watch",title:"Madhouse",creator:"Anthrax",appleArtistId:"80417",relevanceScore:88},{stableId:"related-watch",title:"Associated documentary",creator:"Scott Ian",appleArtistId:"34782634",relevanceScore:89}]},
 {category:"READ",items:[{stableId:"direct-read",title:"NOT: The Illustrated Oral History of Anthrax",creator:"Steve Kurth",appleArtistId:"585651829",relevanceScore:94},{stableId:"related-read",title:"I'm the Man",creator:"Scott Ian",appleArtistId:"34782634",relevanceScore:89}]}
]}};
var payload=eeAssemblePayloadFromCatalogues_({id:"5964845062172455760",title:"Check out the new Anthrax video here",content:"",url:"/anthrax"},analysis,[catalogue]);
JSON.stringify({owner:payload.subject.primaryArtists,keys:payload.diagnostics.artistKeys,categories:payload.categories.map(function(group){return [group.category,group.items.map(function(item){return item.stableId;}),group.items.map(function(item){return item.recommendationProvenance;})];})});
''')
        parsed = json.loads(result)
        self.assertEqual(["Anthrax"], parsed["owner"])
        self.assertEqual(["anthrax"], parsed["keys"])
        categories = {row[0]: row for row in parsed["categories"]}
        self.assertEqual("direct-listen", categories["LISTEN"][1][0])
        self.assertIn("related-watch", categories["WATCH"][1])
        self.assertIn("related-read", categories["READ"][1])
        self.assertEqual("EXACT_SUBJECT", categories["LISTEN"][2][0])
        self.assertIn("RELATIONSHIP_BACKFILL", categories["WATCH"][2])
        self.assertIn("RELATIONSHIP_BACKFILL", categories["READ"][2])

    def test_poisoned_resolved_catalogue_recovers_then_reuses_direct_results(self):
        result = self.run_apps_script(r'''
var registry={schemaVersion:1,structuralLabels:[],articleOverrides:{},artists:[{canonicalName:"Example Artist",slug:"example-artist",aliases:[],articleIds:["post"],ambiguityClass:"distinctive"}]};
var stored={artistKey:"example-artist",canonicalName:"Example Artist",appleArtistId:"",identityConfidence:"HIGH",status:"RESOLVED",identityResolverVersion:EE_APPLE_IDENTITY_RESOLVER_VERSION,catalogue:{categories:[{category:"LISTEN",items:[{stableId:"fallback",title:"Fallback",creator:"Other"}]}]}};
var primaryCalls=0,writes=0,historicalCalls=0,properties={};
eeArtistRegistry_=function(){return registry;};eePutArticleIdentity_=function(){};eeGetArtistCatalogue_=function(){return stored;};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeHistoricalArtistCatalogueRecovery_=function(artist){historicalCalls+=1;return {appleArtistId:"123",categories:[{category:"LISTEN",items:[{stableId:"direct",title:"Direct Album",creator:"Example Artist",appleArtistId:"123",relevanceScore:100}]}]};};
eePrimaryArtistIdentityPayload_=function(){primaryCalls+=1;throw new Error("DISCOVERY_SHOULD_NOT_RUN");};
eeGeneratePayloadLegacy_=function(){throw new Error("DEEP_DISCOVERY_NOT_REQUIRED");};
eePutArtistCatalogue_=function(record){writes+=1;record.identityResolverVersion=EE_APPLE_IDENTITY_RESOLVER_VERSION;stored=record;};
eeAppleSettings_=function(){return {storefront:"FR"};};eeAffiliateUrl_=function(category,url){return url;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var post={id:"post",title:"Example Artist returns",labels:["Example Artist"],content:"",url:"/post"};
var first=eeGeneratePayload_(post),second=eeGeneratePayload_(post);
JSON.stringify({primaryCalls:primaryCalls,writes:writes,historicalCalls:historicalCalls,storedStatus:stored.status,storedId:stored.appleArtistId,firstMode:first.diagnostics.recommendationMode,firstId:first.identity.artistId,firstItem:first.categories[0].items[0].stableId,secondMode:second.diagnostics.recommendationMode,secondItem:second.categories[0].items[0].stableId});
''')
        self.assertEqual('{"primaryCalls":0,"writes":1,"historicalCalls":1,"storedStatus":"RESOLVED","storedId":"123","firstMode":"ARTIST_RELATIONSHIP","firstId":"123","firstItem":"direct","secondMode":"ARTIST_RELATIONSHIP","secondItem":"direct"}', result)

    def test_minimal_pending_catalogue_is_ready_without_waiting_for_related_artist(self):
        result = self.run_apps_script(r'''
var puts=[],discoveries=[];
eeAppleSettings_=function(){return {enabled:true,storefront:"FR"};};
eeArtistRegistry_=function(){return {schemaVersion:1,articleOverrides:{},structuralLabels:[],artists:[
 {canonicalName:"Primary",slug:"primary",aliases:[],articleIds:["1"],ambiguityClass:"distinctive"},
 {canonicalName:"Related",slug:"related",aliases:[],articleIds:["1"],ambiguityClass:"distinctive"}
]};};
eePutArticleIdentity_=function(){};eeGetArtistCatalogue_=function(){return null;};
eeHistoricalArtistCatalogueRecovery_=function(){return null;};
eeDiscoverArtistCatalogue_=function(artist){discoveries.push(artist.slug);if(artist.slug==="related")throw new Error("RELATED_MUST_NOT_BLOCK");return {artistKey:"primary",canonicalName:"Primary",appleArtistId:"99",status:"RESOLVED",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"album",title:"Album",creator:"Primary"}]}],enrichment:{status:"PENDING"}}};};
eePutPayload_=function(post,payload,status){puts.push({status:status,payload:payload});};
var payload=eeProcessPost_({id:"1",title:"Primary and Related",labels:[],content:"",url:"/1"});
JSON.stringify({status:puts[0].status,discoveries:discoveries,items:payload.categories[0].items.length,enrichmentRequired:!!payload.enrichment});
''')
        self.assertEqual(
            '{"status":"READY","discoveries":["primary"],"items":1,"enrichmentRequired":false}',
            result,
        )

    def test_last_known_good_ready_rejects_empty_error_and_poorer_payload(self):
        result = self.run_apps_script(r'''
var existing={storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"a"},{stableId:"b"}]},{category:"WATCH",items:[{stableId:"v"}]}]},writes=[];
eeGetPayload_=function(){return existing;};eeEncodePayloadCell_=function(value){return JSON.stringify(value);};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"]];}};},getRange:function(){return {setValues:function(rows){writes.push(rows[0]);}};}};};
CacheService={getScriptCache:function(){return {remove:function(){}};}};
var post={id:"1",url:"/1"};
var empty=eePutPayload_(post,{storefront:"FR",categories:[]},"EMPTY","none",0);
var error=eePutPayload_(post,{storefront:"FR",categories:[]},"ERROR","failed",0);
var poorer=eePutPayload_(post,{storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"a"}]}]},"READY","",0);
var richer=eePutPayload_(post,{storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"a"},{stableId:"b"},{stableId:"c"}]},{category:"WATCH",items:[{stableId:"v"}]}]},"READY","",0);
JSON.stringify({empty:empty,error:error,poorer:poorer,writes:writes.length,lastStatus:writes[0][5]});
''')
        self.assertEqual(
            '{"empty":false,"error":false,"poorer":false,"writes":1,"lastStatus":"READY"}',
            result,
        )

    def test_quality_corrected_smaller_ready_can_replace_contaminated_larger_ready(self):
        result = self.run_apps_script(r'''
var existing={storefront:"FR",subject:{primaryArtists:["Primary"]},identity:{level:"HIGH",artistId:"1"},categories:[{category:"LISTEN",items:[{stableId:"a"},{stableId:"bad"}]},{category:"WATCH",items:[{stableId:"wrong"}]}]},writes=[];
eeGetPayload_=function(){return existing;};eeEncodePayloadCell_=function(value){return JSON.stringify(value);};
eeArtistRegistry_=function(){return {};};eeReadyQualityIssues_=function(payload){return payload===existing?["CONTAMINATED"]:[];};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"]];}};},getRange:function(){return {setValues:function(rows){writes.push(rows[0]);}};}};};
CacheService={getScriptCache:function(){return {remove:function(){},removeAll:function(){}};}};
var candidate={storefront:"FR",subject:{primaryArtists:["Primary"]},identity:{level:"HIGH",artistId:"1"},categories:[{category:"LISTEN",items:[{stableId:"a"}]}]};
var accepted=eePutPayload_({id:"1",url:"/1"},candidate,"READY","",0);
JSON.stringify({accepted:accepted,writes:writes.length,status:writes[0][5]});
''')
        self.assertEqual('{"accepted":true,"writes":1,"status":"READY"}', result)

    def test_rejected_generation_returns_the_ready_payload_that_remains_stored(self):
        result = self.run_apps_script(r'''
var retained={postId:"1",categories:[{category:"LISTEN",items:[{stableId:"old"}]}]};
eeAppleSettings_=function(){return {enabled:true};};
eeGeneratePayload_=function(){return {postId:"1",categories:[],diagnostics:{emptyClassification:"EMPTY_OTHER"}};};
eePutPayload_=function(){return false;};eeGetPayload_=function(){return retained;};
var result=eeProcessPost_({id:"1",url:"/1"},1);
JSON.stringify({item:result.categories[0].items[0].stableId,categories:result.categories.length});
''')
        self.assertEqual('{"item":"old","categories":1}', result)

    def test_compressed_ready_validity_decodes_instead_of_trusting_prefix(self):
        result = self.run_apps_script(r'''
eeDecodePayloadCell_=function(value){if(value==="GZIP64:bad")throw new Error("corrupt");return {categories:[{category:"LISTEN",items:[{stableId:"ok"}]}]};};
JSON.stringify({bad:eeStoredPayloadHasRecommendations_("GZIP64:bad"),good:eeStoredPayloadHasRecommendations_("GZIP64:good")});
''')
        self.assertEqual('{"bad":false,"good":true}', result)

    def test_minimal_ready_round_trips_through_existing_reader_boundary(self):
        result = self.run_apps_script(r'''
var rows=[["postId","canonicalUrl","generatedAt","storefront","payloadJson","status","error","retryCount"]];
var sheet={getLastRow:function(){return rows.length;},getLastColumn:function(){return 8;},getDataRange:function(){return {getValues:function(){return rows;}};},getRange:function(row,column,rowCount,columnCount){if(column===1&&columnCount===1)return {createTextFinder:function(value){return {matchEntireCell:function(){return this;},findAll:function(){var found=[];for(var i=1;i<rows.length;i++)if(String(rows[i][0])===String(value))found.push({getRow:(function(number){return function(){return number;};})(i+1)});return found;}};}};return {setValues:function(values){rows[row-1]=values[0];},setValue:function(){},getValues:function(){return [rows[row-1]];}};}};
eePayloadSheet_=function(){return sheet;};eeEncodePayloadCell_=function(value){return JSON.stringify(value);};eeDecodePayloadCell_=function(value){return JSON.parse(value);};
var cache={};CacheService={getScriptCache:function(){return {get:function(key){return cache[key]||null;},put:function(key,value){cache[key]=value;},remove:function(key){delete cache[key];}};}};
eeAppleSettings_=function(){return {enabled:true,storefront:"FR"};};eeApplePostAllowed_=function(){return true;};
eeGeneratePayload_=function(post){return {schemaVersion:1,generationVersion:3,postId:String(post.id),storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"album",title:"Album"}]}],diagnostics:{enrichment:"PENDING"}};};
ContentService={MimeType:{JSON:"JSON",JAVASCRIPT:"JS"},createTextOutput:function(text){return {text:text,setMimeType:function(){return this;}};}};
eeProcessPost_({id:"42",url:"/article"});
var stored=eeGetPayload_("42"),response=JSON.parse(doGet({parameter:{action:"payload",postId:"42"}}).text);
JSON.stringify({status:rows[1][5],stored:stored.categories[0].items[0].stableId,served:response.categories[0].items[0].stableId,diagnostics:Object.prototype.hasOwnProperty.call(response,"diagnostics")});
''')
        self.assertEqual(
            '{"status":"READY","stored":"album","served":"album","diagnostics":false}',
            result,
        )

    def test_no_subject_article_does_not_block_later_ready_article(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_ASSEMBLY_INDEX:"1"},writes=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeArticleIdentitySheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],["empty","",0,1,"[]","[]","NONE",false,"","other"],["ready","",0,1,'["artist"]','["Artist"]',"HIGH",false,"","other"]];}};}};};
eeGetArtistCatalogue_=function(key){return key==="artist"?{artistKey:"artist",canonicalName:"Artist",status:"RESOLVED",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"album",title:"Album"}]}],enrichment:{status:"PENDING"}}}:null;};
eeFetchPostById_=function(id){return {id:id,title:id,url:"/"+id,content:""};};eeAppleSettings_=function(){return {storefront:"FR"};};
eeGetPayload_=function(){return null;};eePutPayload_=function(post,payload,status){writes.push([post.id,status]);};
var worker=eeAssembleArticlePayloadsMaintenanceWorker_();JSON.stringify({processed:worker.processed,writes:writes,cursor:props.EE_APPLE_ASSEMBLY_INDEX});
''')
        self.assertEqual(
            '{"processed":2,"writes":[["ready","READY"]],"cursor":"1"}',
            result,
        )

    def test_assembler_skips_permanently_deleted_blogger_posts(self):
        self.assertIn("skippedMissingPost:0", self.code)
        self.assertIn(
            '==="Blogger post not found: "+postId',
            self.code,
        )
        self.assertIn("totals.skippedMissingPost+=1;", self.code)
        self.assertIn(
            'properties.setProperty("EE_APPLE_ASSEMBLY_INDEX",String(nextCursor));',
            self.code,
        )

    def test_assembler_is_bounded_and_resumes_without_apple_calls(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_ASSEMBLY_INDEX:"1"},logs=[],appleCalls=0,rows=[["header"]];
for(var index=1;index<=30;index+=1)rows.push([String(index),"",0,1,"[]","[]","NONE",false,"","other"]);
console.log=function(value){logs.push(JSON.parse(value));};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;}};}};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeArticleIdentitySheet_=function(){return {getDataRange:function(){return {getValues:function(){return rows;}};}};};
eeAppleSearch_=function(){appleCalls+=1;throw new Error("ASSEMBLY_MUST_NOT_CALL_APPLE");};
var first=eeAssembleArticlePayloadsMaintenanceWorker_(),firstCursor=props.EE_APPLE_ASSEMBLY_INDEX,second=eeAssembleArticlePayloadsMaintenanceWorker_();
JSON.stringify({firstProcessed:first.processed,firstSkipped:first.skippedNoSubject,firstCursor:firstCursor,secondProcessed:second.processed,secondCursor:props.EE_APPLE_ASSEMBLY_INDEX,appleCalls:appleCalls,logs:logs.length,nextCursor:logs[1].nextCursor});
''')
        self.assertEqual(
            '{"firstProcessed":25,"firstSkipped":25,"firstCursor":"26",'
            '"secondProcessed":5,"secondCursor":"1","appleCalls":0,"logs":2,"nextCursor":1}',
            result,
        )

    def test_stale_enrichment_does_not_restart_article_assembly(self):
        start = self.code.index("function eeRefreshStaleArtistsMaintenanceWorker_")
        end = self.code.index("function eeAssembleArticlePayloadsMaintenanceWorker_", start)
        refresh = self.code[start:end]
        self.assertNotIn(
            'setProperty("EE_APPLE_ASSEMBLY_INDEX","1")',
            refresh,
        )

    def test_article_context_reranks_cached_items_without_mutating_catalogue(self):
        result = self.run_apps_script(r'''
eeAppleSettings_=function(){return {storefront:"FR"};};
var source={categories:[{category:"LISTEN",items:[
 {stableId:"other",title:"Other Album",relevanceScore:100},
 {stableId:"focus",title:"Focus Album",relevanceScore:96}
]}]},analysis={primaryArtistKeys:["artist"],primaryArtists:["Artist"],people:[],identityConfidence:"HIGH",articleType:"album_review"};
var payload=eeAssemblePayloadFromCatalogues_({id:"1",title:"Album Review: Artist - Focus Album",content:"",url:""},analysis,[{artistKey:"artist",canonicalName:"Artist",catalogue:source}]);
JSON.stringify({order:payload.categories[0].items.map(function(item){return item.stableId;}),cached:source.categories[0].items[1].relevanceScore});
''')
        self.assertEqual('{"order":["focus","other"],"cached":96}', result)

    def test_upsert_is_idempotent_for_migration_rows(self):
        result = self.run_apps_script(r'''
var values=[["artistKey"],["sparks"]],writes=[];
var sheet={getDataRange:function(){return {getValues:function(){return values;}};},getRange:function(row,col,height,width){return {setValues:function(rows){writes.push(row);values[row-1]=rows[0];}};}};
eeUpsertRow_(sheet,0,"sparks",["sparks","Sparks"]);
eeUpsertRow_(sheet,0,"sparks",["sparks","Sparks updated"]);
JSON.stringify({writes:writes,rows:values.length,value:values[1][1]});
''')
        self.assertEqual('{"writes":[2,2],"rows":2,"value":"Sparks updated"}', result)

    def test_generation_two_seed_is_idempotent_and_selective(self):
        result = self.run_apps_script(r'''
var payload={schemaVersion:1,generationVersion:2,postId:"1",subject:{primaryArtists:["Sparks"]},identity:{level:"HIGH",artistId:"99"},categories:[{category:"LISTEN",items:[{stableId:"album"}]}]};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],["1","","","","encoded","READY"]];}};}};};
eeDecodePayloadCell_=function(){return payload;};eeArtistRegistry_=function(){return {artists:[{canonicalName:"Sparks",slug:"sparks"}]};};
var stored=null,puts=0;eeGetArtistCatalogue_=function(){return stored;};eePutArtistCatalogue_=function(record){puts+=1;stored=record;};
var first=eeSeedArtistCataloguesFromGeneration2(),second=eeSeedArtistCataloguesFromGeneration2();
JSON.stringify({first:first.seeded,second:second.seeded,puts:puts,status:stored.status});
''')
        self.assertEqual('{"first":1,"second":0,"puts":1,"status":"RESOLVED"}', result)

    def test_artist_discovery_has_per_artist_concurrency_lease(self):
        self.assertIn('var lease="CATALOGUE_"', self.code)
        self.assertIn('new Error("ARTIST_DISCOVERY_BUSY")', self.code)
        self.assertIn("eeReleaseWorkerLease_(lease)", self.code)

    def test_artist_discovery_emits_compact_per_artist_diagnostics(self):
        result = self.run_apps_script(r'''
var logs=[];console.log=function(value){logs.push(value);};
var saved=null,properties={};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeGetArtistCatalogue_=function(){return {status:"UNRESOLVED"};};
eePrimaryArtistIdentityPayload_=function(){
  var query=eeDiscoveryDiagnosticQuery_({term:"Sparks",entity:"musicArtist",category:"LISTEN"});
  eeDiscoveryDiagnosticAppleCall_();eeDiscoveryDiagnosticCacheHit_();
  eeDiscoveryDiagnosticCandidates_(query,{results:[{},{}]});
  eeDiscoveryDiagnosticDecision_(query,true,"QUALIFYING_RELATIONSHIP");
  eeDiscoveryDiagnosticDecision_(query,false,"NO_QUALIFYING_RELATIONSHIP");
  return {identity:{level:"HIGH",artistId:"99"},categories:[]};
};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"sparks",canonicalName:"Sparks"},{id:"post-1"},true);
var log=JSON.parse(logs[0]);
JSON.stringify({status:record.status,count:logs.length,type:log.type,artistKey:log.artistKey,canonicalName:log.canonicalName,appleCalls:log.appleCalls,cacheHits:log.cacheHits,terminalStatus:log.terminalStatus,terminalReason:log.terminalReason,stoppedBy:log.stoppedBy,elapsedIsNumber:typeof log.elapsedMs==="number",query:log.queries[0]});
''')
        self.assertEqual(
            '{"status":"RESOLVED","count":1,"type":"APPLE_ARTIST_DISCOVERY","artistKey":"sparks",'
            '"canonicalName":"Sparks","appleCalls":1,"cacheHits":1,"terminalStatus":"RESOLVED",'
            '"terminalReason":"PRIMARY_IDENTITY_CONFIDENT","stoppedBy":"","elapsedIsNumber":true,'
            '"query":{"term":"Sparks","entity":"musicArtist","category":"LISTEN","candidateCount":2,'
            '"accepted":1,"rejected":1,"reasons":{"QUALIFYING_RELATIONSHIP":1,"NO_QUALIFYING_RELATIONSHIP":1}}}',
            result,
        )

    def test_artist_discovery_diagnostics_report_retry_stop_without_changing_error(self):
        result = self.run_apps_script(r'''
var logs=[];console.log=function(value){logs.push(value);};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeGetArtistCatalogue_=function(){return {status:"UNRESOLVED"};};
eePrimaryArtistIdentityPayload_=function(){var error=new Error("APPLE_SEARCH_HTTP_429");error.code="APPLE_SEARCH_HTTP_429";error.retryable=true;throw error;};
var caught=null;try{eeDiscoverArtistCatalogue_({slug:"artist",canonicalName:"Artist"},{id:"post-1"},true);}catch(error){caught={code:error.code,retryable:error.retryable};}
var log=JSON.parse(logs[0]);
var stops=["APPLE_SEARCH_HTTP_403","APPLE_SEARCH_HTTP_429","APPLE_SEARCH_EXECUTION_HEADROOM","APPLE_RETRY_LATER_COOLDOWN"].map(function(code){return eeDiscoveryDiagnosticStopReason_({code:code});});
JSON.stringify({caught:caught,count:logs.length,status:log.terminalStatus,reason:log.terminalReason,stoppedBy:log.stoppedBy,stops:stops});
''')
        self.assertEqual(
            '{"caught":{"code":"APPLE_SEARCH_HTTP_429","retryable":true},"count":1,'
            '"status":"RETRY_LATER","reason":"APPLE_SEARCH_HTTP_429","stoppedBy":"429",'
            '"stops":["403","429","HEADROOM","COOLDOWN"]}',
            result,
        )

    def test_artist_discovery_diagnostics_are_wired_to_existing_calls_only(self):
        self.assertIn("eeDiscoveryDiagnosticAppleCall_();", self.code)
        self.assertIn("response=UrlFetchApp.fetch(url,options);", self.code)
        self.assertIn("if(eeAppleDailyQuotaError_(error))", self.code)
        self.assertIn("eeAppleDailyQuotaCooldown_(error);", self.code)
        self.assertLess(
            self.code.index("eeDiscoveryDiagnosticAppleCall_();"),
            self.code.index("response=UrlFetchApp.fetch(url,options);"),
        )
        self.assertEqual(2, self.code.count("if(cached){eeDiscoveryDiagnosticCacheHit_();"))
        self.assertIn("var queryDiagnostic=eeDiscoveryDiagnosticQuery_(query);", self.code)
        self.assertIn("eeDiscoveryDiagnosticCandidates_(queryDiagnostic,response);", self.code)

    def test_clear_primary_artist_resolves_before_exhaustive_enrichment(self):
        result = self.run_apps_script(r'''
var saved=null,legacyCalls=0,searches=[],properties={};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeGetArtistCatalogue_=function(){return {status:"UNRESOLVED"};};
eeArticleAnalysis_=function(){return {relationshipGraph:{nodes:[],edges:[]}};};
eeAppleSettings_=function(){return {storefront:"FR"};};
eeAppleSearch_=function(query){searches.push(query);return {results:[{artistId:"99",artistName:"Ariel Pink",wrapperType:"artist"}]};};
eeAppleLookup_=function(){return {results:[1,2,3].map(function(id){return {artistId:"99",artistName:"Ariel Pink",collectionId:id,collectionName:"Album "+id};})};};
eeAddCandidateToMap_=function(map,raw){if(!raw.collectionId)return false;map[String(raw.collectionId)]={stableId:String(raw.collectionId),category:"LISTEN",creator:raw.artistName,appleArtistId:raw.artistId,title:raw.collectionName,relevanceScore:96};return true;};
eeGeneratePayloadLegacy_=function(){legacyCalls+=1;throw new Error("EXHAUSTIVE_PATH_SHOULD_NOT_RUN");};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"ariel-pink",canonicalName:"Ariel Pink"},{id:"post-1"}),fixedNow=Date.parse(saved.staleAfter)+1;
JSON.stringify({status:record.status,artistId:record.appleArtistId,confidence:record.identityConfidence,searchCount:searches.length,query:{term:searches[0].term,entity:searches[0].entity,category:searches[0].category},legacyCalls:legacyCalls,staleImmediately:Date.parse(saved.staleAfter)<=fixedNow,schemaVersion:record.catalogue.schemaVersion,generationVersion:record.catalogue.generationVersion,categories:record.catalogue.categories.length});
''')
        self.assertEqual(
            '{"status":"RESOLVED","artistId":"99","confidence":"HIGH","searchCount":1,'
            '"query":{"term":"Ariel Pink","entity":"musicArtist","category":"LISTEN"},"legacyCalls":0,'
            '"staleImmediately":true,"schemaVersion":1,"generationVersion":3,"categories":1}',
            result,
        )

    def test_ambiguous_primary_artist_does_not_use_whole_article_fallback(self):
        result = self.run_apps_script(r'''
var saved=null,legacyCalls=0,searches=0,properties={};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeGetArtistCatalogue_=function(){return {status:"UNRESOLVED"};};
eeArticleAnalysis_=function(){return {relationshipGraph:{nodes:[],edges:[]}};};
eeAppleSettings_=function(){return {storefront:"FR"};};
eeAppleSearch_=function(){searches+=1;var rows=[];["11","22"].forEach(function(artistId){[1,2,3].forEach(function(id){rows.push({artistId:artistId,artistName:"Nails",collectionId:artistId+id,collectionName:"Album"});});});return {results:rows};};
eeAddCandidateToMap_=function(){return true;};
eeGeneratePayloadLegacy_=function(){legacyCalls+=1;return {identity:{level:"MODERATE",artistId:null},categories:[]};};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"nails",canonicalName:"Nails"},{id:"post-1"});
JSON.stringify({status:record.status,confidence:record.identityConfidence,primarySearches:searches,legacyCalls:legacyCalls,error:record.error});
''')
        self.assertEqual(
            '{"status":"AMBIGUOUS","confidence":"MODERATE","primarySearches":1,"legacyCalls":0,"error":""}',
            result,
        )
    def test_forced_refresh_revalidates_conflicting_approved_artist(self):
        result = self.run_apps_script(r'''
var saved=null, enrichmentCalls=0, resolutionCalls=0;
var properties={};

eeIdentityMappings_=function(){
  return [
    {alias:"The Darts",artistId:"1146114068",status:"APPROVED"}
  ];
};

eeAcquireWorkerLease_=function(){return true;};
eeReleaseWorkerLease_=function(){};

eeGetArtistCatalogue_=function(){
  return {
    artistKey:"the-darts",
    canonicalName:"The Darts",
    appleArtistId:"1523627235",
    identityConfidence:"HIGH",
    status:"RESOLVED",
    catalogue:{categories:[]}
  };
};

eeIncrementalResolvedEnrichment_=function(){
  enrichmentCalls+=1;
  throw new Error("WRONG_ARTIST_ENRICHMENT");
};

eePrimaryArtistIdentityPayload_=function(){
  resolutionCalls+=1;
  return {
    identity:{level:"HIGH",artistId:"1146114068"},
    categories:[{
      category:"LISTEN",
      items:[{
        stableId:"correct-release",
        appleArtistId:"1146114068",
        creator:"The Darts",
        title:"Correct Artist Release"
      }]
    }]
  };
};

eePutArtistCatalogue_=function(record){saved=record;};

PropertiesService={
  getScriptProperties:function(){
    return {
      getProperty:function(key){return properties[key]||"";},
      setProperty:function(key,value){properties[key]=value;}
    };
  }
};

var record=eeDiscoverArtistCatalogue_(
  {slug:"the-darts",canonicalName:"The Darts"},
  {id:"2142834135613944877"},
  true,
  false
);

JSON.stringify({
  enrichmentCalls:enrichmentCalls,
  resolutionCalls:resolutionCalls,
  appleArtistId:record.appleArtistId,
  savedArtistId:saved.appleArtistId,
  status:record.status
});
''')
        self.assertEqual(
            '{"enrichmentCalls":0,"resolutionCalls":1,'
            '"appleArtistId":"1146114068",'
            '"savedArtistId":"1146114068",'
            '"status":"RESOLVED"}',
            result,
        )
    def test_forced_refresh_finalizes_target_locked_enrichment_without_legacy_generation(self):
        result = self.run_apps_script(r'''
var saved=null,fastCalls=0,legacyCalls=0,enrichmentCalls=0,properties={};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
var existing={artistKey:"beat",canonicalName:"BEAT",appleArtistId:"99",identityConfidence:"HIGH",status:"RESOLVED",catalogue:{categories:[],enrichment:{status:"FINALIZE",completedQueries:[],totalQueries:1,pendingQueries:0}}};
eeGetArtistCatalogue_=function(){return existing;};
eeIncrementalResolvedEnrichment_=function(){enrichmentCalls+=1;return {readyForFinalization:true,categories:[{category:"WATCH",items:[{stableId:"associated",creator:"King Crimson",title:"Associated act film"}]}],enrichment:{status:"FINALIZE",completedQueries:["watch"],totalQueries:1,pendingQueries:0,lastError:""}};};
eePrimaryArtistIdentityPayload_=function(){fastCalls+=1;throw new Error("FAST_PATH_SHOULD_NOT_RUN_AFTER_FINALIZATION");};
eeGeneratePayloadLegacy_=function(){legacyCalls+=1;throw new Error("LEGACY_PATH_MUST_NOT_RUN");};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"beat",canonicalName:"BEAT",associatedActs:["King Crimson"]},{id:"post-1"},true);
JSON.stringify({status:record.status,fastCalls:fastCalls,legacyCalls:legacyCalls,enrichmentCalls:enrichmentCalls,category:record.catalogue.categories[0].category,item:record.catalogue.categories[0].items[0].stableId,enrichment:record.enrichment.status,staleAfter:saved.staleAfter||""});
''')
        self.assertEqual(
            '{"status":"RESOLVED","fastCalls":0,"legacyCalls":0,"enrichmentCalls":1,'
            '"category":"WATCH","item":"associated","enrichment":"COMPLETE","staleAfter":""}',
            result,
        )

    def test_incremental_enrichment_is_locked_to_catalogue_artist_not_whole_article(self):
        result = self.run_apps_script(r'''
var captured=null;
eeArticleAnalysis_=function(){throw new Error("WHOLE_ARTICLE_ANALYSIS_MUST_NOT_RUN");};
eeAppleSettings_=function(){return {storefront:"FR"};};
eeSearchPlan_=function(analysis){captured=analysis;return [];};
var existing={artistKey:"bowling-for-soup",canonicalName:"Bowling For Soup",appleArtistId:"111",catalogue:{categories:[],enrichment:{completedQueries:[]}}};
var progress=eeIncrementalResolvedEnrichment_({slug:"bowling-for-soup",canonicalName:"Bowling For Soup"},{id:"post-1",title:"Bowling For Soup + Simple Plan"},existing);
JSON.stringify({primary:captured.primaryArtists,nodes:captured.relationshipGraph.nodes.map(function(node){return node.name;}),artistIds:captured.existingAppleArtistIds,ready:progress.readyForFinalization});
''')
        self.assertEqual(
            '{"primary":["Bowling For Soup"],"nodes":["Bowling For Soup"],"artistIds":["111"],"ready":true}',
            result,
        )

    def test_catalogue_discovery_functions_do_not_call_whole_article_legacy_generator(self):
        start = self.code.index("function eeDiscoverArtistCatalogue_(")
        end = self.code.index("function eeNextStaleArtistIdentityRetryCandidate_", start)
        self.assertNotIn("eeGeneratePayloadLegacy_", self.code[start:end])
        start = self.code.index("function eeDiscoverArtistCatalogueReadOnly_(")
        end = self.code.index("function eeHistoricalArtistCatalogueRecovery_", start)
        self.assertNotIn("eeGeneratePayloadLegacy_", self.code[start:end])

    def test_resolved_enrichment_headroom_preserves_identity_and_partial_catalogue(self):
        result = self.run_apps_script(r'''
var saved=null,properties={},calls=[];
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
var existing={artistKey:"maceo-parker",canonicalName:"Maceo Parker",appleArtistId:"42",identityConfidence:"HIGH",status:"RESOLVED",musicBrainzId:"mb",catalogue:{categories:[],enrichment:{status:"PENDING",completedQueries:[],totalQueries:2,pendingQueries:2}}};
eeGetArtistCatalogue_=function(){return existing;};
eeArticleAnalysis_=function(){return {primaryArtists:["Maceo Parker"],people:[],associatedPeople:[],existingAppleArtistIds:["42"],relationshipGraph:{nodes:[],edges:[]}};};
eeAppleSettings_=function(){return {storefront:"FR"};};
eeSearchPlan_=function(){return [{category:"LISTEN",media:"music",entity:"album",term:"Maceo Parker",intent:"ARTIST",storefront:"FR"},{category:"WATCH",media:"music",entity:"musicVideo",term:"Maceo Parker",intent:"ARTIST",storefront:"FR"}];};
eeAppleSearch_=function(query){calls.push(query.category);if(query.category==="WATCH"){var error=new Error("APPLE_SEARCH_EXECUTION_HEADROOM");error.code="APPLE_SEARCH_EXECUTION_HEADROOM";error.retryable=true;throw error;}return {results:[{artistId:"42",artistName:"Maceo Parker",collectionId:"album-1",collectionName:"Life on Planet Groove"}]};};
eeAddCandidateToMap_=function(map,raw,query){map[query.category+":"+raw.collectionId]={stableId:raw.collectionId,category:query.category,creator:raw.artistName,title:raw.collectionName,relevanceScore:96};return true;};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"maceo-parker",canonicalName:"Maceo Parker"},{id:"post-1"},true);
JSON.stringify({status:record.status,artistId:record.appleArtistId,confidence:record.identityConfidence,error:record.error,calls:calls,categories:record.catalogue.categories.map(function(group){return [group.category,group.items.length];}),enrichment:record.catalogue.enrichment,savedStatus:saved.status});
''')
        self.assertEqual(
            '{"status":"RESOLVED","artistId":"42","confidence":"HIGH",'
            '"error":"APPLE_SEARCH_EXECUTION_HEADROOM","calls":["LISTEN","WATCH"],'
            '"categories":[["LISTEN",1]],"enrichment":{"status":"PENDING",'
            '"completedQueries":["LISTEN|music|album|maceo parker|FR"],"totalQueries":2,'
            '"pendingQueries":1,"lastError":"APPLE_SEARCH_EXECUTION_HEADROOM"},"savedStatus":"RESOLVED"}',
            result,
        )

    def test_partial_enrichment_resumes_after_completed_query(self):
        result = self.run_apps_script(r'''
var saved=null,properties={},calls=[];EE_APPLE_ENRICHMENT_QUERIES_PER_RUN=1;
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
var existing={artistKey:"artist",canonicalName:"Artist",appleArtistId:"42",identityConfidence:"HIGH",status:"RESOLVED",catalogue:{categories:[],enrichment:{status:"PENDING",completedQueries:[],totalQueries:3,pendingQueries:3}}};
eeGetArtistCatalogue_=function(){return existing;};eeArticleAnalysis_=function(){return {primaryArtists:["Artist"],relationshipGraph:{nodes:[],edges:[]}};};eeAppleSettings_=function(){return {storefront:"FR"};};
eeSearchPlan_=function(){return ["LISTEN","WATCH","READ"].map(function(category){return {category:category,media:category==="READ"?"ebook":"music",entity:category==="LISTEN"?"album":category==="WATCH"?"musicVideo":"ebook",term:"Artist",intent:"ARTIST",storefront:"FR"};});};
eeAppleSearch_=function(query){calls.push(query.category);return {results:[{artistId:"42",artistName:"Artist",collectionId:query.category,collectionName:query.category}]};};
eeAddCandidateToMap_=function(map,raw,query){map[query.category+":"+raw.collectionId]={stableId:raw.collectionId,category:query.category,creator:raw.artistName,title:raw.collectionName,relevanceScore:96};return true;};
eePutArtistCatalogue_=function(record){saved=record;};PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var first=eeDiscoverArtistCatalogue_({slug:"artist",canonicalName:"Artist"},{id:"post"},true);existing={artistKey:saved.artistKey,canonicalName:saved.canonicalName,appleArtistId:saved.appleArtistId,identityConfidence:saved.identityConfidence,status:saved.status,catalogue:saved.catalogue||{categories:saved.categories,enrichment:saved.enrichment}};existing.catalogue={categories:saved.categories,enrichment:saved.enrichment};
var second=eeDiscoverArtistCatalogue_({slug:"artist",canonicalName:"Artist"},{id:"post"},true);
JSON.stringify({calls:calls,firstCompleted:first.enrichment.completedQueries,secondCompleted:second.enrichment.completedQueries,categories:second.categories.map(function(group){return group.category;})});
''')
        self.assertEqual(
            '{"calls":["LISTEN","WATCH"],"firstCompleted":["LISTEN|music|album|artist|FR"],'
            '"secondCompleted":["LISTEN|music|album|artist|FR","WATCH|music|musicVideo|artist|FR"],'
            '"categories":["LISTEN","WATCH"]}',
            result,
        )

    def test_resolved_finalization_transport_failure_cannot_defer_identity(self):
        result = self.run_apps_script(r'''
var saved=null,properties={};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
var existing={artistKey:"artist",canonicalName:"Artist",appleArtistId:"42",identityConfidence:"HIGH",status:"RESOLVED",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"kept"}]}],enrichment:{status:"FINALIZE",completedQueries:["done"],totalQueries:1,pendingQueries:0}}};
eeGetArtistCatalogue_=function(){return existing;};eeIncrementalResolvedEnrichment_=function(){return {readyForFinalization:true,categories:[{category:"LISTEN",items:[{stableId:"new-progress"}]}],enrichment:{status:"FINALIZE",completedQueries:["done","new"],totalQueries:2,pendingQueries:0}};};
eeGeneratePayloadLegacy_=function(){var error=new Error("APPLE_SEARCH_HTTP_429");error.code="APPLE_SEARCH_HTTP_429";error.retryable=true;throw error;};
eePutArtistCatalogue_=function(record){saved=record;};PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
var record=eeDiscoverArtistCatalogue_({slug:"artist",canonicalName:"Artist"},{id:"post"},true);
JSON.stringify({status:record.status,artistId:record.appleArtistId,confidence:record.identityConfidence,item:record.catalogue.categories[0].items[0].stableId,enrichment:record.enrichment.status,error:record.error,savedStatus:saved.status});
''')
        self.assertEqual(
            '{"status":"RESOLVED","artistId":"42","confidence":"HIGH","item":"new-progress",'
            '"enrichment":"COMPLETE","error":"","savedStatus":"RESOLVED"}',
            result,
        )

    def test_exhausted_artist_discovery_is_persisted_as_terminal_error(self):
        result = self.run_apps_script(r'''
var saved=null,properties={},nextLevel="LOW",nextArtistId=null;
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeGetArtistCatalogue_=function(){return {status:"UNRESOLVED"};};
eePrimaryArtistIdentityPayload_=function(){return {identity:{level:nextLevel,artistId:nextArtistId},categories:[{category:"LISTEN",items:[{stableId:"wrong",creator:"Other Artist"}]}],diagnostics:{}};};
eeGeneratePayloadLegacy_=function(){throw new Error("LEGACY_PATH_MUST_NOT_RUN");};
eePutArtistCatalogue_=function(record){saved=record;};
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return properties[key]||"";},setProperty:function(key,value){properties[key]=value;}};}};
function attempt(level,artistId){nextLevel=level;nextArtistId=artistId;saved=null;var returned=eeDiscoverArtistCatalogue_({slug:"crimson-projekt",canonicalName:"Crimson ProjeKct"},{id:"post-1"},true);return {savedStatus:saved.status,savedConfidence:saved.identityConfidence,savedError:saved.error,savedCategories:saved.categories,returnedStatus:returned.status,returnedError:returned.error,catalogueCategories:returned.catalogue.categories};}
JSON.stringify({exhausted:attempt("LOW",null),plausible:attempt("MODERATE",null),confident:attempt("HIGH","123")});
''')
        self.assertEqual(
            '{"exhausted":{"savedStatus":"ERROR","savedConfidence":"LOW","savedError":"APPLE_ARTIST_DISCOVERY_EXHAUSTED",'
            '"savedCategories":[],"returnedStatus":"ERROR","returnedError":"APPLE_ARTIST_DISCOVERY_EXHAUSTED","catalogueCategories":[]},'
            '"plausible":{"savedStatus":"AMBIGUOUS","savedConfidence":"MODERATE","savedError":"","savedCategories":[],"returnedStatus":"AMBIGUOUS","returnedError":"","catalogueCategories":[]},'
            '"confident":{"savedStatus":"RESOLVED","savedConfidence":"HIGH","savedError":"","savedCategories":[],"returnedStatus":"RESOLVED","returnedError":"","catalogueCategories":[]}}',
            result,
        )

    def test_artist_discovery_cursor_advances_only_after_terminal_outcome(self):
        result = self.run_apps_script(r'''
function discoveryCase(rowStatus,failureAt,retryable){
  var props={EE_APPLE_ARTIST_DISCOVERY_INDEX:"1"},history=[],stored=[],fetches=0,discoveries=0;
  PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;if(key==="EE_APPLE_ARTIST_DISCOVERY_INDEX")history.push(value);},deleteProperty:function(key){delete props[key];}};}};
  var row=["artist","Artist",1,1,"","","",rowStatus,"","","","post-1",""];
  eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};
  eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
  eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){EE_APPLE_EXECUTION_DEADLINE=0;};
  eeArtistRegistry_=function(){return {artists:[{slug:"artist",canonicalName:"Artist"}]};};
  eeFetchPostById_=function(){fetches+=1;if(failureAt==="fetch"){var error=new Error("FETCH_FAILED");error.code="FETCH_FAILED";error.retryable=retryable;throw error;}return {id:"post-1"};};
  eeDiscoverArtistCatalogue_=function(){discoveries+=1;if(failureAt==="discover"){var error=new Error("DISCOVERY_FAILED");error.code="DISCOVERY_FAILED";error.retryable=retryable;throw error;}stored.push("RESOLVED");return {status:"RESOLVED"};};
  eePutArtistCatalogue_=function(record){stored.push(record.status);};
  var workerResult=eeDiscoverArtistsMaintenanceWorker_();
  return {status:workerResult.status,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,history:history,stored:stored,fetches:fetches,discoveries:discoveries};
}
JSON.stringify({
  resolved:discoveryCase("RESOLVED","",false),
  success:discoveryCase("UNRESOLVED","",false),
  retryFetch:discoveryCase("UNRESOLVED","fetch",true),
  retryDiscovery:discoveryCase("UNRESOLVED","discover",true),
  fatalFetch:discoveryCase("UNRESOLVED","fetch",false)
});
''')
        self.assertEqual(
            '{"resolved":{"status":"OK","cursor":"2","history":["2"],"stored":[],"fetches":0,"discoveries":0},'
            '"success":{"status":"OK","cursor":"2","history":["1","2"],"stored":["RESOLVED"],"fetches":1,"discoveries":1},'
            '"retryFetch":{"status":"RETRY_LATER","cursor":"1","history":["1","1"],"stored":["UNRESOLVED"],"fetches":1,"discoveries":0},'
            '"retryDiscovery":{"status":"RETRY_LATER","cursor":"1","history":["1","1"],"stored":["UNRESOLVED"],"fetches":1,"discoveries":1},'
            '"fatalFetch":{"status":"OK","cursor":"2","history":["1","2"],"stored":["ERROR"],"fetches":1,"discoveries":0}}',
            result,
        )

    def test_retryable_artist_failures_pin_and_terminal_error_allows_later_rows(self):
        result = self.run_apps_script(r'''
function workerHarness(rows,discover){
  var props={EE_APPLE_ARTIST_DISCOVERY_INDEX:"1"},calls=[],stored=[];
  PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
  eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"]].concat(rows);}};}};};
  eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
  eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){EE_APPLE_EXECUTION_DEADLINE=0;};
  eeFetchPostById_=function(id){return {id:id};};
  eeArtistRegistry_=function(){return {artists:rows.map(function(row){return {slug:row[0],canonicalName:row[1]};})};};
  eeDiscoverArtistCatalogue_=function(artist,post){calls.push(artist.slug);return discover(artist,post);};
  eePutArtistCatalogue_=function(record){stored.push([record.artistKey,record.status,record.identityConfidence,record.error]);};
  var workerResult=eeDiscoverArtistsMaintenanceWorker_();return {status:workerResult.status,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,calls:calls,stored:stored};
}
function row(key){return [key,key,1,1,"","","","UNRESOLVED","","","","post-"+key,""];}
function transient(code){return workerHarness([row("first")],function(){var error=new Error(code);error.code=code;error.retryable=true;throw error;});}
var queue=workerHarness([row("dead-end"),row("later")],function(artist){return artist.slug==="dead-end"?{status:"ERROR",error:"APPLE_ARTIST_DISCOVERY_EXHAUSTED"}:{status:"RESOLVED"};});
JSON.stringify({http403:transient("APPLE_SEARCH_HTTP_403"),http429:transient("APPLE_SEARCH_HTTP_429"),headroom:transient("APPLE_SEARCH_EXECUTION_HEADROOM"),queue:queue});
''')
        self.assertEqual(
            '{"http403":{"status":"RETRY_LATER","cursor":"1","calls":["first"],"stored":[["first","UNRESOLVED","UNRESOLVED","APPLE_SEARCH_HTTP_403"]]},'
            '"http429":{"status":"RETRY_LATER","cursor":"1","calls":["first"],"stored":[["first","UNRESOLVED","UNRESOLVED","APPLE_SEARCH_HTTP_429"]]},'
            '"headroom":{"status":"RETRY_LATER","cursor":"1","calls":["first"],"stored":[["first","UNRESOLVED","UNRESOLVED","APPLE_SEARCH_EXECUTION_HEADROOM"]]},'
            '"queue":{"status":"OK","cursor":"3","calls":["dead-end","later"],"stored":[]}}',
            result,
        )

        worker = self.code[
            self.code.index("function eeDiscoverArtistsMaintenanceWorker_") :
            self.code.index("function eeRefreshStaleArtistsMaintenanceWorker_")
        ]
        for field in ("artistKey", "canonicalName", "terminalStatus", "errorReason", "nextCursor"):
            self.assertIn(field, worker)

    def test_stale_catalogues_have_an_independent_bounded_refresh_worker(self):
        worker = self.code[self.code.index("function eeRefreshStaleArtistsMaintenanceWorker_") : self.code.index("function eeAssembleArticlePayloadsMaintenanceWorker_")]
        self.assertIn("EE_APPLE_STALE_REFRESH_INDEX", worker)
        self.assertIn('eeDiscoverArtistCatalogue_(artist,post,isVerifiedResolved)', worker)
        self.assertNotIn('properties.setProperty("EE_APPLE_ASSEMBLY_INDEX","1")', worker)
        self.assertIn('status:"DEFERRED"', worker)
        self.assertIn('isVerifiedResolved?"ENRICHMENT_REFRESHED"', worker)
        self.assertIn('isDeferred?"DEFERRED_RETRIED":"IDENTITY_RETRIED"', worker)

    def test_legacy_stale_resolved_row_routes_to_resumable_enrichment(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_STALE_REFRESH_INDEX:"1"},forceValues=[];
var row=["lauryn-hill","Ms. Lauryn Hill",1,1,"99","mb","HIGH","RESOLVED",{categories:[{category:"LISTEN",items:[{stableId:"existing"}]}]},"","2000-01-01T00:00:00.000Z","post","",0,"",""];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeArtistRegistry_=function(){return {artists:[{slug:"lauryn-hill",canonicalName:"Ms. Lauryn Hill",ambiguityClass:"distinctive"}]};};eeFetchPostById_=function(){return {id:"post"};};
eeDiscoverArtistCatalogue_=function(artist,post,forceRefresh){forceValues.push(forceRefresh);return {status:"RESOLVED"};};
var worker=eeRefreshStaleArtistsMaintenanceWorker_();JSON.stringify({status:worker.status,terminalStatus:worker.terminalStatus,forceValues:forceValues,cursor:props.EE_APPLE_STALE_REFRESH_INDEX,assembly:props.EE_APPLE_ASSEMBLY_INDEX});
''')
        self.assertEqual(
            '{"status":"ENRICHMENT_REFRESHED","terminalStatus":"RESOLVED",'
            '"forceValues":[true],"cursor":"2"}',
            result,
        )

    def test_nonstale_resolved_listen_only_row_is_immediately_enrichment_eligible(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_STALE_REFRESH_INDEX:"1"},forceValues=[];
var catalogue={categories:[{category:"LISTEN",items:[{stableId:"existing"}]}],enrichment:{status:"PENDING",completedQueries:[],pendingQueries:2}};
var row=["artist","Artist",1,1,"99","mb","HIGH","RESOLVED",catalogue,"","2999-01-01T00:00:00.000Z","post","",0,"",""];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};eeDecodePayloadCell_=function(value){return value;};
eeArtistRegistry_=function(){return {artists:[{slug:"artist",canonicalName:"Artist",ambiguityClass:"distinctive"}]};};eeFetchPostById_=function(){return {id:"post"};};
eeDiscoverArtistCatalogue_=function(artist,post,forceRefresh){forceValues.push(forceRefresh);return {status:"RESOLVED"};};
var worker=eeRefreshStaleArtistsMaintenanceWorker_();JSON.stringify({status:worker.status,forceValues:forceValues,assembly:props.EE_APPLE_ASSEMBLY_INDEX});
''')
        self.assertEqual(
            '{"status":"ENRICHMENT_REFRESHED","forceValues":[true]}',
            result,
        )

    def test_refresh_transport_failure_preserves_legacy_resolved_identity(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_STALE_REFRESH_INDEX:"1"},saved=null;
var oldCatalogue={categories:[{category:"LISTEN",items:[{stableId:"existing"}]}]};
var row=["maceo-parker","Maceo Parker",1,1,"42","mb","HIGH","RESOLVED",oldCatalogue,"","2000-01-01T00:00:00.000Z","post","",0,"",""];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};
eeArtistRegistry_=function(){return {artists:[{slug:"maceo-parker",canonicalName:"Maceo Parker",ambiguityClass:"distinctive"}]};};eeFetchPostById_=function(){return {id:"post"};};eeDecodePayloadCell_=function(value){return value;};
eeDiscoverArtistCatalogue_=function(){var error=new Error("APPLE_SEARCH_EXECUTION_HEADROOM");error.code="APPLE_SEARCH_EXECUTION_HEADROOM";error.retryable=true;throw error;};eePutArtistCatalogue_=function(record){saved=record;};
var worker=eeRefreshStaleArtistsMaintenanceWorker_();JSON.stringify({workerStatus:worker.status,terminalStatus:worker.terminalStatus,savedStatus:saved.status,artistId:saved.appleArtistId,confidence:saved.identityConfidence,item:saved.categories[0].items[0].stableId,enrichment:saved.enrichment.status,error:saved.error});
''')
        self.assertEqual(
            '{"workerStatus":"ENRICHMENT_PENDING","terminalStatus":"RESOLVED",'
            '"savedStatus":"RESOLVED","artistId":"42","confidence":"HIGH","item":"existing",'
            '"enrichment":"PENDING","error":"APPLE_SEARCH_EXECUTION_HEADROOM"}',
            result,
        )

    def test_clear_identity_transport_retry_is_short_and_ambiguous_identity_defers(self):
        result = self.run_apps_script(r'''
function identityCase(ambiguityClass){
  var props={EE_APPLE_ARTIST_DISCOVERY_INDEX:"1"},saved=null,row=["artist","Artist",1,1,"","","UNRESOLVED","UNRESOLVED","","","","post","",2,"",""];
  PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
  eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){};eeFetchPostById_=function(){return {id:"post"};};
  eeArtistRegistry_=function(){return {artists:[{slug:"artist",canonicalName:"Artist",ambiguityClass:ambiguityClass}]};};eeDiscoverArtistCatalogue_=function(){var error=new Error("APPLE_SEARCH_HTTP_429");error.code="APPLE_SEARCH_HTTP_429";error.retryable=true;throw error;};eePutArtistCatalogue_=function(record){saved=record;};
  var worker=eeDiscoverArtistsMaintenanceWorker_(),retryMinutes=ambiguityClass==="common_word"?360:15;return {worker:worker.status,status:saved.status,confidence:saved.identityConfidence,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,retryMinutes:retryMinutes};
}
JSON.stringify({clear:identityCase("distinctive"),fish:identityCase("common_word")});
''')
        self.assertEqual(
            '{"clear":{"worker":"OK","status":"UNRESOLVED","confidence":"UNRESOLVED",'
            '"cursor":"2","retryMinutes":15},"fish":{"worker":"OK","status":"DEFERRED",'
            '"confidence":"DEFERRED","cursor":"2","retryMinutes":360}}',
            result,
        )

    def test_assembler_does_not_publish_empty_for_resolved_pending_catalogue(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_ASSEMBLY_INDEX:"1"},puts=[];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;},deleteProperty:function(key){delete props[key];}};}};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeArticleIdentitySheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],["post-1","",0,1,'["artist"]','["Artist"]',"HIGH",false,"","other"]];}};}};};
eeGetArtistCatalogue_=function(){return {status:"RESOLVED",catalogue:{categories:[],enrichment:{status:"PENDING",pendingQueries:2}}};};
eeFetchPostById_=function(){return {id:"post-1",title:"Artist",content:""};};eeAppleSettings_=function(){return {storefront:"FR"};};
eeGetPayload_=function(){return {categories:[{category:"LISTEN",items:[{stableId:"existing"}]}]};};
eePutPayload_=function(){puts.push([].slice.call(arguments));};
var result=eeAssembleArticlePayloadsMaintenanceWorker_();JSON.stringify({status:result.status,processed:result.processed,puts:puts.length,cursor:props.EE_APPLE_ASSEMBLY_INDEX});
''')
        self.assertEqual(
            '{"status":"OK","processed":1,"puts":0,"cursor":"1"}',
            result,
        )

    def test_architecture_status_exposes_enrichment_counters(self):
        status_function = self.code[
            self.code.index("function eeArchitectureStatus") : self.code.index("function doGet")
        ]
        for counter in (
            "resolvedFullyEnriched",
            "resolvedEnrichmentPending",
            "partiallyEnrichedArtists",
            "articlesWaitingOnEnrichment",
            "unresolvedArtists",
            "deferredArtists",
        ):
            self.assertIn(counter, status_function)

    def test_architecture_counters_migrate_missing_enrichment_metadata_to_pending(self):
        result = self.run_apps_script(r'''
var logs=[];console.log=function(value){logs.push(value);};
var artists=[
 ["header"],
 ["full","Full",1,1,"1","","HIGH","RESOLVED",{categories:[{category:"LISTEN",items:[{stableId:"full"}]}],enrichment:{status:"FULL"}},"","2099-01-01T00:00:00.000Z","post-full","",0,"",""],
 ["legacy","Legacy",1,1,"2","","HIGH","RESOLVED",{categories:[{category:"LISTEN",items:[{stableId:"partial"}]}]},"","2000-01-01T00:00:00.000Z","post-legacy","",0,"",""],
 ["fish","Fish",1,1,"","","DEFERRED","DEFERRED",{categories:[]},"","","post-fish","",3,"","2099-01-01T00:00:00.000Z"]
];
var identities=[["header"],["post-legacy","",0,1,'["legacy"]']];
var payloads=[["header"]];
PropertiesService={getScriptProperties:function(){return {getProperty:function(){return "";}};}};
eeArticleIdentitySheet_=function(){return {getDataRange:function(){return {getValues:function(){return identities;}};}};};eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return artists;}};}};};eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return payloads;}};}};};eeDecodePayloadCell_=function(value){return value;};
var status=eeArchitectureStatus();JSON.stringify({verified:status.verifiedAppleIds,full:status.resolvedFullyEnriched,pending:status.resolvedEnrichmentPending,partial:status.partiallyEnrichedArtists,stale:status.staleArtists,deferred:status.deferredArtists,waiting:status.articlesWaitingOnEnrichment});
''')
        self.assertEqual(
            '{"verified":2,"full":1,"pending":1,"partial":1,"stale":1,"deferred":1,"waiting":1}',
            result,
        )

    def test_daily_urlfetch_quota_sets_24_hour_cooldown(self):
        result = self.run_apps_script(r"""
var props = {};
PropertiesService = {
  getScriptProperties: function() {
    return {
      getProperty: function(key) { return props[key] || ""; },
      setProperty: function(key, value) { props[key] = value; }
    };
  }
};

var before = Date.now();
var error = new Error(
  "Service invoked too many times for one day: urlfetch."
);
var detected = eeAppleDailyQuotaError_(error);
var handled = eeAppleDailyQuotaCooldown_(error);
var remaining = Number(props.EE_APPLE_COOLDOWN_UNTIL) - before;

JSON.stringify({
  detected: detected,
  handled: handled,
  atLeast24Hours: remaining >= 86400000,
  atMost24HoursPlusOneSecond: remaining <= 86401000,
  recorded: props.EE_APPLE_LAST_TRANSIENT_FAILURE.indexOf(
    "URLFETCH_DAILY_QUOTA"
  ) !== -1
});
""")
        self.assertEqual(
            '{"detected":true,"handled":true,'
            '"atLeast24Hours":true,'
            '"atMost24HoursPlusOneSecond":true,'
            '"recorded":true}',
            result,
        )

    def test_production_worker_handles_daily_urlfetch_quota(self):
        result = self.run_apps_script(r"""
var props = {
  EE_APPLE_PRODUCTION_GENERATION: String(EE_APPLE_CONFIG.generationVersion),
  EE_APPLE_PRODUCTION_INDEX: "37"
};
var released = false;

PropertiesService = {
  getScriptProperties: function() {
    return {
      getProperty: function(key) { return props[key] || ""; },
      setProperty: function(key, value) { props[key] = value; }
    };
  }
};

eeAppleSettings_ = function() { return {enabled: true}; };
eeAcquireWorkerLease_ = function() { return true; };
eeReleaseWorkerLease_ = function() { released = true; };
eeSetExecutionDeadline_ = function() {};
eeClearExecutionDeadline_ = function() {};
eeProductionPayloadState_ = function() { return {}; };

eeFetchPosts_ = function() {
  throw new Error("Service invoked too many times for one day: urlfetch.");
};

var result = eeAppleRecommendationsProductionWorker();

JSON.stringify({
  status: result.status,
  cursor: props.EE_APPLE_PRODUCTION_INDEX,
  released: released,
  cooldownSet: Number(props.EE_APPLE_COOLDOWN_UNTIL) > Date.now(),
  retryLater: result.retryLater
});
""")
        self.assertEqual(
            '{"status":"QUOTA_EXHAUSTED",'
            '"cursor":"37",'
            '"released":true,'
            '"cooldownSet":true,'
            '"retryLater":1}',
            result,
        )

    def test_production_worker_preserves_failed_archive_article(self):
        result = self.run_apps_script(r"""
var props = {
  EE_APPLE_PRODUCTION_GENERATION: String(EE_APPLE_CONFIG.generationVersion),
  EE_APPLE_PRODUCTION_INDEX: "37"
};

PropertiesService = {
  getScriptProperties: function() {
    return {
      getProperty: function(key) { return props[key] || ""; },
      setProperty: function(key, value) { props[key] = value; }
    };
  }
};

eeAppleSettings_ = function() { return {enabled: true}; };
eeAcquireWorkerLease_ = function() { return true; };
eeReleaseWorkerLease_ = function() {};
eeSetExecutionDeadline_ = function() {};
eeClearExecutionDeadline_ = function() {};
eeProductionPayloadState_ = function() { return {}; };

eeFetchPosts_ = function(cursor) {
  if(cursor === 1) return [];
  return [{id:"failed-post"}];
};

eeProcessPost_ = function() {
  var error = new Error("APPLE_SEARCH_HTTP_429");
  error.code = "APPLE_SEARCH_HTTP_429";
  error.retryable = true;
  throw error;
};

var result = eeAppleRecommendationsProductionWorker();

JSON.stringify({
  status: result.status,
  cursor: props.EE_APPLE_PRODUCTION_INDEX,
  retryLater: result.retryLater
});
""")
        self.assertEqual(
            '{"status":"RETRY_LATER","cursor":"37","retryLater":1}',
            result,
        )

    def test_discovery_daily_quota_preserves_artist_and_cursor(self):
        result = self.run_apps_script(r"""
var props = {
  EE_APPLE_ARTIST_DISCOVERY_INDEX:"1",
  EE_APPLE_ARTIST_DISCOVERY_RESOLVER_VERSION:
    String(EE_APPLE_IDENTITY_RESOLVER_VERSION)
};
var writes = 0;
var row = [
  "test-artist","Test Artist",1,1,"","","",
  "UNRESOLVED","","","","post-1","",2,"","",
  EE_APPLE_IDENTITY_RESOLVER_VERSION
];

PropertiesService = {
  getScriptProperties:function(){
    return {
      getProperty:function(k){return props[k]||"";},
      setProperty:function(k,v){props[k]=v;}
    };
  }
};

eeAcquireWorkerLease_=function(){return true;};
eeReleaseWorkerLease_=function(){};
eeSetExecutionDeadline_=function(v){
  EE_APPLE_EXECUTION_DEADLINE=v;
};
eeClearExecutionDeadline_=function(){};
eeArtistCatalogueSheet_=function(){
  return {getDataRange:function(){
    return {getValues:function(){
      return [["header"],row];
    }};
  }};
};
eeArtistRegistry_=function(){
  return {artists:[{
    slug:"test-artist",
    canonicalName:"Test Artist"
  }]};
};
eeFetchArtistRepresentativePost_=function(){
  return {id:"post-1"};
};
eeDiscoverArtistCatalogue_=function(){
  throw new Error(
    "Service invoked too many times for one day: urlfetch."
  );
};
eePutArtistCatalogue_=function(){writes++;};

var result=eeDiscoverArtistsMaintenanceWorker_();

JSON.stringify({
  status:result.status,
  cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,
  retryCount:row[13],
  artistStatus:row[7],
  writes:writes,
  cooldown:Number(props.EE_APPLE_COOLDOWN_UNTIL)>Date.now()
});
""")
        self.assertEqual(
            '{"status":"QUOTA_EXHAUSTED",'
            '"cursor":"1",'
            '"retryCount":2,'
            '"artistStatus":"UNRESOLVED",'
            '"writes":0,'
            '"cooldown":true}',
            result,
        )

    def test_stale_refresh_daily_quota_preserves_catalogue(self):
        result = self.run_apps_script(r"""
var props = {EE_APPLE_STALE_REFRESH_INDEX:"1"};
var writes = 0;
var row = [
  "artist","Artist",1,1,"123","","HIGH","RESOLVED",
  "","","2000-01-01T00:00:00.000Z","post-1",
  "",2,"","",EE_APPLE_IDENTITY_RESOLVER_VERSION
];

PropertiesService = {
  getScriptProperties:function(){
    return {
      getProperty:function(k){return props[k]||"";},
      setProperty:function(k,v){props[k]=v;}
    };
  }
};

eeAcquireWorkerLease_=function(){return true;};
eeReleaseWorkerLease_=function(){};
eeSetExecutionDeadline_=function(v){
  EE_APPLE_EXECUTION_DEADLINE=v;
};
eeClearExecutionDeadline_=function(){};

eeArtistCatalogueSheet_=function(){
  return {getDataRange:function(){
    return {getValues:function(){
      return [["header"],row];
    }};
  }};
};

eeArtistRegistry_=function(){
  return {artists:[{
    slug:"artist",
    canonicalName:"Artist"
  }]};
};

eeFetchArtistRepresentativePost_=function(){
  return {id:"post-1"};
};

eeDiscoverArtistCatalogue_=function(){
  throw new Error(
    "Service invoked too many times for one day: urlfetch."
  );
};

eePutArtistCatalogue_=function(){writes++;};

var result=eeRefreshStaleArtistsMaintenanceWorker_();

JSON.stringify({
  status:result.status,
  cursor:props.EE_APPLE_STALE_REFRESH_INDEX,
  retryCount:row[13],
  artistStatus:row[7],
  appleArtistId:row[4],
  writes:writes,
  cooldown:Number(props.EE_APPLE_COOLDOWN_UNTIL)>Date.now()
});
""")
        self.assertEqual(
            '{"status":"QUOTA_EXHAUSTED",'
            '"cursor":"1",'
            '"retryCount":2,'
            '"artistStatus":"RESOLVED",'
            '"appleArtistId":"123",'
            '"writes":0,'
            '"cooldown":true}',
            result,
        )

    def test_production_propagates_maintenance_quota_exhaustion(self):
        result = self.run_apps_script(r"""
var props = {
  EE_APPLE_PRODUCTION_GENERATION:
    String(EE_APPLE_CONFIG.generationVersion),
  EE_APPLE_PRODUCTION_INDEX:"37",
  EE_APPLE_COOLDOWN_UNTIL:String(Date.now()+86400000)
};
var released=false;

PropertiesService={
  getScriptProperties:function(){
    return {
      getProperty:function(k){return props[k]||"";},
      setProperty:function(k,v){props[k]=v;}
    };
  }
};

eeAppleSettings_=function(){return {enabled:true};};
eeAcquireWorkerLease_=function(){return true;};
eeReleaseWorkerLease_=function(){released=true;};
eeSetExecutionDeadline_=function(){};
eeClearExecutionDeadline_=function(){};
eeProductionPayloadState_=function(){return {};};
eeFetchPosts_=function(){return [];};

eeProductionMaintenanceStep_=function(){
  return {
    phase:"DISCOVERY",
    status:"QUOTA_EXHAUSTED",
    result:{
      status:"QUOTA_EXHAUSTED",
      artistKey:"test-artist"
    }
  };
};

// Allow entry into the worker, then simulate the cooldown
// established during its maintenance phase.
props.EE_APPLE_COOLDOWN_UNTIL="0";

eeProductionMaintenanceStep_=function(){
  props.EE_APPLE_COOLDOWN_UNTIL=String(Date.now()+86400000);
  return {
    phase:"DISCOVERY",
    status:"QUOTA_EXHAUSTED",
    result:{status:"QUOTA_EXHAUSTED"}
  };
};

var result=eeAppleRecommendationsProductionWorker();

JSON.stringify({
  status:result.status,
  retryLater:result.retryLater,
  maintenance:result.maintenance.result.status,
  retryAfter:!!result.retryAfter,
  released:released
});
""")
        self.assertEqual(
            '{"status":"QUOTA_EXHAUSTED",'
            '"retryLater":1,'
            '"maintenance":"QUOTA_EXHAUSTED",'
            '"retryAfter":true,'
            '"released":true}',
            result,
        )

    def test_bounded_transient_retries_defer_and_unblock_later_artist(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_ARTIST_DISCOVERY_INDEX:"1"},history=[],calls=[];
var rows=[
  ["blocked","Blocked",1,1,"","","","UNRESOLVED","","","","post-blocked","",0,"",""],
  ["later","Later",1,1,"","","","UNRESOLVED","","","","post-later","",0,"",""]
];
PropertiesService={getScriptProperties:function(){return {getProperty:function(key){return props[key]||"";},setProperty:function(key,value){props[key]=value;if(key==="EE_APPLE_ARTIST_DISCOVERY_INDEX")history.push(value);},deleteProperty:function(key){delete props[key];}};}};
eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"]].concat(rows);}};}};};
eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};
eeSetExecutionDeadline_=function(value){EE_APPLE_EXECUTION_DEADLINE=value;};eeClearExecutionDeadline_=function(){EE_APPLE_EXECUTION_DEADLINE=0;};
eeFetchPostById_=function(id){return {id:id};};
eeArtistRegistry_=function(){return {artists:[{slug:"blocked",canonicalName:"Blocked"},{slug:"later",canonicalName:"Later"}]};};
eePutArtistCatalogue_=function(record){var row=record.artistKey==="blocked"?rows[0]:rows[1];row[6]=record.identityConfidence;row[7]=record.status;row[12]=record.error;row[13]=record.transientRetryCount||0;row[14]=record.lastTransientError||"";row[15]=record.retryAfter||"";};
eeDiscoverArtistCatalogue_=function(artist){calls.push(artist.slug);if(artist.slug==="blocked"){var error=new Error("APPLE_SEARCH_HTTP_403");error.code="APPLE_SEARCH_HTTP_403";error.retryable=true;throw error;}rows[1][6]="HIGH";rows[1][7]="RESOLVED";return {status:"RESOLVED"};};
var first=eeDiscoverArtistsMaintenanceWorker_(),firstState={status:first.status,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,retries:rows[0][13],artistStatus:rows[0][7]};
var second=eeDiscoverArtistsMaintenanceWorker_(),secondState={status:second.status,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,retries:rows[0][13],artistStatus:rows[0][7]};
var third=eeDiscoverArtistsMaintenanceWorker_(),thirdState={status:third.status,cursor:props.EE_APPLE_ARTIST_DISCOVERY_INDEX,retries:rows[0][13],artistStatus:rows[0][7],error:rows[0][12],retryAfter:!!rows[0][15],laterStatus:rows[1][7]};
JSON.stringify({first:firstState,second:secondState,third:thirdState,calls:calls,history:history});
''')
        self.assertEqual(
            '{"first":{"status":"RETRY_LATER","cursor":"1","retries":1,"artistStatus":"UNRESOLVED"},'
            '"second":{"status":"RETRY_LATER","cursor":"1","retries":2,"artistStatus":"UNRESOLVED"},'
            '"third":{"status":"OK","cursor":"3","retries":3,"artistStatus":"DEFERRED","error":"APPLE_SEARCH_HTTP_403","retryAfter":true,"laterStatus":"RESOLVED"},'
            '"calls":["blocked","blocked","blocked","later"],"history":["1","1","1","1","1","2","2","3"]}',
            result,
        )

    def test_all_retryable_artist_failures_are_bounded(self):
        result = self.run_apps_script(r'''
function bounded(code){
  var props={EE_APPLE_ARTIST_DISCOVERY_INDEX:"1"},row=["artist","Artist",1,1,"","","","UNRESOLVED","","","","post","",0,"",""];
  PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;},deleteProperty:function(k){delete props[k];}};}};
  eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(v){EE_APPLE_EXECUTION_DEADLINE=v;};eeClearExecutionDeadline_=function(){};eeFetchPostById_=function(){return {id:"post"};};eeArtistRegistry_=function(){return {artists:[{slug:"artist",canonicalName:"Artist"}]};};
  eePutArtistCatalogue_=function(record){row[6]=record.identityConfidence;row[7]=record.status;row[12]=record.error;row[13]=record.transientRetryCount||0;row[14]=record.lastTransientError||"";row[15]=record.retryAfter||"";};
  eeDiscoverArtistCatalogue_=function(){var e=new Error(code);e.code=code;e.retryable=true;throw e;};
  eeDiscoverArtistsMaintenanceWorker_();eeDiscoverArtistsMaintenanceWorker_();var final=eeDiscoverArtistsMaintenanceWorker_();return [row[7],row[12],row[13],props.EE_APPLE_ARTIST_DISCOVERY_INDEX,final.status];
}
JSON.stringify({http429:bounded("APPLE_SEARCH_HTTP_429"),http504:bounded("APPLE_SEARCH_HTTP_504"),headroom:bounded("APPLE_SEARCH_EXECUTION_HEADROOM"),lease:bounded("ARTIST_DISCOVERY_BUSY")});
''')
        self.assertEqual(
            '{"http429":["DEFERRED","APPLE_SEARCH_HTTP_429",3,"2","OK"],'
            '"http504":["DEFERRED","APPLE_SEARCH_HTTP_504",3,"2","OK"],'
            '"headroom":["DEFERRED","APPLE_SEARCH_EXECUTION_HEADROOM",3,"2","OK"],'
            '"lease":["DEFERRED","ARTIST_DISCOVERY_BUSY",3,"2","OK"]}',
            result,
        )

    def test_deferred_artist_is_retried_after_cooldown_and_can_recover(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_STALE_REFRESH_INDEX:"1"},stored=[];
var row=["deferred","Deferred",1,1,"","","DEFERRED","DEFERRED","","","","post","APPLE_SEARCH_HTTP_403",3,"APPLE_SEARCH_HTTP_403","2000-01-01T00:00:00.000Z"];
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;},deleteProperty:function(k){delete props[k];}};}};
eeArtistCatalogueSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],row];}};}};};eeAcquireWorkerLease_=function(){return true;};eeReleaseWorkerLease_=function(){};eeSetExecutionDeadline_=function(v){EE_APPLE_EXECUTION_DEADLINE=v;};eeClearExecutionDeadline_=function(){};eeFetchPostById_=function(){return {id:"post"};};eeArtistRegistry_=function(){return {artists:[{slug:"deferred",canonicalName:"Deferred"}]};};
eeDiscoverArtistCatalogue_=function(){row[6]="MODERATE";row[7]="AMBIGUOUS";row[12]="";row[13]=0;row[14]="";row[15]="";return {status:"AMBIGUOUS"};};
eePutArtistCatalogue_=function(record){stored.push(record);};
var worker=eeRefreshStaleArtistsMaintenanceWorker_();JSON.stringify({result:worker,status:row[7],retries:row[13],cursor:props.EE_APPLE_STALE_REFRESH_INDEX});
''')
        self.assertEqual(
            '{"result":{"status":"DEFERRED_RETRIED","artistKey":"deferred","terminalStatus":"AMBIGUOUS","cursor":2},"status":"AMBIGUOUS","retries":0,"cursor":"2"}',
            result,
        )

    def test_stale_ready_and_empty_classifications(self):
        result = self.run_apps_script(r'''
JSON.stringify({
  stale:eePayloadHasRecommendations_({categories:[]}),
  ready:eePayloadHasRecommendations_({categories:[{category:"LISTEN",items:[{id:1}]}]}),
  noSubject:eeEmptyClassification_({primaryArtists:[]}),
  low:eeEmptyClassification_({primaryArtists:["Sparks"],identity:{level:"LOW"}}),
  noRaw:eeEmptyClassification_({primaryArtists:["Sparks"],identity:{level:"HIGH"},rawResultCount:0})
});
''')
        self.assertEqual('{"stale":false,"ready":true,"noSubject":"EMPTY_NO_SUBJECT","low":"EMPTY_IDENTITY_LOW","noRaw":"EMPTY_NO_RAW_RESULTS"}', result)

    def test_watch_requires_metadata_and_ranks_long_form_above_video(self):
        result = self.run_apps_script(r'''
var items=[],seen={};
eeAppleTvPush_(items,seen,{id:"title",title:"Sparks Fly",url:"https://tv.apple.com/movie/x/umc.cmc.title",description:"",cast:[]},"FR","Sparks");
eeAppleTvPush_(items,seen,{id:"doc",title:"The Sparks Brothers",url:"https://tv.apple.com/movie/x/umc.cmc.doc",description:"A documentary portrait of Sparks.",cast:[]},"FR","Sparks");
eeAppleTvPush_(items,seen,{id:"actor",title:"The Man Who Fell to Earth",url:"https://tv.apple.com/movie/x/umc.cmc.actor",description:"",cast:["David Bowie"]},"FR","David Bowie");
JSON.stringify(items.map(function(item){return [item.stableId,item.relevanceScore];}));
''')
        self.assertEqual('[["doc",99],["actor",97]]', result)
        self.assertIn('score=88;', self.code)

    def test_primary_artist_quality_for_reviewed_problem_cases(self):
        result = self.run_apps_script(r'''
function query(term,category,entity){return {category:category,entity:entity,term:term,relationshipWeight:96,relationship:"primary band or artist",storefront:"FR"};}
var nails={primaryArtists:["Nails"],people:[]};
var nailsFalse=eeCandidate_({collectionId:1,collectionName:"The Downward Spiral",artistName:"Nine Inch Nails",artistId:10,collectionViewUrl:"https://music.apple.com/fr/album/1"},query("Nails","LISTEN","album"),nails);
var nailsExact=eeCandidate_({collectionId:2,collectionName:"Unsilent Death",artistName:"Nails",artistId:20,collectionViewUrl:"https://music.apple.com/fr/album/2"},query("Nails","LISTEN","album"),nails);
var hollywoodWatch=eeCandidate_({trackId:3,trackName:"Alice Cooper Live",artistName:"Alice Cooper",artistId:30,trackViewUrl:"https://music.apple.com/fr/music-video/3"},query("Alice Cooper","WATCH","musicVideo"),{primaryArtists:["Hollywood Vampires"],people:[]});
var megadethRead=eeCandidate_({trackId:4,trackName:"Mustaine",artistName:"Dave Mustaine",trackViewUrl:"https://books.apple.com/fr/book/id4?at=1010lScn",primaryGenreName:"Music"},query("Dave Mustaine","READ","ebook"),{primaryArtists:["Megadeth"],people:["Dave Mustaine"]});
eeAppleSettings_=function(){return {storefront:"FR"};};
var analysis={primaryArtistKeys:["glitch-mob"],primaryArtists:["The Glitch Mob"],people:[],identityConfidence:"HIGH",articleType:"album_review"};
var payload=eeAssemblePayloadFromCatalogues_({id:"5",title:"Drink The Sea",content:"",url:"/5"},analysis,[{artistKey:"glitch-mob",canonicalName:"The Glitch Mob",appleArtistId:"50",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"related",title:"Other",creator:"Carcass associate",appleArtistId:"51",relevanceScore:999},{stableId:"drink",title:"Drink The Sea",creator:"The Glitch Mob",appleArtistId:"50",relevanceScore:80}]}]}}]);
var carcass=eeCandidate_({collectionId:6,collectionName:"Heartwork",artistName:"Carcass",artistId:60,collectionViewUrl:"https://music.apple.com/fr/album/6"},query("Carcass","LISTEN","album"),{primaryArtists:["Carcass"],people:[]});
var carcassNails=eeCandidate_({collectionId:7,collectionName:"Unsilent Death",artistName:"Nails",artistId:20,collectionViewUrl:"https://music.apple.com/fr/album/7"},query("Carcass","LISTEN","album"),{primaryArtists:["Carcass"],people:[]});
JSON.stringify({nailsFalse:!!nailsFalse,nailsExact:nailsExact&&nailsExact.creator,hollywoodWatch:!!hollywoodWatch,megadethRead:!!megadethRead,drinkFirst:payload.categories[0].items[0].title,carcass:carcass&&carcass.creator,carcassNails:!!carcassNails});
''')
        self.assertEqual(
            '{"nailsFalse":false,"nailsExact":"Nails","hollywoodWatch":false,'
            '"megadethRead":false,"drinkFirst":"Drink The Sea","carcass":"Carcass",'
            '"carcassNails":false}',
            result,
        )

    def test_catalogue_identity_must_match_article_artist(self):
        result = self.run_apps_script(r'''
eeAppleSettings_=function(){return {storefront:"FR"};};
var analysis={primaryArtistKeys:["alter-bridge"],primaryArtists:["Alter Bridge"],people:[],identityConfidence:"HIGH",articleType:"album_review"};
var wrong={artistKey:"album-review",canonicalName:"Album Review",appleArtistId:"452501576",catalogue:{categories:[{category:"WATCH",items:[{stableId:"bad",title:"The Sheepdogs",creator:"The Sheepdogs"}]}]}};
var right={artistKey:"alter-bridge",canonicalName:"Alter Bridge",appleArtistId:"123",catalogue:{categories:[{category:"LISTEN",items:[{stableId:"good",title:"Alter Bridge",creator:"Alter Bridge",appleArtistId:"123"}]}]}};
var payload=eeAssemblePayloadFromCatalogues_({id:"1",title:"Album Review: Alter Bridge - Alter Bridge",content:"",url:""},analysis,[wrong,right]);
JSON.stringify({artistId:payload.identity.artistId,items:payload.categories.map(function(group){return group.items.map(function(item){return item.stableId;});})});
''')
        self.assertEqual('{"artistId":"123","items":[["good"]]}', result)

    def test_ready_quality_repair_is_dry_run_first_and_narrow(self):
        result = self.run_apps_script(r'''
var bad={postId:"bad",canonicalUrl:"https://example.test/bad",subject:{title:"Album Review: Alter Bridge - Alter Bridge",primaryArtists:["Album Review","Alter Bridge"]},identity:{artistId:"452501576"},categories:[{category:"WATCH",items:[{stableId:"sheepdogs",creator:"The Sheepdogs",appleArtistId:"452501576"}]}],diagnostics:{artistKeys:["album-review","alter-bridge"]}};
var good={postId:"good",canonicalUrl:"https://example.test/good",subject:{title:"Alter Bridge announce Paris",primaryArtists:["Alter Bridge"]},identity:{artistId:"123"},categories:[{category:"LISTEN",items:[{stableId:"alter",creator:"Alter Bridge",appleArtistId:"123"}]},{category:"WATCH",items:[{stableId:"video",creator:"Alter Bridge",appleArtistId:"123"}]},{category:"READ",items:[{stableId:"book",creator:"Alter Bridge",appleArtistId:"123"}]}],diagnostics:{artistKeys:["alter-bridge"]}};
var registry={structuralLabels:["album review"],artists:[{canonicalName:"Album Review",slug:"album-review",articleIds:["bad"]},{canonicalName:"Alter Bridge",slug:"alter-bridge",appleArtistId:"123",articleIds:["bad","good"]}]};
eeArtistRegistry_=function(){return registry;};eeDecodePayloadCell_=function(value){return JSON.parse(value);};
eeAppleSettings_=function(){return {spreadsheetId:"sheet"};};var writes=0;
var payloadRows=[["header"],["bad","https://example.test/bad","","",JSON.stringify(bad),"READY"],["good","https://example.test/good","","",JSON.stringify(good),"READY"]];
var artistRows=[["header"],["alter-bridge","Alter Bridge",1,1,"123","","HIGH","RESOLVED",JSON.stringify({enrichment:{status:"FULL"}})]];
SpreadsheetApp={openById:function(){return {getSheetByName:function(name){return {getDataRange:function(){return {getValues:function(){return name==="Apple Payloads"?payloadRows:artistRows;}};},getRange:function(){writes+=1;}};}};}};
var result=eeRepairContaminatedReadyPayloads(true);
JSON.stringify({dryRun:result.dryRun,counts:result.counts,findings:result.findings.map(function(item){return [item.classification,item.postId,item.correctedPrimaryArtists,item.reasons,item.automaticRepairSafe];}),writes:writes});
''')
        audited = json.loads(result)
        self.assertTrue(audited["dryRun"])
        self.assertEqual(2, audited["counts"]["totalReadyScanned"])
        self.assertEqual(1, audited["counts"]["CONTAMINATED"])
        self.assertEqual(1, audited["counts"]["automaticRepairSafe"])
        self.assertEqual("bad", audited["findings"][0][1])
        self.assertIn("SHEEPDOGS_APPLE_ID_UNRELATED_IDENTITY", audited["findings"][0][3])
        self.assertTrue(audited["findings"][0][4])
        self.assertEqual(0, audited["writes"])

    def test_ready_audit_keeps_joint_articles_isolated_and_shared_ids_advisory(self):
        result = self.run_apps_script(r'''
var registry={structuralLabels:["album review","interview","video"],articleOverrides:{},artists:[
 {canonicalName:"Garbage",slug:"garbage",articleIds:["joint","garbage"],appleArtistId:"10"},
 {canonicalName:"Skunk Anansie",slug:"skunk-anansie",articleIds:["joint","skunk"],appleArtistId:"20"},
 {canonicalName:"Carcass",slug:"carcass",articleIds:["carcass"],appleArtistId:"30"},
 {canonicalName:"Nails",slug:"nails",articleIds:["nails"],appleArtistId:"40",ambiguityClass:"common_word"},
 {canonicalName:"Drink The Sea",slug:"drink-the-sea",articleIds:["drink"],appleArtistId:"50",members:["Alain Johannes"]},
 {canonicalName:"Hollywood Vampires",slug:"hollywood-vampires",articleIds:["hollywood"],appleArtistId:"60",members:["Alice Cooper","Joe Perry","Johnny Depp"]},
 {canonicalName:"Possessed",slug:"possessed",articleIds:["possessed"],appleArtistId:"70",ambiguityClass:"common_word"},
 {canonicalName:"Alter Bridge",slug:"alter-bridge",articleIds:["alter"],appleArtistId:"80"},
 {canonicalName:"Kreator",slug:"kreator",articleIds:["kreator"],appleArtistId:"90"}
]};
function payload(id,title,names,keys,artistId,creators){return {postId:id,subject:{title:title,primaryArtists:names},identity:{artistId:artistId},diagnostics:{artistKeys:keys},categories:[{category:"LISTEN",items:creators.map(function(name,index){return {stableId:id+index,creator:name,appleArtistId:artistId};})}]};}
var full={};registry.artists.forEach(function(artist){full[artist.slug]={enrichmentStatus:"FULL"};});
function finding(value,shared){var item=eeReadyAuditFinding_(value,registry,shared||{},full);return [item.classification,item.correctedPrimaryArtists,item.reasons,item.advisories,item.automaticRepairSafe];}
JSON.stringify({
 joint:finding(payload("joint","Garbage and Skunk Anansie in Paris",["Garbage","Skunk Anansie"],["garbage","skunk-anansie"],"10",["Garbage","Skunk Anansie"])),
 garbage:finding(payload("garbage","Garbage @ Le Zénith",["Garbage","Skunk Anansie"],["garbage","skunk-anansie"],"10",["Garbage","Skunk Anansie"])),
 skunk:finding(payload("skunk","Skunk Anansie @ Le Zénith",["Garbage","Skunk Anansie"],["garbage","skunk-anansie"],"20",["Garbage","Skunk Anansie"])),
 carcass:finding(payload("carcass","Carcass @ Le Zénith",["Carcass","Nails"],["carcass","nails"],"30",["Carcass","Nails"])),
 drink:finding(payload("drink","A Conversation with Drink The Sea - Video Interview (video)",["Drink The Sea","Alain Johannes","Loading Data","Conversation","Interview","Video"],["drink-the-sea","alain-johannes","loading-data","conversation","interview","video"],"50",["Drink The Sea","Alain Johannes"])),
 hollywood:finding(payload("hollywood","Hollywood Vampires return to Paris",["Hollywood Vampires","Alice Cooper","Joe Perry","Johnny Depp"],["hollywood-vampires","alice-cooper","joe-perry","johnny-depp"],"60",["Hollywood Vampires","Alice Cooper"])),
 possessed:finding(payload("possessed","Possessed return",["Possessed"],["possessed"],"70",["Possessed"])),
 shared:finding(payload("garbage","Garbage @ Le Zénith",["Garbage"],["garbage"],"10",["Garbage"]),{"10":["garbage","garbage|skunk anansie"]}),
 alter:finding(payload("alter","Album Review: Alter Bridge - Alter Bridge",["Album Review","Alter Bridge"],["album-review","alter-bridge"],"452501576",["The Sheepdogs"])),
 kreator:finding(payload("kreator","Album Review: Kreator - Krushers Of The World",["Album Review","Kreator"],["album-review","kreator"],"452501576",["The Sheepdogs"])),
 unknown:finding(payload("unknown","An uncertain feature",["Unknown"],["unknown"],"",["Unknown"]))
});
''')
        findings = json.loads(result)
        self.assertEqual(["Garbage", "Skunk Anansie"], findings["joint"][1])
        self.assertEqual("CLEAN", findings["joint"][0])
        for key, expected in (("garbage", ["Garbage"]), ("skunk", ["Skunk Anansie"]), ("carcass", ["Carcass"])):
            self.assertEqual("CONTAMINATED", findings[key][0])
            self.assertEqual(expected, findings[key][1])
        self.assertEqual(["Drink The Sea"], findings["drink"][1])
        self.assertEqual(["Hollywood Vampires"], findings["hollywood"][1])
        self.assertEqual("CLEAN", findings["possessed"][0])
        self.assertEqual([], findings["possessed"][2])
        self.assertEqual("CLEAN", findings["shared"][0])
        self.assertFalse(findings["shared"][4])
        self.assertEqual(["APPLE_ID_SHARED_ACROSS_UNRELATED_ARTISTS:10"], findings["shared"][3])
        for key in ("alter", "kreator"):
            self.assertEqual("CONTAMINATED", findings[key][0])
            self.assertIn("SHEEPDOGS_APPLE_ID_UNRELATED_IDENTITY", findings[key][2])
            self.assertTrue(findings[key][4])
        self.assertEqual("AMBIGUOUS", findings["unknown"][0])
        self.assertTrue(findings["unknown"][2])

    def test_ready_audit_allows_verified_secondary_creators_and_repair_preserves_them(self):
        result = self.run_apps_script(r'''
var registry={structuralLabels:[],articleOverrides:{},artists:[
 {canonicalName:"Duff McKagan",slug:"duff-mckagan",articleIds:["duff"],appleArtistId:"10"},
 {canonicalName:"Guns N' Roses",slug:"guns-n-roses",articleIds:[],appleArtistId:"20",members:["Duff McKagan"]},
 {canonicalName:"Hollywood Vampires",slug:"hollywood-vampires",articleIds:["hollywood"],appleArtistId:"30",members:["Alice Cooper","Joe Perry"]},
 {canonicalName:"Drink The Sea",slug:"drink-the-sea",articleIds:["drink"],appleArtistId:"40",associatedActs:["Alain Johannes"]},
 {canonicalName:"Carcass",slug:"carcass",articleIds:["carcass"],appleArtistId:"50"},
 {canonicalName:"Nails",slug:"nails",articleIds:["nails"],appleArtistId:"60"},
 {canonicalName:"Garbage",slug:"garbage",articleIds:["garbage"],appleArtistId:"70"},
 {canonicalName:"Skunk Anansie",slug:"skunk-anansie",articleIds:["skunk"],appleArtistId:"80"}
]};
function item(id,creator,artistId,score){return {stableId:id,title:id,creator:creator,appleArtistId:artistId,relevanceScore:score};}
function payload(id,title,names,keys,artistId,items){return {postId:id,subject:{title:title,primaryArtists:names},identity:{artistId:artistId},diagnostics:{artistKeys:keys},categories:[{category:"LISTEN",items:items}]};}
function audit(value){var finding=eeReadyAuditFinding_(value,registry,{},{});return {classification:finding.classification,corrected:finding.correctedPrimaryArtists,conflicts:finding.conflictingCreators,reasons:finding.reasons,safe:finding.automaticRepairSafe};}
var duff=payload("duff","Duff McKagan announce Paris",["Duff McKagan","Guns N' Roses"],["duff-mckagan","guns-n-roses"],"10",[item("gnr","Guns N' Roses","20",999),item("duff","Duff McKagan","10",10)]);
var candidate=payload("duff","Duff McKagan announce Paris",["Duff McKagan"],["duff-mckagan"],"10",[item("duff","Duff McKagan","10",10)]);
var existing=payload("duff","Duff McKagan announce Paris",["Duff McKagan","Guns N' Roses"],["duff-mckagan","guns-n-roses"],"10",[item("gnr","Guns N' Roses","20",999),item("nails","Nails","60",1000)]);
var merged=eeMergeValidatedRepairItems_(candidate,existing,registry);
JSON.stringify({
 duff:audit(duff),
 hollywood:audit(payload("hollywood","Hollywood Vampires return",["Hollywood Vampires"],["hollywood-vampires"],"30",[item("hv","Hollywood Vampires","30",5),item("alice","Alice Cooper","31",999),item("joe","Joe Perry","32",998)])),
 drink:audit(payload("drink","Drink The Sea announce an album",["Drink The Sea"],["drink-the-sea"],"40",[item("drink","Drink The Sea","40",5),item("alain","Alain Johannes","41",999)])),
 carcass:audit(payload("carcass","Carcass @ Le Zénith",["Carcass"],["carcass"],"50",[item("carcass","Carcass","50",5),item("nails","Nails","60",999)])),
 garbage:audit(payload("garbage","Garbage @ Le Zénith",["Garbage"],["garbage"],"70",[item("garbage","Garbage","70",5),item("skunk","Skunk Anansie","80",999)])),
 merged:merged.categories[0].items.map(function(value){return value.creator;})
});
''')
        findings = json.loads(result)
        self.assertEqual(["Duff McKagan"], findings["duff"]["corrected"])
        self.assertEqual([], findings["duff"]["conflicts"])
        self.assertEqual("CONTAMINATED", findings["duff"]["classification"])
        self.assertTrue(findings["duff"]["safe"])
        self.assertIn("STORED_PRIMARY_ARTISTS_CONFLICT_WITH_CORRECTED_IDENTITY", findings["duff"]["reasons"])
        self.assertEqual([], findings["hollywood"]["conflicts"])
        self.assertEqual([], findings["drink"]["conflicts"])
        self.assertEqual(["Nails"], findings["carcass"]["conflicts"])
        self.assertEqual(["Skunk Anansie"], findings["garbage"]["conflicts"])
        self.assertEqual(["Duff McKagan", "Guns N' Roses"], findings["merged"])

    def test_quality_repair_can_replace_with_fewer_valid_items_and_preserves_on_error(self):
        result = self.run_apps_script(r'''
var existing={subject:{primaryArtists:["Album Review"]},identity:{artistId:"452501576"},categories:[{category:"WATCH",items:[{stableId:"bad1",creator:"The Sheepdogs"},{stableId:"bad2",creator:"The Sheepdogs"}]}],diagnostics:{artistKeys:["album-review"]}};
var registry={structuralLabels:["album review"],artists:[{canonicalName:"Alter Bridge",slug:"alter-bridge",appleArtistId:"123"}]},saved=[];
eeArtistRegistry_=function(){return registry;};eeDecodePayloadCell_=function(){return existing;};eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["header"],["bad","/bad","","","encoded","READY"]];}};}};};
eeAuditContaminatedReadyPayloads=function(){return {counts:{totalReadyScanned:3},findings:[{classification:"CONTAMINATED",postId:"bad",automaticRepairSafe:true},{classification:"AMBIGUOUS",postId:"ambiguous",automaticRepairSafe:false},{classification:"ENRICHMENT_CANDIDATE",postId:"pending",automaticRepairSafe:false}]};};
eeFetchPostById_=function(){return {id:"bad",url:"/bad",title:"Album Review: Alter Bridge - Alter Bridge"};};
eeGeneratePayload_=function(){return {subject:{primaryArtists:["Alter Bridge"]},identity:{artistId:"123"},storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"good",creator:"Alter Bridge",appleArtistId:"123"}]}],diagnostics:{artistKeys:["alter-bridge"]}};};
eePutReviewedQualityRepair_=function(post,payload){saved.push(payload);return true;};
var repaired=eeRepairContaminatedReadyPayloads(false);
eeGeneratePayload_=function(){var error=new Error("APPLE_SEARCH_HTTP_429");error.retryable=true;throw error;};saved=[];var failed=eeRepairContaminatedReadyPayloads(false);
JSON.stringify({repaired:repaired.repaired,count:repaired.repaired.length?1:0,failed:failed.repaired,savedAfterFailure:saved.length});
''')
        self.assertEqual(
            '{"repaired":["bad"],"count":1,"failed":[],"savedAfterFailure":0}',
            result,
        )

    def test_ready_audit_scans_complete_population_and_separates_nonclean_classes(self):
        result = self.run_apps_script(r'''
function payload(id,name,key,artistId,categories,title){return {postId:id,canonicalUrl:"/"+id,subject:{title:title||name+" announce Paris",primaryArtists:[name]},identity:{artistId:artistId},categories:categories||[],diagnostics:{artistKeys:[key]}};}
var listen=[{category:"LISTEN",items:[{stableId:"l",creator:"Artist",appleArtistId:"1"}]}];
var ready=[
 ["clean","/clean","","",JSON.stringify(payload("clean","Artist","artist","1",listen.concat([{category:"WATCH",items:[{stableId:"w",creator:"Artist",appleArtistId:"1"}]},{category:"READ",items:[{stableId:"r",creator:"Artist",appleArtistId:"1"}]}]))),"READY"],
 ["pending","/pending","","",JSON.stringify(payload("pending","Artist","artist","1",listen)),"READY"],
 ["ambiguous","/ambiguous","","",JSON.stringify(payload("ambiguous","Unknown","unknown","",listen,"An uncertain feature")),"READY"],
 ["error","/error","","",JSON.stringify(payload("error","Artist","artist","1",listen)),"ERROR"]
];
var registry={schemaVersion:1,structuralLabels:["news"],articleOverrides:{},artists:[{canonicalName:"Artist",slug:"artist",appleArtistId:"1",articleIds:["clean","pending"]}]};
eeArtistRegistry_=function(){return registry;};eeAppleSettings_=function(){return {spreadsheetId:"sheet"};};eeDecodePayloadCell_=function(value){return JSON.parse(value);};
SpreadsheetApp={openById:function(){return {
 getSheetByName:function(name){
  var rows=name==="Apple Payloads"?[["header"]].concat(ready):[["header"],["artist","Artist",1,1,"1","","HIGH","RESOLVED",JSON.stringify({enrichment:{status:"PENDING"}})]];
  return {getDataRange:function(){return {getValues:function(){return rows;}};}};
 }
};}};
var result;try{result=eeAuditContaminatedReadyPayloads();}catch(error){result={error:String(error&&error.stack||error)};}JSON.stringify(result.error?result:{counts:result.counts,findings:result.findings.map(function(item){return [item.postId,item.classification,item.proposedAction,item.automaticRepairSafe];})});
''')
        audited = json.loads(result)
        self.assertEqual(3, audited["counts"]["totalReadyScanned"])
        self.assertEqual(1, audited["counts"]["CLEAN"])
        self.assertEqual(1, audited["counts"]["ENRICHMENT_CANDIDATE"])
        self.assertEqual(1, audited["counts"]["AMBIGUOUS"])
        self.assertEqual(0, audited["counts"]["duplicateReadyPosts"])
        self.assertEqual(
            [["pending", "ENRICHMENT_CANDIDATE", "CONTINUE_INCREMENTAL_ENRICHMENT", False],
             ["ambiguous", "AMBIGUOUS", "MANUAL_REVIEW", False]],
            audited["findings"],
        )

    def test_ready_audit_final_safety_gates_are_relationship_and_category_aware(self):
        result = self.run_apps_script(r'''
var registry={structuralLabels:["obituary","album review"],articleOverrides:{},artists:[
 {canonicalName:"Obituary",slug:"obituary",articleIds:["obit"],appleArtistId:"1"},
 {canonicalName:"Rolling Stones",slug:"rolling-stones",articleIds:["stones"]},
 {canonicalName:"The Rolling Stones",slug:"the-rolling-stones",articleIds:["stones"]},
 {canonicalName:"Hellacopters",slug:"hellacopters",articleIds:["hella"]},
 {canonicalName:"The Hellacopters",slug:"the-hellacopters",articleIds:["hella"]},
 {canonicalName:"Whitechapel",slug:"whitechapel",articleIds:["joint"]},
 {canonicalName:"Northlane",slug:"northlane",articleIds:["joint"]},
 {canonicalName:"Larkin Poe",slug:"larkin-poe",articleIds:["fnac"]},
 {canonicalName:"FNAC",slug:"fnac",articleIds:["fnac"]},
 {canonicalName:"Duff McKagan",slug:"duff-mckagan",articleIds:["duff"]},
 {canonicalName:"Hollywood Vampires",slug:"hollywood-vampires",articleIds:["hv"]},
 {canonicalName:"Drink The Sea",slug:"drink-the-sea",articleIds:["drink"]},
 {canonicalName:"Carcass",slug:"carcass",articleIds:["carcass"]},
 {canonicalName:"Nails",slug:"nails",articleIds:["nails"]},
 {canonicalName:"Alter Bridge",slug:"alter-bridge",articleIds:["alter"],appleArtistId:"80"}
]};
eeEntityProfiles_=function(){return [
 {name:"Duff McKagan",sideProjects:["Guns N' Roses"]},
 {name:"Hollywood Vampires",members:["Alice Cooper","Joe Perry"]},
 {name:"Drink The Sea",relatedArtists:["Alain Johannes"]}
];};
function item(category,title,creator,id,extra){var value={stableId:title,category:category,title:title,creator:creator,appleArtistId:id};Object.keys(extra||{}).forEach(function(key){value[key]=extra[key];});return value;}
function payload(id,title,names,keys,artistId,groups){return {postId:id,canonicalUrl:"/"+id,subject:{title:title,primaryArtists:names},identity:{artistId:artistId||""},diagnostics:{artistKeys:keys},categories:groups};}
function listen(title,creator,id){return {category:"LISTEN",items:[item("LISTEN",title,creator,id)]};}
function audit(value,dup){var f=eeReadyAuditFinding_(value,registry,{}, {}, {duplicateCount:dup||1});return {classification:f.classification,corrected:f.correctedPrimaryArtists,conflicts:f.conflictingCreators,safe:f.automaticRepairSafe,reasons:f.reasons,blocks:f.safetyBlocks};}
JSON.stringify({
 obituary:audit(payload("obit","Obituary @ Bataclan",["Obituary"],["obituary"],"1",[listen("Cause of Death","Obituary","1")])),
 stones:audit(payload("stones","The Rolling Stones announce Paris",["Rolling Stones"],["rolling-stones"],"",[listen("Hackney Diamonds","The Rolling Stones","")])),
 hella:audit(payload("hella","The Hellacopters announce Paris",["Hellacopters"],["hellacopters"],"",[listen("Overdriver","The Hellacopters","")])),
 joint:audit(payload("joint","Whitechapel and Northlane co-headlining tour to hit Bataclan next month",["Whitechapel","Northlane"],["whitechapel","northlane"],"",[listen("Whitechapel","Whitechapel","")])),
 fnac:audit(payload("fnac","Larkin Poe @ FNAC Forum, Paris",["Larkin Poe","FNAC"],["larkin-poe","fnac"],"",[listen("Bloom","Larkin Poe","")])),
 duff:audit(payload("duff","Duff McKagan announce Paris",["Duff McKagan"],["duff-mckagan"],"",[listen("Lighthouse","Guns N' Roses","")])),
 hv:audit(payload("hv","Hollywood Vampires return",["Hollywood Vampires"],["hollywood-vampires"],"",[listen("Rise","Alice Cooper","")])),
 drink:audit(payload("drink","Drink The Sea return",["Drink The Sea"],["drink-the-sea"],"",[listen("Drink The Sea","Alain Johannes","")])),
 read:audit(payload("duff","Duff McKagan announce Paris",["Duff McKagan"],["duff-mckagan"],"",[{category:"READ",items:[item("READ","It's So Easy","Keith Richards","",{description:"A biography of Duff McKagan"})]}])),
 carcass:audit(payload("carcass","Carcass @ Bataclan",["Carcass"],["carcass"],"",[listen("Nails","Nails","")])),
 alter:audit(payload("alter","Album Review: Alter Bridge - Alter Bridge",["Album Review","Alter Bridge"],["album-review","alter-bridge"],"452501576",[listen("The Sheepdogs","The Sheepdogs","452501576")])),
 duplicate:audit(payload("duff","Duff McKagan announce Paris",["Duff McKagan"],["duff-mckagan"],"",[listen("Lighthouse","Duff McKagan","")]),2)
});
''')
        findings = json.loads(result)
        self.assertNotEqual("CONTAMINATED", findings["obituary"]["classification"])
        for key in ("stones", "hella", "duff", "hv", "drink", "read"):
            self.assertEqual([], findings[key]["conflicts"], key)
        self.assertEqual({"Whitechapel", "Northlane"}, set(findings["joint"]["corrected"]))
        self.assertEqual(["Larkin Poe"], findings["fnac"]["corrected"])
        self.assertEqual(["Nails"], findings["carcass"]["conflicts"])
        self.assertTrue(findings["alter"]["safe"])
        self.assertFalse(findings["duplicate"]["safe"])
        self.assertIn("DUPLICATE_READY_ROW", findings["duplicate"]["blocks"])

    def test_watch_and_read_enrichment_is_primary_only_in_existing_worker(self):
        result = self.run_apps_script(r'''
var analysis={primaryArtists:["Hollywood Vampires"],relationshipGraph:{nodes:[
 {name:"Hollywood Vampires",normalizedName:"hollywood vampires",type:"ARTIST",relationship:"primary band or artist",weight:96},
 {name:"Alice Cooper",normalizedName:"alice cooper",type:"PERSON",relationship:"member of primary artist",weight:90}
]}};
var plan=eeSearchPlan_(analysis,"FR");
JSON.stringify(plan.map(function(item){return item.category+":"+item.term;}));
''')
        self.assertEqual(
            '["LISTEN:Hollywood Vampires","WATCH:Hollywood Vampires",'
            '"READ:Hollywood Vampires","READ:Hollywood Vampires","LISTEN:Alice Cooper"]',
            result,
        )
        enrichment = self.code[
            self.code.index("function eeIncrementalResolvedEnrichment_") :
            self.code.index("function eeDiscoverArtistCatalogue_")
        ]
        self.assertIn("eeSearchPlan_", enrichment)
        self.assertIn("eeAppleSearch_", enrichment)

    def test_every_enabled_apple_link_has_affiliate_token_and_books_fail_closed(self):
        result = self.run_apps_script(r'''
var urls={music:eeAffiliateUrl_("LISTEN","https://music.apple.com/fr/album/example/id1?at=wrong"),legacyMusic:eeAffiliateUrl_("LISTEN","https://itunes.apple.com/fr/album/example/id2"),tv:eeAffiliateUrl_("WATCH","https://tv.apple.com/fr/movie/example/umc.cmc.1"),legacyTv:eeAffiliateUrl_("WATCH","https://itunes.apple.com/fr/movie/example/id3"),bareBook:eeAffiliateUrl_("READ","https://books.apple.com/fr/book/example/id4"),trackedBook:eeAffiliateUrl_("READ","https://books.apple.com/fr/book/example/id4?at=1010lScn")};
var analysis={primaryArtists:["Megadeth"],people:[]},query={category:"READ",entity:"ebook",term:"Megadeth",relationshipWeight:96,relationship:"primary band or artist",storefront:"FR"};
var bare=eeCandidate_({trackId:4,trackName:"Megadeth",artistName:"Megadeth",trackViewUrl:"https://books.apple.com/fr/book/id4",primaryGenreName:"Music"},query,analysis);
var tracked=eeCandidate_({trackId:5,trackName:"Megadeth",artistName:"Megadeth",trackViewUrl:"https://books.apple.com/fr/book/id5?at=1010lScn",primaryGenreName:"Music"},query,analysis);
JSON.stringify({tokens:[urls.music,urls.legacyMusic,urls.tv,urls.legacyTv].every(function(url){return /[?&]at=1010lScn(?:&|$)/.test(url);}),musicApp:/[?&]app=music(?:&|$)/.test(urls.music)&&/[?&]app=music(?:&|$)/.test(urls.legacyMusic),bareBook:urls.bareBook,trackedBook:urls.trackedBook,bareCandidate:!!bare,trackedCandidate:!!tracked});
''')
        self.assertEqual(
            '{"tokens":true,"musicApp":true,"bareBook":"",'
            '"trackedBook":"https://books.apple.com/fr/book/example/id4?at=1010lScn",'
            '"bareCandidate":false,"trackedCandidate":true}',
            result,
        )

    def test_ambiguous_exact_artist_is_allowed_but_substring_watch_is_rejected(self):
        result = self.run_apps_script(r'''
var analysis={primaryArtists:["Yes"],people:[]};
var listen=eeCandidate_({collectionId:1,collectionName:"Fragile",artistName:"Yes",collectionViewUrl:"https://music.apple.com/a",artistId:10},{category:"LISTEN",entity:"album",term:"Yes",relationshipWeight:96,relationship:"primary band or artist",storefront:"FR"},analysis);
var watch=eeCandidate_({trackId:2,trackName:"Say Yes to Life",artistName:"Someone Else",trackViewUrl:"https://music.apple.com/v",description:""},{category:"WATCH",entity:"movie",term:"Yes",relationshipWeight:96,relationship:"primary band or artist",storefront:"FR"},analysis);
JSON.stringify({listen:!!listen,watch:!!watch});
''')
        self.assertEqual('{"listen":true,"watch":false}', result)

    def test_artist_registry_is_embedded_not_fetched_from_calendar_publication(self):
        self.assertIn("var EE_APPLE_ARTIST_REGISTRY=Object.freeze(", self.code)
        self.assertIn("return EE_APPLE_ARTIST_REGISTRY;", self.code)
        self.assertNotIn("artistIndexUrl", self.code)
        self.assertNotIn("archive.electriceyerock.com/proof/artist-index.json", self.code)

    def test_transient_apple_failure_cannot_become_genre_or_site_fallback(self):
        self.assertIn(
            'if(error&&(error.retryable||eeEnrichmentTransient_(error)))throw error;',
            self.code,
        )

    def test_transient_retry_policy_403_429_503(self):
        result = self.run_apps_script(r'''
var stored={};
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return stored[k]||"";},setProperty:function(k,v){stored[k]=v;}};}};
LockService={getScriptLock:function(){return {waitLock:function(){},releaseLock:function(){}};}};
var sleeps=[];Utilities={sleep:function(ms){sleeps.push(ms);}};
function response(code){return {getResponseCode:function(){return code;},getContentText:function(){return "{}";}};}
var sequence=[403,200];UrlFetchApp={fetch:function(){return response(sequence.shift());}};
var recovered=eeAppleFetch_("https://itunes.apple.com/search",{},"APPLE_SEARCH").getResponseCode();
var classifications=[403,429,503].map(function(code){var error=eeAppleHttpError_("APPLE_SEARCH",code);return [error.code,error.retryable];});
sequence=[403,403,403];var failed="";try{eeAppleFetch_("https://itunes.apple.com/search",{},"APPLE_SEARCH");}catch(error){failed=error.code+":"+error.retryable;}
JSON.stringify({recovered:recovered,slept:sleeps.length>0,classifications:classifications,failed:failed});
''')
        self.assertIn('"recovered":200', result)
        self.assertIn('"APPLE_SEARCH_HTTP_403",true', result)
        self.assertIn('"APPLE_SEARCH_HTTP_429",true', result)
        self.assertIn('"APPLE_SEARCH_HTTP_503",true', result)
        self.assertIn('"failed":"APPLE_SEARCH_HTTP_403:true"', result)

    def test_more_than_24_items_survive_and_frontend_reveals_all(self):
        self.assertNotIn("categoryLimit", self.code)
        self.assertNotIn("maxPerCategory", self.theme)
        self.assertIn("var items=group.items.slice();", self.theme)
        self.assertIn("requestPage(group.category,requestedOffset)", self.theme)
        self.assertIn("var requestedOffset=serverCursor;", self.theme)
        self.assertIn("serverCursor=returnedCursor", self.theme)
        self.assertIn("visible+CONFIG.revealStep", self.theme)
        self.assertIn("card.hidden=index>=CONFIG.initialPerCategory;", self.theme)
        self.assertIn('var less=el("button","ee-apple-toggle","Show less")', self.theme)

        result = self.run_apps_script(r'''
eeAppleSettings_=function(){return {enabled:true,storefront:"FR"};};
eeArticleAnalysis_=function(){return {postId:"1",title:"Test Artist",primaryArtists:["Test Artist"],people:[],associatedPeople:[],existingAppleArtistIds:[],relationshipGraph:{nodes:[],edges:[]}};};
eeSearchPlan_=function(){return [{category:"LISTEN",media:"music",entity:"album",term:"Test Artist",intent:"ARTIST",relationship:"primary band or artist",relationshipWeight:96,storefront:"FR"}];};
eeAppleSearch_=function(){var rows=[];for(var i=1;i<=30;i+=1)rows.push({collectionId:i,collectionName:"Album "+i,artistName:"Test Artist",artistId:99,collectionViewUrl:"https://music.apple.com/album/"+i});return {results:rows};};
eePrimaryExactArtistIds_=function(){return [];};
eeResolveIdentity_=function(){return {level:"HIGH",artistId:"99",confidenceScore:100};};
eeAppleLookup_=function(){return {results:[]};};
eeAppleTvSearch_=function(){return [];};
var payload=eeGeneratePayloadLegacy_({id:"1",title:"Test Artist",content:"This Apple-free article discusses Test Artist.",labels:["Test Artist"],url:"https://example.test/post"});
JSON.stringify({ready:eePayloadHasRecommendations_(payload),count:payload.categories[0].items.length,version:payload.generationVersion});
''')
        self.assertEqual('{"ready":true,"count":30,"version":3}', result)

    def test_payload_sheet_preserves_long_blogger_post_ids_as_plain_text(self):
        self.assertIn('sheet.getRange("A:A").setNumberFormat("@");', self.code)
        self.assertIn('String(post.id)', self.code)

    def test_public_reader_uses_targeted_post_id_lookup_not_full_sheet_scan(self):
        result = self.run_apps_script(r'''
var scans=0,ranges=[],rows={
  2:["42","","2026-01-01T00:00:00Z","FR",JSON.stringify({postId:"42",categories:[{category:"LISTEN",items:[{stableId:"old"}]}]}),"READY"],
  4:["42","","2026-02-01T00:00:00Z","FR",JSON.stringify({postId:"42",categories:[{category:"LISTEN",items:[{stableId:"new"}]}]}),"READY"]
};
eePayloadSheet_=function(){return {getLastRow:function(){return 7;},getDataRange:function(){scans+=1;throw new Error("full scan forbidden");},getRange:function(row,column,count,columns){ranges.push([row,column,count,columns]);if(column===1&&columns===1)return {createTextFinder:function(value){return {matchEntireCell:function(){return this;},findAll:function(){return [2,4].map(function(number){return {getRow:function(){return number;}};});}};}};return {getValues:function(){return [rows[row]];}};}};};
JSON.stringify({payload:eeGetPayload_("42"),scans:scans,ranges:ranges});
''')
        parsed = json.loads(result)
        self.assertEqual("new", parsed["payload"]["categories"][0]["items"][0]["stableId"])
        self.assertEqual(0, parsed["scans"])
        self.assertEqual([[2, 1, 6, 1], [2, 1, 1, 8], [4, 1, 1, 8]], parsed["ranges"])

    def test_payload_reader_writer_and_worker_choose_same_duplicate_ready_row(self):
        result = self.run_apps_script(r'''
function payload(id,version){return JSON.stringify({postId:"42",generationVersion:version,categories:[{category:"LISTEN",items:[{stableId:id}]}]});}
var rows=[
  ["postId","canonicalUrl","generatedAt","storefront","payloadJson","status","error","retryCount"],
  ["42","","2026-01-01T00:00:00Z","FR",payload("old",1),"READY","",1],
  ["42","","2026-04-01T00:00:00Z","FR","{}","EMPTY","newer empty",9],
  ["42","","2026-03-01T00:00:00Z","FR",payload("canonical",7),"READY","",3]
],writeRow=0;
eePayloadSheet_=function(){return {
  getLastRow:function(){return rows.length;},
  getDataRange:function(){return {getValues:function(){return rows.map(function(row){return row.slice();});}};},
  getRange:function(row,column,count,columns){
    return {
      createTextFinder:function(){return {matchEntireCell:function(){return this;},findAll:function(){return [2,3,4].map(function(number){return {getRow:function(){return number;}};});}};},
      getValues:function(){return [rows[row-1].slice(0,columns)];},
      setValues:function(values){writeRow=row;rows[row-1]=values[0].slice();}
    };
  }
};};
eePayloadAtLeastAsUseful_=function(){return true;};
eeEncodePayloadCell_=function(value){return JSON.stringify(value);};
CacheService={getScriptCache:function(){return {remove:function(){},removeAll:function(){}};}};
var before=eeGetPayload_("42"),state=eeProductionPayloadState_();
eePutPayload_({id:"42",url:"/42"},{postId:"42",storefront:"FR",categories:[{category:"LISTEN",items:[{stableId:"replacement"}]}]},"READY","",4);
JSON.stringify({reader:before.categories[0].items[0].stableId,stateVersion:state["42"].generationVersion,stateRetry:state["42"].retryCount,writeRow:writeRow});
''')
        self.assertEqual('{"reader":"canonical","stateVersion":7,"stateRetry":3,"writeRow":4}', result)

    def test_duplicate_row_selection_prefers_valid_ready_over_newer_invalid_state(self):
        result = self.run_apps_script(r'''
var values=[
  ["postId","canonicalUrl","generatedAt","storefront","payloadJson","status","error","retryCount"],
  ["42","","2026-03-01T00:00:00Z","FR",JSON.stringify({generationVersion:5,categories:[{category:"LISTEN",items:[{stableId:"ready"}]}]}),"READY","",2],
  ["42","","2026-04-01T00:00:00Z","FR","not-json","READY","broken",8],
  ["42","","2026-05-01T00:00:00Z","FR","{}","EMPTY","empty",9]
];
var selected=eeCanonicalPayloadRowFromValues_(values,"42");
JSON.stringify({row:selected.rowNumber,ready:selected.validReady,item:selected.payload.categories[0].items[0].stableId});
''')
        self.assertEqual('{"row":2,"ready":true,"item":"ready"}', result)

    def test_public_reader_duplicate_empty_and_malformed_rows_do_not_hide_ready(self):
        result = self.run_apps_script(r'''
var valid=JSON.stringify({postId:"42",categories:[{category:"LISTEN",items:[{stableId:"valid"}]}]}),rows={2:["42","","2026-03-01T00:00:00Z","FR","{}","EMPTY"],3:["42","","2026-04-01T00:00:00Z","FR","not-json","READY"],5:["42","","","FR",valid,"READY"],7:["42","","","FR",valid.replace("valid","highest-row"),"READY"]};
eePayloadSheet_=function(){return {getLastRow:function(){return 7;},getRange:function(row,column,count,columns){if(column===1&&columns===1)return {createTextFinder:function(){return {matchEntireCell:function(){return this;},findAll:function(){return [2,3,5,7].map(function(number){return {getRow:function(){return number;}};});}};}};return {getValues:function(){return [rows[row]];}};}};};
eeGetPayload_("42").categories[0].items[0].stableId;
''')
        self.assertEqual("highest-row", result)

    def test_public_page_builds_compact_envelope_without_full_payload_clone(self):
        page = self.code[self.code.index("function eePublicPayloadPage_"):self.code.index("function eeClearPublicPayloadCache_")]
        self.assertNotIn("eePublicPayload_(payload)", page)
        self.assertNotIn("JSON.stringify(payload)", page)
        self.assertNotIn("JSON.parse", page)
        result = self.run_apps_script(r'''
var originalItems=[{stableId:"one"},{stableId:"two"},{stableId:"three"},{stableId:"four"},{stableId:"five"}],payload={schemaVersion:1,postId:"42",diagnostics:{private:true},privateField:"no",categories:[{category:"LISTEN",items:originalItems}]};
var page=eePublicPayloadPage_(payload,"LISTEN",0,4);page.categories[0].items.pop();
JSON.stringify({keys:Object.keys(page).sort(),storedLength:payload.categories[0].items.length,diagnostics:page.diagnostics||null,privateField:page.privateField||null});
''')
        self.assertEqual('{"keys":["categories","postId","schemaVersion"],"storedLength":5,"diagnostics":null,"privateField":null}', result)

    def test_public_payload_initial_page_and_category_pagination(self):
        result = self.run_apps_script(r'''
function items(prefix,count){var rows=[];for(var i=0;i<count;i+=1)rows.push({stableId:prefix+i,title:prefix+i,url:"https://music.apple.com/"+prefix+i});return rows;}
var payload={schemaVersion:1,postId:"42",diagnostics:{private:true},categories:[{category:"LISTEN",items:items("l",30)},{category:"WATCH",items:items("w",10)},{category:"READ",items:[]}]};
var initial=eePublicPayloadPage_(payload,"",0,4),second=eePublicPayloadPage_(payload,"LISTEN",4,4),bad=eePublicPayloadPage_(payload,"LISTEN","bad",99),all=[],offset=0,page;
do{page=eePublicPayloadPage_(payload,"LISTEN",offset,4).categories[0];all=all.concat(page.items.map(function(item){return item.stableId;}));offset=page.nextOffset;}while(page.hasMore);
JSON.stringify({initial:initial.categories.map(function(group){return [group.category,group.items.length,group.total,group.hasMore];}),second:second.categories[0].items.map(function(item){return item.stableId;}),bad:[bad.categories[0].offset,bad.categories[0].limit],allCount:all.length,uniqueCount:Object.keys(all.reduce(function(map,id){map[id]=true;return map;},{})).length,privateDiagnostics:Object.prototype.hasOwnProperty.call(initial,"diagnostics")});
''')
        self.assertEqual(
            '{"initial":[["LISTEN",4,30,true],["WATCH",4,10,true]],"second":["l4","l5","l6","l7"],"bad":[0,4],"allCount":30,"uniqueCount":30,"privateDiagnostics":false}',
            result,
        )

    def test_public_endpoint_falls_back_when_slice_cache_fails(self):
        result = self.run_apps_script(r'''
var payload={schemaVersion:1,postId:"42",categories:[{category:"LISTEN",items:[1,2,3,4,5].map(function(id){return {stableId:String(id),title:String(id),url:"https://music.apple.com/"+id};})}]};
eeApplePostAllowed_=function(){return true;};eeGetPayload_=function(){return payload;};
CacheService={getScriptCache:function(){return {get:function(){throw new Error("cache unavailable");},put:function(){throw new Error("cache unavailable");}};}};
ContentService={MimeType:{JAVASCRIPT:"js",JSON:"json"},createTextOutput:function(text){return {text:text,setMimeType:function(){return this;}};}};
doGet({parameter:{action:"payload",postId:"42"}}).text;
''')
        parsed = json.loads(result)
        self.assertEqual(4, len(parsed["categories"][0]["items"]))
        self.assertTrue(parsed["categories"][0]["hasMore"])

    def test_public_endpoint_does_not_cache_payload_miss(self):
        result = self.run_apps_script(r'''
var payload={
  schemaVersion:1,
  postId:"42",
  categories:[
    {
      category:"LISTEN",
      items:[
        {
          stableId:"album",
          title:"Album",
          url:"https://music.apple.com/album"
        }
      ]
    }
  ]
};

var reads=0,puts=0,cache={};

eeApplePostAllowed_=function(){return true;};

eeGetPayload_=function(){
  reads+=1;
  return reads===1?null:payload;
};

CacheService={
  getScriptCache:function(){
    return {
      get:function(key){return cache[key]||null;},
      put:function(key,value){
        puts+=1;
        cache[key]=value;
      }
    };
  }
};

ContentService={
  MimeType:{JAVASCRIPT:"js",JSON:"json"},
  createTextOutput:function(text){
    return {
      text:text,
      setMimeType:function(){return this;}
    };
  }
};

var first=JSON.parse(
  doGet({
    parameter:{
      action:"payload",
      postId:"42"
    }
  }).text
);

var second=JSON.parse(
  doGet({
    parameter:{
      action:"payload",
      postId:"42"
    }
  }).text
);

JSON.stringify({
  firstCategories:first.categories.length,
  secondCategories:second.categories.length,
  reads:reads,
  puts:puts,
  keys:Object.keys(cache)
});
''')

        self.assertEqual(
            '{"firstCategories":0,"secondCategories":1,"reads":2,"puts":1,'
            '"keys":["ee-public-v3:42:ALL:0:4"]}',
            result,
        )

    def test_public_endpoint_ignores_cached_empty_payload(self):
        result = self.run_apps_script(r'''
var payload={
  schemaVersion:1,
  postId:"42",
  categories:[
    {
      category:"LISTEN",
      items:[
        {
          stableId:"album",
          title:"Album",
          url:"https://music.apple.com/album"
        }
      ]
    }
  ]
};

var reads=0,puts=0;
var cache={
  "ee-public-v3:42:ALL:0:4":
    JSON.stringify({
      schemaVersion:1,
      postId:"42",
      categories:[]
    })
};

eeApplePostAllowed_=function(){return true;};

eeGetPayload_=function(){
  reads+=1;
  return payload;
};

CacheService={
  getScriptCache:function(){
    return {
      get:function(key){return cache[key]||null;},
      put:function(key,value){
        puts+=1;
        cache[key]=value;
      }
    };
  }
};

ContentService={
  MimeType:{JAVASCRIPT:"js",JSON:"json"},
  createTextOutput:function(text){
    return {
      text:text,
      setMimeType:function(){return this;}
    };
  }
};

var response=JSON.parse(
  doGet({
    parameter:{
      action:"payload",
      postId:"42"
    }
  }).text
);

JSON.stringify({
  categories:response.categories.length,
  item:response.categories[0].items[0].stableId,
  reads:reads,
  puts:puts
});
''')

        self.assertEqual(
            '{"categories":1,"item":"album","reads":1,"puts":1}',
            result,
        )

    def test_normal_payload_write_invalidates_old_and_new_public_pages_after_write(self):
        result = self.run_apps_script(r'''
function items(count){var rows=[];for(var i=0;i<count;i++)rows.push({stableId:String(i)});return rows;}
var oldPayload={postId:"42",categories:[{category:"LISTEN",items:items(5)}]},nextPayload={postId:"42",categories:[{category:"LISTEN",items:items(9)},{category:"WATCH",items:items(2)}]},written=false,removed=[],events=[];
eeGetPayload_=function(){return oldPayload;};eePayloadAtLeastAsUseful_=function(){return true;};eeEncodePayloadCell_=function(){return "stored";};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["postId"]];}};},getRange:function(){return {setValues:function(){written=true;events.push("write");}};}};};
CacheService={getScriptCache:function(){return {remove:function(key){removed.push(key);},removeAll:function(keys){events.push("invalidate");removed=removed.concat(keys);}};}};
eePutPayload_({id:"42",url:""},nextPayload,"READY","",0);
JSON.stringify({written:written,events:events,keys:removed.filter(function(key){return key.indexOf("ee-public-v3:")===0;}).sort()});
''')
        self.assertEqual(
            '{"written":true,"events":["write","invalidate"],"keys":["ee-public-v3:42:ALL:0:4","ee-public-v3:42:LISTEN:0:4","ee-public-v3:42:LISTEN:4:4","ee-public-v3:42:LISTEN:8:4","ee-public-v3:42:WATCH:0:4"]}',
            result,
        )

    def test_quality_repair_write_invalidates_public_pages_after_success(self):
        result = self.run_apps_script(r'''
function items(count){var rows=[];for(var i=0;i<count;i++)rows.push({stableId:String(i)});return rows;}
var oldPayload={postId:"42",categories:[{category:"READ",items:items(5)}]},nextPayload={postId:"42",categories:[{category:"READ",items:items(9)}]},removed=[],writtenStatus="",events=[];
eeGetPayload_=function(){return oldPayload;};eeEncodePayloadCell_=function(){return "stored";};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["postId"],["42"]];}};},getRange:function(){return {setValues:function(values){writtenStatus=values[0][6];events.push("write");}};}};};
CacheService={getScriptCache:function(){return {remove:function(key){removed.push(key);},removeAll:function(keys){events.push("invalidate");removed=removed.concat(keys);}};}};
var ok=eePutReviewedQualityRepair_({id:"42",url:""},nextPayload);
JSON.stringify({ok:ok,status:writtenStatus,events:events,keys:removed.filter(function(key){return key.indexOf("ee-public-v3:")===0;}).sort()});
''')
        self.assertEqual(
            '{"ok":true,"status":"QUALITY_REPAIR","events":["write","invalidate"],"keys":["ee-public-v3:42:ALL:0:4","ee-public-v3:42:READ:0:4","ee-public-v3:42:READ:4:4","ee-public-v3:42:READ:8:4"]}',
            result,
        )

    def test_failed_quality_repair_sheet_write_does_not_invalidate_public_pages(self):
        result = self.run_apps_script(r'''
var invalidations=0,payload={postId:"42",categories:[{category:"LISTEN",items:[{stableId:"one"}]}]};
eeGetPayload_=function(){return payload;};eeEncodePayloadCell_=function(){return "stored";};
eePayloadSheet_=function(){return {getDataRange:function(){return {getValues:function(){return [["postId"],["42"]];}};},getRange:function(){return {setValues:function(){throw new Error("write failed");}};}};};
CacheService={getScriptCache:function(){return {remove:function(){invalidations+=1;},removeAll:function(){invalidations+=1;}};}};
try{eePutReviewedQualityRepair_({id:"42",url:""},payload);}catch(error){}
invalidations;
''')
        self.assertEqual("0", result)

    def test_public_cache_invalidation_has_no_200_offset_cap(self):
        result = self.run_apps_script(r'''
var items=[];for(var i=0;i<209;i++)items.push({stableId:String(i)});var removed=[];
CacheService={getScriptCache:function(){return {removeAll:function(keys){removed=removed.concat(keys);}};}};
eeClearPublicPayloadCache_("42",{categories:[{category:"LISTEN",items:items}]},null);
JSON.stringify({count:removed.length,has204:removed.indexOf("ee-public-v3:42:LISTEN:204:4")!==-1,has208:removed.indexOf("ee-public-v3:42:LISTEN:208:4")!==-1,last:removed[removed.length-1]});
''')
        self.assertEqual('{"count":54,"has204":true,"has208":true,"last":"ee-public-v3:42:LISTEN:208:4"}', result)

    def test_public_endpoint_cache_key_uses_canonical_effective_parameters(self):
        result = self.run_apps_script(r'''
var keys=[];eeApplePostAllowed_=function(){return true;};
CacheService={getScriptCache:function(){return {get:function(key){keys.push(key);return JSON.stringify({schemaVersion:1,postId:"42",categories:[{category:"LISTEN",items:[{stableId:"cached",title:"Cached",url:"https://music.apple.com/cached"}]}]});},put:function(){}};}};
ContentService={MimeType:{JAVASCRIPT:"js",JSON:"json"},createTextOutput:function(text){return {text:text,setMimeType:function(){return this;}};}};
doGet({parameter:{action:"payload",postId:"42",category:"listen",offset:"-2.5",limit:"999"}});
doGet({parameter:{action:"payload",postId:"42",category:"LISTEN",offset:"4.9",limit:"4.8"}});
JSON.stringify(keys);
''')
        self.assertEqual('["ee-public-v3:42:LISTEN:0:4","ee-public-v3:42:LISTEN:4:4"]', result)

    def test_frontend_starts_early_and_uses_async_fetch_without_hidden_preload(self):
        from pathlib import Path

        theme = Path(
            "deliverables/apple-related/Electric-Eye-Theme.xml"
        ).read_text(encoding="utf-8")

        marker = "ee-related-on-apple-candidate-js"
        self.assertIn(marker, theme)

        start = theme.index(marker)
        end = theme.index("</script>", start)
        apple = theme[start:end]

        self.assertIn(
            "https://archive.electriceyerock.com/proof/apple-payload-",
            apple,
        )
        self.assertIn("script.async=true;", apple)
        self.assertIn("loadStaticPayload(function(){", apple)
        self.assertIn('requestPage("",0)', apple)

        self.assertNotIn("fetch(CONFIG.endpoint+", apple)
        self.assertNotIn('rel="preload"', apple)
        self.assertNotIn("new Image()", apple)

    def test_frontend_server_cursor_advances_independently_of_duplicate_cards(self):
        apple = self.theme[self.theme.index('id=\'ee-related-on-apple-candidate-js\''):]
        self.assertIn("var requestedOffset=serverCursor;", apple)
        self.assertIn("if(!id||seenIds[id])return;", apple)
        self.assertIn("returnedCursor>requestedOffset", apple)
        self.assertIn("serverCursor=returnedCursor", apple)
        self.assertIn("hasMore=false;", apple)
        self.assertLess(apple.index("if(!id||seenIds[id])return;"), apple.index("serverCursor=returnedCursor"))

    def test_frontend_preserves_post_identity_after_context_dom_removal(self):
        self.assertEqual(2, self.theme.count("ee-apple-context-capture"))
        self.assertIn("window.EE_APPLE_POST_ID", self.theme)
        self.assertIn("window.EE_APPLE_POST_URL", self.theme)
        apple = self.theme.split("id='ee-related-on-apple-candidate-js'", 1)[1]
        self.assertIn('if(window.EE_APPLE_POST_ID)', apple)
        self.assertIn('name==="data-ee-post-id"', apple)

    def test_frontend_bad_item_cannot_abort_entire_module(self):
        apple = self.theme.split("id='ee-related-on-apple-candidate-js'", 1)[1]
        insertion = apple.index('postBody.insertAdjacentElement("afterend",module);')
        population = apple.index('categories.forEach(function(group){')
        self.assertLess(insertion, population)
        self.assertIn('try{appendItem(item);}catch(error){}', apple)
        self.assertIn('if(!module.querySelector(".ee-apple-card")){module.remove();return;}', apple)

    def test_frontend_can_collapse_before_all_remote_pages_are_loaded(self):
        apple = self.theme[self.theme.index('id=\'ee-related-on-apple-candidate-js\''):]
        # Current contract: on-demand paging only; no hidden prefetch.
        self.assertIn('var requestedOffset=serverCursor;', apple)
        self.assertIn('requestPage(group.category,requestedOffset)', apple)
        self.assertIn('more.disabled=true;', apple)
        self.assertIn('less.addEventListener("click"', apple)
        self.assertIn('card.hidden=index>=CONFIG.initialPerCategory', apple)

        self.assertNotIn("prefetchNext", apple)
        self.assertNotIn("prefetchPromise", apple)
        self.assertNotIn("prefetchedPage", apple)
        self.assertNotIn("IntersectionObserver", apple)
        self.assertNotIn('rootMargin:"800px 0px"', apple)


    def test_selective_refresh_has_independent_cursor_contract(self):
        refresh = self.code[self.code.index("function eeRefreshPayloadForPostId") :]
        self.assertNotIn('setProperty("EE_APPLE_BACKFILL_INDEX"', refresh)
        self.assertIn("EE_APPLE_REFRESH_READY_INDEX", refresh)
        self.assertIn("EE_APPLE_REFRESH_EMPTY_INDEX", refresh)
        self.assertIn("generationVersion: 3", self.code)

        result = self.run_apps_script(r'''
var stored={EE_APPLE_BACKFILL_INDEX:"77"};
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return stored[k]||"";},setProperty:function(k,v){stored[k]=v;},deleteProperty:function(k){delete stored[k];}};}};
eeFetchPostById_=function(id){return {id:id,title:"Selective",url:"",content:"",labels:[]};};
eeProcessPost_=function(post){return {generationVersion:2,postId:post.id,categories:[{category:"LISTEN",items:[{id:1}]}]};};
eeRefreshPayloadForPostId("3124541008960499514");
stored.EE_APPLE_BACKFILL_INDEX;
''')
        self.assertEqual("77", result)

    def test_artist_representative_post_has_live_article_fallback(self):
        self.assertIn("function eeFetchArtistRepresentativePost_", self.code)
        self.assertIn('message!==missingPrefix+preferred', self.code)
        self.assertIn('((artist||{}).articleIds||[])', self.code)
        self.assertIn('eeArticleIdentitySheet_().getDataRange().getValues()', self.code)
        self.assertGreaterEqual(
            self.code.count("eeFetchArtistRepresentativePost_("),
            4,
        )
        retry_start = self.code.index("function eeRetryNextStaleArtistIdentity")
        retry_end = self.code.index("function ee", retry_start + 20)
        self.assertNotIn("NO_REPRESENTATIVE_POST", self.code[retry_start:retry_end])

    def test_fetch_post_by_id_pages_feed_returns_match_and_reports_exhaustion(self):
        helper = self.code[
            self.code.index("function eeFetchPostById_") :
            self.code.index("function eeRetryStoredErrors_")
        ]
        self.assertIn("eeFetchPosts_(startIndex, batchSize)", helper)
        self.assertIn("startIndex += posts.length", helper)
        self.assertNotIn("UrlFetchApp.fetch", helper)
        self.assertNotRegex(helper, r"EE_APPLE_CONFIG\.feedUrl\s*\+\s*[\"']/[\"']")
        self.assertIn('throw new Error("Blogger post not found: " + targetId)', helper)

        discovery_worker = self.code[
            self.code.index("function eeDiscoverArtistsMaintenanceWorker_") :
            self.code.index("function eeRefreshStaleArtistsMaintenanceWorker_")
        ]
        self.assertIn("eeFetchArtistRepresentativePost_", discovery_worker)

        result = self.run_apps_script(r'''
var calls=[];
eeFetchPosts_=function(start,size){
  calls.push([start,size]);
  if(start===1)return [{id:"1"},{id:"2"}];
  if(start===3)return [{id:"999",title:"Target",url:"https://example.test/target",content:"Body",labels:["Target"]}];
  return [];
};
var post=eeFetchPostById_("999");
var foundCalls=calls.slice(),missing="";calls=[];
eeFetchPosts_=function(start,size){calls.push([start,size]);return start===1?[{id:"1"},{id:"2"}]:[];};
try{eeFetchPostById_("404");}catch(error){missing=error.message;}
JSON.stringify({id:post.id,title:post.title,foundCalls:foundCalls,missingCalls:calls,missing:missing});
''')
        self.assertEqual(
            '{"id":"999","title":"Target","foundCalls":[[1,500],[3,500]],'
            '"missingCalls":[[1,500],[3,500]],"missing":"Blogger post not found: 404"}',
            result,
        )

    def test_transient_article_failure_preserves_existing_row_and_batch_continues(self):
        result = self.run_apps_script(r'''
var writes=[];
eeAppleSettings_=function(){return {enabled:true};};
eeGeneratePayload_=function(){var error=new Error("APPLE_SEARCH_HTTP_403");error.retryable=true;throw error;};
eePutPayload_=function(post,payload,status,error){writes.push([post.id,status,error]);};
try{eeProcessPost_({id:"failed"});}catch(error){}
var props={EE_APPLE_BACKFILL_INDEX:"1"};
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;}};}};
eeFetchPosts_=function(){return [{id:"a",title:"A"},{id:"b",title:"B"}];};
eeGetPayload_=function(){return null;};
eeProcessPost_=function(post){if(post.id==="a")throw new Error("APPLE_SEARCH_HTTP_403");return {categories:[{category:"LISTEN",items:[{id:1}]}]};};
var batch=eeBackfillBatch(true);
JSON.stringify({write:writes[0],statuses:batch.results.map(function(item){return item.status;}),cursor:props.EE_APPLE_BACKFILL_INDEX});
''')
        self.assertEqual('{"statuses":["ERROR","READY"],"cursor":"3"}', result)

    def test_retryable_backfill_failure_pins_cursor(self):
        result = self.run_apps_script(r'''
var props={EE_APPLE_BACKFILL_INDEX:"9"};
PropertiesService={getScriptProperties:function(){return {getProperty:function(k){return props[k]||"";},setProperty:function(k,v){props[k]=v;}};}};
eeAppleSettings_=function(){return {enabled:true};};
eeFetchPosts_=function(){return [{id:"a",title:"A"}];};eeGetPayload_=function(){return null;};
eeProcessPost_=function(){var error=new Error("APPLE_SEARCH_HTTP_429");error.code="APPLE_SEARCH_HTTP_429";error.retryable=true;throw error;};
var result=eeBackfillBatch(true);JSON.stringify({status:result.status,cursor:props.EE_APPLE_BACKFILL_INDEX,next:result.nextIndex});
''')
        self.assertEqual('{"status":"RETRY_LATER","cursor":"9","next":9}', result)

    def test_old_valid_ready_payload_remains_compatible(self):
        result = self.run_apps_script('JSON.stringify(eePayloadHasRecommendations_({schemaVersion:1,categories:[{category:"READ",items:[{stableId:"old"}]}]}));')
        self.assertEqual("true", result)

    def test_javascript_parses_with_system_javascript_compiler(self):
        scripts = {}
        for script_id in (
            "ee-safe-article-redesign-js",
            "ee-related-on-apple-candidate-js",
            "ee-apple-music-embed-enhancer",
        ):
            start = self.theme.index(f"<script id='{script_id}'")
            start = self.theme.index("//<![CDATA[", start) + len("//<![CDATA[")
            end = self.theme.index("//]]>", start)
            scripts[script_id] = self.theme[start:end]

        for script_id, source in scripts.items():
            check_javascript_syntax(source, script_id)
        check_javascript_syntax(self.code, "Code")


if __name__ == "__main__":
    unittest.main()
