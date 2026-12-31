import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from artist_review_title_anchors import apply, retained_review_evidence, artist_metadata
from apple_index_recovery import linked_album_row
from unittest.mock import patch
from artist_external_links import build

class ReviewIdentityTests(unittest.TestCase):
    def setUp(self):
        self.r={"schemaVersion":1,"artists":{"example":{"name":"Example Artist","links":{},"anchors":{}}}}
        self.row=dict(slug="example",name="Example Artist",postId="123",title="Album Review: Example Artist - Example Release",
                      articleUrl="https://example.com/review",releaseTitle="Example Release",storefront="fr")
        self.row["card"]=linked_album_row(dict(wrapperType="collection",collectionId=456,artistId=789,
            artistName="Example Artist",collectionName="Example Release",collectionViewUrl="https://music.apple.com/fr/album/example-release/456",
            artworkUrl100="https://is1-ssl.mzstatic.com/image/art.jpg"),"456","fr")
        self.rows=[dict(slug="example",appleArtistId="789",evidence=[self.row])]
        self.authored={"example":("Example Artist",{"123":dict(t=self.row["title"],u=self.row["articleUrl"],y="album_review",l=["Example Artist"])})}
        self.meta={c:{"789":[artist_metadata(dict(wrapperType="artist",artistId=789,artistName="Example Artist",
                   artistLinkUrl=f"https://music.apple.com/{c}/artist/example-artist/789"),"789",c)]} for c in ("fr","us")}

    def test_promote_and_retain_only_exact_evidence(self):
        out,stats=apply(self.r,self.rows,self.authored,self.meta)
        self.assertEqual(stats["new_artists"],1)
        record=out["artists"]["example"]
        self.assertEqual(record["anchors"]["apple"],"789")
        self.assertEqual(len(retained_review_evidence("example",record,self.authored)),1)
        self.authored["example"][1]["123"]["t"]="Changed title"
        self.assertEqual(retained_review_evidence("example",record,self.authored),[])

    def test_regular_refresh_retains_then_removes_stale_evidence(self):
        out,_=apply(self.r,self.rows,self.authored,self.meta)
        idx={"artists":[{"slug":"example","canonicalName":"Example Artist"}]}
        with patch("artist_external_links.verified_apple_payloads",return_value={}), patch("artist_external_links.editorial_direct_articles",return_value=self.authored):
            refreshed=build(idx,{},out,Path("."),limit=0)
            self.assertEqual(refreshed["artists"]["example"]["anchors"]["apple"],"789")
            self.authored["example"][1]["123"]["t"]="Changed title"
            stale=build(idx,{},refreshed,Path("."),limit=0)
            self.assertEqual(stale["artists"]["example"]["links"],{})

    def test_reject_collaboration_primary_artist(self):
        self.meta["fr"]["789"][0]["artistName"]="Different Artist"
        out,stats=apply(self.r,self.rows,self.authored,self.meta)
        self.assertEqual(stats["creator_or_evidence_rejected"],1)
        self.assertEqual(out["artists"]["example"]["links"],{})

    def test_reject_missing_storefront_result(self):
        del self.meta["us"]
        out,stats=apply(self.r,self.rows,self.authored,self.meta)
        self.assertEqual(stats["metadata_pending"],1)
        self.assertEqual(out["artists"]["example"]["links"],{})

if __name__=="__main__":
    unittest.main()
