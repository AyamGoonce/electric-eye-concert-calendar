import importlib.util
import json
import requests
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "resolve_genres.py"
SPEC = importlib.util.spec_from_file_location("genre_resolver_maintenance", SCRIPT)
resolver = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(resolver)


class GenreResolverTests(unittest.TestCase):
    def test_same_name_musicbrainz_candidates_are_rejected(self):
        payload = {"artists": [
            {"name": "LOST", "score": 100, "type": "Group", "id": "one"},
            {"name": "Lost", "score": 98, "type": "Person", "id": "two"},
        ]}
        candidate, status = resolver.select_musicbrainz_candidate(payload, "LOST")
        self.assertIsNone(candidate)
        self.assertEqual("ambiguous_identity", status)

    def test_non_musical_and_substring_identities_are_rejected(self):
        payload = {"artists": [
            {"name": "The Buoys Tribute", "score": 100, "type": "Group"},
            {"name": "The Buoys", "score": 100, "type": "Other"},
        ]}
        candidate, status = resolver.select_musicbrainz_candidate(payload, "The Buoys")
        self.assertIsNone(candidate)
        self.assertEqual("unresolved", status)

    def test_dry_run_does_not_write_cache_or_reviewed_mappings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            asset = root / "calendar-data.js"
            asset.write_text(
                "window.ElectricEyeConcertData = Object.freeze(" +
                json.dumps([{"h": "Blank Artist", "x": [], "f": None}]) + ");",
                encoding="utf-8",
            )
            with patch.object(resolver, "musicbrainz_batch", return_value={
                "blank artist": {
                    "artist": "Blank Artist", "genre": None,
                    "status": "unresolved", "scores": {}, "evidence": [],
                }
            }):
                report = resolver.resolve_calendar_asset(asset)

            self.assertEqual(1, report["blank_rows"])
            self.assertEqual(0, report["resolved_events"])
            self.assertEqual([asset], list(root.iterdir()))

    def test_production_does_not_import_or_execute_maintenance_resolver(self):
        root = SCRIPT.parents[1]
        production_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in [*(root / "concert_calendar").glob("*.py"),
                         *(root / ".github" / "workflows").glob("*.yml")]
            if path.name != "research-calendar-genres.yml"
        )
        self.assertNotIn("resolve_genres", production_text)

    def test_independent_research_workflow_cannot_publish(self):
        root = SCRIPT.parents[1]
        workflow = (root / ".github" / "workflows" / "research-calendar-genres.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/resolve_genres.py", workflow)
        self.assertIn("contents: read", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("git push", workflow)
        self.assertNotIn("workflow_run:", workflow)
        self.assertNotIn("concert_calendar.automation", workflow)
        self.assertIn("persist-credentials: false", workflow)

    def test_resolver_uses_current_public_taxonomy(self):
        self.assertIn(
            "Chanson Française / Variétés",
            resolver.GENRE_RULES,
        )
        self.assertIn(
            "Comedy / Spoken Word",
            resolver.GENRE_RULES,
        )
        self.assertNotIn("French chanson", resolver.GENRE_RULES)
        self.assertNotIn("Comedy", resolver.GENRE_RULES)

        self.assertEqual(
            "Chanson Française / Variétés",
            resolver.ITUNES_GENRE_MAP["chanson française"],
        )
        self.assertEqual(
            "Chanson Française / Variétés",
            resolver.ITUNES_GENRE_MAP["variété française"],
        )
        self.assertNotIn(
            "French chanson",
            resolver.ITUNES_GENRE_MAP.values(),
        )

    def test_genre_terms_use_token_boundaries(self):
        self.assertFalse(
            resolver._genre_term_matches(
                "biographical film",
                "rap",
            )
        )
        self.assertTrue(
            resolver._genre_term_matches(
                "French hip-hop",
                "hip-hop",
            )
        )
        self.assertTrue(
            resolver._genre_term_matches(
                "synth-pop",
                "pop",
            )
        )


    def test_two_independent_sources_can_resolve_genre(self):
        result = resolver.combine_provider_results({
            "musicbrainz": {
                "status": "resolved",
                "genre": "R&B / Soul / Funk",
            },
            "apple": {
                "status": "resolved",
                "genre": "R&B / Soul / Funk",
            },
        })
        self.assertEqual("resolved", result["status"])
        self.assertEqual("R&B / Soul / Funk", result["genre"])
        self.assertEqual(["apple", "musicbrainz"], result["providers"])

    def test_identity_conflict_blocks_even_two_agreeing_providers(self):
        result = resolver.combine_provider_results({
            "apple": {"status": "resolved", "genre": "Pop"},
            "bandcamp": {"status": "resolved", "genre": "Pop"},
            "musicbrainz": {"status": "ambiguous_identity", "genre": None},
        })
        self.assertEqual("ambiguous", result["status"])
        self.assertIsNone(result["genre"])

    def test_apple_same_name_distinct_ids_do_not_vote(self):
        with patch.object(resolver.requests, "get") as get:
            get.return_value.json.return_value = {"results": [
                {"artistName": "Example", "artistId": 1, "primaryGenreName": "Pop"},
                {"artistName": "Example", "artistId": 2, "primaryGenreName": "Pop"},
            ]}
            result = resolver.itunes_lookup("Example")
        self.assertEqual("ambiguous_identity", result["status"])

    def test_wikidata_does_not_fall_back_to_unrelated_musician(self):
        with patch.object(resolver.requests, "get") as get:
            get.return_value.json.return_value = {"search": [
                {"id": "Q1", "label": "Example Tribute", "description": "musical group"},
            ]}
            self.assertIsNone(resolver.wikidata_lookup("Example"))
            self.assertEqual(1, get.call_count)

    def test_wikidata_rejects_multiple_exact_musical_identities(self):
        with patch.object(resolver.requests, "get") as get:
            get.return_value.json.return_value = {"search": [
                {"id": "Q1", "label": "Example", "description": "musician"},
                {"id": "Q2", "label": "Example", "description": "band"},
            ]}
            self.assertEqual("ambiguous_identity", resolver.wikidata_lookup("Example")["status"])
            self.assertEqual(1, get.call_count)

    def test_bandcamp_rejects_distinct_same_name_artist_pages(self):
        with patch.object(resolver.requests, "post") as post:
            post.return_value.json.return_value = {"auto": {"results": [
                {"name": "Example", "band_id": 1, "item_url_root": "https://example1.bandcamp.com"},
                {"name": "Example", "band_id": 2, "item_url_root": "https://example2.bandcamp.com"},
            ]}}
            self.assertEqual("ambiguous_identity", resolver.bandcamp_lookup("Example")["status"])

    def test_single_source_requires_review(self):
        result = resolver.combine_provider_results({
            "apple": {
                "status": "resolved",
                "genre": "Pop",
            },
        })
        self.assertEqual("review_candidate", result["status"])
        self.assertEqual("Pop", result["genre"])

    def test_conflicting_sources_remain_ambiguous(self):
        result = resolver.combine_provider_results({
            "musicbrainz": {
                "status": "resolved",
                "genre": "Rock / Indie / Punk",
            },
            "apple": {
                "status": "resolved",
                "genre": "Pop",
            },
        })
        self.assertEqual("ambiguous", result["status"])
        self.assertIsNone(result["genre"])
        self.assertEqual(
            {
                "Pop": ["apple"],
                "Rock / Indie / Punk": ["musicbrainz"],
            },
            result["votes"],
        )

    def test_unresolved_provider_does_not_block_consensus(self):
        result = resolver.combine_provider_results({
            "musicbrainz": {
                "status": "resolved",
                "genre": "Jazz / Blues",
            },
            "apple": {
                "status": "resolved",
                "genre": "Jazz / Blues",
            },
            "bandcamp": {
                "status": "unresolved",
                "genre": None,
            },
        })
        self.assertEqual("resolved", result["status"])
        self.assertEqual("Jazz / Blues", result["genre"])


    def test_provider_transport_failure_is_not_cached(self):
        import requests
        import tempfile

        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "provider.json"

            def broken(_artist):
                raise requests.RequestException("503")

            result = resolver.provider_result(
                "apple",
                "Example Artist",
                lookup=broken,
                cache_path=cache,
            )

            self.assertEqual("unavailable", result["status"])
            self.assertFalse(cache.exists())

    def test_genuine_unresolved_provider_result_can_be_cached(self):
        import tempfile

        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "provider.json"

            result = resolver.provider_result(
                "apple",
                "Unknown Artist",
                lookup=lambda _artist: None,
                cache_path=cache,
            )

            self.assertEqual("unresolved", result["status"])
            self.assertTrue(cache.exists())

            stored = json.loads(cache.read_text(encoding="utf-8"))
            self.assertEqual(
                "unresolved",
                stored["unknown artist"]["status"],
            )

    def test_artist_consensus_combines_independent_provider_results(self):
        lookups = {
            "musicbrainz": lambda _artist: {
                "status": "resolved",
                "genre": "R&B / Soul / Funk",
            },
            "apple": lambda _artist: {
                "status": "resolved",
                "genre": "R&B / Soul / Funk",
            },
            "bandcamp": lambda _artist: {
                "status": "unresolved",
                "genre": None,
            },
            "wikidata": lambda _artist: {
                "status": "resolved",
                "genre": "R&B / Soul / Funk",
            },
        }

        result = resolver.resolve_artist_consensus(
            "Lee Fields",
            lookups=lookups,
            cache_paths={
                "musicbrainz": None,
                "apple": None,
                "bandcamp": None,
                "wikidata": None,
            },
        )

        self.assertEqual("resolved", result["status"])
        self.assertEqual("R&B / Soul / Funk", result["genre"])
        self.assertEqual(
            ["apple", "musicbrainz", "wikidata"],
            result["providers"],
        )

    def test_artist_consensus_preserves_provider_conflict(self):
        lookups = {
            "musicbrainz": lambda _artist: {
                "status": "resolved",
                "genre": "Rock / Indie / Punk",
            },
            "apple": lambda _artist: {
                "status": "resolved",
                "genre": "Pop",
            },
        }

        result = resolver.resolve_artist_consensus(
            "Example",
            providers=("musicbrainz", "apple"),
            lookups=lookups,
            cache_paths={
                "musicbrainz": None,
                "apple": None,
            },
        )

        self.assertEqual("ambiguous", result["status"])
        self.assertIsNone(result["genre"])


    def test_explicit_none_disables_provider_cache(self):
        import tempfile

        with tempfile.TemporaryDirectory() as temporary:
            default_cache = Path(temporary) / "default.json"
            old = resolver.PROVIDER_CACHE_PATHS["apple"]
            resolver.PROVIDER_CACHE_PATHS["apple"] = default_cache

            try:
                result = resolver.provider_result(
                    "apple",
                    "Example Artist",
                    lookup=lambda _artist: {
                        "status": "resolved",
                        "genre": "Pop",
                    },
                    cache_path=None,
                )
            finally:
                resolver.PROVIDER_CACHE_PATHS["apple"] = old

            self.assertEqual("resolved", result["status"])
            self.assertFalse(default_cache.exists())

    def test_provider_list_parser(self):
        self.assertEqual(
            ("apple", "wikidata", "bandcamp"),
            resolver.parse_provider_list(
                "apple, wikidata, bandcamp"
            ),
        )

        with self.assertRaises(ValueError):
            resolver.parse_provider_list(
                "apple,definitely-not-a-provider"
            )

    def test_research_queue_prioritizes_unattempted_over_partial_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            asset = root / "calendar.js"
            asset.write_text("window.ElectricEyeConcertData = Object.freeze(" +
                json.dumps([{"h": "High Impact", "x": []}] * 5 +
                           [{"h": "New Artist", "x": []}]) + ");", encoding="utf-8")
            (root / "apple.json").write_text(json.dumps({"high impact": {"status": "unresolved"}}))
            with patch("concert_calendar.genres.mapping_for_artist", return_value=None), patch.object(
                resolver, "resolve_artist_consensus",
                return_value={"artist": "New Artist", "status": "unresolved", "genre": None}
            ) as research:
                resolver.resolve_calendar_consensus(asset, providers=("apple", "bandcamp"),
                                                     cache_dir=root, limit=1)
            self.assertEqual("New Artist", research.call_args.args[0])

    def test_rotation_advances_even_when_all_providers_unavailable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            asset = root / "calendar.js"
            asset.write_text("window.ElectricEyeConcertData = Object.freeze(" +
                json.dumps([{"h": "High Impact", "x": []}] * 5 +
                           [{"h": "New Artist", "x": []}]) + ");", encoding="utf-8")
            with patch("concert_calendar.genres.mapping_for_artist", return_value=None), patch.object(
                resolver, "resolve_artist_consensus",
                side_effect=lambda artist, **kwargs: {
                    "artist": artist, "status": "unresolved", "genre": None,
                    "provider_results": {"apple": {"status": "unavailable"}},
                },
            ) as research:
                for _ in range(3):
                    resolver.resolve_calendar_consensus(asset, providers=("apple",),
                                                         cache_dir=root, limit=1)
            self.assertEqual(["High Impact", "New Artist", "High Impact"],
                             [call.args[0] for call in research.call_args_list])
            self.assertFalse((root / "apple.json").exists())
            self.assertEqual({"high impact": 3, "new artist": 2},
                             json.loads((root / "research-rotation.json").read_text()))

    def test_bulk_consensus_ranks_high_impact_identities_first(self):
        import tempfile

        with tempfile.TemporaryDirectory() as temporary:
            asset = Path(temporary) / "calendar.js"

            asset.write_text(
                "window.ElectricEyeConcertData = Object.freeze(" +
                json.dumps([
                    {"h": "One Off", "x": [], "f": None},
                    {"h": "High Impact", "x": [], "f": None},
                    {"h": "High Impact", "x": [], "f": None},
                    {"h": "Already Classified", "x": ["Pop"], "f": None},
                    {"h": "Festival Act", "x": [], "f": "Festival"},
                ]) +
                ");",
                encoding="utf-8",
            )

            with patch(
                "concert_calendar.genres.load_reviewed_mappings",
                return_value={"artists": [], "overrides": []},
            ), patch(
                "concert_calendar.genres.mapping_for_artist",
                return_value=None,
            ), patch.object(
                resolver,
                "resolve_artist_consensus",
                side_effect=lambda artist, **kwargs: {
                    "artist": artist,
                    "status": "review_candidate",
                    "genre": "Pop",
                    "providers": ["apple"],
                    "votes": {"Pop": ["apple"]},
                    "provider_results": {
                        "apple": {
                            "status": "resolved",
                            "genre": "Pop",
                        }
                    },
                },
            ):
                report = resolver.resolve_calendar_consensus(
                    asset,
                    providers=("apple",),
                    cache_dir=None,
                )

            self.assertEqual(2, report["research_identities"])
            self.assertEqual(3, report["research_rows"])

            self.assertEqual(
                ["High Impact", "One Off"],
                [row["artist"] for row in report["review_candidates"]],
            )

            self.assertEqual(
                [2, 1],
                [row["affected_events"] for row in report["review_candidates"]],
            )

    def test_research_identity_removes_performance_time(self):
        self.assertEqual(
            "Artist",
            resolver.research_artist_identity(
                "Artist – 19h00"
            ),
        )

    def test_research_identity_removes_named_jam_context(self):
        cases = {
            "Cecil L. Recchia + Jam Vocale – 19h00":
                "Cecil L. Recchia",
            "Cecil L. Recchia + Jam Vocale – 21h00":
                "Cecil L. Recchia",
            "Big Dez + Jam blues":
                "Big Dez",
            "David Sauzay + jam – 19h30":
                "David Sauzay",
            "David Sauzay + jam – 21h30":
                "David Sauzay",
        }

        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(
                    expected,
                    resolver.research_artist_identity(raw),
                )

    def test_research_identity_does_not_split_arbitrary_billing(self):
        self.assertEqual(
            "Artist A + Artist B",
            resolver.research_artist_identity(
                "Artist A + Artist B"
            ),
        )
        self.assertEqual(
            "Coco & Clair Clair",
            resolver.research_artist_identity(
                "Coco & Clair Clair"
            ),
        )


    def test_provider_retries_429_then_succeeds(self):
        response = requests.Response()
        response.status_code = 429
        response.headers["Retry-After"] = "3"

        error = requests.HTTPError(
            "429 Too Many Requests",
            response=response,
        )

        calls = []

        def lookup(_artist):
            calls.append(1)
            if len(calls) == 1:
                raise error
            return {
                "status": "resolved",
                "genre": "Pop",
            }

        with patch.object(
            resolver,
            "_pace_provider",
        ), patch.object(
            resolver.time,
            "sleep",
        ) as sleep:
            result = resolver.provider_result(
                "apple",
                "Example Artist",
                lookup=lookup,
                cache_path=None,
            )

        self.assertEqual("resolved", result["status"])
        self.assertEqual(2, len(calls))
        sleep.assert_called_once_with(3.0)

    def test_provider_does_not_retry_403(self):
        response = requests.Response()
        response.status_code = 403

        error = requests.HTTPError(
            "403 Forbidden",
            response=response,
        )

        calls = []

        def lookup(_artist):
            calls.append(1)
            raise error

        with patch.object(
            resolver,
            "_pace_provider",
        ), patch.object(
            resolver.time,
            "sleep",
        ):
            result = resolver.provider_result(
                "apple",
                "Example Artist",
                lookup=lookup,
                cache_path=None,
            )

        self.assertEqual("unavailable", result["status"])
        self.assertEqual(1, len(calls))

    def test_exhausted_transient_failure_stays_unavailable_and_uncached(self):
        import tempfile

        response = requests.Response()
        response.status_code = 503

        error = requests.HTTPError(
            "503 Service Unavailable",
            response=response,
        )

        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "provider.json"

            with patch.object(
                resolver,
                "_pace_provider",
            ), patch.object(
                resolver.time,
                "sleep",
            ):
                result = resolver.provider_result(
                    "bandcamp",
                    "Example Artist",
                    lookup=lambda _artist: (_ for _ in ()).throw(error),
                    cache_path=cache,
                )

            self.assertEqual("unavailable", result["status"])
            self.assertFalse(cache.exists())

    def test_retry_after_header_controls_delay(self):
        response = requests.Response()
        response.status_code = 429
        response.headers["Retry-After"] = "7"

        error = requests.HTTPError(
            "429 Too Many Requests",
            response=response,
        )

        self.assertEqual(
            7.0,
            resolver._provider_retry_delay(error, 1),
        )



if __name__ == "__main__":
    unittest.main()
