import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlparse

from concert_calendar import index_refresh as refresh
from concert_calendar.automation import ProductionValidationError


class IndexRefreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pages = self.root / "pages"
        self.proof = self.pages / "proof"
        self.proof.mkdir(parents=True)
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()

    def asset(self, directory, name, payload):
        _, prefix = refresh.POINTERS[name]
        sha = hashlib.sha256(payload).hexdigest()
        filename = f"{prefix}{sha[:16]}.js"
        (directory / filename).write_bytes(payload)
        manifest = json.dumps({"data": filename, "sha256": sha})
        js = ("window.ElectricEyeContentManifest=Object.freeze(" if name.startswith("electric")
              else "var manifest = Object.freeze(")
        (directory / name).write_text(js + manifest + ");")
        return filename

    def baseline(self):
        data = b'window.ElectricEyeConcertData = Object.freeze([{"i":"event"}]);'
        files = {"calendar-data.1234.js":data, "calendar-state.json":b"{}",
                 "calendar-source-state.json":b"{}"}
        for name, body in files.items():
            (self.proof / name).write_bytes(body)
        manifest = {"data": "calendar-data.1234.js", "sha256": refresh.digest(self.proof / "calendar-data.1234.js"),
                    "count": 1, "state": "calendar-state.json",
                    "stateSha256": refresh.digest(self.proof / "calendar-state.json"),
                    "sourceState": "calendar-source-state.json",
                    "sourceStateSha256": refresh.digest(self.proof / "calendar-source-state.json")}
        (self.proof / "calendar-current.js").write_text("var manifest = Object.freeze(" + json.dumps(manifest) + ");")
        return refresh.calendar_snapshot(self.proof)[0]

    def prepare(self):
        baseline = self.baseline()
        for name in refresh.POINTERS:
            self.asset(self.proof, name, b"old")
            self.asset(self.candidate, name, b"new")
        for name in refresh.EXPORTS:
            (self.candidate / name).write_text("export")
        for route in refresh.ROUTES:
            path = self.candidate / route / "example" / "index.html"
            path.parent.mkdir(parents=True)
            path.write_text("new route")
        (self.candidate / "baseline.json").write_text(json.dumps(baseline))
        return baseline

    def test_promote_preserves_calendar_and_unrelated_apple_files(self):
        baseline = self.prepare()
        (self.proof / "apple-payload-123.js").write_text("apple")
        concert_route = self.pages / "concert" / "event" / "index.html"
        concert_route.parent.mkdir(parents=True)
        concert_route.write_text("concert")
        with patch.object(refresh, "git_timestamp", return_value=0):
            refresh.promote(self.candidate, self.pages)
        self.assertEqual(refresh.calendar_snapshot(self.proof)[0], baseline)
        self.assertEqual((self.proof / "apple-payload-123.js").read_text(), "apple")
        self.assertEqual(concert_route.read_text(), "concert")
        self.assertEqual((self.pages / "artist/example/index.html").read_text(), "new route")
        for name in refresh.ARTIST_PAGE_ASSETS:
            self.assertEqual((self.proof / name).read_bytes(), (self.candidate / name).read_bytes())
        for name in refresh.POINTERS:
            self.assertEqual(refresh.manifest(self.proof, name), refresh.manifest(self.candidate, name))

    def test_invalid_calendar_and_candidate_fail_closed(self):
        self.prepare()
        pointer = self.candidate / "genre-current.js"
        data = refresh.manifest(self.candidate, pointer.name)["data"]
        (self.candidate / data).write_text("invalid")
        with self.assertRaises(ProductionValidationError):
            refresh.promote(self.candidate, self.pages)
        self.assertNotEqual((self.proof / pointer.name).read_bytes(), pointer.read_bytes())
        (self.proof / "calendar-state.json").write_text("invalid")
        with self.assertRaises(ProductionValidationError):
            refresh.calendar_snapshot(self.proof)

    def test_missing_articles_and_artist_contraction_rejected(self):
        old = {"artists":{"a":{}}, "articles":[{"u":"https://www.electriceyerock.com/2026/01/a.html"}]}
        with self.assertRaises(ProductionValidationError):
            refresh.validate_content(old, {"artists":{"a":{}}, "articles":[]})
        with self.assertRaises(ProductionValidationError):
            refresh.validate_content(old, {**old, "artists":{}})
        refresh.validate_content(old, old)

    def test_diff_allowlist(self):
        candidate = "proof/candidates/index-12-1"
        refresh.assert_index_paths([f"{candidate}/baseline.json", "proof/genre-current.js",
                                    "artist/example/index.html", "proof/artist-page.js",
                                    "proof/artist-page.css"], candidate)
        for path in ("proof/calendar-current.js", "proof/calendar-state.json",
                     "proof/apple-progress.json", "proof/other-page.js",
                     "concert/example/index.html", "index.html"):
            with self.subTest(path=path), self.assertRaises(ProductionValidationError):
                refresh.assert_index_paths([path], candidate)

    def test_stage_rejects_tampered_asset(self):
        self.prepare()
        (self.candidate / "artist-index.csv").unlink()
        with self.assertRaises(ProductionValidationError):
            refresh.stage(self.candidate, self.root / "stage")

    def test_published_genre_evidence_uses_no_external_network(self):
        mappings = self.root / "mappings.json"
        mappings.write_text('{"artists":[]}')
        mid = "a0000000-0000-0000-0000-000000000001"
        content = {"artists": {"test-act": {"n": "Fictitious Test Act", "ar": [],
                                            "identity": {"musicBrainzId": mid}},
                               "similar-act": {"n": "Fictitious Test Acts", "ar": []}},
                   "articles": []}
        evidence = {"test-act": {"Doom Metal": {
            "status": "resolved", "provider": "musicbrainz", "entityId": mid,
            "rawEvidence": [{"raw": "Doom Metal", "weight": 4}],
        }}, "Fictitious Test Acts": {"Jazz": ["apple"]}}
        with patch("concert_calendar.genre_index.anchored_detailed_lookup", side_effect=AssertionError):
            genres = refresh.build_genre_index(mappings_path=mappings, content_index=content,
                                                published_external_evidence=evidence)
        self.assertIn("Doom Metal", genres["reviewGenres"]["test-act"]["direct"])
        self.assertEqual(genres["reviewGenres"]["similar-act"]["direct"], [])
        content["artists"]["test-act"]["identity"]["musicBrainzId"] = "b0000000-0000-0000-0000-000000000002"
        with patch("concert_calendar.genre_index.anchored_detailed_lookup", side_effect=AssertionError):
            genres = refresh.build_genre_index(mappings_path=mappings, content_index=content,
                                                published_external_evidence=evidence)
        self.assertEqual([], genres["reviewGenres"]["test-act"]["direct"])

    def test_hosted_verification_rejects_valid_but_stale_index(self):
        self.prepare()
        def fake_fetch(url):
            path = urlparse(url).path.removeprefix("/")
            if path == "genre-current.js":
                return (self.proof / path).read_bytes(), "application/javascript"
            return (self.candidate / path).read_bytes(), "application/javascript"
        with patch.object(refresh, "fetch", side_effect=fake_fetch):
            with self.assertRaises(ProductionValidationError):
                refresh.verify(self.candidate, "https://example.test", timeout=0)

