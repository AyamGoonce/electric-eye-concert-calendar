import json
import unittest
import tempfile
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from scripts.apple_editorial_themes import (theme_labels, theme_card, enrich_editorial_themes, apply_cards)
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
