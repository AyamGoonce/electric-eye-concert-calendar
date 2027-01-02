import unittest
from unittest.mock import Mock
import requests

from concert_calendar.live_photos import enrich_live_photos, sample_photos, samples_from_article, photo_url, FEED, EXTRACTOR_VERSION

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
        self.assertEqual(len(samples), 12)
        self.assertEqual(len(set(samples)), 12)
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

    def test_legacy_equals_suffix_and_png_photo(self):
        base="https://blogger.googleusercontent.com/img/a/AVvXsExample_123"
        html = f'<a href="{base}=s0"><img src="{base}=w640-h426" data-original-width="6000" data-original-height="4000"></a>'
        html += image("actual", name="concert.png")
        html += image("screenshot", name="Screenshot 2026.png")
        self.assertEqual(sample_photos(html),[base+"=s900",HOST+"actual/s900/concert.png"])

    def test_latest_review_priority_new_publication_and_recovery(self):
        def url(i):
            return f"https://www.electriceyerock.com/2026/12/show-{i}.html"
        # Patch the bulk threshold out by using a single pending and a cached
        # older review. It should fetch the latest and keep the older cache.
        sources=[entry("1",url=url(1)),entry("2",url=url(2))]
        articles=[dict(record("1",url(1)),d="2026-01-01",pd="2026-01-01"),
                  dict(record("2",url(2)),d="2026-12-01",pd="2026-12-01")]
        prior={"articles":[dict(articles[0],gp=[HOST+"old/s900/concert.JPG"],gpv=sources[0]["updated"]["$t"],gpa=EXTRACTOR_VERSION)]}
        index={"artists":{"example":{"da":[0,1]}},"articles":articles}
        get=Mock(return_value={"entry":entry("2",url=url(2),html=image("new"))})
        enrich_live_photos(index,sources,prior,get=get)
        get.assert_called_once_with(FEED+"/2",{"alt":"json"})
        self.assertEqual(articles[1]["gp"],[HOST+"new/s900/concert.JPG"])
        self.assertEqual(articles[0]["gp"],prior["articles"][0]["gp"])

    def test_reprocess_old_empty_cache_and_keep_existing_on_failure(self):
        source=entry()
        prior={"articles":[dict(record(),gp=[],gpv=source["updated"]["$t"],gpa=1)]}
        index={"articles":[record()]}
        get=Mock(return_value={"entry":entry(html=image("legacy"))})
        enrich_live_photos(index,[source],prior,get=get)
        self.assertEqual(index["articles"][0]["gpa"],EXTRACTOR_VERSION)
        self.assertTrue(index["articles"][0]["gp"])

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

    def test_recover_public_body_only_when_feed_fails(self):
        index = {"articles":[record()]}
        html = (f'<html><head><link rel="canonical" href="{ARTICLE}"></head>'
                + image("sidebar") + '<div class="post-body entry-content"><div>'
                + image("actual") + '</div></div>' + image("footer") + '</html>')
        get_html = Mock(return_value=html)
        enrich_live_photos(index, [entry()], get=Mock(side_effect=requests.Timeout()), get_html=get_html)
        self.assertEqual(index["articles"][0]["gp"], [HOST+"actual/s900/concert.JPG"])
        self.assertEqual(index["articles"][0]["gps"], "article_body")
        self.assertEqual(index["diagnostics"]["livePhotography"]["pendingReviews"], 0)
        self.assertIsNone(samples_from_article(html.replace(ARTICLE, ARTICLE+"?other"), ARTICLE))
        self.assertIsNone(samples_from_article(html.replace("post-body entry-content", "sidebar"), ARTICLE))

    def test_empty_feed_retries_body_and_caches_verified_empty(self):
        index = {"articles":[record()]}
        get = Mock(return_value={"entry":entry(html="<p>Text only</p>")})
        enrich_live_photos(index, [entry()], get=get, get_html=Mock(return_value=None))
        self.assertEqual(index["diagnostics"]["livePhotography"]["pendingReviews"], 1)
        next_index = {"articles":[record()]}
        html = f'<link rel="canonical" href="{ARTICLE}"><div class="post-body"><p>Text only</p></div>'
        enrich_live_photos(next_index, [entry()], index, get=get, get_html=Mock(return_value=html))
        self.assertEqual(next_index["diagnostics"]["livePhotography"]["confirmedEmptyReviews"], 1)
        self.assertEqual(next_index["diagnostics"]["livePhotography"]["pendingReviews"], 0)

    def test_wrong_article_and_version_not_accepted(self):
        prior = {"articles":[dict(record(),gp=[],gpv="old")]}
        for candidate in (entry(html=image(1), url="https://www.electriceyerock.com/2026/12/other.html"),
                          entry(html=image(1), rev="different")):
            index = {"articles":[record()]}
            enrich_live_photos(index,[entry()],prior,get=Mock(return_value={"entry":candidate}))
            self.assertEqual(index["articles"][0]["gpv"],"old")

if __name__ == "__main__":
    unittest.main()
