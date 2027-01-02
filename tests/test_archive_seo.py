import json
import re
import unittest
from unittest.mock import patch
from concert_calendar import archive_seo as seo

URL = "https://www.electriceyerock.com/2026/12/test.html"
PHOTO = "https://blogger.googleusercontent.com/img/b/R29vZ2xl/a/s72-c/test.JPG"
CANON = seo.ARCHIVE+"/artist/test/"

def article(title, kind="concert_review", url=URL, image=PHOTO, date="2026-12-01"):
    return {"t":title,"u":url,"y":kind,"im":image,"d":date}

def slugify(n):
    return re.sub(r"[^a-z0-9]+","-",n.lower()).strip("-")

class TestArchiveSEO(unittest.TestCase):
    def test_metadata_is_safe_and_uses_collection_not_article(self):
        title = 'Test </script><script>alert(1)</script>'
        out = seo.metadata(title,"Coverage & photography",CANON,"Test",
                  [article("Actual review")], PHOTO, {"@type":"MusicGroup","name":title,"sameAs":["https://music.apple.com/artist/123"]})
        self.assertIn('property="og:image"',out)
        self.assertIn('name="twitter:card" content="summary_large_image"',out)
        self.assertIn('content="Coverage &amp; photography"',out)
        self.assertNotIn("<script>alert(1)",out)
        payload = out.split('<script type="application/ld+json">')[1].split('</script>')[0]
        graph = json.loads(payload)["@graph"]
        self.assertEqual(graph[0]["@type"],"CollectionPage")
        self.assertEqual(graph[0]["url"],CANON)
        self.assertEqual(graph[0]["mainEntity"]["itemListElement"][0]["url"],URL)
        self.assertEqual(graph[1]["@type"],"BreadcrumbList")
        self.assertEqual(graph[2]["name"],title)

    def test_hero_prioritizes_named_review_and_rejects_video(self):
        data = [article("Test video","concert_review", image="https://i.ytimg.com/vi/abcdefghijk/default.jpg"),
                article("Other performer","concert_review", image=PHOTO.replace("/a/","/b/")),
                article("Test @ Venue","concert_review"),
                article("Test new album","news")]
        self.assertEqual(seo.social_photo(data,"Test",[],slugify),PHOTO.replace("/s72-c/","/s1200/"))
        self.assertIsNone(seo.social_photo(data[:1],"Test",[],slugify))

    def test_static_links_escaped_and_articles_validated(self):
        records=seo.article_records({"articles":[article("Test & friends"),article("Unsafe",url="javascript:alert(1)")]},[0,1,0,-1,99])
        self.assertEqual(len(records),1)
        body=seo.static_body("Test","Original coverage",records, [("Genre","/genre/test/")])
        self.assertIn('id="ee-static-archive"',body)
        self.assertIn('Test &amp; friends',body)
        self.assertIn(URL,body)
        self.assertNotIn("javascript:",body)

    def test_verified_same_as_no_band_fallback_or_wrong_identity(self):
        artist={"n":"Test","identity":{"appleArtistId":"123","appleIdentityConfidence":"HIGH","externalProfileFallback":"Other"}}
        record={"name":"Test","anchors":{"apple":"123"},"links":{
            "appleMusic":{"url":"https://music.apple.com/fr/artist/test/123","confidence":"verified","evidence":["review"]},
            "instagram":{"url":"https://instagram.com/test","confidence":"corroborated","evidence":["official website"]},
            "facebook":{"url":"https://facebook.com/wrong","confidence":"candidate","evidence":["search"]},
            "youtube":{"url":"https://evil.example/@test","confidence":"verified","evidence":["review"]}}}
        self.assertEqual(seo.same_as(artist,"test",{"test":record}),["https://music.apple.com/fr/artist/test/123","https://instagram.com/test"])
        record["anchors"]["apple"]="456"
        self.assertEqual(seo.same_as(artist,"test",{"test":record}),["https://music.apple.com/artist/123"])

    def test_ads_disabled_and_requires_explicit_review_and_substantial_coverage(self):
        config={"enabled":True,"publisher_id":"ca-pub-1234567890123456","slot_id":"1234567890","hosting_confirmed":True,
                "consent_confirmed":True,"manual_placements_confirmed":True,"reviewed_artist_slugs":["test"]}
        direct=[article("Review"),article("News","news"),article("Interview","interview")]
        self.assertEqual(seo.ads_attributes(dict(config, enabled=False),"test",{},direct),"")
        automatic=dict(config, automatic_eligibility=True, reviewed_artist_slugs=[])
        self.assertIn('data-ee-ad-client=',seo.ads_attributes(automatic,"other",{},direct))
        self.assertEqual(seo.ads_attributes(automatic,"other",{},direct[:2]),"")
        self.assertEqual(seo.ads_attributes(automatic,"other",{"identity":{"hideFromArtistIndex":True}},direct),"")
        for key in ("enabled","hosting_confirmed","consent_confirmed","manual_placements_confirmed"):
            self.assertEqual(seo.ads_attributes(dict(automatic,**{key:False}),"other",{},direct),"")
        self.assertIn('data-ee-ad-client="ca-pub-1234567890123456"',seo.ads_attributes(config,"test",{},direct))
        for key in ("enabled","hosting_confirmed","consent_confirmed","manual_placements_confirmed"):
            self.assertEqual(seo.ads_attributes(dict(config,**{key:False}),"test",{},direct),"")
        self.assertEqual(seo.ads_attributes(config,"other",{},direct),"")
        self.assertEqual(seo.ads_attributes(config,"test",{},direct[:2]),"")
        self.assertEqual(seo.ads_attributes(config,"test",{"identity":{"hideFromArtistIndex":True}},direct),"")
        self.assertEqual(seo.ads_attributes(dict(config, publisher_id="evil"),"test",{},direct),"")

    @patch("concert_calendar.archive_seo.requests.get",side_effect=seo.requests.Timeout)
    def test_registry_unavailable_falls_back(self,get):
        self.assertEqual(seo.verified_registry(),{})

if __name__=="__main__":
    unittest.main()
