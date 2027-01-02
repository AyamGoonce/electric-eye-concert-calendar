import copy
import unittest

from concert_calendar.gallery_eligibility import apply_gallery_eligibility, apply_performance_coverage, load_membership_periods


def review(pid, performed, published=None, **kw):
    return {"pi": pid, "y": "concert_review", "ed": performed,
            "d": performed or published, "pd": published or performed, **kw}


class GalleryEligibilityTests(unittest.TestCase):
    def fixture(self):
        return {
            "articles": [
                review("1", "2012-06-05", "2026-01-02"),
                review("2", "2016-08-22"),
                review("3", None, "2026-06-05"),
                review("4", "2016-05-13"),
                review("5", "2026-07-01"),
                review("6", "2026-07-03"),
                review("7", "1990-05-01"),
                review("8", "2026-07-05"),
                {"pi": "9", "y": "news", "ed": "2026-07-05"},
                review("10", "2027-01-01"),
            ],
            "artists": {
                "guns-n-roses": {"n": "Guns N' Roses", "da": [0,1,2,4,5,6,8,9], "ar":[0,1,2,4,5,6,7,8,9]},
                "axl-rose": {"n": "Axl Rose", "da":[3], "ar":[0,1,2,3,4,5,6,8,9], "hc":[{"id":3}]},
                "slash": {"n":"Slash", "da":[], "ar":[0,1,7]},
                "duff-mckagan": {"n":"Duff McKagan","da":[], "ar":[]},
                "ac-dc":{"n":"AC/DC", "da":[3,7], "ar":[3,7]},
                "guest":{"n":"Guest", "da":[], "ar":[5]},
                "unverified":{"n":"Unverified","da":[], "ar":[1], "identity":{"associatedActs":["Guns N' Roses"]}},
            },
        }

    def test_periods_specific_performance_and_unknown_dates(self):
        index = self.fixture()
        before = copy.deepcopy(index)
        # Exclusion takes precedence even for a period-confirmed artist. An
        # exact performer is allowed only for a concert, not a news article.
        overrides = {"6": {"galleryPerformers":["Guest","Missing artist"], "galleryExcludedPerformers":["Duff McKagan"]},
                     "9": {"galleryPerformers":["Guest"]}}
        apply_gallery_eligibility(index, overrides)
        artists = index["artists"]
        self.assertEqual(artists["axl-rose"]["ga"], [0,1,3,4,5,6,9])
        self.assertEqual(artists["slash"]["ga"], [1,4,5,6,9])  # not 2012 even with 2026 publication
        self.assertEqual(artists["duff-mckagan"]["ga"], [1,4,6,9])
        self.assertEqual(artists["guest"]["ga"], [5])
        self.assertEqual(artists["unverified"]["ga"], [])
        self.assertEqual(set(artists), set(before["artists"]))
        self.assertEqual(index["articles"], before["articles"])
        for slug in artists:
            self.assertEqual({k:v for k,v in artists[slug].items() if k != "ga"},before["artists"][slug])

    def test_performance_coverage_preserves_editorial_credit_and_is_idempotent(self):
        index = self.fixture()
        index["artists"]["slash"]["identity"] = {"articleCount": 3, "articleIds": ["1","2","7"]}
        before = copy.deepcopy(index)
        apply_gallery_eligibility(index)
        stats = apply_performance_coverage(index)
        artists = index["artists"]
        self.assertEqual(artists["slash"]["ra"], [4,5,6,9])
        self.assertEqual(artists["slash"]["ar"], [0,1,4,5,6,7,9])
        self.assertEqual(artists["slash"]["identity"]["articleCount"], 7)
        self.assertEqual(artists["slash"]["identity"]["articleIds"], ["1","2","7"])
        self.assertEqual(artists["slash"]["da"], [])
        self.assertEqual(artists["axl-rose"]["hc"], before["artists"]["axl-rose"]["hc"])
        self.assertEqual(index["articles"], before["articles"])
        self.assertEqual(set(artists), set(before["artists"]))
        self.assertEqual(apply_performance_coverage(index), stats)
        self.assertNotIn(0, artists["duff-mckagan"]["ar"])
        # A reviewed period correction removes only previously inferred links.
        apply_gallery_eligibility(index, periods=[])
        apply_performance_coverage(index)
        self.assertEqual(artists["slash"]["ar"], [0,1,7])
        self.assertNotIn("ra", artists["slash"])

    def test_reviewed_belew_projects_and_stones_tenure(self):
        names = ["BEAT", "The Crimson ProjeKct", "Celebrating David Bowie",
                 "King Crimson", "The Rolling Stones", "Drink The Sea"]
        dates = ["2026-06-10", "2014-03-13", "2018-01-10", "2018-11-17",
                 "2017-10-25", "2022-07-23", "2025-12-09"]
        index = {"articles": [review(str(i), d) for i,d in enumerate(dates)],
                 "artists": {str(i): {"n": name, "ar": ids, "da": ids}
                             for i, (name, ids) in enumerate(zip(names, [[0],[1],[2],[3],[4,5],[6]]))}}
        for name in ("Adrian Belew", "Tony Levin", "Charlie Watts", "Peter Buck", "Alain Johannes"):
            index["artists"][name] = {"n": name, "ar": [], "da": []}
        apply_gallery_eligibility(index)
        apply_performance_coverage(index)
        self.assertEqual(index["artists"]["Adrian Belew"]["ar"], [0,1,2])
        self.assertEqual(index["artists"]["Tony Levin"]["ar"], [0,1,3])
        self.assertEqual(index["artists"]["Charlie Watts"]["ar"], [4])
        self.assertEqual(index["artists"]["Peter Buck"]["ar"], [])
        self.assertEqual(index["artists"]["Alain Johannes"]["ar"], [6])

    def test_existing_article_exclusion_beats_direct_and_explicit(self):
        index = self.fixture()
        apply_gallery_eligibility(index, {"4":{"excludedArtists":["Axl Rose"],"galleryPerformers":["Axl Rose"]}})
        self.assertNotIn(3,index["artists"]["axl-rose"]["ga"])

    def test_no_inheritance_from_associations_not_direct(self):
        index = self.fixture()
        index["artists"]["guns-n-roses"]["da"] = []
        apply_gallery_eligibility(index)
        self.assertEqual(index["artists"]["axl-rose"]["ga"], [3])
        self.assertEqual(index["artists"]["slash"]["ga"], [])

    def test_registry_requires_sources_and_exact_bounds(self):
        row = dict(load_membership_periods()[0])
        for bad in (dict(row, sourceUrls=[]), dict(row, **{"from":"1985"}),
                    dict(row, through="1985-01-01")):
            with self.assertRaises(ValueError):
                apply_gallery_eligibility(self.fixture(), periods=[bad])


if __name__ == "__main__":
    unittest.main()
