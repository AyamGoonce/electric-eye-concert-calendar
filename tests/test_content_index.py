import tempfile
import unittest
import json
from pathlib import Path

import concert_calendar.content_index as content_index
from concert_calendar.content_index import build_index, classify_article, enrich_events, write_assets
from concert_calendar.models import ConcertEvent


def entry(title, labels, date="2026-01-01", image=None):
    value = {
        "id": {"$t": "tag:blogger.com,1999:blog-1.post-123456"},
        "title": {"$t": title},
        "published": {"$t": f"{date}T12:00:00+01:00"},
        "category": [{"term": label} for label in labels],
        "link": [{
            "rel": "alternate", "type": "text/html",
            "href": "https://www.electriceyerock.com/post-" + date,
        }],
    }
    if image:
        value["media$thumbnail"] = {"url": image}
    return value


class ContentIndexTests(unittest.TestCase):
    def test_event_dates_are_distinct_from_publication_dates(self):
        fixtures = [
            entry("Example Band @ Bataclan, Paris - December 14th, 2026",
                  ["Concert Review", "Example Band"], "2026-12-15"),
            entry("An announcement for December 14th, 2026",
                  ["News", "Example Band"], "2026-12-01"),
            entry("Example Band @ Bataclan, Paris", ["Concert Review"], "2026-12-20"),
            entry("French Band @ Bataclan, Paris - 20 mai 2017",
                  ["Concert Review", "French Band"], "2017-05-21"),
            entry("Example Other @ Bataclan, Paris - September 3rd, 2019",
                  [], "2019-09-04"),
        ]
        rows = build_index(fixtures)["articles"]
        self.assertEqual(["2026-12-14", "2026-12-01", "2026-12-20", "2017-05-20", "2019-09-03"],
                         [row["d"] for row in rows])
        self.assertEqual(["2026-12-15", "2026-12-01", "2026-12-20", "2017-05-21", "2019-09-04"],
                         [row["pd"] for row in rows])
        self.assertEqual("2026-12-14", rows[0]["ed"])
        self.assertNotIn("ed", rows[1])
        self.assertIsNone(rows[2]["ed"])

    def test_date_parser_handles_house_title_variants_and_rejects_ambiguity(self):
        from concert_calendar.article_dates import concert_date_from_title
        cases = {
            "Prince @ Le Zénith, Paris - June 6th, 2014 (2nd Show)": "2014-06-06",
            "Trust @ L'Olympia, Paris - October, 19th 2022": "2022-10-19",
            "Ange @ le Trianon, Paris - 31 janvier 2020": "2020-01-31",
            "Renaud @ Le Zénith, Paris - 20 mai 2017": "2017-05-20",
            "Band – 1er août 2026": "2026-08-01",
            "Staples Jr. Singers @ La Maroquinerie, Paris - January 30th, 2023": "2023-01-30",
            "Duff McKagan @ Trabendo, Paris - September 3rd, 2019": "2019-09-03",
            "The Fleshtones @ Divan du Monde, Paris - December 8, 2014": "2014-12-08",
            "Band @ Hall - February 30th, 2026": None,
            "Band @ Hall - Devember 19th, 2026": None,
            "Band @ Hall - June 20th, 2026 and June 21st, 2026": None,
            "Band @ Hall - 2026": None,
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(expected, concert_date_from_title(title))

    def test_missing_review_label_recovers_from_independent_editorial_label(self):
        review = entry("Example Gnome @ Bataclan, Paris - December 14th, 2026",
                       ["Concert Review", "Bataclan", "Stoner Metal"], "2026-12-14")
        news = entry("Another Band Announces Tour",
                     ["News", "Another Band", "Example Gnome"], "2026-09-13")
        index = build_index([review, news])
        self.assertEqual(["example-gnome"], index["articles"][0]["a"])
        self.assertEqual([0], index["artists"]["example-gnome"]["da"])
        self.assertNotIn("example-gnome", index["articles"][1]["a"])
        self.assertEqual(1, index["diagnostics"]["missingReviewArtistLabels"]["recovered"])

    def test_missing_review_label_recovers_existing_exact_artist(self):
        news = entry("Example Trio Releases New Album", ["News", "Example Trio"])
        review = entry("Example Trio @ Bataclan, Paris - December 14th, 2026",
                       ["Concert Review"], "2026-12-14")
        index = build_index([news, review])
        self.assertEqual(["example-trio"], index["articles"][1]["a"])
        self.assertEqual([0, 1], index["artists"]["example-trio"]["da"])

    def test_missing_review_label_requires_independent_non_playlist_evidence(self):
        review = entry("Unverified Quartet @ Bataclan, Paris - December 14th, 2026",
                       ["Concert Review"], "2026-12-14")
        playlist = entry("Friday's Playlist: Example", ["Playlist", "Unverified Quartet"])
        index = build_index([review, playlist])
        self.assertNotIn("unverified-quartet", index["artists"])
        self.assertEqual([], index["articles"][0]["a"])
        self.assertEqual(1, index["diagnostics"]["missingReviewArtistLabels"]["unresolved"])

    def test_missing_review_label_does_not_create_composite_or_genre_identity(self):
        for subject in ("Example One + Example Two", "Doom Metal"):
            with self.subTest(subject=subject):
                review = entry(f"{subject} @ Bataclan, Paris - December 14th, 2026",
                               ["Concert Review"], "2026-12-14")
                news = entry("Another Band Announces Tour", ["News", subject])
                index = build_index([review, news])
                self.assertNotIn(content_index.slugify(subject), index["artists"])
                self.assertEqual([], index["articles"][0]["a"])

    def test_playlist_metadata_never_creates_artist_identity(self):
        for title, section in [
            ("Friday's Playlist: Cubist Blues", "Playlists"),
            ("Thursday's Playlist: Psycho Killer", "News"),
            ("Friday'sMonday's Playlist: Canterbury", "Apple Music"),
            ("Friday’s Playlists: Cabaret releases", "Playlist"),
        ]:
            with self.subTest(title=title):
                labels = [section, "Cubist Blues", "Psycho Killer", "Canterbury", "Cabaret"]
                item = entry(title, labels)
                item["summary"] = {"$t": " ".join(labels)}
                self.assertEqual("playlist", classify_article(title, labels))
                self.assertEqual({}, content_index.seed_artist_labels([item]))
                index = build_index([item])
                self.assertEqual([], index["articles"][0]["a"])
                self.assertEqual(labels, index["articles"][0]["l"])

    def test_playlist_can_associate_independently_established_and_reviewed_artists(self):
        review = entry("Example Band @ Bataclan, Paris - January 1st, 2026",
                       ["Concert Review", "Example Band"])
        playlist = entry("Friday's Playlist: Cubist Blues",
                         ["Playlists", "Cubist Blues", "Example Band", "Phil Spalding"],
                         "2026-01-02")
        index = build_index([review, playlist])
        self.assertIn("example-band", index["artists"])
        self.assertIn("phil-spalding", index["artists"])
        self.assertNotIn("cubist-blues", index["artists"])
        self.assertEqual({"example-band", "phil-spalding"}, set(index["articles"][1]["a"]))
        self.assertEqual([0], index["artists"]["example-band"]["da"])

    def test_genre_taxonomy_does_not_seed_artists(self):
        labels = ["Doom Metal", "Experimental", "Outlaw Country",
                  "Hip Hop", "alternative country", "P-Funk"]
        article = entry("Friday's Playlist: " + " / ".join(labels),
                        ["Friday's Playlist", *labels])
        article["summary"] = {"$t": " ".join(labels)}
        index = build_index([article])
        for label in labels:
            self.assertNotIn(content_index.slugify(label), index["artists"])
        self.assertEqual([], index["articles"][0]["a"])
        self.assertEqual(labels, index["articles"][0]["l"][1:])

    def test_genre_cannot_seed_from_structured_review_or_exact_title(self):
        article = entry("Doom Metal @ Bataclan, Paris - January 1st, 2026",
                        ["Concert Review", "Doom Metal"])
        index = build_index([article], concert_review_associations={
            article["link"][0]["href"]: ["Doom Metal", "Experimental"],
        })
        self.assertNotIn("doom-metal", index["artists"])
        self.assertNotIn("experimental", index["artists"])

    def test_reviewed_p_funk_artist_homonym_survives(self):
        article = entry("P-Funk @ Bataclan, Paris - January 1st, 2026",
                        ["Concert Review", "P-Funk"])
        index = build_index([article])
        self.assertIn("p-funk", index["artists"])
        self.assertIn("Parliament Funkadelic", index["artists"]["p-funk"]["al"])

    def test_artist_name_not_genre_alias(self):
        from concert_calendar.genres import canonicalize_genre_term
        self.assertIsNone(canonicalize_genre_term("Parliament-Funkadelic"))
        self.assertEqual("P-Funk", canonicalize_genre_term("P Funk"))

    def test_revisit_collaboration_seeds_both_labeled_artists(self):
        article = entry(
            "Keb' Mo' and Pynk Beard Revisit Bring It On Home",
            ["News", "Keb' Mo'", "Pynk Beard"],
        )
        seeds = content_index.seed_artist_labels([article])
        self.assertIn("Keb' Mo'", seeds)
        self.assertIn("Pynk Beard", seeds)
        index = build_index([article], generated_at="2026-11-06T00:00:00Z")
        self.assertIn("keb-mo", index["artists"])
        self.assertIn("pynk-beard", index["artists"])

    @staticmethod
    def reviewed_entry(title, labels, url, post_id, date="2026-01-01"):
        item = entry(title, labels, date)
        item["id"]["$t"] = f"tag:blogger.com,1999:blog-1.post-{post_id}"
        item["link"][0]["href"] = url
        return item

    def test_stevie_wonder_to_celebrate_headline_seeds_artist(self):
        index = build_index([
            entry(
                "Stevie Wonder to celebrate half a century of Songs In The Key Of Life in Paris next month!",
                ["News", "Paris", "Soul", "Songs In The Key Of Life", "Stevie Wonder"],
            ),
        ], generated_at="2026-10-12T00:00:00Z")

        self.assertIn("stevie-wonder", index["artists"])
        self.assertEqual(["stevie-wonder"], index["articles"][0]["a"])
        self.assertNotIn("songs-in-the-key-of-life", index["artists"])
        self.assertNotIn("paris", index["artists"])

    def test_geographic_label_is_structural_without_hiding_real_artists(self):
        index = build_index([
            entry(
                "Gyasi back in Paris next month!",
                ["Concert", "Gyasi", "Paris", "Rock"],
                "2026-01-01",
            ),
            entry(
                "Obituary @ Bataclan, Paris - January 1st, 2026",
                ["Concert Review", "Obituary", "Paris"],
                "2026-01-02",
            ),
        ], generated_at="2026-01-03T00:00:00Z")

        self.assertIn("gyasi", index["artists"])
        self.assertNotIn("paris", index["artists"])
        self.assertEqual(["gyasi"], index["articles"][0]["a"])
        self.assertIn("obituary", index["artists"])
        self.assertEqual(["obituary"], index["articles"][1]["a"])

        with tempfile.TemporaryDirectory() as directory:
            content_index.write_artist_exports(directory, index)
            registry = json.loads(
                Path(directory, "artist-index.json").read_text(encoding="utf-8")
            )
        self.assertIn("paris", registry["structuralLabels"])
        self.assertNotIn("Paris", [artist["canonicalName"] for artist in registry["artists"]])

    def test_editorial_prefix_labels_never_seed_pseudo_artists(self):
        index = build_index([
            entry(
                "Album Review: Alter Bridge - Alter Bridge",
                ["Album Review", "Alter Bridge"],
                "2026-01-01",
            ),
            entry(
                "Album Review: Kreator - Krushers Of The World",
                ["Album Review", "Kreator"],
                "2026-01-02",
            ),
            entry(
                "Album Review - The Hellacopters - Overdriver",
                ["Album Review", "The Hellacopters"],
                "2026-01-03",
            ),
            entry(
                "Concert Review: Example Artist live in Paris",
                ["Concert Review", "Example Artist"],
                "2026-01-04",
            ),
        ], generated_at="2026-01-05T00:00:00Z")

        self.assertNotIn("album-review", index["artists"])
        self.assertNotIn("concert-review", index["artists"])
        self.assertEqual(["alter-bridge"], index["articles"][0]["a"])
        self.assertEqual(["kreator"], index["articles"][1]["a"])
        self.assertEqual(["the-hellacopters"], index["articles"][2]["a"])

    def test_obituary_category_does_not_create_band_match_without_title_evidence(self):
        index = build_index([
            entry(
                "Obituary @ Bataclan, Paris - January 1st, 2026",
                ["Concert Review", "Obituary"],
                "2026-01-01",
            ),
            entry(
                "Frank Beard, ZZ Top drummer, dies aged 76",
                ["News", "Obituary", "Frank Beard", "ZZ Top"],
                "2026-01-02",
            ),
        ], generated_at="2026-01-03T00:00:00Z")

        self.assertIn("obituary", index["artists"])
        self.assertEqual([0], index["artists"]["obituary"]["ar"])
        self.assertIn("obituary", index["articles"][0]["a"])
        self.assertNotIn("obituary", index["articles"][1]["a"])

        beat = build_index([
            entry("BEAT @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "BEAT"]),
        ], generated_at="2026-01-03T00:00:00Z")
        self.assertIn("beat", beat["artists"])
        self.assertIn("beat", beat["articles"][0]["a"])

    def test_titled_subjects_do_not_inherit_billmates_or_members(self):
        index = build_index([
            entry("Garbage @ Le Zénith, Paris - May 25th, 2026", ["Concert Review", "Garbage", "Skunk Anansie"], "2026-01-01"),
            entry("Skunk Anansie @ Le Zénith, Paris - May 25th, 2026", ["Concert Review", "Garbage", "Skunk Anansie"], "2026-01-02"),
            entry("Garbage and Skunk Anansie in Paris in May", ["Concert", "Garbage", "Skunk Anansie"], "2026-01-03"),
            entry("A Conversation with Drink The Sea - Video Interview (video)", ["Interview", "Drink The Sea", "Alain Johannes", "Loading Data"], "2026-01-04"),
            entry("Loading Data @ Point Éphémère, Paris - December 18, 2014", ["Concert Review", "Loading Data"], "2026-01-05"),
            entry("Hollywood Vampires return to Paris", ["Hollywood Vampires", "Alice Cooper", "Joe Perry", "Johnny Depp"], "2026-01-06"),
        ], generated_at="2026-01-07T00:00:00Z")

        self.assertEqual(["garbage"], index["articles"][0]["a"])
        self.assertEqual(["skunk-anansie"], index["articles"][1]["a"])
        self.assertEqual({"garbage", "skunk-anansie"}, set(index["articles"][2]["a"]))
        self.assertEqual(["drink-the-sea"], index["articles"][3]["a"])
        self.assertEqual(["loading-data"], index["articles"][4]["a"])
        self.assertEqual(["the-hollywood-vampires"], index["articles"][5]["a"])

    def test_reviewed_single_article_artists_keep_cross_article_shortcuts(self):
        fixtures = []
        reviewed = [
            ("The Ladyboys", "the-ladyboys", "8467572246638059202",
             "the-ladyboys-la-dame-de-canton-paris.html", "1849854224"),
            ("Ferals", "ferals", "5560118024484060769",
             "ferals-la-dame-de-canton-paris-devember.html", "1891424682"),
            ("Dendana", "dendana", "8423756175365702035",
             "dendana-babour-sauvage-paris-december.html", "1535861417"),
        ]
        for name, slug, post_id, path, apple_id in reviewed:
            item = entry(name + " @ Paris, December 19th, 2026",
                         ["Concert Review", name], "2026-12-19")
            item["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-" + post_id
            item["link"][0]["href"] = "https://www.electriceyerock.com/2026/12/" + path
            fixtures.append(item)
        control = entry("Example Band @ Paris, December 19th, 2026",
                        ["Concert Review", "Example Band"], "2026-12-19")
        control["link"][0]["href"] = "https://www.electriceyerock.com/2026/12/example-band.html"
        fixtures.append(control)
        index = build_index(fixtures)
        for i, (name, slug, post_id, path, apple_id) in enumerate(reviewed):
            self.assertIn(slug, index["articles"][i]["a"])
            self.assertEqual([i], index["artists"][slug]["da"])
            self.assertEqual(apple_id, index["artists"][slug]["identity"]["appleArtistId"])
        self.assertIn("hicham", index["articles"][2]["a"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            payload = json.loads(compact.split("Object.freeze(", 1)[1].split(");", 1)[0])
            for i, (name, slug, _, _, _) in enumerate(reviewed):
                self.assertEqual(slug, payload["terms"][name])
                self.assertEqual(fixtures[i]["link"][0]["href"],
                                 payload["directArticleUrls"][slug])
            self.assertEqual(control["link"][0]["href"],
                             payload["directArticleUrls"]["example-band"])

    def test_pestilence_news_co_subject_and_scoped_autolinking(self):
        path = "/2026/08/shred-fest-with-obscura-and-pestilence.html"
        news = entry("Shred Fest with Obscura and Pestilence - A Valentine's Day Massacre at Petit Bain",
                     ["News", "Concert", "Obscura", "Pestilence", "Death Metal",
                      "Cryptic Shift", "DVRK", "Thus", "Petit Bain", "Shred Fest"],
                     "2026-08-01")
        review = entry("Obscura @ Hellfest, Clisson - June 20th, 2026",
                       ["Concert Review", "Obscura"], "2026-06-20")
        unrelated = entry("Another Band talks about pestilence", ["News", "Another Band"])
        news["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-255474317135654546"
        news["link"][0]["href"] = "https://www.electriceyerock.com" + path
        review["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-752717331627828553"
        review["link"][0]["href"] = "https://www.electriceyerock.com/2026/06/obscura-hellfest-clisson-june-20th-2026.html"
        index = build_index([news, review, unrelated])
        self.assertIn("obscura", index["articles"][0]["a"])
        self.assertIn("pestilence", index["articles"][0]["a"])
        self.assertEqual([0, 1], index["artists"]["obscura"]["ar"])
        self.assertEqual([0], index["artists"]["pestilence"]["da"])
        identity = index["artists"]["pestilence"]["identity"]
        self.assertEqual("89643611", identity["appleArtistId"])
        self.assertIn("Death Metal", identity["genres"])
        self.assertNotIn("pestilence", index["articles"][2]["a"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            payload = json.loads(compact.split("Object.freeze(", 1)[1].split(");", 1)[0])
            self.assertEqual("pestilence", payload["terms"]["Pestilence"])
            self.assertIn("pestilence", payload["proseAutolinkExclusions"])
            self.assertEqual(["pestilence"], payload["proseAutolinkArticleAllowlist"][path])
            self.assertEqual(news["link"][0]["href"], payload["directArticleUrls"]["pestilence"])

    def test_sugar_identity_and_article_scoped_autolinking(self):
        review = entry("Sugar @ Élysée-Montmartre, Paris - June 13th, 2026",
                       ["Concert Review", "Sugar", "Bob Mould"], "2026-06-13")
        news = entry("Bob Mould and Sugar expand reunion tour: Paris date announced!",
                     ["News", "Sugar", "Bob Mould"], "2026-01-22")
        unrelated = entry("Another Band releases Sugar", ["News", "Another Band"])
        paths = [
            "/2026/06/sugar-elysee-montmartre-paris-june-13th.html",
            "/2026/01/bob-mould-and-sugar-expand-reunion-tour.html",
        ]
        for item, post_id, path in zip((review, news),
                                       ("1341413658388034014", "6465381608625299887"),
                                       paths):
            item["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-" + post_id
            item["link"][0]["href"] = "https://www.electriceyerock.com" + path
        index = build_index([review, news, unrelated])
        sugar = index["artists"]["sugar"]
        self.assertEqual([0, 1], sugar["ar"])
        self.assertEqual([0, 1], sugar["da"])
        self.assertEqual("530175867", sugar["identity"]["appleArtistId"])
        self.assertEqual("ambiguous", sugar["identity"]["ambiguityClass"])
        self.assertEqual("https://sugarcopperblue.com/", sugar["os"])
        self.assertNotIn("sugar", index["articles"][2]["a"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            payload = json.loads(compact.split("Object.freeze(", 1)[1].split(");", 1)[0])
            self.assertIn("sugar", payload["proseAutolinkExclusions"])
            self.assertEqual({path: ["sugar"] for path in paths},
                             payload["proseAutolinkArticleAllowlist"])

    def test_dendana_review_guest_credits_are_searchable_not_primary(self):
        article = entry(
            "Dendana @ Babour Sauvage, Paris - December 27th, 2026",
            ["Concert Review", "Dendana", "Lilya", "Ryadh", "Hicham",
             "Sandra Hamaidi", "Hafid Djemaï", "Babour Sauvage", "Gnawa"],
            "2026-12-27", image="https://example.com/dendana.jpg",
        )
        article["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-8423756175365702035"
        article["link"][0]["href"] = (
            "https://www.electriceyerock.com/2026/12/dendana-babour-sauvage-paris-december.html"
        )
        results = build_index([article])
        guests = ["lilya", "ryadh", "hicham", "sandra-hamaidi"]
        self.assertNotIn("hafid-djemai", results["artists"])
        self.assertEqual(["dendana", *guests], results["articles"][0]["a"])
        self.assertEqual([0], results["artists"]["dendana"]["da"])
        self.assertIn("World", results["artists"]["dendana"]["identity"]["genres"])
        for slug in guests:
            with self.subTest(slug=slug):
                artist = results["artists"][slug]
                self.assertEqual([0], artist["ar"])
                self.assertEqual([], artist["da"])
                self.assertEqual([], artist["identity"]["reviewedArticleIds"])
                self.assertNotIn("crh", artist)
                self.assertFalse(artist["identity"]["hideFromArtistIndex"])
        for slug, aid in {"dendana": "1535861417", "lilya": "1808201361", "ryadh": "1097913773", "hicham": "1585357533"}.items():
            self.assertEqual(aid, results["artists"][slug]["identity"]["appleArtistId"])
        self.assertNotIn("riyadh", results["artists"])
        self.assertNotIn("hichem-takaoute", results["artists"])
        self.assertEqual("Sandra Hamaïdi", results["artists"]["sandra-hamaidi"]["n"])
        self.assertEqual("sandra-hamaidi", results["lookup"]["sandra hamaidi"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, results)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            self.assertIn('"proseAutolinkArticleAllowlist":{"/2026/12/dendana-babour-sauvage-paris-december.html":["hicham"]}', compact)
            self.assertIn('"proseAutolinkExclusions":["hicham"]', compact)
        # Another article with those labels cannot automatically inherit guests.
        article["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-123456"
        unrelated = build_index([article])
        self.assertEqual(["dendana"], unrelated["articles"][0]["a"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, unrelated)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            self.assertIn('"proseAutolinkArticleAllowlist":{}', compact)

    def test_owner_consolidated_artist_identities(self):
        rows = [
            entry("Jason Isbell @ Paris", ["Concert Review", "Jason Isbell"], "2025-01-01"),
            entry("Jason Isbell and the 400 Unit @ Paris", ["Concert Review", "Jason Isbell and the 400 Unit"], "2025-01-02"),
            entry("Kid Congo @ Paris", ["Concert Review", "Kid Congo"], "2025-01-03"),
            entry("Kid Congo & the Pink Monkey Birds @ Paris", ["Concert Review", "Pink Monkey Birds", "Kid Congo"], "2025-01-04"),
        ]
        for i, row in enumerate(rows):
            row["id"]["$t"] += str(i)
        data = build_index(rows)
        self.assertEqual({"jason-isbell", "kid-congo"}, set(data["artists"]))
        self.assertEqual([0,1], data["artists"]["jason-isbell"]["ar"])
        self.assertEqual([2,3], data["artists"]["kid-congo"]["ar"])
        self.assertEqual("jason-isbell", data["lookup"]["jason isbell and the 400 unit"])
        self.assertEqual("kid-congo", data["lookup"]["pink monkey birds"])

    def test_schema_two_identity_record_and_human_exports(self):
        index = build_index([
            entry("BEAT @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "BEAT"]),
        ], generated_at="2026-01-01T00:00:00Z")
        identity = index["artists"]["beat"]["identity"]
        self.assertEqual(2, index["schema"])
        self.assertEqual("BEAT", identity["canonicalName"])
        self.assertEqual("common_word", identity["ambiguityClass"])
        self.assertIn("Tony Levin", identity["members"])
        self.assertEqual(["123456"], identity["articleIds"])

        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            json_export = Path(directory, "artist-index.json").read_text()
            csv_export = Path(directory, "artist-index.csv").read_text()
            associations = Path(directory, "artist-article-associations.csv").read_text()
        self.assertIn('"canonicalName": "BEAT"', json_export)
        self.assertIn('"structuralLabels": [', json_export)
        self.assertIn('"obituary"', json_export)
        self.assertIn("canonicalName,slug,aliases", csv_export)
        self.assertIn("beat,BEAT,123456", associations)

    def test_prose_direct_links_only_for_sole_verified_main_domain_articles(self):
        def row(name, day):
            value = entry(f"{name} @ Bataclan, Paris - January {day}th, 2026",
                          ["Concert Review", name], f"2026-01-{day:02d}")
            value["link"][0]["href"] = f"https://www.electriceyerock.com/2026/01/{name.lower()}-{day}.html"
            return value

        index = build_index([
            row("Korn", 11), row("Architects", 12), row("Architects", 13),
            row("Maggie Lindemann", 14), row("Tori Amos", 15),
        ])
        # A reviewed guest might have just one associated article but is not
        # its direct subject. An untrusted URL should also retain archive routing.
        index["artists"]["maggie-lindemann"]["da"] = []
        foreign = index["artists"]["tori-amos"]["ar"][0]
        index["articles"][foreign]["u"] = "https://example.org/2026/01/tori.html"
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
            payload = json.loads(compact.split("Object.freeze(", 1)[1].split(");", 1)[0])
        self.assertEqual({"korn": "https://www.electriceyerock.com/2026/01/korn-11.html"},
                         payload["directArticleUrls"])
        self.assertEqual("architects", payload["terms"]["Architects"])
        self.assertEqual("maggie-lindemann", payload["terms"]["Maggie Lindemann"])

    def test_write_assets_includes_relationship_nodes_in_full_payload(self):
        original = content_index.load_artist_identity_overrides
        content_index.load_artist_identity_overrides = lambda: {
            "aliases": {},
            "artists": {
                "The Smiths": {
                    "members": ["Morrissey"],
                },
            },
            "articleOverrides": {},
        }
        try:
            index = build_index(
                [],
                generated_at="2026-01-01T00:00:00Z",
            )
        finally:
            content_index.load_artist_identity_overrides = original

        with tempfile.TemporaryDirectory() as directory:
            result = write_assets(directory, index)
            asset = Path(directory, result["filename"]).read_text(
                encoding="utf-8"
            )

        self.assertIn('"relationshipNodes"', asset)
        self.assertIn('"the-smiths"', asset)
        self.assertIn('"Morrissey"', asset)

    def test_cached_concert_review_associations_loader(self):
        payload = {
            "schemaVersion": 1,
            "source": "https://www.electriceyerock.com/p/concert-photos-reviews.html",
            "associations": {
                "https://www.electriceyerock.com/2026/01/example.html": [
                    "Example Artist"
                ]
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "concert_review_associations.json")
            path.write_text(
                json.dumps(payload),
                encoding="utf-8",
            )

            associations = (
                content_index.load_concert_review_associations(path)
            )

        self.assertEqual(
            {
                "https://www.electriceyerock.com/2026/01/example.html": [
                    "Example Artist"
                ]
            },
            associations,
        )

    def test_missing_cached_concert_review_associations_returns_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "missing.json")

            self.assertEqual(
                {},
                content_index.load_concert_review_associations(path),
            )

    def test_article_url_rejects_unsafe_scheme(self):
        unsafe = entry("Unsafe article", ["News"])
        unsafe["link"][0]["href"] = "javascript:alert(1)"

        index = build_index([unsafe], generated_at="2026-01-01T00:00:00Z")

        self.assertEqual(index["articles"], [])

    def test_calendar_only_artist_cannot_create_index_identity(self):
        index = build_index([
            entry("Some general news", ["News", "Calendar Only Band"]),
        ], generated_at="2026-01-01T00:00:00Z")
        self.assertEqual(index["artists"], {})

    def test_article_override_can_exclude_combined_credit(self):
        article = entry(
            "Album Review: Rhiannon Giddens & Justin Robinson - Example",
            ["Album Review", "Rhiannon Giddens & Justin Robinson"],
            "2026-01-01",
        )

        original = content_index.load_artist_identity_overrides
        content_index.load_artist_identity_overrides = lambda: {
            "aliases": {},
            "artists": {},
            "articleOverrides": {
                "123456": {
                    "excludedArtists": [
                        "Rhiannon Giddens & Justin Robinson",
                    ],
                    "primaryArtists": [
                        "Rhiannon Giddens",
                        "Justin Robinson",
                    ],
                }
            },
        }
        try:
            index = build_index(
                [article],
                generated_at="2026-01-02T00:00:00Z",
            )
        finally:
            content_index.load_artist_identity_overrides = original

        self.assertNotIn(
            "rhiannon-giddens-justin-robinson",
            index["artists"],
        )
        self.assertIn("rhiannon-giddens", index["artists"])
        self.assertIn("justin-robinson", index["artists"])

    def test_zero_article_relationship_identity_exports_as_node_only(self):
        original = content_index.load_artist_identity_overrides
        content_index.load_artist_identity_overrides = lambda: {
            "aliases": {},
            "artists": {
                "The Smiths": {
                    "members": ["Morrissey"],
                },
            },
            "articleOverrides": {},
        }
        try:
            index = build_index(
                [],
                generated_at="2026-01-01T00:00:00Z",
            )
        finally:
            content_index.load_artist_identity_overrides = original

        self.assertEqual(index["artists"], {})
        self.assertIn("the-smiths", index["relationshipNodes"])
        self.assertEqual(
            ["Morrissey"],
            index["relationshipNodes"]["the-smiths"]["identity"]["members"],
        )

    def test_search_link_and_search_association_are_exported(self):
        article = entry(
            "Floor Jansen announces new show",
            ["News", "Floor Jansen"],
            "2026-01-01",
        )

        original = content_index.load_artist_identity_overrides
        content_index.load_artist_identity_overrides = lambda: {
            "aliases": {},
            "artists": {
                "Floor Jansen": {
                    "searchLinks": ["Nightwish"],
                },
                "Peter Hook & The Light": {
                    "searchAssociations": ["New Order", "Joy Division"],
                },
            },
            "articleOverrides": {},
        }
        try:
            index = build_index(
                [article],
                generated_at="2026-01-02T00:00:00Z",
            )
        finally:
            content_index.load_artist_identity_overrides = original

        self.assertEqual(
            ["Nightwish"],
            index["artists"]["floor-jansen"]["identity"]["searchLinks"],
        )
        self.assertIn(
            "peter-hook-the-light",
            index["relationshipNodes"],
        )
        self.assertEqual(
            ["New Order", "Joy Division"],
            index["relationshipNodes"]["peter-hook-the-light"]["identity"]["searchAssociations"],
        )

    def test_article_types_associations_and_concert_hero_rules(self):
        image = "https://blogger.googleusercontent.com/example/s72-c/photo.jpg"
        entries = [
            entry("The Example @ Bataclan, Paris - January 1st, 2026", ["Concert", "Review", "Concert Review", "The Example"], "2026-01-01", image),
            entry("Album Review: The Example - Record", ["Album Review", "The Example"], "2025-12-01", "https://blogger.googleusercontent.com/example/s72-c/cover.jpg"),
            entry("The Example announce a tour", ["News", "The Example"], "2025-11-01"),
        ]
        index = build_index(entries, generated_at="2026-01-01T00:00:00Z")
        artist = index["artists"]["the-example"]
        self.assertEqual(len(artist["ar"]), 3)
        self.assertEqual(artist["crh"]["d"], "2026-01-01")
        self.assertIn("/s320-c/", artist["crh"]["im"])
        self.assertEqual(
            [article["y"] for article in index["articles"]],
            ["concert_review", "album_review", "news"],
        )
        self.assertEqual(index["articles"][1]["im"], "https://blogger.googleusercontent.com/example/s320-c/cover.jpg")
        self.assertNotIn("im", index["articles"][2])


    def test_concert_review_archive_supplies_structured_artist_identity(self):
        source = """
var EE_NEW_REVIEWS=[
  {title:"Earth @ Venue",artist:"Earth",url:"https://www.electriceyerock.com/2026/01/earth-review.html"},
  {title:"Fish @ Venue",artist:"Fish",url:"https://www.electriceyerock.com/2026/01/fish-review.html"}
];
var EE_ARCHIVE_REVIEWS=[
  {title:"Massacre @ Venue",artist:"Massacre",url:"https://www.electriceyerock.com/2026/01/massacre-review.html"},
  {title:"Wargasm @ Venue",artist:"Wargasm",url:"https://www.electriceyerock.com/2026/01/wargasm-review.html"},
  {title:"Composite",artist:"Earl Sweatshirt and MIKE",url:"https://www.electriceyerock.com/2026/01/composite-review.html"},
  {title:"Context",artist:"Hellfest 2026",url:"https://www.electriceyerock.com/2026/01/hellfest-review.html"}
];
"""
        associations = content_index.parse_concert_review_associations(source)

        self.assertEqual(
            associations["https://www.electriceyerock.com/2026/01/earth-review.html"],
            ["Earth"],
        )

        entries = []
        for offset, artist in enumerate(("Earth", "Fish", "Massacre", "Wargasm"), 1):
            item = entry(
                "A concert review whose Blogger metadata does not identify the act",
                ["Concert Review"],
                f"2026-01-{offset:02d}",
            )
            item["link"][0]["href"] = (
                f"https://www.electriceyerock.com/2026/01/{artist.lower()}-review.html"
            )
            entries.append(item)

        composite = entry(
            "Composite billing",
            ["Concert Review"],
            "2026-01-05",
        )
        composite["link"][0]["href"] = (
            "https://www.electriceyerock.com/2026/01/composite-review.html"
        )
        entries.append(composite)

        context = entry(
            "Festival context",
            ["Concert Review"],
            "2026-01-06",
        )
        context["link"][0]["href"] = (
            "https://www.electriceyerock.com/2026/01/hellfest-review.html"
        )
        entries.append(context)

        index = build_index(
            entries,
            generated_at="2026-01-07T00:00:00Z",
            concert_review_associations=associations,
        )

        for slug in ("earth", "fish", "massacre", "wargasm"):
            self.assertIn(slug, index["artists"])
            self.assertEqual(
                1,
                len(index["artists"][slug]["identity"]["concertReviewArchiveArticleIds"]),
            )

        self.assertNotIn("earl-sweatshirt-and-mike", index["artists"])
        self.assertNotIn("hellfest-2026", index["artists"])

    def test_review_archive_membership_is_independent_of_artist_and_title_format(self):
        rows = [
            ("Hellfest Open Air Festival 2026", ["Concerts", "Reviews", "Metal"],
             "https://www.electriceyerock.com/2026/06/hellfest-2026.html", "Hellfest 2026"),
            ("Solace @ La Maroquinerie, Paris.- May 7th, 2026", ["Concerts", "Reviews", "Metal", "Stoner Rock"],
             "https://www.electriceyerock.com/2026/05/solace-la-maroquinerie-paris-may-7th.html", "Solace"),
            ("Steve Earle & the Dukes @ Trabendo, Paris July 2nd, 2018", ["Concerts", "Reviews", "Country", "Americana"],
             "https://www.electriceyerock.com/2018/07/steve-earle-dukes-trabendo-paris-july.html", "Steve Earle & the Dukes"),
        ]
        entries = []
        associations = {}
        for title, labels, url, billing in rows:
            item = entry(title, labels, "2026-06-22")
            item["link"][0]["href"] = url
            entries.append(item)
            associations[url] = [billing]
        unrelated = entry("Other post", ["Metal"], "2026-06-22")
        unrelated["link"][0]["href"] = "https://www.electriceyerock.com/2026/06/unrelated.html"
        entries.append(unrelated)
        index = build_index(entries, concert_review_associations=associations)
        for item in index["articles"][:3]:
            self.assertEqual("other", item["y"])
            self.assertTrue(item["reviewArchive"])
        self.assertNotIn("reviewArchive", index["articles"][3])
        self.assertNotIn("hellfest-2026", index["artists"])

    def test_concert_review_archive_accepts_quoted_keys(self):
        source = """
var EE_NEW_REVIEWS=[];
var EE_ARCHIVE_REVIEWS=[
  {"url":"https://www.electriceyerock.com/2023/06/depeche-mode-stade-de-france-saint.html",
   "title":"Depeche Mode @ Stade de France",
   "artist":"Depeche Mode"}
];
"""
        associations = content_index.parse_concert_review_associations(source)
        self.assertEqual(
            associations[
                "https://www.electriceyerock.com/2023/06/depeche-mode-stade-de-france-saint.html"
            ],
            ["Depeche Mode"],
        )

    def test_concert_review_variants_reuse_existing_canonical_artist(self):
        dolls_url = "https://www.electriceyerock.com/2026/01/dresden-dolls.html"
        surf_url = "https://www.electriceyerock.com/2026/01/surf-gang.html"

        dolls = entry(
            "Dresden Dolls @ Venue",
            ["Dresden Dolls", "Concert Review"],
            "2026-01-01",
        )
        dolls["link"][0]["href"] = dolls_url

        surf = entry(
            "Surf Gang @ Venue",
            ["Surf Gang", "Concert Review"],
            "2026-01-02",
        )
        surf["link"][0]["href"] = surf_url

        index = build_index(
            [dolls, surf],
            generated_at="2026-01-03T00:00:00Z",
            concert_review_associations={
                dolls_url: ["The Dresden Dolls"],
                surf_url: ["Surf Gang (DJ Set)"],
            },
        )

        self.assertIn("the-dresden-dolls", index["artists"])
        self.assertNotIn("dresden-dolls", index["artists"])
        self.assertIn("surf-gang", index["artists"])
        self.assertNotIn("surf-gang-dj-set", index["artists"])

    def test_concert_review_archive_reuses_longer_project_forms(self):
        known = {
            content_index.normalize_artist("The Pineapple Thief"): "The Pineapple Thief",
            content_index.normalize_artist("Brant Bjork"): "Brant Bjork",
            content_index.normalize_artist("Warren Haynes"): "Warren Haynes",
            content_index.normalize_artist("Koritni"): "Koritni",
            content_index.normalize_artist("Duff McKagan"): "Duff McKagan",
            content_index.normalize_artist("EarthMotion"): "EarthMotion",
        }

        cases = {
            "Pineapple Thief": "The Pineapple Thief",
            "Brant Bjork Trio": "Brant Bjork",
            "The Warren Haynes Band": "Warren Haynes",
            "Lex Koritni": "Koritni",
            "Duff Mc Kagan": "Duff McKagan",
            "Earth Motion": "EarthMotion",
        }

        for archive_name, expected in cases.items():
            self.assertEqual(
                expected,
                content_index._concert_review_existing_canonical(
                    archive_name,
                    known,
                ),
            )

    def test_concert_review_archive_malformed_artist_cannot_seed_identity(self):
        malformed = (
            "Fleshgod Apocalypse@ la Machine du Moulin Rouge, Paris",
            "KNOWER @Grande Halle de la Villette, Paris",
            "Scary Goldings (Scary Pockets, Larry Goldings, John Scofield, MonoNeon) @Grande Halle de la Villette, Paris",
            "Julien Gasc Duo / avec Nina Savary - Petit Bain, Paris",
        )

        for artist in malformed:
            self.assertFalse(
                content_index._concert_review_artist_can_seed(artist),
                artist,
            )

    def test_concert_review_exact_identity_wins_over_variant(self):
        known = {
            content_index.normalize_artist("Pixies"): "Pixies",
            content_index.normalize_artist("The Pixies"): "The Pixies",
        }

        self.assertEqual(
            "Pixies",
            content_index._concert_review_existing_canonical(
                "Pixies",
                known,
            ),
        )
        self.assertEqual(
            "The Pixies",
            content_index._concert_review_existing_canonical(
                "The Pixies",
                known,
            ),
        )

    def test_concert_review_composite_billing_does_not_add_secondary_artist(self):
        url = "https://www.electriceyerock.com/2018/07/robert-plant-test.html"

        item = entry(
            "Robert Plant & the Sensational Space Shifters @ Venue",
            ["Robert Plant", "Sensational Space Shifters", "Concert Review"],
            "2018-07-23",
        )
        item["link"][0]["href"] = url

        index = build_index(
            [item],
            generated_at="2018-07-24T00:00:00Z",
            concert_review_associations={
                url: ["Robert Plant & the Sensational Space Shifters"],
            },
        )

        article = index["articles"][0]
        self.assertIn("robert-plant", article["a"])
        self.assertIn("sensational-space-shifters", article["a"])

        # The archive mapping itself must not be what marks either identity
        # as structurally supplied.
        for slug in ("robert-plant", "sensational-space-shifters"):
            self.assertEqual(
                [],
                index["artists"][slug]["identity"][
                    "concertReviewArchiveArticleIds"
                ],
            )


    def test_reviewed_manual_relationship_batch(self):
        overrides = content_index.load_artist_identity_overrides()
        artists = overrides["artists"]
        aliases = overrides["aliases"]
        article_overrides = overrides["articleOverrides"]

        # Faces is a hidden relationship node; The Faces is only an alias.
        self.assertFalse(
            artists["Faces"].get("searchResultVisible", False)
        )
        self.assertEqual("Faces", aliases["The Faces"])
        self.assertIn("Ronnie Wood", artists["Faces"]["members"])

        # Tribute relationships.
        self.assertIn(
            "Rock N' Roll Doctors",
            artists["Black Sabbath"]["associatedActs"],
        )
        self.assertIn(
            "Black Sabbath",
            artists["Rock N' Roll Doctors"]["associatedActs"],
        )
        self.assertTrue(artists["Grateful Dead"]["hideFromArtistIndex"])
        self.assertIn(
            "Dark Star Orchestra",
            artists["Grateful Dead"]["associatedActs"],
        )

        expected_members = {
            "Scary Goldings": {"Larry Goldings"},
            "Megadeth": {"Dave Mustaine"},
            "Metallica": {
                "James Hetfield",
                "Kirk Hammett",
                "Lars Ulrich",
                "Robert Trujillo",
            },
            "Carcass": {"Bill Steer", "Jeff Walker"},
            "Arch Enemy": {"Alissa White-Gluz"},
            "Depeche Mode": {"Dave Gahan", "Martin Gore"},
            "The Waterboys": {"Mike Scott"},
            "Garbage": {"Shirley Manson"},
            "Slipknot": {"Jim Root", "Corey Taylor"},
            "Afghan Whigs": {"Greg Dulli"},
            "Skunk Anansie": {"Skin"},
            "Clutch": {
                "Neil Fallon",
                "Tim Sult",
                "Jan-Paul Gaster",
                "Dan Maines",
            },
            "Stereophonics": {"Kelly Jones"},
            "Rage Against the Machine": {"Tom Morello"},
            "Red Hot Chili Peppers": {"Flea"},
            "Therapy?": {"Andy Cairns"},
        }

        for band, members in expected_members.items():
            self.assertTrue(
                members.issubset(set(artists[band].get("members", []))),
                band,
            )

        self.assertEqual("Robert Trujillo", aliases["Rob Trujillo"])

        # Reviewed invisible-band cases.
        self.assertTrue(
            artists["Rage Against the Machine"]["hideFromArtistIndex"]
        )
        self.assertTrue(
            artists["Red Hot Chili Peppers"]["hideFromArtistIndex"]
        )

        # Patterson Hood is a reviewed primary subject of his solo article.
        self.assertEqual(
            ["Patterson Hood"],
            article_overrides["769330683119258944"]["primaryArtists"],
        )

        # Thom Yorke is a show-specific subject, not a permanent band member.
        self.assertEqual(
            ["Flea", "Thom Yorke"],
            article_overrides["2464282514414023979"]["primaryArtists"],
        )
        self.assertNotIn(
            "Thom Yorke",
            artists["Flea"].get("members", []),
        )

    def test_concert_review_archive_rejects_missing_artist_and_external_url(self):
        source = """
var EE_NEW_REVIEWS=[
  {title:"Fallback-only",url:"https://www.electriceyerock.com/2026/01/no-artist.html"},
  {title:"External",artist:"Wrong",url:"https://example.com/wrong.html"}
];
var EE_ARCHIVE_REVIEWS=[];
"""
        self.assertEqual(
            {},
            content_index.parse_concert_review_associations(source),
        )

    def test_manual_artist_article_association_survives_automatic_miss(self):
        manual_url = "https://www.electriceyerock.com/2026/01/manual-artist.html"
        item = entry("A genuinely miscellaneous post", ["News"], "2026-01-04")
        item["link"][0]["href"] = manual_url

        content_index.MANUAL_ARTIST_ARTICLES["Engelbert Humperdinck"] = {manual_url}
        try:
            index = build_index(
                [item],
                generated_at="2026-01-01T00:00:00Z",
            )
        finally:
            del content_index.MANUAL_ARTIST_ARTICLES["Engelbert Humperdinck"]

        self.assertIn("engelbert-humperdinck", index["artists"])
        self.assertEqual(
            index["lookup"]["engelbert humperdinck"],
            "engelbert-humperdinck",
        )
        self.assertEqual(index["artists"]["engelbert-humperdinck"]["ar"], [0])

    def test_prose_ambiguous_artist_remains_available_to_structured_lookup(self):
        index = build_index([
            entry("Live @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "Live"]),
        ], generated_at="2026-01-01T00:00:00Z")
        self.assertIn("live", index["artists"])
        self.assertEqual("live", index["lookup"]["live"])
        self.assertIn("Live", index["diagnostics"]["proseAutolinkExclusions"])

    def test_reviewed_common_word_live_false_positives_do_not_create_artist(self):
        items = [
            self.reviewed_entry(
                "Exhibit: Play It Loud @ Metropolitan Museum of Art",
                ["Play It Loud", "Exhibit"],
                "https://www.electriceyerock.com/play-it-loud.html",
                "6997",
            ),
            self.reviewed_entry(
                "Convention: Mondial du Tatouage @ Grande Halle de la Villette",
                ["Mondial du Tatouage", "Tatouage", "Convention"],
                "https://www.electriceyerock.com/mondial-du-tatouage.html",
                "6998",
            ),
            self.reviewed_entry(
                "The first live album by Sparks is here!",
                ["News", "Live", "Sparks"],
                "https://www.electriceyerock.com/2026/08/the-first-live-album-by-sparks-is-here.html",
                "1990071812697989870",
            ),
            self.reviewed_entry(
                "Friday's Playlist: Great Live Performances (part one)",
                ["Friday's Playlist", "Live"],
                "https://www.electriceyerock.com/2020/01/fridays-playlist-great-live.html",
                "1158533944436168877",
            ),
        ]

        index = build_index(items, generated_at="2026-01-01T00:00:00Z")

        self.assertNotIn("live", index["artists"])

    def test_reviewed_identity_visibility_relationships_and_billings(self):
        items = [
            self.reviewed_entry(
                "Scary Goldings feat. John Scofield, MonoNeon & Louis Cole @ Jazz à la Villette, Paris - September 4th, 2022",
                [
                    "Concert Review", "Scary Goldings",
                    "Scary Goldings feat. John Scofield", "John Scofield",
                    "MonoNeon", "MonoNeon & Louis Cole", "Scary Pockets",
                ],
                "https://www.electriceyerock.com/2022/09/scary-goldings-feat-john-scofield.html",
                "4253062553459285019",
                "2022-09-04",
            ),
            self.reviewed_entry(
                "Scary Pockets @ Élysée-Montmartre, Paris",
                ["Concert Review", "Scary Pockets"],
                "https://www.electriceyerock.com/scary-pockets.html",
                "7001",
            ),
            self.reviewed_entry(
                "MonoNeon @ Alhambra, Paris",
                ["Concert Review", "MonoNeon"],
                "https://www.electriceyerock.com/mononeon.html",
                "7002",
            ),
            self.reviewed_entry(
                "R.I.P. Frank Beard, drummer of ZZ Top",
                ["News", "Obituary", "Frank Beard", "ZZ Top"],
                "https://www.electriceyerock.com/2026/08/rip-frank-beard.html",
                "6325116386435382454",
            ),
            self.reviewed_entry(
                "David Coverdale announces retirement from touring",
                ["News", "David Coverdale", "Whitesnake"],
                "https://www.electriceyerock.com/david-coverdale-retires.html",
                "7004",
            ),
            self.reviewed_entry(
                "Interview with Roger Miret and Vinnie Stigma",
                ["Interview", "Roger Miret", "Vinnie Stigma", "Agnostic Front"],
                "https://www.electriceyerock.com/roger-miret-vinnie-stigma.html",
                "7005",
            ),
            self.reviewed_entry(
                "Renaud et ses invités",
                ["News", "Renaud"],
                "https://www.electriceyerock.com/2026/05/renaud-et-ses-invites-le-zenith-paris.html",
                "7003",
            ),
        ]
        playlist_cases = {
            "Eddie Van Halen": "https://www.electriceyerock.com/2020/10/eddie-van-halen-1955-2020.html",
            "George Harrison": "https://www.electriceyerock.com/2021/11/fridays-mondays-playlist-george.html",
            "Elliot Easton": "https://www.electriceyerock.com/2022/06/fridays-playlist-elliot-easton-sessions.html",
            "John McGeoch": "https://www.electriceyerock.com/2022/04/fridays-playlist-john-mcgeoch-sessions.html",
            "Ginger Baker": "https://www.electriceyerock.com/2019/10/fridays-playlist-rip-ginger-baker.html",
            "Jesse “Ed” Davis": "https://www.electriceyerock.com/2025/06/fridays-playlist-jess-ed-davis-sessions.html",
            "Robert Quine": "https://www.electriceyerock.com/2021/12/fridays-playlist-robert-quine-sessions.html",
            "Ollie Halsall": "https://www.electriceyerock.com/2022/04/fridays-playlist-ollie-halsall-sessions.html",
            "Ronnie James Dio": "https://www.electriceyerock.com/2020/05/fridays-saturdays-playlist-ronnie-james.html",
        }
        for offset, (artist, url) in enumerate(playlist_cases.items(), 7100):
            items.append(self.reviewed_entry(
                f"Friday's Playlist: {artist}",
                ["Friday's Playlist", artist],
                url,
                str(offset),
            ))

        index = build_index(items, generated_at="2026-01-01T00:00:00Z")

        for pseudo in (
            "Play It Loud", "Tatouage", "Mondial du Tatouage",
            "Scary Goldings feat. John Scofield", "MonoNeon & Louis Cole",
            "Mikkey Dee & Friends play Motörhead",
        ):
            self.assertNotIn(content_index.slugify(pseudo), index["artists"])

        for artist in (
            "Scary Pockets", "Scary Goldings", "MonoNeon", "Louis Cole",
            "John Scofield", *playlist_cases,
        ):
            slug = content_index.slugify(artist)
            self.assertIn(slug, index["artists"], artist)
            self.assertTrue(index["artists"][slug]["da"], artist)
            self.assertFalse(
                index["artists"][slug]["identity"]["hideFromArtistIndex"],
                artist,
            )

        self.assertEqual("eddie-van-halen", index["lookup"]["ed van halen"])
        self.assertEqual("eddie-van-halen", index["lookup"]["edward van halen"])
        self.assertEqual("jesse-ed-davis", index["lookup"]["jesse ed davis"])
        self.assertEqual("ronnie-james-dio", index["lookup"]["rj dio"])
        self.assertNotIn("dio", index["lookup"])

        scary_goldings = index["artists"]["scary-goldings"]
        scary_pockets = index["artists"]["scary-pockets"]
        self.assertIn(
            "Scary Pockets",
            scary_goldings["identity"]["associatedActs"],
        )
        self.assertIn(
            "Scary Goldings",
            scary_pockets["identity"]["associatedActs"],
        )
        self.assertNotEqual(scary_goldings["n"], scary_pockets["n"])
        jazz_article = next(
            article
            for article in index["articles"]
            if article["pi"] == "4253062553459285019"
        )
        for artist in (
            "scary-goldings", "john-scofield", "mononeon", "louis-cole",
        ):
            self.assertIn(artist, jazz_article["a"])

        for person, band in (
            ("Frank Beard", "ZZ Top"),
            ("David Coverdale", "Whitesnake"),
            ("Vinnie Stigma", "Agnostic Front"),
            ("Roger Miret", "Agnostic Front"),
        ):
            record = index["artists"][content_index.slugify(person)]
            self.assertTrue(record["da"], person)
            self.assertFalse(
                record["identity"]["hideFromArtistIndex"],
                person,
            )
            self.assertIn(band, record["identity"]["associatedActs"])
            band_entity = (
                index["artists"].get(content_index.slugify(band))
                or index["relationshipNodes"][content_index.slugify(band)]
            )
            self.assertIn(person, band_entity["identity"]["members"])
            self.assertNotIn(person, band_entity["al"])

        self.assertEqual(
            ["ZZ Top"],
            index["artists"]["frank-beard"]["identity"]["searchLinks"],
        )

        for person, band in (
            ("Robert Jon Burrison", "Robert Jon & The Wreck"),
            ("Ewan Currie", "The Sheepdogs"),
        ):
            node = index["relationshipNodes"][content_index.slugify(person)]
            self.assertEqual([band], node["identity"]["searchLinks"])

        self.assertIn("van-halen", index["relationshipNodes"])
        self.assertIn("the-cars", index["relationshipNodes"])
        self.assertIn("the-beatles", index["relationshipNodes"])
        self.assertIn("cream", index["relationshipNodes"])
        reviewed_relationships = (
            ("eddie-van-halen", "Van Halen", "van-halen", "Eddie Van Halen"),
            ("george-harrison", "The Beatles", "the-beatles", "George Harrison"),
            ("elliot-easton", "The Cars", "the-cars", "Elliot Easton"),
            ("ginger-baker", "Cream", "cream", "Ginger Baker"),
        )
        for artist_slug, band, band_slug, artist in reviewed_relationships:
            self.assertIn(
                band,
                index["artists"][artist_slug]["identity"]["associatedActs"],
            )
            self.assertIn(
                artist,
                index["relationshipNodes"][band_slug]["identity"]["members"],
            )

        self.assertEqual(
            {
                "Public Image Ltd.", "Magazine", "Visage",
                "Siouxsie and the Banshees",
            },
            set(index["artists"]["john-mcgeoch"]["identity"]["associatedActs"]),
        )
        self.assertEqual(
            ["Lloyd Cole"],
            index["artists"]["robert-quine"]["identity"]["collaborators"],
        )
        self.assertNotIn("lloyd-coles-band", index["relationshipNodes"])
        dio_node = index["relationshipNodes"]["dio"]
        self.assertEqual("Dio", dio_node["n"])
        self.assertEqual(["Ronnie James Dio"], dio_node["identity"]["searchLinks"])
        self.assertIn(
            "Dio",
            index["artists"]["ronnie-james-dio"]["identity"]["associatedActs"],
        )

        agnostic_front_entity = (
            index["artists"].get("agnostic-front")
            or index["relationshipNodes"]["agnostic-front"]
        )
        agnostic_front = agnostic_front_entity["identity"]
        self.assertEqual(
            {"Roger Miret", "Vinnie Stigma"},
            set(agnostic_front["members"]),
        )
        self.assertNotIn("Roger Miret", agnostic_front_entity["al"])
        self.assertNotIn("Vinnie Stigma", agnostic_front_entity["al"])
        conflicts = {
            (row["canonical"], row["alias"])
            for row in index["diagnostics"]["aliasRelationshipConflicts"]
        }
        for corrected in (
            ("Agnostic Front", "Roger Miret"),
            ("Agnostic Front", "Vinnie Stigma"),
            ("Whitesnake", "David Coverdale"),
            ("The Sheepdogs", "Ewan Currie"),
            ("Robert Jon & The Wreck", "Robert Jon Burrison"),
        ):
            self.assertNotIn(corrected, conflicts)
        self.assertIn(
            ("Jello Biafra", "Guantanamo School of Medicine"),
            conflicts,
        )

        for guest in ("Francis Cabrel", "Hugues Aufray", "Pascal Obispo"):
            guest_record = index["artists"][content_index.slugify(guest)]
            self.assertTrue(guest_record["da"])

    def test_reviewed_person_interviews_are_visible_without_becoming_band_aliases(self):
        index = build_index([
            self.reviewed_entry(
                "A conversation with Ewan Currie of The Sheepdogs (video)",
                ["Interview", "Ewan Currie", "The Sheepdogs"],
                "https://www.electriceyerock.com/ewan-currie.html",
                "1741500482528981785",
            ),
            self.reviewed_entry(
                "A conversation with Robert Jon Burrison from Robert Jon & the Wreck (video)",
                ["Interview", "Robert Jon Burrison", "Robert Jon & The Wreck"],
                "https://www.electriceyerock.com/robert-jon-burrison.html",
                "1621359244804023360",
            ),
        ], generated_at="2026-01-01T00:00:00Z")

        for person, band in (
            ("Ewan Currie", "The Sheepdogs"),
            ("Robert Jon Burrison", "Robert Jon & The Wreck"),
        ):
            person_record = index["artists"][content_index.slugify(person)]
            band_record = index["artists"][content_index.slugify(band)]

            self.assertTrue(person_record["da"])
            self.assertFalse(person_record["identity"]["hideFromArtistIndex"])
            self.assertIn(band, person_record["identity"]["associatedActs"])
            self.assertIn(person, band_record["identity"]["members"])
            self.assertNotIn(person, band_record["al"])

    def test_faces_and_fred_wesley_use_reviewed_canonical_identities(self):
        index = build_index([
            self.reviewed_entry(
                "The Faces announce a reunion",
                ["News", "The Faces", "Ronnie Wood"],
                "https://www.electriceyerock.com/the-faces-reunion.html",
                "8001",
            ),
            self.reviewed_entry(
                "Fred Wesley Generations Trio @ New Morning, Paris - March 12th, 2026",
                ["Concert Review", "Fred Wesley Generations Trio"],
                "https://www.electriceyerock.com/2026/03/fred-wesley-generations-trio-new.html",
                "5234475963389878611",
            ),
        ], generated_at="2026-01-01T00:00:00Z")

        self.assertIn("faces", index["artists"])
        self.assertNotIn("the-faces", index["artists"])
        self.assertEqual("faces", index["lookup"]["the faces"])
        self.assertIn("Ronnie Wood", index["artists"]["faces"]["identity"]["members"])

        relationship_index = build_index(
            [], generated_at="2026-01-01T00:00:00Z"
        )
        self.assertFalse(
            relationship_index["relationshipNodes"]["faces"]["identity"][
                "searchResultVisible"
            ]
        )

        self.assertIn("fred-wesley", index["artists"])
        self.assertNotIn("fred-wesley-generations-trio", index["artists"])
        for variant in (
            "fred wesley generations trio",
            "generations trio",
            "generations",
        ):
            self.assertEqual("fred-wesley", index["lookup"][variant])
        self.assertEqual(["fred-wesley"], index["articles"][1]["a"])

        overrides = content_index.load_artist_identity_overrides()
        self.assertEqual(
            ["George Clinton", "Bootsy Collins", "Maceo Parker", "Fred Wesley"],
            overrides["artists"]["P-Funk"]["searchLinks"],
        )
        self.assertEqual(
            {"P-Funk All Stars": ["George Clinton"], "P-Funk Allstars": ["George Clinton"]},
            overrides["artists"]["P-Funk"]["searchAliasLinks"],
        )
        self.assertNotIn(
            "The Jeff Beck Group",
            overrides["artists"]["Ronnie Wood"]["associatedActs"],
        )

    def test_new_suspicious_single_article_billing_is_flagged_not_collapsed(self):
        index = build_index([
            entry(
                "Example Singer with Friends @ Club, Paris - January 1st, 2026",
                ["Concert Review", "Example Singer with Friends"],
            )
        ], generated_at="2026-01-01T00:00:00Z")

        self.assertIn("example-singer-with-friends", index["artists"])
        self.assertEqual(
            ["Example Singer with Friends"],
            index["diagnostics"]["suspiciousBillingIdentities"],
        )

    def test_down_stays_indexed_and_compact_but_is_excluded_from_free_prose(self):
        index = build_index([
            entry("Down @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "Down"]),
        ], generated_at="2026-01-01T00:00:00Z")
        event = ConcertEvent(
            date="2027-01-01", headliner="Down", venue="Bataclan",
            city="Paris", department="75",
        )
        enrich_events([event], index)

        self.assertIn("down", index["artists"])
        self.assertEqual("down", index["lookup"]["down"])
        self.assertEqual("down", event.electric_eye_links[0]["slug"])
        self.assertEqual("Down", event.electric_eye_links[0]["display"])
        with tempfile.TemporaryDirectory() as directory:
            write_assets(directory, index)
            compact = Path(directory, "electric-eye-artist-lookup.js").read_text()
        self.assertIn('"Down":"down"', compact)
        self.assertIn('"proseAutolinkExclusions":["down"]', compact)

    def test_bireli_lagrene_reviewed_spelling_variants_enrich_calendar_dates(self):
        index = build_index([
            entry("Bireli Lagrene @ Studio Sextan, Malakoff - March 17th, 2026",
                  ["Concert Review", "Bireli Lagrene"], "2026-03-17"),
            entry("Album Review: Biréli Lagrène", ["Album Review", "Biréli Lagrène"], "2026-12-29"),
            entry("Ambré @ Le Trianon, Paris - August 31st, 2026",
                  ["Concert Review", "Ambré"], "2026-08-31"),
        ], generated_at="2026-12-31T02:00:00Z")
        events = [
            ConcertEvent(date=day, headliner=name, venue="Studio Raspail",
                         city="Paris", department="75")
            for day, name in [
                ("2027-01-29", "Biréli Lagrene"), ("2027-01-30", "Biréli Lagrene"),
                ("2027-02-01", "Biréli Lagrène"), ("2027-02-02", "Bireli Lagrene"),
                ("2027-03-08", "Ambre"),
            ]
        ]
        enrich_events(events, index)
        self.assertEqual("Bireli Lagrene", index["artists"]["bireli-lagrene"]["n"])
        self.assertEqual(2, len(index["artists"]["bireli-lagrene"]["ar"]))
        for event in events[:4]:
            self.assertEqual("bireli-lagrene", event.electric_eye_links[0]["slug"])
            self.assertEqual(event.headliner, event.electric_eye_links[0]["display"])
            self.assertEqual(2, event.electric_eye_links[0]["total"])
        self.assertIsNone(events[-1].electric_eye_links)

    def test_exact_index_match_enriches_links_and_prefers_review_hero(self):
        image = "https://blogger.googleusercontent.com/example/s72-c/photo.jpg"
        index = build_index([
            entry("The Example @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "The Example"], image=image),
        ], generated_at="2026-01-01T00:00:00Z")
        event = ConcertEvent(
            date="2027-01-01", headliner="The Example", venue="Bataclan",
            city="Paris", department="75", image_url="https://official.example/image.jpg",
            image_source="Bataclan",
        )
        enrich_events([event], index)
        self.assertEqual(event.electric_eye_links[0]["slug"], "the-example")
        self.assertEqual(event.electric_eye_links[0]["display"], "The Example")
        self.assertEqual(event.electric_eye_links[0]["role"], "headliner")
        self.assertEqual(event.image_source, "Electric Eye concert review")
        self.assertEqual(event.electric_eye_links[0]["total"], 1)

    def test_multi_artist_event_uses_unique_aggregate_article_count(self):
        entries = [
            entry("Alpha @ Bataclan, Paris - January 1st, 2026", ["Concert Review", "Alpha"], "2026-01-01"),
            entry("Beta @ Bataclan, Paris - January 2nd, 2026", ["Concert Review", "Beta"], "2026-01-02"),
            entry("Alpha and Beta announce dates", ["News", "Alpha", "Beta"], "2026-01-03"),
        ]
        index = build_index(entries, generated_at="2026-01-01T00:00:00Z")
        event = ConcertEvent(date="2027-01-01", headliner="Alpha", openers=["Beta"], venue="Bataclan", city="Paris", department="75")
        enrich_events([event], index)
        self.assertEqual(len(event.electric_eye_links), 2)
        self.assertEqual(event.electric_eye_links[0]["total"], 3)
        self.assertEqual(["headliner", "opener"], [item["role"] for item in event.electric_eye_links])

    def test_support_review_hero_never_replaces_official_event_image(self):
        image = "https://blogger.googleusercontent.com/example/s72-c/photo.jpg"
        index = build_index([entry("Support @ Club, Paris - January 1st, 2026", ["Concert Review", "Support"], image=image)])
        event = ConcertEvent(date="2027-01-01", headliner="Unindexed", openers=["Support"], venue="Bataclan", city="Paris", department="75", image_url="https://official.example/event.jpg", image_source="Bataclan")
        enrich_events([event], index)
        self.assertEqual(event.image_url, "https://official.example/event.jpg")
        self.assertEqual(event.image_source, "Bataclan")

    def test_reviewed_legacy_house_title_classification(self):
        self.assertEqual(classify_article("Band @ Bataclan, Paris - June 30th, 2025", []), "concert_review")
        self.assertEqual(classify_article("Interview: Band", []), "interview")
        self.assertEqual(classify_article("Album Review: Band - Record", []), "album_review")
        self.assertEqual(classify_article("Band announces dates", ["News"]), "news")
        self.assertEqual(classify_article("Band To Perform At Le Zénith Next Fall", []), "news")
        self.assertEqual(classify_article("A genuinely miscellaneous post", []), "other")

    def test_unindexed_artist_keeps_official_image_without_ee_link(self):
        index = build_index([], generated_at="2026-01-01T00:00:00Z")
        event = ConcertEvent(
            date="2027-01-01", headliner="Calendar Only", venue="Bataclan",
            city="Paris", department="75", image_url="https://official.example/image.jpg",
            image_source="Bataclan",
        )
        enrich_events([event], index)
        self.assertIsNone(event.electric_eye_links)
        self.assertEqual(event.image_source, "Bataclan")

    def test_autolinker_contract_is_compact_first_occurrence_and_dom_safe(self):
        script = Path("concert_calendar/static/artist-autolinker.js").read_text()
        self.assertIn("allOccurrences:false", script)
        self.assertIn("linked.has(slug)", script)
        self.assertIn('rootSelector:".post-body, .entry-content"', script)
        for excluded in (
            "a,script,style,noscript,code,pre",
            "button,input,select,textarea",
            "iframe,object,embed",
            "nav,[role='navigation'],[role='button']",
            ".ad,.adsbygoogle",
            "[data-ee-no-autolink], .ee-no-autolink",
        ):
            self.assertIn(excluded, script)
        self.assertNotIn(".widget", script)
        self.assertNotIn("ElectricEyeContentIndex", script)

    def test_autolinker_allows_blogger_post_body_inside_blog_widget(self):
        script = Path("concert_calendar/static/artist-autolinker.js").read_text()
        blogger_fixture = """
          <div class="widget Blog">
            <div class="post-body"><p>Sparks played in Paris.</p></div>
          </div>
          <aside class="widget"><p>Sparks sidebar item.</p></aside>
        """

        self.assertIn('<div class="widget Blog">', blogger_fixture)
        self.assertIn('<div class="post-body">', blogger_fixture)
        self.assertNotIn(".widget", script)
        self.assertIn('document.querySelectorAll(config.rootSelector)', script)
        self.assertIn('link.href=direct || data.artistPage+encodeURIComponent(slug)', script)

    def test_autolinker_sidebar_and_protected_content_contract(self):
        script = Path("concert_calendar/static/artist-autolinker.js").read_text()
        protected_fixture = """
          <aside class="widget">Sparks sidebar item.</aside>
          <div class="post-body">
            <a href="/existing">Sparks</a>
            <ins class="adsbygoogle">Sparks</ins>
            <iframe title="Sparks embed"></iframe>
            <p data-ee-no-autolink>Sparks opted out.</p>
          </div>
        """

        self.assertIn('<aside class="widget">', protected_fixture)
        self.assertIn('rootSelector:".post-body, .entry-content"', script)
        for protected in ("a,script,style,noscript", ".adsbygoogle", "iframe", "[data-ee-no-autolink]"):
            self.assertIn(protected, script)

    def test_artist_page_groups_articles_and_links_exact_calendar_event(self):
        script = Path("concert_calendar/static/artist-page.js").read_text()
        for heading in ("Concert Reviews", "Interviews", "Album Reviews", "News", "Playlists"):
            self.assertIn(heading, script)
        self.assertIn('"#event-"+event.i', script)

    def test_event_coverage_page_deduplicates_urls_and_uses_all_event_artists(self):
        script = Path("concert_calendar/static/coverage-page.js").read_text()
        self.assertIn("new Map()", script)
        self.assertIn("articles.get(article.u)", script)
        self.assertIn("(event.ee||[]).map", script)
        self.assertIn("Related artists:", script)


if __name__ == "__main__":
    unittest.main()

class ReviewedProfileIdentityTests(unittest.TestCase):
    def test_editor_confirmed_billing_resolves_to_canonical_artists(self):
        cases = [
            ("7229429368237563010", "Ambrose Akinmusire Quintet", {"ambrose-akinmusire"}),
            ("240477900134663706", "Earl Sweatshirt and Mike", {"earl-sweatshirt", "mike"}),
            ("1191275634545645537", "Earl Sweatshirt and Mike", {"earl-sweatshirt", "mike"}),
            ("2464282514414023979", "Flea & the Honora Band", {"flea", "thom-yorke"}),
            ("9050759823737976746", "Jesse Sykes with Phil Wandscher & Bill Herzog", {"jesse-sykes-the-sweet-hereafter"}),
            ("6215417841055031184", "Kathrine Shepard", {"sylvaine"}),
            ("3588529080695857933", "Nile Rodgers & Chic", {"nile-rodgers", "chic"}),
            ("3150319714720866125", "Public Enemy Radio", {"public-enemy"}),
            ("3193678338922733540", "Renaud et ses invités", {"renaud"}),
            ("8665536615605938893", "Ty Segall & Freedom Band", {"ty-segall"}),
        ]
        for post_id, billing, expected in cases:
            with self.subTest(billing=billing):
                row = entry(billing + " @ Paris", ["Concert Review", billing])
                row["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-" + post_id
                index = build_index([row])
                self.assertEqual(expected, set(index["articles"][0]["a"]))
                self.assertEqual(billing + " @ Paris", index["articles"][0]["t"])
                self.assertEqual(expected, set(index["artists"]))
                for artist in index["artists"].values():
                    self.assertNotIn(artist["n"], artist["identity"]["members"])

    def test_band_profile_fallbacks_are_explicit_relationships(self):
        names = ["Ron Mael", "Russell Mael", "Robert Jon Burrison", "Andy Cairns"]
        rows = [entry(name + " @ Paris", ["Concert Review", name]) for name in names]
        index = build_index(rows)
        expected = {"ron-mael": "Sparks", "russell-mael": "Sparks",
                    "robert-jon-burrison": "Robert Jon & The Wreck", "andy-cairns": None}
        for slug, band in expected.items():
            identity = index["artists"][slug]["identity"]
            self.assertEqual(band, identity["externalProfileFallback"])
            if band:
                self.assertIn(band, identity["searchLinks"] + identity["associatedActs"])

    def test_four_more_reviewed_artist_identities(self):
        cases = [
            ("4734235421673273719", ["Cindy Blackman", "Cindy Blackman Santana"], "cindy-blackman-santana", "48685064"),
            ("953699039614740564", ["Nick Mason & Saucerful of Secrets"], "nick-mason", "1495413096"),
            ("6680970813435794446", ["Pink Balls Sisters"], "pink-balls-sister", None),
            ("6518961862459027612", ["Surf Gang (DJ Set)"], "surf-gang", "1501257392"),
        ]
        for post_id, names, slug, apple_id in cases:
            with self.subTest(names=names):
                row = entry(names[0] + " @ Paris", ["Concert Review"] + names)
                row["id"]["$t"] = "tag:blogger.com,1999:blog-1.post-" + post_id
                index = build_index([row])
                self.assertEqual({slug}, set(index["articles"][0]["a"]))
                self.assertEqual({slug}, set(index["artists"]))
                self.assertEqual(apple_id, index["artists"][slug]["identity"]["appleArtistId"])
