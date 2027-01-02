import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from concert_calendar.genre_index import build_genre_index
from concert_calendar.genre_review import load_review, historical_genres, CONTINUITY_PATH
from concert_calendar.genres import canonicalize_genre_term, genre_parent_chain, build_browse_genre_groups
from concert_calendar.genre_external import anchored_detailed_lookup


class GenreReviewTests(unittest.TestCase):
    def build(self, artists, articles=None, evidence=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mappings.json"
            path.write_text('{"artists":[]}')
            with patch("concert_calendar.genre_index.anchored_detailed_lookup", side_effect=AssertionError("unexpected network")):
                return build_genre_index(path, {"artists": artists, "articles": articles or []},
                                         published_external_evidence=evidence or {})

    def test_every_owner_decision_even_with_competing_direct_evidence(self):
        rules = load_review()["artists"]
        artists = {slug: {"n": row["artist"], "ar": [],
                          "identity": {"genres": row["keep"] + row["remove"]}}
                   for slug, row in rules.items()}
        result = self.build(artists)
        self.assertEqual(160, sum(len(row["remove"]) for row in rules.values()))
        self.assertEqual(22, sum(len(row["keep"]) for row in rules.values()))
        for slug, row in rules.items():
            present = set(result["reviewGenres"][slug]["filter"])
            self.assertFalse(present & set(row["remove"]), slug)
            self.assertTrue(set(row["keep"]) <= present, slug)

    def test_heavy_metal_removal_preserves_metal_and_black_metal(self):
        result = self.build({"abbath": {"n": "Abbath", "identity": {"genres": ["Black Metal", "Heavy Metal"]}}})
        self.assertEqual({"Black Metal", "Metal"}, set(result["reviewGenres"]["abbath"]["filter"]))

    def test_explicit_parent_removal_does_not_remove_retained_child(self):
        result = self.build({"the-dresden-dolls": {"n": "The Dresden Dolls",
                             "identity": {"genres": ["Dark Cabaret", "Art Pop"]}}})
        self.assertIn("Art Pop", result["reviewGenres"]["the-dresden-dolls"]["filter"])
        self.assertNotIn("Pop", result["reviewGenres"]["the-dresden-dolls"]["filter"])

    def test_aliases_and_browse_relationships(self):
        for raw in ("Prog", "Gothic", "Goth"):
            self.assertIsNone(canonicalize_genre_term(raw))
        self.assertEqual(["Singer-Songwriter"], genre_parent_chain("Singer-Songwriter"))
        self.assertEqual(["Americana"], genre_parent_chain("Americana"))
        self.assertEqual(["New Wave"], genre_parent_chain("New Wave"))
        self.assertEqual(["Dark Cabaret"], genre_parent_chain("Dark Cabaret"))
        self.assertEqual(["Disco"], genre_parent_chain("Disco"))
        groups = build_browse_genre_groups()
        self.assertIn("Singer-Songwriter", groups["Folk"])
        self.assertIn("Americana", groups["Country / Americana"])
        self.assertIn("Blackgaze", groups["Rock"])

    def test_new_flat_bill_labels_are_not_artist_level_evidence(self):
        artists = {"headline-test": {"n": "Headline Test", "ar": [0]},
                   "support-test": {"n": "Support Test", "ar": []}}
        articles = [{"t": "Headline Test @ Venue", "y": "concert_review",
                     "a": ["headline-test"], "l": ["Headline Test", "Support Test", "Jazz"],
                     "u": "https://www.electriceyerock.com/2027/01/example.html"}]
        result = self.build(artists, articles)
        self.assertNotIn("Jazz", result["reviewGenres"]["headline-test"]["filter"])
        self.assertTrue(any(r["reason"] == "flat_multi_artist_label"
                            for r in result["diagnostics"]["genreReviewQueue"]))
        self.assertIn("Jazz", result["reviewArticleGenres"][articles[0]["u"]]["direct"])

    def test_no_homonym_replay_and_new_artist_has_no_name_based_lookup(self):
        result = self.build({"new-artist": {"n": "A Namesake", "ar": []}},
                            evidence={"A Namesake": {"Classical": ["apple"]}})
        self.assertEqual([], result["reviewGenres"]["new-artist"]["filter"])

    def test_historical_subject_evidence_requires_same_slug_url_and_anchor(self):
        continuity = {"artists": {"old": {"artist": "Test Name",
            "articleUrls": ["https://example.test/one"], "anchors": {}, "genres": {"Jazz": ["wikidata"]}}}}
        record = {"n": "Test Name", "identity": {"articleUrls": ["https://example.test/one"]}}
        self.assertEqual({"Jazz": ["wikidata"]}, historical_genres("old", record, continuity))
        self.assertFalse(historical_genres("different-slug", record, continuity))
        record["identity"]["musicBrainzId"] = "different"
        self.assertFalse(historical_genres("old", record, continuity))

    def test_stage_two_owner_rules_and_article_independence(self):
        decisions = load_review()["stage2"]["artists"]
        artists = {slug: {"n": row["artist"], "ar": [],
                          "identity": {"genres": row["keep"] + row["remove"]}}
                   for slug, row in decisions.items()}
        artists["karen-o-danger-mouse"]["ar"] = [0]
        article = {"t": "Karen O & Danger Mouse @ Venue", "y": "concert_review",
                   "a": ["karen-o-danger-mouse"], "l": ["Jazz"],
                   "u": "https://www.electriceyerock.com/2027/01/example.html"}
        result = self.build(artists, [article])
        for slug, row in decisions.items():
            present = set(result["reviewGenres"][slug]["filter"])
            self.assertFalse(present & set(row["remove"]), slug)
            self.assertTrue(set(row["keep"]) <= present, slug)
        self.assertIn("Jazz", result["reviewArticleGenres"][article["u"]]["direct"])

    def test_principal_subject_requires_exact_reviewed_billing_and_repeated_articles(self):
        artists = {"guns-n-roses": {"n": "Guns N' Roses", "ar": [0, 1]},
                   "axl-rose": {"n": "Axl Rose", "ar": [0, 1]},
                   "support-test": {"n": "Support Test", "ar": []}}
        articles = [
            {"t": "Guns N' Roses @ Venue", "y": "concert_review",
             "a": ["guns-n-roses", "axl-rose"], "l": ["Axl Rose", "Hard Rock", "Classic Rock", "Rock"],
             "u": f"https://www.electriceyerock.com/2027/01/principal-{i}.html"}
            for i in range(2)]
        result = self.build(artists, articles)
        self.assertTrue({"Hard Rock", "Classic Rock", "Rock"} <= set(result["reviewGenres"]["guns-n-roses"]["direct"]))
        self.assertNotIn("Classic Rock", result["reviewGenres"]["axl-rose"]["direct"])
        self.assertEqual("reviewed_principal_subject", result["diagnostics"]["genreArticleEvidenceBySlug"]["guns-n-roses"]["Hard Rock"][0]["scope"])
        for bad in ("co-headline", "playlist", "support label", "support reverse"):
            changed = [dict(article) for article in articles]
            if bad == "co-headline":
                changed[1]["t"] = "Guns N' Roses + Other Band @ Venue"
            elif bad == "playlist":
                changed[1]["y"] = "playlist"
            elif bad == "support label":
                changed[1]["l"] = changed[1]["l"] + ["Support Test"]
            else:
                changed[1]["a"] = changed[1]["a"] + ["support-test"]
            checked = self.build(artists, changed)
            self.assertNotIn("Classic Rock", checked["reviewGenres"]["guns-n-roses"]["direct"], bad)

    def test_stage_two_taxonomy_migration_and_browsing(self):
        self.assertEqual("Heavy Metal", canonicalize_genre_term("Traditional Heavy Metal"))
        self.assertEqual("Powerviolence", canonicalize_genre_term("Power Violence"))
        self.assertEqual("Gypsy Jazz", canonicalize_genre_term("Jazz Manouche"))
        self.assertEqual(["Rap"], genre_parent_chain("Rap"))
        self.assertEqual(["Neo-Soul", "Soul", "R&B / Soul / Funk"], genre_parent_chain("Neo-Soul"))
        self.assertEqual(["Italo Disco", "Electronic"], genre_parent_chain("Italo Disco"))
        groups = build_browse_genre_groups()
        self.assertIn("Italo Disco", groups["Disco"])
        self.assertIn("Rap", groups["Hip-Hop / Rap"])
        self.assertIn("Hip-Hop", groups["Hip-Hop / Rap"])
        for genre in ("Latin Jazz", "Celtic Rock", "Honky-Tonk", "Neoclassical Metal", "Cowpunk"):
            self.assertEqual(genre, canonicalize_genre_term(genre))
        for genre in ("Contemporary Country", "Post-Punk Revival"):
            self.assertNotEqual(genre, canonicalize_genre_term(genre))

    def test_nonmusical_artist_keeps_page_without_genres(self):
        result = self.build({"roger-dean": {"n": "Roger Dean", "identity": {"genres": ["Rock", "Art Rock"]}}})
        self.assertEqual([], result["reviewGenres"]["roger-dean"]["filter"])

    def test_new_correction_requires_surviving_editorial_subject(self):
        row = load_review()["stage2"]["evidenceBackedCorrections"]["alien-weaponry"]
        missing = self.build({"alien-weaponry": {"n": row["artist"], "identity": {"articleUrls": ["https://example.org/other"]}}})
        self.assertNotIn("Thrash Metal", missing["reviewGenres"]["alien-weaponry"]["filter"])
        present = self.build({"alien-weaponry": {"n": row["artist"], "identity": {"articleUrls": row["articleUrls"]}}})
        self.assertIn("Thrash Metal", present["reviewGenres"]["alien-weaponry"]["filter"])

    def test_apple_exact_id_requires_two_same_artist_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache.json"
            artist = {"wrapperType": "artist", "artistId": 123, "artistName": "Test", "primaryGenreName": "Jazz"}
            def album(id_, aid):
                return {"wrapperType": "collection", "collectionType": "Album", "artistId": aid,
                        "collectionId": id_, "primaryGenreName": "Jazz"}
            with patch("concert_calendar.genre_external._request_json",
                       return_value={"results": [artist, album(1, 123), album(2, 999)]}):
                self.assertEqual([], anchored_detailed_lookup("Test", "apple", "123", cache_path=cache)["genres"])
            cache.unlink()
            with patch("concert_calendar.genre_external._request_json",
                       return_value={"results": [artist, album(1, 123), album(2, 123)]}):
                result = anchored_detailed_lookup("Test", "apple", "123", cache_path=cache)
                self.assertEqual(["Jazz"], result["genres"])
                self.assertEqual("123", result["entityId"])
                self.assertEqual(["1", "2"], result["rawEvidence"][0]["releaseIds"])
