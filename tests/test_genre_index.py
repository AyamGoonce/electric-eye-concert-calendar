import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from concert_calendar.genre_index import (
    build_genre_index,
    genre_term_is_artist_name_fragment,
    normalized_phrase_in_text,
    public_genre_names,
)


def make_content_index(artists, articles):
    return {
        "artists": artists,
        "articles": articles,
    }


def article(title, labels, artists, article_type="other"):
    return {
        "t": title,
        "l": labels,
        "a": artists,
        "y": article_type,
    }


class GenreIndexEvidenceTests(unittest.TestCase):
    def test_persistent_mappings_cannot_resurrect_genre_only_artists(self):
        with tempfile.TemporaryDirectory() as tmp:
            mappings = Path(tmp) / "genre_mappings.json"
            mappings.write_text(json.dumps({"artists": [
                {"artist": "Doom Metal", "genre": "Metal"},
                {"artist": "Experimental", "genre": "Electronic"},
                {"artist": "Jungle", "genre": "Electronic"},
            ]}), encoding="utf-8")
            index = build_genre_index(mappings_path=mappings)
        names = {name for genre in index["genres"] for name in genre["artists"]}
        self.assertNotIn("Doom Metal", names)
        self.assertNotIn("Experimental", names)
        self.assertIn("Jungle", names)

    def build(self, artists, articles):
        with tempfile.TemporaryDirectory() as tmp:
            mappings = Path(tmp) / "genre_mappings.json"
            mappings.write_text(
                json.dumps({"artists": []}),
                encoding="utf-8",
            )

            with (
                patch(
                    "concert_calendar.genre_index.resolve_musicbrainz_genres",
                    return_value={},
                ),
                patch(
                    "concert_calendar.genre_index.musicbrainz_relationship_genres",
                    return_value={},
                ),
                patch(
                    "concert_calendar.genre_index.wikidata_detailed_lookup",
                    return_value={},
                ),
                patch(
                    "concert_calendar.genre_index.apple_detailed_lookup",
                    return_value={},
                ),
            ):
                return build_genre_index(
                    mappings_path=mappings,
                    content_index=make_content_index(artists, articles),
                )

    @staticmethod
    def genres_for(index, artist):
        return {
            genre["name"]
            for genre in index["genres"]
            if artist in genre.get("directArtists", [])
        }

    def test_hidden_artist_identities_do_not_appear_in_public_genre_memberships(self):
        articles = [
            article(
                "Axl Rose announces a show",
                ["Hard Rock"],
                ["axl-rose"],
                "news",
            ),
            article(
                "Convention coverage",
                ["Death Metal"],
                ["convention"],
                "other",
            ),
        ]
        artists = {
            "axl-rose": {
                "n": "Axl Rose",
                "ar": [0],
                "identity": {"genres": []},
            },
            "convention": {
                "n": "Convention",
                "ar": [1],
                "identity": {"genres": []},
            },
        }

        index = self.build(artists, articles)

        for genre in index["genres"]:
            self.assertNotIn("Axl Rose", genre.get("artists", []))
            self.assertNotIn("Axl Rose", genre.get("directArtists", []))
            self.assertNotIn("Convention", genre.get("artists", []))
            self.assertNotIn("Convention", genre.get("directArtists", []))

    def test_artist_named_in_title_accepts_article_genre_labels(self):
        articles = [
            article(
                "Album Review: Jason Isbell - Foxes in the Snow",
                [
                    "Album Review",
                    "Americana",
                    "Country",
                    "Folk",
                    "Jason Isbell",
                ],
                ["jason-isbell"],
                "album_review",
            ),
            article(
                "Jason Isbell & the 400 Unit @ Café de la Danse, Paris",
                [
                    "Alt-Country",
                    "Americana",
                    "Country",
                    "Folk",
                    "Rock",
                    "Southern Rock",
                ],
                ["400-unit", "jason-isbell"],
                "concert_review",
            ),
        ]
        artists = {
            "jason-isbell": {
                "n": "Jason Isbell",
                "ar": [0, 1],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Jason Isbell")

        # Single-artist article evidence is retained.
        self.assertIn("Americana", genres)
        self.assertIn("Country", genres)
        self.assertIn("Folk", genres)

        # The Jason Isbell & the 400 Unit article is multi-artist.
        # Its flat Blogger genre labels cannot establish which genre
        # belongs to which artist.
        self.assertNotIn("Alt-Country", genres)
        self.assertNotIn("Rock", genres)

    def test_generic_roundup_does_not_leak_genres_to_artist(self):
        articles = [
            article(
                "December 22nd, 2023: The Best of 2023",
                [
                    "Alt-Country",
                    "Americana",
                    "Classic Rock",
                    "Country",
                    "Death Metal",
                    "Folk",
                    "Heavy Metal",
                    "Metal",
                    "Rock",
                ],
                ["400-unit", "jason-isbell", "rhiannon-giddens"],
                "other",
            )
        ]
        artists = {
            "jason-isbell": {
                "n": "Jason Isbell",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Jason Isbell")

        self.assertNotIn("Death Metal", genres)
        self.assertNotIn("Heavy Metal", genres)
        self.assertNotIn("Metal", genres)
        self.assertNotIn("Classic Rock", genres)

    def test_generic_playlist_does_not_leak_marillion_genres(self):
        articles = [
            article(
                "Friday's Playlist: 2023 Concerts",
                [
                    "Blues Rock",
                    "Death Metal",
                    "Heavy Metal",
                    "Marillion",
                    "Metal",
                    "Rock",
                ],
                ["guns-n-roses", "marillion"],
                "playlist",
            )
        ]
        artists = {
            "marillion": {
                "n": "Marillion",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Marillion")

        self.assertNotIn("Blues Rock", genres)
        self.assertNotIn("Death Metal", genres)
        self.assertNotIn("Heavy Metal", genres)
        self.assertNotIn("Metal", genres)

    def test_marillion_keeps_dedicated_genres_without_playlist_contamination(self):
        articles = [
            article(
                "Friday's Playlist: 2023 Concerts",
                [
                    "Blues Rock",
                    "Death Metal",
                    "Heavy Metal",
                    "Marillion",
                    "Metal",
                    "Rock",
                ],
                ["guns-n-roses", "marillion"],
                "playlist",
            ),
            article(
                "Marillion @ Le Trianon, Paris - November 13th, 2023",
                [
                    "Marillion",
                    "Prog",
                    "Prog Rock",
                    "Progressive Rock",
                    "Rock",
                ],
                ["marillion"],
                "concert_review",
            ),
        ]
        artists = {
            "marillion": {
                "n": "Marillion",
                "ar": [0, 1],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Marillion")

        self.assertIn("Progressive Rock", genres)
        self.assertIn("Rock", genres)
        self.assertNotIn("Blues Rock", genres)
        self.assertNotIn("Death Metal", genres)
        self.assertNotIn("Heavy Metal", genres)
        self.assertNotIn("Metal", genres)

    def test_artist_named_in_multi_artist_title_does_not_inherit_flat_genres(self):
        articles = [
            article(
                "Artist Alpha, Artist Beta and Artist Gamma announce joint tour",
                ["Jazz", "Death Metal", "Electronic"],
                ["artist-alpha", "artist-beta", "artist-gamma"],
                "news",
            )
        ]
        artists = {
            "artist-beta": {
                "n": "Artist Beta",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Artist Beta")

        self.assertNotIn("Jazz", genres)
        self.assertNotIn("Death Metal", genres)
        self.assertNotIn("Electronic", genres)

    def test_playlist_title_genre_requires_matching_genre_label(self):
        articles = [
            article(
                "Friday's Playlist: Rap and Hip Hop",
                ["Hip Hop", "Playlist", "Public Enemy"],
                ["public-enemy"],
                "playlist",
            )
        ]
        artists = {
            "public-enemy": {
                "n": "Public Enemy",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Public Enemy")

        self.assertNotIn("Hip-Hop", genres)

    def test_non_playlist_title_genre_does_not_apply_to_unnamed_artist(self):
        articles = [
            article(
                "Swedish Rock Invasion Hits Paris with Blues Pills",
                ["Rock", "Blues Pills", "Spiders"],
                ["blues-pills", "spiders"],
                "news",
            )
        ]
        artists = {
            "spiders": {
                "n": "Spiders",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Spiders")

        self.assertNotIn("Rock", genres)

    def test_historical_article_without_reverse_artist_association_can_use_labels(self):
        articles = [
            article(
                "Stanley Clarke @ l'Auditorium de la Seine Musicale",
                ["Jazz", "Jazz Fusion"],
                [],
                "concert_review",
            )
        ]
        artists = {
            "stanley-clarke": {
                "n": "Stanley Clarke",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)
        genres = self.genres_for(index, "Stanley Clarke")

        self.assertIn("Jazz Fusion", genres)
        self.assertIn("Jazz", genres)

    def test_new_canonical_genres_exist_and_inherit_correctly(self):
        from concert_calendar.genres import (
            canonicalize_genre_term,
            genre_parent_chain,
            load_genre_taxonomy,
        )

        taxonomy = load_genre_taxonomy()

        self.assertEqual(
            "Gypsy Jazz",
            canonicalize_genre_term("Gypsy Jazz", taxonomy),
        )
        self.assertEqual(
            "Gypsy Jazz",
            canonicalize_genre_term("Jazz Manouche", taxonomy),
        )
        self.assertEqual(
            "Gypsy Jazz",
            canonicalize_genre_term("Manouche Jazz", taxonomy),
        )
        self.assertIn(
            "Jazz",
            genre_parent_chain("Gypsy Jazz", taxonomy),
        )

        self.assertEqual(
            "New York Hardcore",
            canonicalize_genre_term("New York Hardcore", taxonomy),
        )
        self.assertEqual(
            "New York Hardcore",
            canonicalize_genre_term("NYHC", taxonomy),
        )

        nyhc_parents = genre_parent_chain(
            "New York Hardcore",
            taxonomy,
        )
        self.assertIn("Hardcore Punk", nyhc_parents)
        self.assertIn("Punk", nyhc_parents)


    def test_single_artist_review_accepts_canonical_alias_billing(self):
        artists = {
            "little-steven-van-zandt": {
                "n": '"Little" Steven Van Zandt',
                "al": ["Little Steven and The Disciples of Soul"],
                "ar": [0],
                "identity": {"genres": []},
            },
        }
        articles = [article(
            "Little Steven and The Disciples of Soul @ La Cigale",
            ["Garage Rock", "Soul"],
            ["little-steven-van-zandt"],
            "concert_review",
        )]
        index = self.build(artists, articles)
        self.assertIn("Garage Rock", self.genres_for(index, '"Little" Steven Van Zandt'))
        self.assertIn("Soul", self.genres_for(index, '"Little" Steven Van Zandt'))

    def test_alias_does_not_bypass_multi_artist_or_playlist_guard(self):
        artists = {
            "alias-example": {
                "n": "Canonical Example",
                "al": ["Alternate Billing"],
                "ar": [0, 1],
                "identity": {"genres": []},
            },
        }
        articles = [
            article("Alternate Billing @ Venue", ["Country"],
                    ["alias-example", "other-act"], "concert_review"),
            article("Alternate Billing playlist", ["Metal"],
                    ["alias-example"], "playlist"),
        ]
        index = self.build(artists, articles)
        self.assertNotIn("Country", self.genres_for(index, "Canonical Example"))
        self.assertNotIn("Metal", self.genres_for(index, "Canonical Example"))

    def test_genre_provenance_distinguishes_identity_and_article_labels(self):
        artist = "Provenance Example"
        artists = {"provenance-example": {
            "n": artist, "ar": [0], "identity": {"genres": ["Rock"]},
        }}
        articles = [article("Provenance Example @ Venue", ["Soul"],
                            ["provenance-example"], "concert_review")]
        evidence = self.build(artists, articles)["diagnostics"]["genreEvidence"][artist]
        self.assertEqual(["content_identity"], evidence["Rock"])
        self.assertEqual(["electric_eye_article"], evidence["Soul"])
        articles[0]["l"] = []
        evidence = self.build(artists, articles)["diagnostics"]["genreEvidence"][artist]
        self.assertNotIn("Soul", evidence)

    def test_relationship_genres_do_not_replace_exact_artist_evidence(self):
        artists = {"relationship-example": {
            "n": "Relationship Example", "ar": [], "identity": {},
        }}
        with tempfile.TemporaryDirectory() as tmp:
            mappings = Path(tmp) / "mappings.json"
            mappings.write_text(json.dumps({"artists": []}), encoding="utf-8")
            with (
                patch("concert_calendar.genre_index.resolve_musicbrainz_genres",
                      return_value={"relationship example": {
                          "genres": [], "musicbrainz_id": "test-id"}}),
                patch("concert_calendar.genre_index.musicbrainz_relationship_genres",
                      return_value={"genres": ["Metal"]}) as relationships,
                patch("concert_calendar.genre_index.wikidata_detailed_lookup",
                      return_value={"genres": ["Jazz"]}),
                patch("concert_calendar.genre_index.apple_detailed_lookup",
                      return_value={}),
            ):
                index = build_genre_index(mappings_path=mappings,
                                          content_index=make_content_index(artists, []))
            relationships.assert_not_called()
        self.assertEqual({"Jazz"}, self.genres_for(index, "Relationship Example"))

    def test_mapping_capitalization_uses_canonical_editorial_name(self):
        artists = {"mathieu-des-longchamps": {
            "n": "Mathieu des Longchamps", "ar": [0], "identity": {},
        }}
        articles = [article("Mathieu des Longchamps @ Venue",
                            ["Chanson Française"], ["mathieu-des-longchamps"],
                            "concert_review")]
        with tempfile.TemporaryDirectory() as tmp:
            mappings = Path(tmp) / "mappings.json"
            mappings.write_text(json.dumps({"artists": [{
                "artist": "MATHIEU DES LONGCHAMPS",
                "genre": "Chanson Française / Variétés",
            }]}), encoding="utf-8")
            with patch("concert_calendar.genre_index.resolve_musicbrainz_genres",
                       return_value={}):
                index = build_genre_index(mappings_path=mappings,
                                          content_index=make_content_index(artists, articles))
        self.assertIn("Chanson Française", self.genres_for(index, "Mathieu des Longchamps"))
        self.assertFalse(self.genres_for(index, "MATHIEU DES LONGCHAMPS"))

    def test_review_crosswalk_separates_direct_and_parent_genres(self):
        artists = {"crosswalk-example": {
            "n": "Crosswalk Example", "ar": [0], "identity": {},
        }}
        articles = [article("Crosswalk Example @ Venue", ["Death Metal"],
                            ["crosswalk-example"], "concert_review")]
        row = self.build(artists, articles)["reviewGenres"]["crosswalk-example"]
        self.assertIn("Death Metal", row["direct"])
        self.assertNotIn("Metal", row["direct"])
        self.assertIn("Metal", row["filter"])

    def test_review_article_labels_do_not_depend_on_artist_genre_membership(self):
        artists = {
            "collaboration-a": {"n": "Collaboration A", "ar": [0], "identity": {}},
            "collaboration-b": {"n": "Collaboration B", "ar": [0], "identity": {}},
            "jungle": {"n": "Jungle", "ar": [3], "identity": {}},
        }
        articles = [
            article("Different Billing @ Venue", ["Trip-Hop", "Rock"],
                    ["collaboration-a", "collaboration-b"], "concert_review"),
            article("Unmatched Artist @ Venue", ["Riot Grrrl", "Concerts", "Unknown"],
                    [], "concert_review"),
            article("Playlist", ["Metal"], [], "playlist"),
            article("Jungle @ Venue", ["Jungle", "Funk"], ["jungle"],
                    "concert_review"),
        ]
        for i, row in enumerate(articles):
            row["u"] = f"http://electriceyerock.com/2026/01/review-{i}.html?m=1"
        index = self.build(artists, articles)
        review = index["reviewArticleGenres"]
        base = "https://www.electriceyerock.com/2026/01/review-"
        self.assertEqual(["Rock", "Trip Hop"], review[base + "0.html"]["direct"])
        self.assertIn("Electronic", review[base + "0.html"]["filter"])
        self.assertEqual(["Riot Grrrl"], review[base + "1.html"]["direct"])
        self.assertIn("Punk", review[base + "1.html"]["filter"])
        self.assertNotIn(base + "2.html", review)
        self.assertEqual(["Funk"], review[base + "3.html"]["direct"])
        for name in ("Collaboration A", "Collaboration B"):
            self.assertNotIn("Trip Hop", self.genres_for(index, name))

    def test_archive_review_genres_use_confirmed_membership_not_artist_identity(self):
        rows = [
            ("Hellfest Open Air Festival 2026", ["Heavy Metal", "Metal", "Sludge Metal"], "other", True),
            ("Solace @ La Maroquinerie, Paris.- May 7th, 2026", ["Hard Rock", "Metal", "Rock", "Stoner Rock"], "other", True),
            ("Steve Earle & the Dukes @ Trabendo, Paris July 2nd, 2018", ["Alt-Country", "Americana", "Country", "Outlaw Country", "Rock"], "other", True),
            ("Chicago Blues Festival Tour @ New Morning", ["Blues"], "concert_review", False),
            ("Unlisted other article", ["Metal"], "other", False),
            ("Album Review: Example", ["Metal"], "album_review", True),
            ("Comic-Con", ["Photography", "Reviews"], "other", True),
        ]
        articles = []
        for i, (title, labels, kind, archived) in enumerate(rows):
            item = article(title, labels, [], kind)
            item["u"] = f"https://www.electriceyerock.com/2026/06/archive-{i}.html"
            if archived:
                item["reviewArchive"] = True
            articles.append(item)
        review = self.build({}, articles)["reviewArticleGenres"]
        for i, expected in enumerate([
            {"Metal", "Heavy Metal", "Sludge Metal"},
            {"Metal", "Hard Rock", "Rock", "Stoner Rock"},
            {"Country", "Americana", "Alt-Country", "Outlaw Country", "Rock"},
            {"Blues"},
        ]):
            self.assertEqual(expected, set(review[articles[i]["u"]]["direct"]))
        for i in (4, 5, 6):
            self.assertNotIn(articles[i]["u"], review)

    def test_phrase_matching_uses_token_boundaries(self):
        self.assertTrue(
            normalized_phrase_in_text(
                "Ash",
                "Ash @ Le Trabendo, Paris",
            )
        )
        self.assertFalse(
            normalized_phrase_in_text(
                "Ash",
                "Nashville Rock Night",
            )
        )

    def test_artist_name_token_does_not_create_genre_assignment(self):
        articles = [
            article(
                "Spite House @ La Maroquinerie, Paris",
                ["Concert Review", "House", "Spite House"],
                ["spite-house"],
                "concert_review",
            )
        ]
        artists = {
            "spite-house": {
                "n": "Spite House",
                "ar": [0],
                "identity": {"genres": []},
            }
        }

        index = self.build(artists, articles)

        self.assertTrue(
            genre_term_is_artist_name_fragment("House", "Spite House")
        )
        self.assertNotIn("House", self.genres_for(index, "Spite House"))

    def test_public_genre_visibility_uses_one_qualifying_artist_and_ancestors(self):
        records = [
            {"name": "Rock", "parent": None, "artists": []},
            {"name": "Niche", "parent": "Rock", "artists": ["Article Solo"]},
            {"name": "Calendar Singleton", "parent": None, "artists": ["Calendar Solo"]},
            {"name": "Empty", "parent": None, "artists": []},
        ]

        visible = public_genre_names(
            records,
            visible_artists={"Calendar Solo"},
            article_backed_artists={"Article Solo"},
        )

        self.assertIn("Niche", visible)
        self.assertIn("Rock", visible)
        self.assertIn("Calendar Singleton", visible)
        self.assertNotIn("Empty", visible)

        reappeared = public_genre_names(
            [
                *records[:3],
                {"name": "Empty", "parent": None, "artists": ["Future Artist"]},
            ],
            visible_artists={"Calendar Solo", "Future Artist"},
            article_backed_artists={"Article Solo"},
        )
        self.assertIn("Empty", reappeared)

    def test_reviewed_exclusions_and_musicbrainz_low_score_filter(self):
        articles = [
            article("Prince announces a show", [], ["prince"], "news"),
            article("Elton John announces a show", [], ["elton-john"], "news"),
            article("Keefus Ciancia announces a show", [], ["keefus-ciancia"], "news"),
        ]
        artists = {
            "prince": {"n": "Prince", "ar": [0], "identity": {"genres": []}},
            "elton-john": {"n": "Elton John", "ar": [1], "identity": {"genres": []}},
            "keefus-ciancia": {"n": "Keefus Ciancia", "ar": [2], "identity": {"genres": []}},
        }

        with tempfile.TemporaryDirectory() as tmp:
            mappings = Path(tmp) / "genre_mappings.json"
            mappings.write_text(json.dumps({"artists": []}), encoding="utf-8")
            musicbrainz = {
                "prince": {
                    "genres": ["Funk", "Deep House", "House", "Trap"],
                    "scores": {"Funk": 22, "Deep House": 1, "House": 1, "Trap": 1},
                },
                "elton john": {
                    "genres": ["Pop", "House"],
                    "scores": {"Pop": 19, "House": 1},
                },
                "keefus ciancia": {"genres": [], "scores": {}, "musicbrainz_id": "keefus"},
            }
            with (
                patch("concert_calendar.genre_index.resolve_musicbrainz_genres", return_value=musicbrainz),
                patch("concert_calendar.genre_index.musicbrainz_relationship_genres", return_value={"genres": ["P-Funk"]}),
                patch("concert_calendar.genre_index.wikidata_detailed_lookup", return_value={}),
                patch("concert_calendar.genre_index.apple_detailed_lookup", return_value={}),
            ):
                index = build_genre_index(
                    mappings_path=mappings,
                    content_index=make_content_index(artists, articles),
                )

        self.assertEqual({"Funk"}, self.genres_for(index, "Prince"))
        self.assertEqual({"Pop"}, self.genres_for(index, "Elton John"))
        self.assertNotIn("P-Funk", self.genres_for(index, "Keefus Ciancia"))

    def test_kreator_album_title_labels_do_not_contaminate_concert_review_genres(self):
        artists = {
            "kreator": {"n": "Kreator", "ar": [0, 1, 2], "identity": {}},
            "songhoy-blues": {"n": "Songhoy Blues", "ar": [3], "identity": {}},
        }
        live_labels = ["Concerts", "Heavy Metal", "Kreator", "Metal", "Thrash Metal"]
        articles = [
            article("Kreator @ Le Zénith, Paris - March 24th, 2026",
                    live_labels, ["kreator"], "concert_review"),
            article("Album Review: Kreator - Krushers Of The World",
                    ["Albums", "Death Metal", "Grindcore", "Heavy Metal", "Kreator",
                     "Krushers Of The World", "Metal", "Thrash Metal", "World"],
                    ["kreator"], "album_review"),
            article("Kreator @ L'Olympia, Paris - February 27th, 2023",
                    live_labels, ["kreator"], "concert_review"),
            article("Songhoy Blues @ La Marbrerie, Montreuil",
                    ["World"], ["songhoy-blues"], "concert_review"),
        ]
        for i, row in enumerate(articles):
            row["u"] = f"https://www.electriceyerock.com/2026/03/review-{i}.html"
        index = self.build(artists, articles)
        self.assertEqual({"Heavy Metal", "Metal", "Thrash Metal"},
                         self.genres_for(index, "Kreator"))
        row = index["reviewGenres"]["kreator"]
        self.assertEqual({"Heavy Metal", "Metal", "Thrash Metal"}, set(row["filter"]))
        for i in (0, 2):
            genres = index["reviewArticleGenres"][articles[i]["u"]]
            self.assertEqual({"Heavy Metal", "Metal", "Thrash Metal"}, set(genres["filter"]))
        self.assertIn("World", index["reviewGenres"]["songhoy-blues"]["filter"])

    def test_genre_outlier_audit_flags_without_deleting(self):
        artist = "Wide Spectrum"
        direct = [
            "Rock", "Pop", "Jazz", "Electronic", "Country",
            "Punk", "Funk", "Metal",
        ]
        artists = {
            "wide-spectrum": {
                "n": artist,
                "ar": [],
                "identity": {"genres": direct},
            }
        }

        index = self.build(artists, [])
        reasons = {
            row["reason"]
            for row in index["diagnostics"]["genreOutliers"]
            if row["artist"] == artist
        }

        self.assertIn("high_direct_genre_count", reasons)
        self.assertTrue(self.genres_for(index, artist))


if __name__ == "__main__":
    unittest.main()
