import json
from pathlib import Path
import tempfile
import unittest

from concert_calendar.genre_research_cache import (
    load_corroborated_cache, enrich_from_research_cache, METHOD,
)
from concert_calendar.genre_release_audit import genre_release_audit
from concert_calendar.models import ConcertEvent


class IndependentGenreCacheTests(unittest.TestCase):
    def write(self, root, provider, record):
        (root / f"{provider}.json").write_text(json.dumps({"example artist": record}))

    def seed(self, root):
        common = {"artist": "Example Artist", "status": "resolved", "genre": "Pop"}
        self.write(root, "musicbrainz", {**common, "musicbrainz_id": "57d42a12-972d-492d-9877-905be66b29de"})
        self.write(root, "apple", {**common, "evidence": [
            {"artistName": "Example Artist", "artistId": 123, "genre": "Pop"}
        ]})

    def test_two_provider_ids_enable_future_appearances_and_preserve_explicit_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root)
            items = [
                ConcertEvent("2028-01-01", "Example Artist", "Venue", "Paris", "75"),
                ConcertEvent("2028-02-01", "Example Artist", "Other Venue", "Paris", "75",
                             genre="Rock", genre_public="Rock / Indie / Punk",
                             genre_method="source_mapping", genre_evidence=[{"raw": "Rock"}]),
            ]
            report = {"total": 2, "populated": 1, "blank": 1, "blank_no_raw": 1}
            enrich_from_research_cache(items, report, root)
            self.assertEqual("Pop", items[0].genre_public)
            self.assertEqual(METHOD, items[0].genre_method)
            self.assertEqual("Rock / Indie / Punk", items[1].genre_public)
            self.assertEqual(0, report["blank"])
            diagnostics = report["external_research_cache"]
            self.assertEqual(1, diagnostics["candidate_identities"])
            self.assertEqual({"existing_genre_evidence": 1}, diagnostics["matched_event_rejections"])
            self.assertEqual({}, diagnostics["rejected_identities"])
            audit = genre_release_audit(items, report, [])
            self.assertEqual([], audit["provenance_defects"])

    def test_ambiguity_vetoes_matching_genres(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root)
            self.write(root, "wikidata", {"artist": "Example Artist", "status": "ambiguous_identity"})
            diagnostics = {}
            self.assertEqual({}, load_corroborated_cache(root, diagnostics=diagnostics))
            self.assertEqual({"invalid_or_ambiguous_evidence": 1}, diagnostics["rejected_identities"])

    def test_missing_corrupt_or_single_provider_cache_is_optional(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual({}, load_corroborated_cache(root))
            self.seed(root)
            (root / "apple.json").write_text("not json")
            self.assertEqual({}, load_corroborated_cache(root))

    def test_multiartist_bill_is_not_inferred(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root)
            event = ConcertEvent("2028-01-01", "Example Artist", "Venue", "Paris", "75",
                                 co_headliners=["Other Artist"])
            report = {"total": 1, "populated": 0, "blank": 1, "blank_no_raw": 1}
            enrich_from_research_cache([event], report, root)
            self.assertIsNone(event.genre_public)
            self.assertEqual({"multiartist_or_festival": 1},
                             report["external_research_cache"]["matched_event_rejections"])
