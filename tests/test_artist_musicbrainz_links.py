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

    def test_two_editorially_reviewed_members_are_required(self):
        a="12345678-1234-1234-1234-123456789012"
        b="12345678-1234-1234-1234-123456789013"
        member1="12345678-1234-1234-1234-123456789014"
        member2="12345678-1234-1234-1234-123456789015"
        i={"artists":[{"slug":"same-name","canonicalName":"Same Name","members":["Jane Example","Joe Example"],"identityEvidence":["Reviewed Electric Eye artist relationship"]}]}
        data={"schemaVersion":1,"artists":{"same-name":{"name":"Same Name","anchors":{},"links":{}}}}
        c=dict([self.candidate(a,("fe33d22f-c3b0-4d68-bd53-a856badf2b15","https://official.example/"))])
        c[a]["members"]={"jane example":{member1}}
        self.assertNotIn("musicbrainz",mb.enrich(copy.deepcopy(data),i,c,"test")["artists"]["same-name"])
        c[a]["members"]["joe example"]={member2}
        out=mb.enrich(copy.deepcopy(data),i,c,"test")["artists"]["same-name"]
        self.assertEqual(out["musicbrainz"],a)
        self.assertEqual(out["links"]["website"]["url"],"https://official.example/")
        self.assertEqual(out["musicbrainzMemberEvidence"],["jane example","joe example"])
        c[b]=copy.deepcopy(c[a])
        self.assertNotIn("musicbrainz",mb.enrich(copy.deepcopy(data),i,c,"test")["artists"]["same-name"])

    def test_legacy_direct_catalogue_album(self):
        from scripts.artist_external_links import owned_album_id
        card={"creator":"Same Name","appleArtistId":"123","relevanceTier":"DIRECT","mediaType":"Album",
              "canonicalAppleUrl":"https://music.apple.com/fr/album/title/456?uo=4",
              "relevanceReason":"Album by the article's verified artist.",
              "relationshipContext":"Album by the article's verified artist."}
        self.assertEqual(owned_album_id(card,"same name","123"),"456")
        self.assertIsNone(owned_album_id(dict(card,recommendationProvenance="GENRE_FALLBACK"),"same name","123"))
        self.assertIsNone(owned_album_id(dict(card,canonicalAppleUrl="https://music.apple.com.evil.example/fr/album/title/456"),"same name","123"))
        self.assertIsNone(owned_album_id(dict(card,appleArtistId="999"),"same name","123"))

    def test_member_table_extracts_historical_members_only(self):
        import io, sqlite3, tarfile, tempfile
        from pathlib import Path
        def row(n, fields):
            x=[r"\N"]*n
            for k,v in fields.items(): x[k]=str(v)
            return "\t".join(x)+"\n"
        gids=["12345678-1234-1234-1234-12345678901"+str(i) for i in range(3)]
        tables={
            "artist": "".join(row(19,{0:n+1,1:gids[n],2:name}) for n,name in enumerate(["Same Name","Jane Example","Joe Example"])),
            "l_artist_artist": row(9,{0:1,1:11,2:2,3:1})+row(9,{0:2,1:12,2:3,3:1}),
            "l_artist_url": row(9,{0:1,1:13,2:1,3:1}),
            "link": row(11,{0:11,1:31,10:"f"})+row(11,{0:12,1:31,5:"2010",10:"t"})+row(11,{0:13,1:32,10:"f"}),
            "link_type": row(16,{0:31,3:mb.MEMBER_GUID,4:"artist",5:"artist",12:"f"})+row(16,{0:32,3:"fe33d22f-c3b0-4d68-bd53-a856badf2b15",4:"artist",5:"url",12:"f"}),
            "url": row(5,{0:1,2:"https://official.example/"})
        }
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"core.tar.bz2"
            with tarfile.open(path,"w:bz2") as f:
                for name,value in reversed(list(tables.items())):
                    b=value.encode(); info=tarfile.TarInfo("mbdump/"+name);info.size=len(b);f.addfile(info,io.BytesIO(b))
            db=sqlite3.connect(":memory:")
            candidates=mb.extract(path,{"same name"},set(),db,{"jane example","joe example"})
            self.assertEqual(candidates[gids[0]]["members"],{"jane example":{gids[1]},"joe example":{gids[2]}})

    def test_authored_review_title_identity_and_manifest(self):
        import hashlib, json, tempfile
        from pathlib import Path
        from scripts.artist_external_links import verified_apple_payloads
        a={"slug":"same-name","canonicalName":"Same Name","articleIds":["123"],"ambiguityClass":"ambiguous"}
        article={"pi":"123","t":"Album Review: Same Name - Midnight Thunder","a":["same-name"],"y":"album_review"}
        card={"creator":"Same Name","title":"Midnight Thunder","appleArtistId":"456",
              "stableId":"789","canonicalAppleUrl":"https://music.apple.com/fr/album/midnight-thunder/789","mediaType":"Album","relevanceTier":"DIRECT","recommendationProvenance":"EXACT_SUBJECT"}
        payload={"postId":"123","identity":{"level":"HIGH","artistId":"456"},"subject":{"primaryArtists":["Same Name"]},
                 "categories":[{"category":"LISTEN","items":[card]}]}
        with tempfile.TemporaryDirectory() as d:
            proof=Path(d)
            def write_index():
                data="window.ElectricEyeContentIndex=Object.freeze("+json.dumps({"artists":{"same-name":{"n":"Same Name","da":[0]}},"articles":[article]})+");"
                digest=hashlib.sha256(data.encode()).hexdigest()
                filename="electric-eye-content."+digest[:16]+".js"
                (proof/filename).write_text(data)
                (proof/"electric-eye-content-current.js").write_text("window.ElectricEyeContentManifest=Object.freeze("+json.dumps({"data":filename,"sha256":digest})+");")
            write_index()
            (proof/"apple-payload-123.js").write_text("window.__EE_APPLE_STATIC_PAYLOAD__="+json.dumps(payload)+";")
            self.assertEqual(verified_apple_payloads([a],proof),{"same-name":("456",["123"])})
            article["t"]="Same Name concert photo gallery"
            write_index()
            self.assertEqual(verified_apple_payloads([a],proof),{})
            article["t"]="Album Review: Same Name - Midnight Thunder"
            article["a"]=["another-artist"]
            write_index()
            self.assertEqual(verified_apple_payloads([a],proof),{})

if __name__=="__main__":
    unittest.main()
