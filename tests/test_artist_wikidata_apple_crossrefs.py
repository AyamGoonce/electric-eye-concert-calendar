import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from artist_wikidata_apple_crossrefs import targets,plan
from artist_wikidata_crossrefs import apply
from artist_external_links import entry_link

class AppleCrossrefTests(unittest.TestCase):
    def setUp(self):
        self.r={"schemaVersion":1,"artists":{"example":{"name":"Example Artist","links":{"appleMusic":entry_link("https://music.apple.com/artist/123","test",["test"])},"anchors":{"apple":"123"}}}}
        self.idx={"artists":[{"slug":"example","canonicalName":"Example Artist"}]}
        def c(v): return [{"rank":"normal","mainsnak":{"datavalue":{"value":v}}}]
        self.e={"id":"Q123","labels":{"en":{"value":"Example Artist"}},"claims":{"P2850":c("123"),"P2003":c("exampleartist"),"P434":c("11111111-1111-1111-1111-111111111111")}}

    def test_exact_apple_not_name_only(self):
        t=targets(self.r,self.idx)
        p,e=plan(self.r,t,{"123":[self.e]})
        out,stats=apply(self.r,p,e)
        self.assertEqual(stats["artists_improved"],1)
        self.assertIn("instagram",out["artists"]["example"]["links"])

    def test_no_anchor(self):
        self.r["artists"]["example"]["anchors"]={}
        self.assertEqual(targets(self.r,self.idx),{})

    def test_ambiguous_candidate(self):
        e2=dict(self.e,id="Q456")
        p,e=plan(self.r,targets(self.r,self.idx),{"123":[self.e,e2]})
        self.assertEqual(p,{})

if __name__=="__main__":
    unittest.main()
