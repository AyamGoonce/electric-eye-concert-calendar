import json
import unittest
import tempfile
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from scripts.apple_editorial_themes import (theme_labels, theme_card, enrich_editorial_themes, apply_cards, refresh_theme_labels, LABEL_STATE, cache_key)
from scripts.apple_storefronts import Catalogue, seed_regional_themes, build_overlay, publish_regional_themes, write_overlay
from scripts.apple_read_pilot import is_pilot_link

ART="https://is1-ssl.mzstatic.com/image/thumb/Music/example/100x100bb.jpg"
def row(entity="movie",country="fr",ident=11,title="A Crime Story",desc="Detectives investigate a serial killer in this thriller."):
    movie=entity=="movie"
    return {"kind":"feature-movie" if movie else entity,"trackName":title,"artistName":"Creator","trackId":ident,
            "description":desc,"artworkUrl100":ART,"trackViewUrl":
                f"https://itunes.apple.com/{country}/movie/story/id{ident}" if movie else
                f"https://books.apple.com/{country}/{'book' if entity=='ebook' else 'audiobook'}/story/id{ident}"}

def payload():
    return {"postId":"1","subject":{"primaryArtists":["Artist"]},"identity":{},
            "categories":[{"category":"LISTEN","items":[{"stableId":"1","title":"Album","url":"https://music.apple.com/fr/album/1"}]},
                          {"category":"WATCH","items":[{"stableId":"2","title":"Music video","url":"https://music.apple.com/fr/music-video/2","relevanceTier":"DIRECT"}]}]}

class Themes(unittest.TestCase):
    def test_explicit_controlled_labels_only(self):
        self.assertEqual(theme_labels(["Serial killers","Rock","theme: arbitrary","Theme : Serial Killers"]),["serial killers"])
        self.assertEqual(theme_labels(["serial killers","Industrial Metal"]),[])
    def test_expanded_concepts_and_precision(self):
        self.assertEqual(theme_labels(["Theme: Marvel","Theme: superheroes","Theme: stripping","Theme: Porn","Theme: Sex","theme: space exploration","theme: music industry"]),
                         ["adult film industry","marvel superheroes","music industry","sexuality and culture","space exploration","strip clubs and burlesque","superheroes"])
        self.assertIsNotNone(theme_card(row(desc="Marvel Studios presents a film about heroes in a new adventure."),"marvel superheroes","movie","fr"))
        self.assertIsNone(theme_card(row(desc="A documentary about an engineering marvel."),"marvel superheroes","movie","fr"))
        self.assertIsNotNone(theme_card(row(desc="This documentary tells the history of strip clubs and the culture surrounding their performers."),"strip clubs and burlesque","movie","fr"))
        self.assertIsNotNone(theme_card(row("ebook",desc="A scholarly study of human sexuality and the history of social attitudes."),"sexuality and culture","ebook","fr"))
        self.assertIsNone(theme_card(dict(row("ebook",desc="A study of human sexuality."),genres=["Erotica","Fiction"]),"sexuality and culture","ebook","fr"))
        self.assertIsNotNone(theme_card(row(desc="A documentary about the adult film industry and its history."),"adult film industry","movie","fr"))
        self.assertIsNone(theme_card(row(desc="Adult video from the adult film industry."),"adult film industry","movie","fr"))

    def test_live_labels_override_stale_index_and_survive_feed_failure(self):
        def entry(pid,labels):
            return {"id":{"$t":"tag:blogger.com,1999:blog-123.post-"+pid},
                    "title":{"$t":"Article "+pid},"updated":{"$t":"2026-12-20T12:00:00Z"},
                    "link":[{"rel":"alternate","href":"https://www.electriceyerock.com/2025/10/article-"+pid+".html"}],
                    "category":[{"term":l} for l in labels]}
        p=payload()
        state={}
        stale={"articles":[{"pi":"1","l":[]}]}
        calls=[]
        def fetch(url):
            calls.append(url)
            self.assertIn("orderby=updated",url)
            return json.dumps({"feed":{"entry":[entry("1",["Theme: Serial Killers"]),entry("2",["Theme: Superheroes"])]}})
        refresh_theme_labels(stale,state,fetch=fetch,now=1,max_label_scans=0)
        self.assertEqual(len(calls),1)
        best={"1":((0,0),p)}
        def results(url):
            return json.dumps({"results":[]})
        repairs=enrich_editorial_themes(best,stale,state,fetch=results,now=1)
        self.assertEqual(repairs["1"]["subject"]["editorialThemes"],["serial killers"])
        self.assertEqual(repairs["1"]["categories"],p["categories"])
        self.assertEqual(repairs["2"]["subject"]["editorialThemes"],["superheroes"])
        self.assertEqual(repairs["2"]["categories"],[])
        def fail(_): raise OSError("Temporary")
        refresh_theme_labels(stale,state,fetch=fail,now=2,max_label_scans=0)
        self.assertEqual(theme_labels(state[LABEL_STATE]["posts"]["1"]["labels"]),["serial killers"])
        def removal(url):
            if "orderby=updated" in url:
                return json.dumps({"feed":{"entry":[entry("2",["Theme: Superheroes"])]}})
            self.assertTrue(url.endswith("/1?alt=json"))
            return json.dumps({"entry":entry("1",["Rock"])})
        stale={"articles":[{"pi":"1","l":["Theme: Serial Killers"]}]}
        refresh_theme_labels(stale,state,fetch=removal,now=3,max_label_scans=0)
        self.assertEqual(state[LABEL_STATE]["posts"]["1"]["labels"],[])
        removed=enrich_editorial_themes({"1":((0,0),repairs["1"])},stale,state,fetch=results,now=3)
        self.assertEqual(removed["1"],p)

    def test_older_label_discovered_from_exact_label_feed(self):
        state={}
        def fetch(url):
            if "/-/" not in url:
                return json.dumps({"feed":{"category":[{"term":"Theme: Superheroes"},{"term":"Rock"}],"entry":[]}})
            self.assertIn("Theme%3A%20Superheroes",url)
            return json.dumps({"feed":{"entry":[{"id":{"$t":"tag:blogger.com,1999:blog-123.post-99"},
                "title":{"$t":"Backdated playlist"},"updated":{"$t":"1991-04-01T10:00:00Z"},
                "link":[{"rel":"alternate","href":"https://www.electriceyerock.com/1991/04/playlist.html"}],
                "category":[{"term":"Theme: Superheroes"}]}]}})
        refresh_theme_labels({"articles":[]},state,fetch=fetch,now=1)
        self.assertEqual(theme_labels(state[LABEL_STATE]["posts"]["99"]["labels"]),["superheroes"])

    def test_evidence_and_links(self):
        self.assertIsNone(theme_card(row(desc="A comedy compares the neighbour to a serial killer."),"serial killers","movie","fr"))
        self.assertIsNone(theme_card(row(desc="A serial killer is mentioned."),"serial killers","movie","fr"))
        self.assertIsNone(theme_card(row(country="us"),"serial killers","movie","fr"))
        self.assertIsNone(theme_card(dict(row(),artworkUrl100="https://bad.example/x"),"serial killers","movie","fr"))
        self.assertIn("at=1010lScn",theme_card(row(),"serial killers","movie","fr")["url"])
        self.assertTrue(is_pilot_link(theme_card(row("ebook"),"serial killers","ebook","fr")["url"]))
    def test_no_unlabelled_queries_order_and_removal(self):
        p=payload()
        q=dict(p,postId="2")
        calls=[]
        def fetch(url):
            calls.append(url)
            entity=parse_qs(urlsplit(url).query)["entity"][0]
            return json.dumps({"results":[row(entity,ident={"movie":11,"ebook":12,"audiobook":13}[entity])]})
        state={}
        best={"1":((0,0),p),"2":((0,0),q)}
        index={"articles":[{"pi":"1","l":["Theme: Serial Killers"]},{"pi":"2","l":["Serial Killers"]}]}
        repairs=enrich_editorial_themes(best,index,state,fetch=fetch,now=1)
        self.assertEqual(set(repairs),{"1"})
        self.assertEqual(len(calls),6)
        result=repairs["1"]
        self.assertEqual(result["categories"][0],p["categories"][0])
        self.assertEqual([x["stableId"] for x in result["categories"][1]["items"]],["2","11"])
        self.assertEqual(len(result["categories"][2]["items"]),2)
        self.assertEqual(apply_cards(result,[],[]),p)
        self.assertEqual(enrich_editorial_themes({"1":((0,0),result)},index,state,fetch=fetch,now=2),{})
        self.assertEqual(len(calls),6)
    def test_direct_and_genre_order_and_duplicate(self):
        p=payload()
        p["subject"]["editorialThemes"]=["serial killers"]
        p["categories"][1]["items"].append({"stableId":"3","title":"Genre filler","discoverySource":"GENRE_ARTIST_FILM","url":"https://itunes.apple.com/fr/movie/id3"})
        card=theme_card(row(),"serial killers","movie","fr")
        out=apply_cards(p,[card,card])
        self.assertEqual([i["stableId"] for i in out["categories"][1]["items"]],["2","11","3"])
        self.assertEqual(apply_cards(out,[],[]),apply_cards(p,[],[]))

    def test_regional_independent_cache(self):
        p=payload()
        p["categories"]=[]
        p["subject"]["editorialThemes"]=["serial killers"]
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            entity,country=q["entity"][0],q["country"][0]
            return [row(entity,country,ident={"movie":11,"ebook":12,"audiobook":13}[entity])]
        cache=Catalogue({},fetch=fetch,now=1,max_requests=10)
        self.assertEqual(seed_regional_themes({"1":p},cache,6,("us",)),6)
        overlay=build_overlay(p,"us",cache)
        self.assertEqual([g["category"] for g in overlay["categories"]],["WATCH","READ"])
        self.assertTrue(all(c["storefront"]=="US" for g in overlay["categories"] for c in g["items"]))
        self.assertEqual(cache.remaining,4)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            path=target/"us"/"1.js"
            write_overlay(path,overlay)
            jobs={"us|1":{"fingerprint":"complete","editorialThemes":["serial killers"]}}
            untagged=dict(p,subject={})
            self.assertEqual(publish_regional_themes({"1":untagged},jobs,cache,target,2,("us",)),1)
            raw=path.read_text().split("window.__eeAppleRegionalReceive(",1)[1]
            self.assertEqual(json.JSONDecoder().raw_decode(raw)[0]["categories"],[])
            self.assertEqual(cache.remaining,4)

if __name__=="__main__": unittest.main()
