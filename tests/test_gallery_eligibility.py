import copy
import unittest

from concert_calendar.gallery_eligibility import apply_gallery_eligibility, load_membership_periods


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
