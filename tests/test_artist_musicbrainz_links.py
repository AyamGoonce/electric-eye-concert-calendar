import copy
import unittest
from collections import defaultdict
from scripts import artist_musicbrainz_core as mb
from scripts.artist_external_links import entry_link

class HistoricalRelationshipTest(unittest.TestCase):
    def candidate(self, gid, *relations):
        c = {"name":"Same Name","links":defaultdict(set),"qid":set()}
        for guid,url in relations:
            mb.add_relation(c, mb.TYPES.get(guid), url)
        return gid,c

    def test_exact_apple_and_legacy_relation_guids(self):
        for guid in ("63cc5d1f-f096-4c94-a43f-ecb32ea94161","f8319a2f-f824-4617-81c8-be6560b3b203"):
            _,c=self.candidate("x",(guid,"https://itunes.apple.com/gb/artist/same-name/id123"),(guid,"https://music.apple.com/us/artist/123"),(guid,"https://music.apple.com/us/album/123"))
            self.assertEqual(c["links"]["appleMusic"], {"https://music.apple.com/artist/123"})
        for url in ("https://music.apple.com.evil.example/artist/123","https://music.apple.com@evil.example/artist/123","https://music.apple.com/us/album/123","https://music.apple.com/us/artist/123?i=99","http://music.apple.com/us/artist/123"):
            self.assertIsNone(mb.apple_profile(url))
    def test_conflicts_and_name_only(self):
        i={"artists":[{"slug":"same-name","canonicalName":"Same Name"}]}
        a="12345678-1234-1234-1234-123456789012"
        b="12345678-1234-1234-1234-123456789013"
        apple="63cc5d1f-f096-4c94-a43f-ecb32ea94161"
        site="fe33d22f-c3b0-4d68-bd53-a856badf2b15"
        data={"schemaVersion":1,"artists":{"same-name":{"name":"Same Name","anchors":{"apple":"123"},"links":{"website":entry_link("https://original.example/","review",["review"],manual=True)}}}}
        candidates=dict([self.candidate(a,(apple,"https://music.apple.com/artist/123"),(site,"https://other.example/"))])
        result=mb.enrich(copy.deepcopy(data),i,candidates,"test")
        self.assertEqual(result["artists"]["same-name"]["musicbrainz"],a)
        self.assertEqual(result["artists"]["same-name"]["links"]["website"],data["artists"]["same-name"]["links"]["website"])
        self.assertEqual(result["artists"]["same-name"]["musicbrainzConflicts"],["website"])
        candidates.update([self.candidate(b,(apple,"https://music.apple.com/artist/123"))])
        self.assertNotIn("musicbrainz",mb.enrich(copy.deepcopy(data),i,candidates,"test")["artists"]["same-name"])
        no_anchor=copy.deepcopy(data); no_anchor["artists"]["same-name"]["anchors"]={}
        self.assertNotIn("musicbrainz",mb.enrich(no_anchor,i,candidates,"test")["artists"]["same-name"])
        candidates.pop(b)
        candidates[a]["links"]["appleMusic"].add("https://music.apple.com/artist/999")
        self.assertNotIn("musicbrainz",mb.enrich(copy.deepcopy(data),i,candidates,"test")["artists"]["same-name"])

if __name__=="__main__":
    unittest.main()
