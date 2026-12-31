import copy
import unittest
from scripts import artist_archive_apple as aa
from scripts.artist_external_links import entry_link

class ArchiveAnchorTest(unittest.TestCase):
    def setUp(self):
        self.row = {"slug":"example","name":"Example","postId":"123","title":"Example - Live",
                    "articleUrl":"https://www.electriceyerock.com/example.html","albumRefs":{"456":"fr"}}
        self.post = {"pi":"123","t":self.row["title"],"u":self.row["articleUrl"],"l":["Example"],"a":["example"],"y":"concert_review"}
        self.authored = {"example":("Example",{"123":self.post})}
        self.registry = {"schemaVersion":1,"artists":{"example":{"name":"Example","anchors":{},"links":{}}}}
        self.card = {"stableId":"456","appleArtistId":"789","creator":"Example","title":"Release",
                     "canonicalAppleUrl":"https://music.apple.com/fr/album/release/456","artworkUrl":"https://is1-ssl.mzstatic.com/image.png","storefront":"FR"}
        self.cache = {"fr:456":{"checkedOn":aa.TODAY.isoformat(),"cards":[self.card]}}

    def apply(self):
        result, stats = aa.apply(copy.deepcopy(self.registry),[self.row],self.authored,self.cache)
        return result["artists"]["example"], stats

    def test_exact_album_anchor_and_retention(self):
        rec, stats = self.apply()
        self.assertEqual(stats["new_anchors"],1)
        self.assertEqual(rec["anchors"]["apple"],"789")
        self.assertEqual(len(aa.retained_evidence("example",rec,self.authored)),1)
        self.post["l"] = ["Other"]
        self.assertEqual(aa.retained_evidence("example",rec,self.authored),[])
        self.assertFalse(self.apply()[0]["links"])

    def test_pending_conflicting_and_homonym(self):
        self.row["albumRefs"]["222"]="fr"
        self.assertFalse(self.apply()[0]["links"])
        other=dict(self.card,stableId="222",appleArtistId="111",
                   canonicalAppleUrl="https://music.apple.com/fr/album/other/222")
        self.cache["fr:222"]={"checkedOn":aa.TODAY.isoformat(),"cards":[other]}
        self.assertFalse(self.apply()[0]["links"])
        other["creator"]="Different Artist"
        self.assertTrue(self.apply()[0]["links"])
        self.registry["artists"]["example-2"]={"name":"Example","links":{}}
        self.assertFalse(self.apply()[0]["links"])

    def test_mismatched_metadata_and_existing_link(self):
        self.card["canonicalAppleUrl"]="https://example.net/fr/album/release/456"
        self.assertFalse(self.apply()[0]["links"])
        self.card["canonicalAppleUrl"]="https://music.apple.com/fr/album/release/456"
        old=entry_link("https://music.apple.com/artist/999","review",["verified"],manual=True)
        self.registry["artists"]["example"]["links"]["appleMusic"]=old
        rec,_=self.apply()
        self.assertEqual(rec["links"]["appleMusic"],old)
        self.assertFalse(rec["anchors"])

    def test_cache_uses_successful_negatives_and_resumes(self):
        refs={("fr","456"),("gb","123")}
        cache={}
        calls=[]
        def lookup(country, ids):
            calls.append((country,ids))
            return {album:[] for album in ids}
        aa.fill_cache(refs,cache,max_batches=1,request=lookup,pause=lambda _:None)
        self.assertEqual(len(cache),1)
        aa.fill_cache(refs,cache,max_batches=2,request=lookup,pause=lambda _:None)
        self.assertEqual(len(cache),2)
        self.assertEqual(len(calls),2)

if __name__=="__main__":
    unittest.main()
