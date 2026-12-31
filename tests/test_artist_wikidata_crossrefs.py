import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from artist_wikidata_crossrefs import plan, apply
from artist_external_links import entry_link

MB="11111111-1111-1111-1111-111111111111"
def claim(v):
    return [{"rank":"normal","mainsnak":{"datavalue":{"value":v}}}]

class CrossrefTests(unittest.TestCase):
    def setUp(self):
        self.r={"schemaVersion":1,"artists":{"example":{"name":"Example Artist","links":{"appleMusic":entry_link("https://music.apple.com/artist/123","test",["test"])},"anchors":{"apple":"123"},"musicbrainz":MB}}}
        self.idx={"artists":[{"slug":"example","canonicalName":"Example Artist"}]}
        self.c={MB:{"qid":{"Q123"}}}
        self.entities={"Q123":{"id":"Q123","labels":{"en":{"value":"Example Artist"}},"claims":{"P434":claim(MB),"P2850":claim("123"),"P2003":claim("exampleartist"),"P856":claim("https://exampleartist.com/")}}}

    def test_exact_backlink(self):
        p=plan(self.r,self.idx,self.c)
        out,stats=apply(self.r,p,self.entities)
        self.assertEqual(stats["artists_improved"],1)
        self.assertEqual(len(out["artists"]["example"]["links"]),3)
        self.assertEqual(out["artists"]["example"]["wikidata"],"Q123")

    def test_wrong_anchor_rejected(self):
        self.entities["Q123"]["claims"]["P2850"]=claim("999")
        out,stats=apply(self.r,plan(self.r,self.idx,self.c),self.entities)
        self.assertEqual(stats["identity_conflict"],1)
        self.assertEqual(len(out["artists"]["example"]["links"]),1)

    def test_keep_existing(self):
        self.r["artists"]["example"]["links"]["instagram"]=entry_link("https://instagram.com/old","test",["test"])
        out,stats=apply(self.r,plan(self.r,self.idx,self.c),self.entities)
        self.assertEqual(out["artists"]["example"]["links"]["instagram"]["url"],"https://instagram.com/old")

    def test_shared_id_rejected(self):
        self.c["22222222-2222-2222-2222-222222222222"]={"qid":{"Q123"}}
        self.assertEqual(plan(self.r,self.idx,self.c),{})

if __name__=="__main__":
    unittest.main()
