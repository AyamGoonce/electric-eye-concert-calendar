import json
from pathlib import Path
import tempfile
import unittest

from scripts import artist_external_links as links


def claim(value, rank="normal", ended=False):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": value}},
            **({"qualifiers": {"P582": [{}]}} if ended else {})}


def entity(qid, name, aid=None, **claims):
    base = dict(claims)
    if aid:
        base["P2850"] = [claim(aid)]
    return {"id": qid, "labels": {"en": {"value": name}}, "claims": base}


def artist(name="Sugar", slug="sugar", aid="530175867"):
    return {"canonicalName": name, "slug": slug, "appleArtistId": aid,
            "appleIdentityConfidence": "HIGH" if aid else None,
            "identityEvidence": ["Verified release"], "ambiguityClass": "ambiguous"}


class Client:
    def __init__(self, rows):
        self.rows = rows
    def candidates(self, name):
        return self.rows


class ArtistExternalLinksTest(unittest.TestCase):
    def test_strict_destinations(self):
        for p, url in [
            ("facebook", "https://www.facebook.com/share/abc"),
            ("instagram", "https://www.instagram.com/p/ABC/"),
            ("youtube", "https://www.youtube.com/watch?v=abc"),
            ("appleMusic", "https://music.apple.com/album/123"),
            ("website", "https://facebook.com/band"),
            ("website", "https://user@example.com/"),
            ("website", "https://127.0.0.1/"),
            ("instagram", "https://instagram.com.evil.example/band"),
        ]:
            self.assertIsNone(links.safe_url(p, url), url)
        self.assertTrue(links.safe_url("youtube", "https://www.youtube.com/channel/UCfy-C9TYYPR7WWV4TQwszow"))
        self.assertTrue(links.safe_url("appleMusic", "https://music.apple.com/us/artist/sugar/530175867"))

    def test_homonym_requires_external_anchor(self):
        wrong = entity("Q1", "Sugar", "123", P2013=[claim("wrong")])
        right = entity("Q2", "Sugar", "530175867", P2013=[claim("sugarcopperblue")],
                       P2003=[claim("old", ended=True), claim("official")])
        exact, matches = links.eligible_entities(artist(), [wrong, right], {"apple": "530175867"})
        self.assertEqual(len(exact), 2)
        self.assertEqual(matches, [right])
        self.assertEqual(links.eligible_entities(artist(aid=None), [right], {})[1], [])
        self.assertEqual(links.wikidata_links(right)["instagram"], "https://www.instagram.com/official")
        self.assertNotIn("facebook", links.wikidata_links(entity("Q3", "Sugar", P2013=[claim("one"), claim("two")])))

    def test_manual_links_and_conflict_preserved(self):
        a = artist()
        manual = {"artists": {"sugar": {"name": "Sugar", "links": {
            "facebook": {"url": "https://www.facebook.com/sugarcopperblue", "evidence": ["official site"]}
        }}}}
        with tempfile.TemporaryDirectory() as d:
            rows = [entity("Q2", "Sugar", "530175867", P2013=[claim("different")], P2003=[claim("official")])]
            data = links.build({"artists": [a]}, manual, None, Path(d), client=Client(rows), limit=1)
        record = data["artists"]["sugar"]
        self.assertEqual(record["links"]["facebook"]["url"], "https://www.facebook.com/sugarcopperblue")
        self.assertEqual(record["conflicts"], ["facebook"])
        self.assertIn("instagram", record["links"])
        self.assertIn("sugar", data["artists"])

    def test_name_only_queues_no_links(self):
        with tempfile.TemporaryDirectory() as d:
            data = links.build({"artists": [artist(aid=None)]}, {}, None, Path(d),
                               client=Client([entity("Q1", "Sugar", "123")]), limit=1)
        self.assertEqual(data["artists"]["sugar"]["links"], {})
        self.assertEqual(data["artists"]["sugar"]["candidates"], ["Q1"])

    def test_explicit_editorial_release_reuses_verified_identity(self):
        a = artist(aid=None)
        a["articleIds"] = ["1234"]
        payload = {"postId": "1234", "identity": {"source": "EDITORIAL_APPLE_RELEASE",
                   "artistIds": {"Sugar": "530175867"}, "linkedAlbumIds": {"999": "530175867"}},
                   "subject": {"primaryArtists": ["Sugar"]}, "categories": [{"category": "LISTEN", "items": [
                       {"creator": "Sugar", "stableId": "999", "appleArtistId": "530175867",
                        "recommendationProvenance": "EDITORIAL_APPLE_RELEASE"}]}]}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "apple-payload-1234.js"
            path.write_text("window.__EE_APPLE_STATIC_PAYLOAD__=" + json.dumps(payload) + ";")
            self.assertEqual(links.verified_apple_payloads([a], Path(d)), {"sugar": ("530175867", ["1234"])})
            payload["categories"][0]["items"][0]["recommendationProvenance"] = "GENRE_FALLBACK"
            path.write_text("window.__EE_APPLE_STATIC_PAYLOAD__=" + json.dumps(payload) + ";")
            self.assertEqual(links.verified_apple_payloads([a], Path(d)), {})

    def test_provider_error_does_not_mutate_previous(self):
        class Failing:
            def candidates(self, name):
                raise RuntimeError("provider down")
        with tempfile.TemporaryDirectory() as d:
            a = artist()
            old = links.build({"artists": [a]}, {}, None, Path(d))
            before = json.dumps(old)
            with self.assertRaises(RuntimeError):
                links.build({"artists": [a]}, {}, old, Path(d), client=Failing(), limit=1)
            self.assertEqual(json.dumps(old), before)


if __name__ == "__main__":
    unittest.main()
