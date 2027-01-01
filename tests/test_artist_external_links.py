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


    def test_legacy_manual_resolver_honors_holds_and_global_ownership(self):
        with tempfile.TemporaryDirectory() as d:
            bones = artist("Bones", "bones", "123")
            other = artist("Other", "other", "456")
            entities = [entity("Q1","Bones","123",P2013=[claim("TeamSESH")],P2003=[claim("shared")]),
                        entity("Q2","Other","456",P2003=[claim("shared")])]
            data = links.build({"artists":[bones,other]}, {}, None, Path(d), client=Client(entities), limit=2)
            self.assertNotIn("facebook", data["artists"]["bones"]["links"])
            self.assertNotIn("instagram", data["artists"]["bones"]["links"])
            self.assertNotIn("instagram", data["artists"]["other"]["links"])
            self.assertIn("instagram", data["artists"]["bones"]["conflicts"])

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
            path.write_text("window.__EE_APPLE_STATIC_PAYLOAD__=" + json.dumps(payload) + ";if(window.__eeAppleStaticReceive)window.__eeAppleStaticReceive(window.__EE_APPLE_STATIC_PAYLOAD__);")
            self.assertEqual(links.verified_apple_payloads([a], Path(d)), {"sugar": ("530175867", ["1234"])})
            payload["categories"][0]["items"][0]["recommendationProvenance"] = "GENRE_FALLBACK"
            path.write_text("window.__EE_APPLE_STATIC_PAYLOAD__=" + json.dumps(payload) + ";if(window.__eeAppleStaticReceive)window.__eeAppleStaticReceive(window.__EE_APPLE_STATIC_PAYLOAD__);")
            self.assertEqual(links.verified_apple_payloads([a], Path(d)), {})

    def test_batch_uses_verified_anchors_and_rejects_wrong_name(self):
        from unittest.mock import patch
        from io import BytesIO
        def row(qid, aid, **fields):
            return {k: {"value": v} for k, v in
                    {"item": "http://www.wikidata.org/entity/" + qid, "apple": aid, **fields}.items()}
        rows = [row("Q1", "530175867", label="Sugar"),
                row("Q1", "530175867", prop="P2850", value="530175867"),
                row("Q1", "530175867", prop="P2003", value="official"),
                row("Q2", "530175867", label="Different Artist"),
                row("Q2", "530175867", prop="P2850", value="530175867"),
                row("Q2", "530175867", prop="P2003", value="wrong")]
        with tempfile.TemporaryDirectory() as d, patch.object(links, "urlopen", return_value=BytesIO(
                json.dumps({"results": {"bindings": rows}}).encode())) as request:
            data = links.build({"artists": [artist(), artist("Unknown", "unknown", None)]}, {}, None,
                               Path(d), client=links.Wikidata(), limit=2)
            self.assertEqual(request.call_count, 1)
            self.assertEqual(data["artists"]["sugar"]["links"]["instagram"]["url"], "https://www.instagram.com/official")
            self.assertEqual(data["artists"]["unknown"]["resolution"], "needs_anchor")
            self.assertEqual(data["artists"]["unknown"]["links"], {})

    def test_resolved_report_is_clickable_sorted_and_preserves_review_queue(self):
        manual = {"artists": {"sugar": {"name": "Sugar", "links": {
            "website": {"url": "https://sugarcopperblue.com/", "evidence": ["official site"]},
            "instagram": {"url": "https://www.instagram.com/sugarcopperblue", "evidence": ["official site"]}
        }}}}
        with tempfile.TemporaryDirectory() as d:
            data = links.build({"artists": [artist(), artist("Alpha", "alpha", "111"), artist("Unknown", "unknown", None)]},
                               manual, None, Path(d))
            original = json.dumps(data)
            report = links.report(data)
            resolved, missing = report.split("## Resolved artists")[1].split("## Review queue")
            self.assertIn("**2** artists with at least one verified link", resolved)
            self.assertIn("[Sugar](https://archive.electriceyerock.com/artist/sugar/)", resolved)
            self.assertIn("| 3/5 | [Website](https://sugarcopperblue.com/)", resolved)
            self.assertLess(resolved.index("[Sugar]"), resolved.index("[Alpha]"))
            self.assertIn("at=1010lScn&app=music&ct=ee-artist-index&ls=1", resolved)
            self.assertNotIn("Unknown", resolved)
            self.assertIn("Unknown", missing)
            self.assertIn("Sugar", missing)
            self.assertEqual(json.dumps(data), original)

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

class MusicBrainzCoreTest(unittest.TestCase):
    def test_core_rows_and_homonym_protection(self):
        import io
        import sqlite3
        import tarfile
        from scripts import artist_musicbrainz_core as mb
        gid = "12345678-1234-1234-1234-123456789012"
        other = "12345678-1234-1234-1234-123456789013"
        def row(n, fields):
            x = [r"\N"] * n
            for k, v in fields.items():
                x[k] = str(v)
            return "\t".join(x) + "\n"
        apple_type = "64785d6c-2eeb-4f86-9418-b6c2d6c53c13"
        site_type = "fe33d22f-c3b0-4d68-bd53-a856badf2b15"
        tables = {
            "artist": row(19,{0:1,1:gid,2:"Sugar"}) + row(19,{0:2,1:other,2:"Sugar"}),
            "l_artist_url": "".join(row(9,{0:n,1:n,2:a,3:n}) for n,a in [(1,1),(2,1),(3,2),(4,2)]),
            "link": "".join(row(11,{0:n,1:t,10:"f"}) for n,t in [(1,1),(2,2),(3,1),(4,2)]),
            "link_type": row(16,{0:1,3:apple_type,4:"artist",5:"url",6:"apple music",12:"f"})+
                         row(16,{0:2,3:site_type,4:"artist",5:"url",6:"official homepage",12:"f"}),
            "url": "".join(row(5,{0:n,2:u}) for n,u in [(1,"https://music.apple.com/artist/530175867"),
                (2,"https://sugarcopperblue.com/"),(3,"https://music.apple.com/artist/999"),(4,"https://wrong.test/")]),
        }
        with tempfile.TemporaryDirectory() as d:
            archive = Path(d)/"mbdump.tar.bz2"
            with tarfile.open(archive, "w:bz2") as f:
                # Deliberately reverse ordering, proving filtering does not depend on table order.
                for name, value in reversed(list(tables.items())):
                    b = value.encode()
                    info = tarfile.TarInfo("mbdump/"+name)
                    info.size = len(b)
                    f.addfile(info, io.BytesIO(b))
            db = sqlite3.connect(":memory:")
            candidates = mb.extract(archive, {"sugar"}, set(), db)
            a = artist()
            data = links.build({"artists":[a]}, {}, None, Path(d))
            result = mb.enrich(data, {"artists":[a]}, candidates, "20261231-000000")
            self.assertEqual(result["artists"]["sugar"]["musicbrainz"], gid)
            self.assertEqual(result["artists"]["sugar"]["links"]["website"]["url"], "https://sugarcopperblue.com/")
            unrelated = links.build({"artists":[artist(aid=None)]}, {}, None, Path(d))
            self.assertNotIn("musicbrainz", mb.enrich(unrelated,{"artists":[artist(aid=None)]},candidates,"test")["artists"]["sugar"])

