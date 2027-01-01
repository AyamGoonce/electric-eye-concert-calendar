import unittest
from unittest.mock import Mock
import requests

from concert_calendar.live_photos import enrich_live_photos, sample_photos, photo_url, FEED

HOST = "https://blogger.googleusercontent.com/img/b/R29vZ2xl/"
ARTICLE = "https://www.electriceyerock.com/2026/12/example.html"

def image(i, w=6720, h=4480, name="concert.JPG"):
    url = f"{HOST}{i}/s320/{name}"
    full = url.replace("/s320/", "/s0/")
    return f'<a href="{full}"><img src="{url}" data-original-width="{w}" data-original-height="{h}" width="320" height="213"></a>'

def entry(pid="1", rev="2026-12-30T00:00:00Z", html=None, url=ARTICLE):
    result = {"id":{"$t":"tag:blogger.com,1999:blog-999.post-"+pid},
              "updated":{"$t":rev}, "link":[{"rel":"alternate","href":url}]}
    if html is not None:
        result["content"] = {"$t":html}
    return result

def record(pid="1", url=ARTICLE, kind="concert_review"):
    return {"pi":pid,"u":url,"y":kind}

class TestLivePhotos(unittest.TestCase):
    def test_selects_landscape_samples_and_dedupes(self):
        html = "".join(image(i) for i in range(20)) + image(0) + image("portrait", 1000, 1500)
        samples = sample_photos(html)
        self.assertEqual(len(samples), 6)
        self.assertEqual(len(set(samples)), 6)
        self.assertIn("/0/s900/", samples[0])
        self.assertIn("/19/s900/", samples[-1])
        self.assertNotIn("portrait", "".join(samples))

    def test_rejects_non_photo_assets_and_unsafe_hosts(self):
        html = image("logo", name="apple-music-banner.JPG") + image("tiny", 100, 100)
        html += image("foreign").replace("blogger.googleusercontent.com", "foreign.example")
        html += image("linked").replace(HOST+"linked/s0/concert.JPG", "https://www.electriceyerock.com/2020/01/another.html")
        html += '<img src="https://i.ytimg.com/vi/abcdefghijk/maxresdefault.jpg">'
        self.assertEqual(sample_photos(html), [])
        self.assertIsNone(photo_url("https://blogger.googleusercontent.com.evil.example/a/s900/p.jpg"))

    def test_legacy_full_size_anchor(self):
        url = HOST+"old/s400/old.JPG"
        html = f'<a href="{url.replace("/s400/", "/s1600/")}"><img width="400" height="267" src="{url}"></a>'
        self.assertEqual(sample_photos(html), [url.replace("/s400/", "/s900/")])

    def test_seed_exact_id_cache_and_exclude_news(self):
        source = entry()
        full = entry(html=image(1))
        get = Mock(return_value={"entry":full})
        index = {"articles":[record(), record("2", "https://www.electriceyerock.com/2026/12/news.html", "news")]}
        enrich_live_photos(index, [source], get=get)
        self.assertEqual(index["articles"][0]["gp"], [HOST+"1/s900/concert.JPG"])
        self.assertEqual(index["articles"][0]["gpv"], source["updated"]["$t"])
        self.assertNotIn("gp", index["articles"][1])
        get.assert_called_once()
        next_index = {"articles":[record()]}
        unknown = Mock(side_effect=AssertionError("Unchanged data must not fetch"))
        enrich_live_photos(next_index, [source], index, get=unknown)
        self.assertEqual(next_index["articles"][0]["gp"], index["articles"][0]["gp"])
        unknown.assert_not_called()

    def test_bulk_backfill_fetches_one_page_for_multiple_reviews(self):
        def url(i):
            return f"https://www.electriceyerock.com/2026/12/show-{i}.html"
        sources = [entry(str(i), url=url(i)) for i in range(1,8)]
        full = [entry(str(i), url=url(i), html=image(i)) for i in range(1,8)]
        index = {"articles":[record(str(i), url(i)) for i in range(1,8)]}
        get = Mock(return_value={"feed":{"entry":full}})
        enrich_live_photos(index,sources,get=get)
        self.assertTrue(all(a.get("gp") for a in index["articles"]))
        get.assert_called_once_with(FEED,{"alt":"json","max-results":50,"start-index":1})

    def test_refresh_edited_post_preserves_previous_on_failure(self):
        prior = {"articles":[dict(record(), gp=[HOST+"old/s900/concert.JPG"], gpv="old")]}
        index = {"articles":[record()]}
        get = Mock(side_effect=requests.Timeout())
        enrich_live_photos(index,[entry()],prior,get=get)
        self.assertEqual(index["articles"][0]["gpv"], "old")
        self.assertEqual(index["articles"][0]["gp"], prior["articles"][0]["gp"])
        get.assert_called_once_with(FEED+"/1",{"alt":"json"})
        get = Mock(return_value={"entry":entry(html=image("new"))})
        enrich_live_photos(index,[entry()],prior,get=get)
        self.assertEqual(index["articles"][0]["gp"],[HOST+"new/s900/concert.JPG"])

    def test_wrong_article_and_version_not_accepted(self):
        prior = {"articles":[dict(record(),gp=[],gpv="old")]}
        for candidate in (entry(html=image(1), url="https://www.electriceyerock.com/2026/12/other.html"),
                          entry(html=image(1), rev="different")):
            index = {"articles":[record()]}
            enrich_live_photos(index,[entry()],prior,get=Mock(return_value={"entry":candidate}))
            self.assertEqual(index["articles"][0]["gpv"],"old")

if __name__ == "__main__":
    unittest.main()
