import copy
import unittest

from concert_calendar.artist_image_selection import apply_artist_images, load_overrides
from concert_calendar.archive_seo import artist_social_photo
from concert_calendar.content_index import build_index

BASE = "https://blogger.googleusercontent.com/img/b/R29vZ2xl/example/s72-c/"
def article(name, kind, day, image, artists=("example",)):
    return {"t":name,"u":f"https://www.electriceyerock.com/2026/12/{day}.html",
            "y":kind,"d":f"2026-12-{day:02d}","im":BASE+image,"a":list(artists)}
def idx(articles, direct):
    return {"artists":{"example":{"n":"Example Artist","al":[],"ar":list(range(len(articles))),"da":direct}},
            "articles":articles}

class ArtistImages(unittest.TestCase):
    def test_priority_and_incidental_coverage(self):
        data=idx([article("Other Band @ Venue","concert_review",30,"other.jpg"),
                  article("Example Artist announces a tour","news",29,"news.jpg"),
                  article("Album Review: Example Artist - Record","album_review",28,"cover.jpg"),
                  article("Example Artist @ Venue","concert_review",10,"live.jpg"),
                  article("A tribute to Example Artist @ Venue","concert_review",31,"other.jpg")],[1,2,3,4])
        before=copy.deepcopy(data)
        apply_artist_images(data,{})
        self.assertEqual([3,2,1],[x["id"] for x in data["artists"]["example"]["hc"]])
        self.assertEqual(before["articles"], data["articles"])
        self.assertEqual(before["artists"]["example"]["ar"], data["artists"]["example"]["ar"])
        self.assertTrue(artist_social_photo(data,data["artists"]["example"]).endswith("/s1200/live.jpg"))

    def test_precise_filename_can_rescue_an_indirect_association(self):
        data=idx([article("A Night of Jazz","concert_review",1,"ExampleArtist20261201.jpg"),
                  article("Other Band","news",2,"Artist.jpg")],[])
        apply_artist_images(data,{})
        self.assertEqual([0],[x["id"] for x in data["artists"]["example"]["hc"]])

    def test_selected_image_is_persistent_including_missing_feed_thumbnail(self):
        a=article("Other Band","concert_review",1,"other.jpg")
        a.pop("im")
        data=idx([a],[])
        selected=BASE+"selected.jpg"
        apply_artist_images(data,{"example":{"article_url":a["u"],"image_url":selected}})
        self.assertEqual([{"id":0,"im":selected}],data["artists"]["example"]["hc"])
        self.assertNotIn("im",a)
        self.assertTrue(artist_social_photo(data,data["artists"]["example"]).endswith("/s1200/selected.jpg"))
        apply_artist_images(data,{"example":None})
        self.assertEqual([],data["artists"]["example"]["hc"])
        self.assertIsNone(artist_social_photo(data,data["artists"]["example"]))
        self.assertEqual([0],data["artists"]["example"]["ar"])

    def test_stale_selection_never_falls_back_to_unapproved_photo(self):
        data=idx([article("Example Artist @ Venue","concert_review",1,"auto.jpg")],[0])
        diagnostic=apply_artist_images(data,{"example":{"article_url":"https://www.electriceyerock.com/2026/01/missing.html","image_url":BASE+"chosen.jpg"}})
        self.assertEqual(["example"],diagnostic["staleOverrides"])
        self.assertEqual([],data["artists"]["example"]["hc"])

    def test_related_manual_source_does_not_change_article_membership(self):
        data=idx([article("Example Artist @ Venue","concert_review",1,"auto.jpg"),
                  article("Side Project @ Venue","concert_review",2,"other.jpg")],[0])
        data["artists"]["example"]["ar"]=[0]
        before=copy.deepcopy(data)
        decision={"article_url":data["articles"][1]["u"],"image_url":BASE+"chosen.jpg"}
        self.assertEqual(["example"],apply_artist_images(data,{"example":decision})["staleOverrides"])
        decision["allow_related_source"]=True
        self.assertEqual([],apply_artist_images(data,{"example":decision})["staleOverrides"])
        self.assertEqual([{"id":1,"im":BASE+"chosen.jpg","reviewedSource":True}],data["artists"]["example"]["hc"])
        self.assertEqual(before["articles"],data["articles"])
        self.assertEqual([0],data["artists"]["example"]["ar"])
        self.assertEqual([0],data["artists"]["example"]["da"])
        self.assertTrue(artist_social_photo(data,data["artists"]["example"]).endswith("/s1200/chosen.jpg"))
        apply_artist_images(data,{})
        self.assertEqual([0],[row["id"] for row in data["artists"]["example"]["hc"]])

    def test_related_performance_never_becomes_automatic_portrait(self):
        data = idx([article("Example Artist @ Venue", "concert_review", 1, "ExampleArtist.jpg"),
                    article("Other Band @ Venue", "concert_review", 2, "ExampleArtist.jpg")], [0])
        data["artists"]["example"]["ra"] = [1]
        apply_artist_images(data, {})
        self.assertEqual([0], [row["id"] for row in data["artists"]["example"]["hc"]])

    def test_manual_portrait_locked_unless_opted_in_to_strict_direct_renewal(self):
        data = idx([article("Example Artist @ Venue", "concert_review", 1, "old.jpg"),
                    article("Other Band @ Venue", "concert_review", 2, "ExampleArtist.jpg"),
                    article("Example Artist @ Venue", "concert_review", 3, "ExampleArtist.jpg"),
                    article("Example Artist & Other Band @ Venue", "concert_review", 4, "ExampleArtist.jpg")],
                   [0,2,3])
        for a in data["articles"]:
            a["ed"] = a["d"]
        artist = data["artists"]["example"]
        artist["ra"] = [1]
        decision = {"article_url": data["articles"][0]["u"], "image_url": BASE+"selected.jpg"}
        apply_artist_images(data, {"example": decision})
        self.assertEqual(artist["hc"][0]["im"], decision["image_url"])
        decision["renew_on_direct_review"] = True
        diagnostic = apply_artist_images(data, {"example": decision})
        self.assertEqual([2], [r["id"] for r in artist["hc"]])
        self.assertEqual(diagnostic["renewed"], ["example"])
        data["articles"][2]["im"] = BASE+"generic.jpg"
        apply_artist_images(data, {"example": decision})
        self.assertEqual(artist["hc"][0]["im"], decision["image_url"])
        apply_artist_images(data, {"example": None})
        self.assertEqual(artist["hc"], [])

    def test_registry_contains_reviewed_decisions(self):
        registry=load_overrides()
        self.assertGreaterEqual(len(registry),17)
        self.assertIsNone(registry["joy-division"])
        self.assertTrue(registry["thom-yorke"]["image_url"])
        self.assertGreaterEqual(len(registry), 17)
        self.assertTrue(registry["adrian-belew"]["allow_related_source"])
        self.assertNotIn("hafid-djemai", registry)

    def test_retired_artist_urls_redirect_without_duplicate_profiles(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from concert_calendar.production_export import write_clean_routes
        data={"artists":{"jason-isbell":{"n":"Jason Isbell","ar":[],"da":[],"hc":[]},
                         "kid-congo":{"n":"Kid Congo","ar":[],"da":[],"hc":[]}},"articles":[]}
        with TemporaryDirectory() as directory:
            result=write_clean_routes(directory,data,[],genre_index={"genres":[]},ad_config={})
            self.assertEqual(2,result["artists"])
            for old, target in [("jason-isbell-and-the-400-unit","jason-isbell"),("pink-monkey-birds","kid-congo")]:
                page=Path(directory,"artist",old,"index.html").read_text()
                self.assertIn('rel="canonical" href="https://archive.electriceyerock.com/artist/'+target+'/"',page)
                self.assertNotIn("/artist/"+old+"/",Path(directory,"archive-sitemap.xml").read_text())
            self.assertFalse(Path(directory,"artist","hafid-djemai").exists())

    def test_axl_editorial_scope(self):
        def entry(title,slug,pid,labels):
            return {"id":{"$t":"tag:blogger.com,1999:blog-1.post-"+pid},"title":{"$t":title},
                    "published":{"$t":"2026-12-01T10:00:00Z"},
                    "category":[{"term":x} for x in labels],
                    "link":[{"rel":"alternate","type":"text/html","href":"https://www.electriceyerock.com/2026/12/"+slug+".html"}],
                    "media$thumbnail":{"url":BASE+"band.jpg"}}
        rows=[entry("AC/DC @ Marseille","marseille","7246169822937525098",["AC/DC","Concert Review"]),
              entry("AC/DC @ Paris","paris","2",["AC/DC","Axl Rose","Concert Review"]),
              entry("Guns N' Roses @ Paris","guns","3",["Guns N' Roses","Concert Review"]),
              entry("Axl Rose announces new music","solo","4",["Axl Rose","News"])]
        index=build_index(rows)
        axl=index["artists"]["axl-rose"]
        self.assertFalse(axl["identity"]["hideFromArtistIndex"])
        self.assertEqual([0,2,3],axl["ar"])
        self.assertEqual([0,3],axl["da"])
        # Isolate automatic selection from the production override registry.
        apply_artist_images(index,{})
        self.assertEqual([3],[r["id"] for r in axl["hc"]])
        apply_artist_images(index,{"axl-rose":{"article_url":index["articles"][2]["u"],"image_url":BASE+"band.jpg"}})
        self.assertEqual([2],[r["id"] for r in axl["hc"]])
        self.assertNotIn("axl-rose",index["articles"][1]["a"])

if __name__ == "__main__":
    unittest.main()
