import hashlib
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
import io
import contextlib
from unittest.mock import Mock, patch
from datetime import datetime, timedelta, timezone
import json

from concert_calendar.automation import (
    PUBLIC_STABLE_ASSETS,
    STALE_PUBLIC_TEST_ASSETS,
    ProductionValidationError,
    publish,
    promote_verified,
    read_pointer,
    read_published_source_state,
    read_published_calendar_events,
    stage_candidate,
    validate_count_regression,
    validate_genre_coverage,
    validate_events,
    validate_source_report,
    validated_publication_files,
    verify_hosted,
)
from concert_calendar.production_export import build_current_pointer, build_data_asset
from concert_calendar.venue_export import build_venue_current_pointer
from concert_calendar.genre_export import (
    build_genre_current_pointer,
    build_genre_data_asset,
)
from concert_calendar.source_retention import SOURCE_STATE_FILENAME, write_source_state
from concert_calendar.event_state import (
    EventStateError,
    canonical_event_identity,
    load_state,
    is_new,
    reconcile_state,
    write_state,
)
from concert_calendar.models import ConcertEvent
from concert_calendar.venues import normalize_event_venue
from concert_calendar.sources import load_events_with_report


def valid_event(index=0):
    return {
        "d": "2027-01-01",
        "h": f"Artist {index}",
        "o": [],
        "v": "La CLEF",
        "c": "Saint-Germain-en-Laye",
        "x": ["Hip-hop / Rap"],
        "p": ["Example promoter"],
        "t": "https://example.com/tickets",
        "f": False,
        "so": False,
        "fs": "2026-08-20T00:00:00Z",
        "i": f"{index:016x}",
        "ts": "tickets",
        "st": None,
    }


def write_generated_publication(destination, marker="candidate"):
    destination.mkdir(parents=True, exist_ok=True)
    for stable in PUBLIC_STABLE_ASSETS:
        if stable not in {
            "electric-eye-content-current.js",
            "venue-current.js",
            "genre-current.js",
        }:
            (destination / stable).write_text(stable, encoding="utf-8")
    content_body = f"content-{marker}".encode()
    content_digest = hashlib.sha256(content_body).hexdigest()
    content_name = f"electric-eye-content.{content_digest[:16]}.js"
    (destination / content_name).write_bytes(content_body)
    (destination / "electric-eye-content-current.js").write_text(
        "window.ElectricEyeContentManifest=Object.freeze("
        + json.dumps({"data": content_name, "sha256": content_digest})
        + ");\n",
        encoding="utf-8",
    )
    venue_body = (
        "(function(){\n"
        '  "use strict";\n'
        '  window.ElectricEyeVenueData = Object.freeze({"Test Venue":{}});\n'
        "}());\n"
    ).encode("utf-8")
    venue_digest = hashlib.sha256(venue_body).hexdigest()
    venue_name = f"venue-data.{venue_digest[:16]}.js"
    (destination / venue_name).write_bytes(venue_body)
    (destination / "venue-current.js").write_text(
        build_venue_current_pointer(
            venue_name,
            venue_digest,
            1,
        ),
        encoding="utf-8",
    )

    genre_name, genre_digest, genre_asset = build_genre_data_asset(
        {
            "genres": [
                {
                    "name": "Rock",
                    "slug": "rock",
                    "parent": None,
                    "artists": [],
                }
            ]
        }
    )
    (destination / genre_name).write_text(
        genre_asset,
        encoding="utf-8",
    )
    (destination / "genre-current.js").write_text(
        build_genre_current_pointer(
            genre_name,
            genre_digest,
            1,
        ),
        encoding="utf-8",
    )

    state = {"version": 1, "updated_at": "2026-08-23T10:00:00Z", "events": {}}
    state_digest = write_state(destination / "calendar-state.json", state)
    source_state_digest = write_source_state(
        destination / SOURCE_STATE_FILENAME,
        {"version": 1, "updated_at": "2026-08-23T10:00:00Z", "sources": {}},
    )
    filename, digest, asset = build_data_asset(
        [valid_event(index) for index in range(100)],
        published_at="2026-08-23T10:00:00Z",
    )
    (destination / filename).write_text(asset, encoding="utf-8")
    (destination / "calendar-current.js").write_text(
        build_current_pointer(
            filename, digest, 100,
            published_at="2026-08-23T10:00:00Z",
            state_sha256=state_digest,
            source_state_sha256=source_state_digest,
        ),
        encoding="utf-8",
    )

    (destination / "index.html").write_text(
        "<!doctype html><title>Electric Eye Archive</title>",
        encoding="utf-8",
    )
    artist_route = destination / "artist" / "test-artist"
    artist_route.mkdir(parents=True)
    (artist_route / "index.html").write_text(
        "<!doctype html><title>Test Artist</title>",
        encoding="utf-8",
    )
    genre_route = destination / "genre" / "rock"
    genre_route.mkdir(parents=True)
    (genre_route / "index.html").write_text(
        "<!doctype html><title>Rock</title>",
        encoding="utf-8",
    )

    concert_route = destination / "concert" / "0000000000000000"
    concert_route.mkdir(parents=True)
    (concert_route / "index.html").write_text(
        "<!doctype html><title>Test Concert</title>",
        encoding="utf-8",
    )

    return filename, digest


class AutomationValidationTests(unittest.TestCase):
    def test_publication_pointer_requires_source_state_fields_as_a_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp)
            write_generated_publication(generated)
            pointer = generated / "calendar-current.js"
            value = pointer.read_text(encoding="utf-8")
            self.assertEqual(SOURCE_STATE_FILENAME, read_pointer(pointer)["sourceState"])
            pointer.write_text(value.replace('"sourceStateSha256":', '"missingSourceStateSha256":'),
                               encoding="utf-8")
            with self.assertRaises(ProductionValidationError):
                read_pointer(pointer)

    def test_source_state_digest_is_required_for_candidate_stage_and_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generated = root / "generated"
            pages = root / "pages"
            write_generated_publication(generated)
            (generated / SOURCE_STATE_FILENAME).write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ProductionValidationError, "source state"):
                validated_publication_files(generated)
            with self.assertRaises(ProductionValidationError):
                stage_candidate(type("Args", (), {
                    "generated_dir": str(generated), "pages_dir": str(pages),
                    "candidate_id": "a" * 64 + "-1",
                })())
            self.assertFalse((pages / "proof" / "candidates").exists())

    def test_published_source_state_bootstrap_and_malformed_hash_behavior(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_pointer = root / "old-calendar-current.js"
            old_pointer.write_text(
                build_current_pointer("calendar-data.old.js", "a" * 64, 100,
                                      state_sha256="b" * 64), encoding="utf-8",
            )
            self.assertIsNone(read_published_source_state(old_pointer))
            generated = root / "generated"
            write_generated_publication(generated)
            pointer = generated / "calendar-current.js"
            self.assertEqual({}, read_published_source_state(pointer)["sources"])
            (generated / SOURCE_STATE_FILENAME).write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ProductionValidationError, "source state hash"):
                read_published_source_state(pointer)

    def test_hosted_verification_checks_source_state_digest(self):
        from concert_calendar import automation

        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp)
            _, digest = write_generated_publication(generated)
            base = "https://example.invalid/candidate"

            def fetch(url):
                name = url.split("?", 1)[0].removeprefix(base + "/")
                body = (generated / name).read_bytes()
                kind = "application/json" if name.endswith(".json") else (
                    "text/html" if name.endswith(".html") else
                    "text/css" if name.endswith(".css") else "application/javascript"
                )
                return body, kind

            args = type("Args", (), {"base_url": base, "sha256": digest, "timeout": .1})()
            with patch.object(automation, "fetch", side_effect=fetch) as hosted_fetch:
                self.assertEqual(0, verify_hosted(args))
            paths = [call.args[0].split("?", 1)[0] for call in hosted_fetch.call_args_list]
            self.assertEqual(1, paths.count(base + "/electric-eye-content-current.js"))
            for name in ("artist-page.css", "genre-current.js", "venue-current.js"):
                self.assertIn(base + "/" + name, paths)

            # A concurrent request must not bypass stable-asset validation.
            (generated / "artist-page.css").write_bytes(b"")
            with patch.object(automation, "fetch", side_effect=fetch), \
                 patch.object(automation.time, "sleep", return_value=None), \
                 contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ProductionValidationError, "artist-page.css"):
                    verify_hosted(args)
            (generated / "artist-page.css").write_text("artist-page.css", encoding="utf-8")
            (generated / SOURCE_STATE_FILENAME).write_text("{}", encoding="utf-8")
            with patch.object(automation, "fetch", side_effect=fetch), \
                 patch.object(automation.time, "sleep", return_value=None), \
                 contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ProductionValidationError, "source state"):
                    verify_hosted(args)

    def test_failed_promotion_advances_neither_event_nor_source_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pages = root / "pages"
            old_generated = root / "old"
            new_generated = root / "new"
            write_generated_publication(old_generated, marker="old")
            publish(type("Args", (), {
                "generated_dir": str(old_generated), "pages_dir": str(pages),
            })())
            proof = pages / "proof"
            prior_event_state = (proof / "calendar-state.json").read_bytes()
            prior_source_state = (proof / SOURCE_STATE_FILENAME).read_bytes()

            _, digest = write_generated_publication(new_generated, marker="new")
            event_digest = write_state(
                new_generated / "calendar-state.json",
                {"version": 1, "updated_at": "2026-08-24T10:00:00Z", "events": {}},
            )
            source_digest = write_source_state(
                new_generated / SOURCE_STATE_FILENAME,
                {"version": 1, "updated_at": "2026-08-24T10:00:00Z", "sources": {}},
            )
            manifest = read_pointer(new_generated / "calendar-current.js")
            (new_generated / "calendar-current.js").write_text(
                build_current_pointer(
                    manifest["data"], digest, manifest["count"],
                    published_at="2026-08-24T10:00:00Z",
                    state_sha256=event_digest,
                    source_state_sha256=source_digest,
                ), encoding="utf-8",
            )
            candidate_id = digest + "-2"
            stage_candidate(type("Args", (), {
                "generated_dir": str(new_generated), "pages_dir": str(pages),
                "candidate_id": candidate_id,
            })())
            candidate = proof / "candidates" / candidate_id
            with self.assertRaisesRegex(ProductionValidationError, "hosted failed"):
                promote_verified(type("Args", (), {
                    "candidate_dir": str(candidate), "pages_dir": str(pages),
                })(), verifier=lambda _: (_ for _ in ()).throw(
                    ProductionValidationError("hosted failed")
                ))
            self.assertEqual(prior_event_state, (proof / "calendar-state.json").read_bytes())
            self.assertEqual(prior_source_state, (proof / SOURCE_STATE_FILENAME).read_bytes())

    def test_reads_calendar_data_asset_produced_by_current_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            generated = Path(tmp)
            write_generated_publication(generated)

            events = read_published_calendar_events(
                generated / "calendar-current.js"
            )

            self.assertEqual(100, len(events))
            self.assertEqual("Artist 0", events[0]["h"])

    def test_source_timing_is_streamed_for_attempts_and_completion(self):
        event = ConcertEvent(
            date="2027-01-01", headliner="Artist", venue="La CLEF",
            city="Saint-Germain-en-Laye", department="78",
        )
        scraper = type(
            "StreamingScraper", (), {
                "SOURCE_NAME": "Streaming source",
                "load_events": Mock(side_effect=[RuntimeError("temporary"), [event]]),
            },
        )
        output = io.StringIO()
        with (
            patch("concert_calendar.sources.discover_scrapers_with_issues", return_value=([scraper], {})),
            contextlib.redirect_stdout(output),
        ):
            load_events_with_report(scraper_attempts=2, retry_delay_seconds=0)
        text = output.getvalue()
        self.assertIn("PHASE START | source_loading", text)
        self.assertIn("SOURCE ATTEMPT | Streaming source | attempt=1 | status=exception", text)
        self.assertIn("SOURCE ATTEMPT | Streaming source | attempt=2 | status=success | records=1", text)
        self.assertIn("SOURCE COMPLETE | Streaming source | status=ok | attempts=2 | records=1", text)
        self.assertIn("PHASE COMPLETE | source_loading", text)

    def test_genre_coverage_guard_rejects_catastrophic_collapse(self):
        with self.assertRaises(ProductionValidationError):
            validate_genre_coverage({"total": 1000, "populated": 99})
        validate_genre_coverage({"total": 1000, "populated": 100})

    def test_source_loader_retries_zero_result_with_a_bound(self):
        scraper = type(
            "Scraper",
            (),
            {"SOURCE_NAME": "Transient source", "load_events": Mock(return_value=[])},
        )
        with patch(
            "concert_calendar.sources.discover_scrapers_with_issues",
            return_value=([scraper], {}),
        ):
            events, report = load_events_with_report(
                scraper_attempts=3, retry_delay_seconds=0
            )

        self.assertEqual(events, [])
        self.assertEqual(report.source_counts, {"Transient source": 0})
        self.assertEqual(scraper.load_events.call_count, 3)
        self.assertEqual("failed", report.source_health[0]["status"])
        self.assertIn("Unexpected empty inventory", report.source_failures["Transient source"])
        with patch("concert_calendar.automation.CORE_SOURCES", set()):
            with self.assertRaisesRegex(ProductionValidationError, "zero event count"):
                validate_source_report(report)

    def test_source_health_allows_explicitly_legitimate_empty_source(self):
        scraper = type(
            "Scraper",
            (),
            {
                "SOURCE_NAME": "Seasonal source",
                "ALLOW_EMPTY": True,
                "load_events": Mock(return_value=[]),
            },
        )
        healthy = type(
            "HealthyScraper",
            (),
            {
                "SOURCE_NAME": "Healthy source",
                "load_events": Mock(return_value=[ConcertEvent(
                    date="2027-01-01",
                    headliner="Artist",
                    venue="La CLEF",
                    city="Saint-Germain-en-Laye",
                    department="78",
                )]),
            },
        )
        with (
            patch(
                "concert_calendar.sources.discover_scrapers_with_issues",
                return_value=([scraper, healthy], {}),
            ),
            patch("concert_calendar.automation.CORE_SOURCES", set()),
        ):
            _, report = load_events_with_report(
                scraper_attempts=1, retry_delay_seconds=0
            )
            validate_source_report(report)

    def test_source_health_rejects_unregistered_scraper_file(self):
        with patch(
            "concert_calendar.sources.discover_scrapers_with_issues",
            return_value=([], {"broken_source": "load_events() is missing"}),
        ):
            _, report = load_events_with_report(
                scraper_attempts=1, retry_delay_seconds=0
            )
        with self.assertRaisesRegex(
            ProductionValidationError, "Scraper registration failures"
        ):
            validate_source_report(report)

    def test_source_health_rejects_registered_scraper_not_exercised(self):
        scraper = type(
            "Scraper",
            (),
            {
                "SOURCE_NAME": "Healthy source",
                "load_events": Mock(return_value=[ConcertEvent(
                    date="2027-01-01",
                    headliner="Artist",
                    venue="La CLEF",
                    city="Saint-Germain-en-Laye",
                    department="78",
                )]),
            },
        )
        with patch(
            "concert_calendar.sources.discover_scrapers_with_issues",
            return_value=([scraper], {}),
        ):
            _, report = load_events_with_report(
                scraper_attempts=1, retry_delay_seconds=0
            )
        report = replace(
            report,
            configured_sources=report.configured_sources + ["Skipped source"],
        )
        with self.assertRaisesRegex(
            ProductionValidationError, "were not exercised: Skipped source"
        ):
            validate_source_report(report)

    def test_source_health_reports_crashed_scraper_without_failing_build(self):
        scraper = type(
            "Scraper",
            (),
            {
                "SOURCE_NAME": "Broken source",
                "load_events": Mock(side_effect=RuntimeError("upstream failed")),
            },
        )
        with patch(
            "concert_calendar.sources.discover_scrapers_with_issues",
            return_value=([scraper], {}),
        ):
            _, report = load_events_with_report(
                scraper_attempts=1, retry_delay_seconds=0
            )
        self.assertEqual("failed", report.source_health[0]["status"])
        self.assertEqual(1, report.source_health[0]["attempt_count"])
        self.assertEqual(0, report.source_health[0]["retry_count"])
        self.assertEqual(0, report.source_health[0]["fresh_event_count"])
        self.assertEqual(0, report.source_health[0]["fallback_event_count"])
        self.assertIn(
            "RuntimeError: upstream failed",
            report.source_failures["Broken source"],
        )
        with (
            patch("concert_calendar.automation.CORE_SOURCES", set()),
            self.assertRaisesRegex(
                ProductionValidationError, "zero event count"
            ),
        ):
            validate_source_report(report)

    def test_one_failed_source_does_not_discard_healthy_source_events(self):
        failed = type(
            "FailedScraper",
            (),
            {
                "SOURCE_NAME": "Failed source",
                "load_events": Mock(side_effect=TimeoutError("timed out")),
            },
        )
        healthy = type(
            "HealthyScraper",
            (),
            {
                "SOURCE_NAME": "Healthy source",
                "load_events": Mock(return_value=[ConcertEvent(
                    date="2027-01-01",
                    headliner="Artist",
                    venue="La CLEF",
                    city="Saint-Germain-en-Laye",
                    department="78",
                )]),
            },
        )
        with (
            patch(
                "concert_calendar.sources.discover_scrapers_with_issues",
                return_value=([failed, healthy], {}),
            ),
            patch("concert_calendar.automation.CORE_SOURCES", set()),
        ):
            events, report = load_events_with_report(
                scraper_attempts=3, retry_delay_seconds=0
            )
            validate_source_report(report)

        self.assertEqual(1, len(events))
        self.assertEqual("Artist", events[0].headliner)
        self.assertEqual(3, failed.load_events.call_count)
        failed_health = report.source_health[0]
        self.assertEqual("failed", failed_health["status"])
        self.assertEqual(3, failed_health["attempt_count"])
        self.assertEqual(2, failed_health["retry_count"])
        self.assertEqual(0, failed_health["fresh_event_count"])
        self.assertEqual(0, failed_health["fallback_event_count"])
        self.assertEqual("ok", report.source_health[1]["status"])
        self.assertEqual(1, report.source_health[1]["fresh_event_count"])

    def test_failed_core_source_is_degraded_not_misreported_as_empty(self):
        scraper = type(
            "FailedCoreScraper",
            (),
            {
                "SOURCE_NAME": "Core source",
                "load_events": Mock(side_effect=ConnectionError("offline")),
            },
        )
        healthy = type(
            "HealthyScraper",
            (),
            {
                "SOURCE_NAME": "Healthy source",
                "load_events": Mock(return_value=[ConcertEvent(
                    date="2027-01-01",
                    headliner="Artist",
                    venue="La CLEF",
                    city="Saint-Germain-en-Laye",
                    department="78",
                )]),
            },
        )
        with (
            patch(
                "concert_calendar.sources.discover_scrapers_with_issues",
                return_value=([scraper, healthy], {}),
            ),
            patch("concert_calendar.automation.CORE_SOURCES", {"Core source"}),
        ):
            _, report = load_events_with_report(
                scraper_attempts=1, retry_delay_seconds=0
            )
            validate_source_report(report)

        self.assertEqual("failed", report.source_health[0]["status"])
        self.assertNotEqual("empty", report.source_health[0]["status"])

    def test_multiple_source_failures_still_trip_global_count_guard(self):
        with self.assertRaisesRegex(
            ProductionValidationError, "outside guarded range"
        ):
            validate_count_regression(500, 2000)

    def test_count_regression_guard_allows_normal_drift(self):
        validate_count_regression(1600, 1732)

    def test_count_regression_guard_rejects_large_drop(self):
        with self.assertRaises(ProductionValidationError):
            validate_count_regression(900, 1732)

    def test_explicit_override_allows_large_change(self):
        validate_count_regression(900, 1732, allow_large_change=True)

    def test_event_contract_rejects_duplicate_records(self):
        events = [valid_event(index) for index in range(100)]
        events[-1] = events[0].copy()
        with self.assertRaises(ProductionValidationError):
            validate_events(events)

    def test_event_contract_rejects_raw_public_genre(self):
        events = [valid_event(index) for index in range(100)]
        events[0]["x"] = ["Rap, Hip-Hop"]
        with self.assertRaises(ProductionValidationError):
            validate_events(events)

    def test_event_contract_rejects_descriptive_venue_billing(self):
        events = [valid_event(index) for index in range(100)]
        events[0]["v"] = "En première partie de ARTIST | La Seine Musicale"
        with self.assertRaises(ProductionValidationError):
            validate_events(events)

    def test_event_contract_rejects_relocation_notice_headliner(self):
        events = [valid_event(index) for index in range(100)]
        events[0]["h"] = "CHANGEMENT DE SALLE _ Artist"
        with self.assertRaises(ProductionValidationError):
            validate_events(events)

    def test_event_contract_allows_legitimate_move_title(self):
        events = [valid_event(index) for index in range(100)]
        events[0]["h"] = "The Move"
        validate_events(events)

    def test_event_contract_allows_legitimate_angle_bracket_title(self):
        events = [valid_event(index) for index in range(100)]
        events[0]["h"] = "ALL(H)OURS <RISE UP>"
        validate_events(events)

    def test_publish_stages_data_before_pointer_and_keeps_three_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            generated = root / "generated"
            pages = root / "pages"
            proof = pages / "proof"
            generated.mkdir()
            proof.mkdir(parents=True)

            old_names = []
            for marker in ("oldest", "previous"):
                body = marker.encode()
                digest = hashlib.sha256(body).hexdigest()
                name = f"calendar-data.{digest[:16]}.js"
                (proof / name).write_bytes(body)
                old_names.append((name, digest))
            (proof / "calendar-current.js").write_text(
                build_current_pointer(old_names[-1][0], old_names[-1][1], 100),
                encoding="utf-8",
            )

            subprocess_result = __import__("subprocess").run(
                ["git", "init", "-q"], cwd=pages, check=True
            )
            self.assertEqual(subprocess_result.returncode, 0)
            __import__("subprocess").run(
                ["git", "add", "."], cwd=pages, check=True
            )
            __import__("subprocess").run(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "commit",
                    "-qm",
                    "fixture",
                ],
                cwd=pages,
                check=True,
            )

            filename, digest = write_generated_publication(generated)
            args = type(
                "Args",
                (),
                {"generated_dir": str(generated), "pages_dir": str(pages)},
            )()

            publish(args)

            self.assertEqual(read_pointer(proof / "calendar-current.js")["data"], filename)
            self.assertEqual(len(list(proof.glob("calendar-data.*.js"))), 3)
            self.assertEqual((proof / "calendar-state.json").read_text(), (generated / "calendar-state.json").read_text())
            self.assertEqual((proof / SOURCE_STATE_FILENAME).read_bytes(),
                             (generated / SOURCE_STATE_FILENAME).read_bytes())

    def test_candidate_failure_leaves_live_release_and_success_promotes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            generated = root / "generated"
            pages = root / "pages"
            proof = pages / "proof"
            proof.mkdir(parents=True)
            old_body = b"known-good"
            old_digest = hashlib.sha256(old_body).hexdigest()
            old_name = f"calendar-data.{old_digest[:16]}.js"
            (proof / old_name).write_bytes(old_body)
            (proof / "calendar-current.js").write_text(
                build_current_pointer(old_name, old_digest, 99), encoding="utf-8"
            )
            for stale in STALE_PUBLIC_TEST_ASSETS:
                (proof / stale).write_text("test harness", encoding="utf-8")
            __import__("subprocess").run(["git", "init", "-q"], cwd=pages, check=True)
            __import__("subprocess").run(["git", "add", "."], cwd=pages, check=True)
            __import__("subprocess").run(
                ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "baseline"],
                cwd=pages, check=True,
            )
            filename, digest = write_generated_publication(generated)
            candidate_id = digest + "-123"
            stage_candidate(type("Args", (), {
                "generated_dir": str(generated), "pages_dir": str(pages),
                "candidate_id": candidate_id,
            })())
            candidate = proof / "candidates" / candidate_id
            self.assertEqual((candidate / SOURCE_STATE_FILENAME).read_bytes(),
                             (generated / SOURCE_STATE_FILENAME).read_bytes())
            promote_args = type("Args", (), {
                "candidate_dir": str(candidate), "pages_dir": str(pages),
                "base_url": "https://example.invalid/candidate",
                "sha256": digest, "timeout": 1,
            })()

            def fail_verification(_args):
                raise ProductionValidationError("forced hosted verification failure")

            with self.assertRaises(ProductionValidationError):
                promote_verified(promote_args, verifier=fail_verification)
            self.assertEqual(read_pointer(proof / "calendar-current.js")["data"], old_name)
            self.assertFalse((proof / SOURCE_STATE_FILENAME).exists())

            promote_verified(promote_args, verifier=lambda _args: 0)
            self.assertEqual(read_pointer(proof / "calendar-current.js")["data"], filename)
            self.assertEqual((proof / SOURCE_STATE_FILENAME).read_bytes(),
                             (candidate / SOURCE_STATE_FILENAME).read_bytes() if candidate.exists()
                             else (generated / SOURCE_STATE_FILENAME).read_bytes())
            self.assertFalse(any((proof / stale).exists() for stale in STALE_PUBLIC_TEST_ASSETS))
            self.assertFalse((proof / "candidates").exists())

    def test_final_verification_rollback_is_a_normal_commit_restoring_baseline(self):
        with tempfile.TemporaryDirectory() as temporary:
            pages = Path(temporary)
            proof = pages / "proof"
            proof.mkdir()
            subprocess = __import__("subprocess")
            subprocess.run(["git", "init", "-q"], cwd=pages, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=pages, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=pages, check=True)
            (proof / "calendar-current.js").write_text("known-good", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=pages, check=True)
            subprocess.run(["git", "commit", "-qm", "baseline"], cwd=pages, check=True)
            baseline = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=pages, text=True).strip()

            (proof / "calendar-current.js").write_text("promoted-candidate", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=pages, check=True)
            subprocess.run(["git", "commit", "-qm", "promotion"], cwd=pages, check=True)
            subprocess.run(
                ["git", "restore", f"--source={baseline}", "--staged", "--worktree", "--", "."],
                cwd=pages, check=True,
            )
            subprocess.run(["git", "commit", "-qm", "rollback"], cwd=pages, check=True)

            self.assertEqual((proof / "calendar-current.js").read_text(), "known-good")
            self.assertEqual(
                subprocess.check_output(["git", "rev-list", "--count", "HEAD"], cwd=pages, text=True).strip(),
                "3",
            )
            subprocess.run(["git", "merge-base", "--is-ancestor", baseline, "HEAD"], cwd=pages, check=True)


class PersistentEventStateTests(unittest.TestCase):
    NOW = datetime(2026, 8, 23, 12, tzinfo=timezone.utc)

    def make_event(self, **changes):
        values = {
            "date": "2026-09-01", "headliner": "The Afghan Whigs",
            "venue": "Le Trabendo", "city": "Paris", "department": "75",
            "ticket_url": "https://example.com/old",
        }
        values.update(changes)
        return ConcertEvent(**values)

    def test_bootstrap_baseline_is_not_new(self):
        event = self.make_event()
        state = reconcile_state([event], None, now=self.NOW)
        self.assertLess(
            datetime.fromisoformat(event.first_seen.replace("Z", "+00:00")),
            self.NOW - timedelta(hours=72),
        )
        self.assertEqual(1, len(state["events"]))

    def test_new_event_gets_first_seen_and_it_survives_metadata_improvements(self):
        baseline = reconcile_state([self.make_event(headliner="Other")], None, now=self.NOW)
        event = self.make_event()
        first = reconcile_state([event], baseline, now=self.NOW)
        self.assertEqual("2026-08-23T12:00:00Z", event.first_seen)
        improved = self.make_event(
            headliner="The Afghan Whigs",
            ticket_url="https://official.example/ticket",
            openers=["Ed Harcourt"],
            genre="Rock",
        )
        second = reconcile_state(
            [improved], first,
            now=datetime(2026, 8, 24, 12, tzinfo=timezone.utc),
        )
        self.assertEqual(event.first_seen, improved.first_seen)
        self.assertEqual(first["events"][canonical_event_identity(event)]["first_seen"], second["events"][canonical_event_identity(improved)]["first_seen"])

    def test_capitalization_improvement_does_not_reset_first_seen(self):
        old = self.make_event(headliner="THE AFGHAN WHIGS")
        state = reconcile_state([old], None, now=self.NOW)
        improved = self.make_event(headliner="The Afghan Whigs")
        reconcile_state([improved], state, now=self.NOW)
        self.assertEqual(old.first_seen, improved.first_seen)

    def test_canonical_venue_spelling_improvement_does_not_reset_first_seen(self):
        old = self.make_event(venue="La Marberie")
        normalize_event_venue(old)
        state = reconcile_state([old], None, now=self.NOW)
        improved = self.make_event(venue="La Marbrerie")
        normalize_event_venue(improved)
        reconcile_state([improved], state, now=self.NOW + timedelta(hours=6))
        self.assertEqual(old.first_seen, improved.first_seen)

    def test_plenitude_rename_does_not_reset_first_seen(self):
        old = self.make_event(
            date="2026-11-27", headliner="Muse",
            venue="Paris La Défense Arena", city="Nanterre", department="92",
        )
        state = reconcile_state([old], None, now=self.NOW)
        current = self.make_event(
            date="2026-11-27", headliner="Muse",
            venue="Plénitude Arena", city="Nanterre", department="92",
        )

        reconcile_state([current], state, now=self.NOW + timedelta(hours=6))

        self.assertEqual(old.first_seen, current.first_seen)

    def test_reviewed_tour_title_does_not_reset_first_seen(self):
        old = self.make_event(
            date="2026-09-09", headliner="KATSEYE",
            venue="Accor Arena",
        )
        state = reconcile_state([old], None, now=self.NOW)
        improved = self.make_event(
            date="2026-09-09",
            headliner="KATSEYE - THE WILDWORLD TOUR",
            venue="Accor Arena",
        )

        reconcile_state([improved], state, now=self.NOW + timedelta(hours=6))

        self.assertEqual(old.first_seen, improved.first_seen)

    def test_reviewed_move_preserves_predecessor_first_seen(self):
        old = self.make_event(headliner="Father of Peace", venue="L'Alhambra")
        old.date = "2026-10-06"
        state = reconcile_state([old], None, now=self.NOW)
        moved = self.make_event(headliner="Father of Peace", venue="La Maroquinerie")
        moved.date = "2026-10-06"

        reconcile_state([moved], state, now=self.NOW + timedelta(hours=6))

        self.assertEqual(old.first_seen, moved.first_seen)

    def test_new_reviewed_moves_preserve_predecessor_first_seen(self):
        cases = (
            ("2026-10-30", "Clawfinger", "Élysée Montmartre", "Le Trabendo"),
            ("2026-09-13", "Os Garotin", "Cabaret Sauvage", "New Morning"),
            ("2027-03-18", "South Arcade", "Backstage By The Mill", "L'Alhambra"),
        )
        for event_date, artist, old_venue, new_venue in cases:
            with self.subTest(artist=artist):
                old = self.make_event(headliner=artist, venue=old_venue)
                old.date = event_date
                state = reconcile_state([old], None, now=self.NOW)
                moved = self.make_event(headliner=artist, venue=new_venue)
                moved.date = event_date

                reconcile_state([moved], state, now=self.NOW + timedelta(hours=6))

                self.assertEqual(old.first_seen, moved.first_seen)

    def test_malformed_state_fails_without_overwriting_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "calendar-state.json"
            path.write_text('{"broken":true}\n', encoding="utf-8")
            before = path.read_bytes()
            with self.assertRaises(EventStateError):
                load_state(path)
            self.assertEqual(before, path.read_bytes())

    def test_unpublished_candidate_does_not_advance_published_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            published = Path(temporary) / "published-state.json"
            baseline = reconcile_state([self.make_event()], None, now=self.NOW)
            write_state(published, baseline)
            before = published.read_bytes()

            candidate_event = self.make_event(headliner="A Genuinely New Artist")
            reconcile_state(
                [candidate_event], load_state(published),
                now=self.NOW + timedelta(hours=6),
            )

            self.assertEqual(before, published.read_bytes())

    def test_new_window_expires_after_72_hours(self):
        first_seen = "2026-08-23T12:00:00Z"
        self.assertTrue(is_new(first_seen, now=self.NOW + timedelta(hours=72)))
        self.assertFalse(
            is_new(first_seen, now=self.NOW + timedelta(hours=72, seconds=1))
        )


class PagesPublicationWorkflowTests(unittest.TestCase):
    def test_workflow_explicitly_requests_pages_build_at_every_publication(self):
        workflow = (
            Path(__file__).resolve().parents[1]
            / ".github/workflows/update-calendar.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("  pages: write", workflow)
        self.assertIn("Check Pages branch publishing configuration", workflow)
        # Pages POST requests must run for candidate, promotion and rollback.
        # Check the endpoint and HTTP failure handling, not JSON-CLI syntax:
        # GitHub Pages can accept the build while returning an empty body.
        self.assertEqual(
            3,
            workflow.count('"https://api.github.com/repos/${GITHUB_REPOSITORY}/pages/builds"'),
        )
        self.assertEqual(3, workflow.count("--fail-with-body --retry 3"))
        self.assertEqual(3, workflow.count("--request POST --output /dev/null"))
        self.assertLess(
            workflow.index("Stage immutable candidate publication"),
            workflow.index("Verify candidate and stage live promotion"),
        )


if __name__ == "__main__":
    unittest.main()
