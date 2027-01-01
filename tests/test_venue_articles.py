import unittest

from concert_calendar.venue_articles import build_venue_article_associations


def entry(title, url, date="2026-01-01", labels=None):
    return {
        "title": {"$t": title},
        "published": {"$t": date + "T12:00:00.000Z"},
        "category": [
            {"term": label}
            for label in (labels or ["Concert Review"])
        ],
        "link": [
            {
                "rel": "alternate",
                "type": "text/html",
                "href": url,
            }
        ],
    }


class VenueArticleAssociationTests(unittest.TestCase):
    def test_base_aerienne_217_historical_reviews(self):
        from concert_calendar.venues import resolve_venue_name
        from concert_calendar.venue_index import build_venue_index
        from concert_calendar.venue_articles import MANUAL_REVIEW_URL_VENUES
        venue = 'Base Aérienne 217'
        for alias in (venue, 'BA 217', 'Base Aérienne de Brétigny'):
            self.assertEqual(venue, resolve_venue_name(alias))
        self.assertIsNone(resolve_venue_name('Download Paris'))
        entries = [entry('Artist @ Download Paris - June 15th, 2018', url)
                   for url in MANUAL_REVIEW_URL_VENUES]
        articles = build_venue_article_associations(entries)
        self.assertEqual(3, len(articles[venue]))
        record = build_venue_index([], articles=articles)[venue]
        self.assertTrue(record['mapReady'])
        self.assertEqual((48.598067, 2.329860), (record['lat'], record['lng']))

    def test_concert_date_is_not_blogger_publication_date(self):
        entries = [
            entry("Walter Trout @ La Cigale, Paris - May 26th, 2019",
                  "https://www.electriceyerock.com/trout.html", "2019-05-27"),
            entry("Kris Barras Band @ La Cigale, Paris - May 26th, 2019",
                  "https://www.electriceyerock.com/barras.html", "2019-05-28"),
            entry("A concert @ La Cigale, Paris - May 27th, 2019",
                  "https://www.electriceyerock.com/next.html", "2019-05-27"),
        ]
        records = build_venue_article_associations(entries, {"La Cigale"})["La Cigale"]
        self.assertEqual(["2019-05-27", "2019-05-26", "2019-05-26"],
                         [record["date"] for record in records])
        self.assertEqual({"2019-05-27", "2019-05-28"},
                         {record["publishedDate"] for record in records[1:]})

    def test_invalid_event_date_is_not_inferred_from_publication(self):
        record, diagnostics = build_venue_article_associations([
            entry("Ferals @ La Dame de Canton, Paris - Devember 19th, 2026",
                  "https://www.electriceyerock.com/ferals.html", "2026-12-19"),
        ], {"La Dame de Canton"}, include_diagnostics=True)
        self.assertEqual("", record["La Dame de Canton"][0]["date"])
        self.assertEqual("2026-12-19", record["La Dame de Canton"][0]["publishedDate"])
        self.assertEqual(1, len(diagnostics["unresolvedConcertDates"]))


    def test_structured_review_resolves_known_venue(self):
        entries = [
            entry(
                "Artist @ Le Trianon, Paris – March 1st, 2026",
                "https://www.electriceyerock.com/2026/03/test.html",
            )
        ]

        result, diagnostics = build_venue_article_associations(
            entries,
            known_venues={"Le Trianon"},
            include_diagnostics=True,
        )

        self.assertEqual(len(result["Le Trianon"]), 1)
        self.assertEqual(
            result["Le Trianon"][0]["title"],
            "Artist @ Le Trianon, Paris – March 1st, 2026",
        )
        self.assertEqual(diagnostics["unresolvedReviews"], [])

    def test_historical_alias_resolves_to_canonical_venue(self):
        entries = [
            entry(
                "Artist @ Zénith, Paris - January 2nd, 2020",
                "https://www.electriceyerock.com/2020/01/test.html",
            )
        ]

        result = build_venue_article_associations(
            entries,
            known_venues={"Le Zénith Paris – La Villette"},
        )

        self.assertEqual(
            len(result["Le Zénith Paris – La Villette"]),
            1,
        )

    def test_former_venue_name_resolves_to_current_physical_identity(self):
        entries = [
            entry(
                "Artist @ Batofar, Paris - November 28th, 2014",
                "https://www.electriceyerock.com/2014/11/batofar.html",
            )
        ]

        result = build_venue_article_associations(
            entries,
            known_venues={"Le Bateau Phare"},
        )

        self.assertEqual(1, len(result["Le Bateau Phare"]))
        self.assertIn("@ Batofar", result["Le Bateau Phare"][0]["title"])

    def test_supersonic_rooms_resolve_separately_and_map(self):
        from concert_calendar.venue_index import build_venue_index

        entries = [
            entry("Flurp @ Supersonic (Club), Paris – December 21st, 2026",
                  "https://www.electriceyerock.com/club.html",
                  labels=["Concert Review", "Supersonic"]),
            entry("Band @ Supersonic Records, Paris – December 1st, 2026",
                  "https://www.electriceyerock.com/records.html",
                  labels=["Concert Review", "Supersonic", "Supersonic Records"]),
            entry("Another Band @ Supersonic Club, Paris – December 2nd, 2026",
                  "https://www.electriceyerock.com/club2.html"),
        ]
        articles, diagnostics = build_venue_article_associations(
            entries, include_diagnostics=True,
        )
        self.assertEqual(2, len(articles["Supersonic"]))
        self.assertEqual(1, len(articles["Supersonic Records"]))
        self.assertEqual([], diagnostics["unresolvedReviews"])
        self.assertEqual([], diagnostics["resolvedOutsideRegistry"])

        index = build_venue_index([], articles=articles)
        club = index["Supersonic"]
        records = index["Supersonic Records"]
        self.assertEqual("Supersonic", club["name"])
        self.assertEqual("Supersonic (Club)", club["displayName"])
        self.assertIn("supersonic club", club["aliases"])
        self.assertNotIn("supersonic club", records.get("aliases", []))
        self.assertTrue(club["mapReady"])
        self.assertTrue(records["mapReady"])
        self.assertNotEqual((club["lat"], club["lng"]),
                            (records["lat"], records["lng"]))
        self.assertEqual("9 rue Biscornet, 75012 Paris", club["address"])
        self.assertEqual("9 bis rue Biscornet, 75012 Paris", records["address"])
        self.assertEqual(18, club["mapZoom"])
        self.assertEqual(18, records["mapZoom"])

    def test_babour_sauvage_review_has_distinct_map_and_venue(self):
        from concert_calendar.venue_index import build_venue_index
        articles, diagnostics = build_venue_article_associations([
            entry("Dendana @ Babour Sauvage, Paris - December 27th, 2026",
                  "https://www.electriceyerock.com/2026/12/dendana-babour-sauvage-paris-december.html"),
            entry("Osees @ Cabaret Sauvage, Paris - May 15th, 2025",
                  "https://www.electriceyerock.com/cabaret.html"),
        ], include_diagnostics=True)
        self.assertEqual([], diagnostics["unresolvedReviews"])
        self.assertEqual([], diagnostics["resolvedOutsideRegistry"])
        self.assertEqual(1, len(articles["Babour Sauvage"]))
        self.assertEqual(1, len(articles["Cabaret Sauvage"]))
        index = build_venue_index([], articles=articles)
        babour = index["Babour Sauvage"]
        cabaret = index["Cabaret Sauvage"]
        self.assertTrue(babour["mapReady"])
        self.assertTrue(cabaret["mapReady"])
        self.assertNotEqual((babour["lat"], babour["lng"]), (cabaret["lat"], cabaret["lng"]))
        self.assertNotIn("babour sauvage", cabaret.get("aliases", []))
        self.assertEqual("59 boulevard Macdonald, 75019 Paris", babour["address"])

    def test_diabolus_exhibition_review_resolves_philharmonie(self):
        from concert_calendar.venues import resolve_venue_name

        venue = "Philharmonie de Paris"
        url = "https://www.electriceyerock.com/2024/07/metal-diabolus-in-musica.html"
        for spelling in ("La Philarmonie, Paris", "La Philarmonie de Paris",
                         "La Philharmonie de Paris", "La Philharmonie, Paris"):
            with self.subTest(spelling=spelling):
                articles, diagnostics = build_venue_article_associations([
                    entry("Exhibit: Metal - Diabolus In Musica @ " + spelling,
                          url, date="2024-07-25",
                          labels=["Concert Review", "Exhibit", "Exhibition", "Metal"]),
                ], include_diagnostics=True)
                self.assertEqual([url], [a["url"] for a in articles[venue]])
                self.assertEqual([], diagnostics["unresolvedReviews"])
                self.assertEqual([], diagnostics["resolvedOutsideRegistry"])
        self.assertEqual(venue, resolve_venue_name("Philharmonie de Paris"))

    def test_summerstage_central_park_review_short_names_resolve(self):
        from concert_calendar.venue_index import build_venue_index
        from concert_calendar.venues import resolve_venue_name

        entries = [
            entry("Simple Plan @ SummerStage, New York City - August 19th, 2026",
                  "https://www.electriceyerock.com/2026/08/simple-plan-capital-one-city-parks.html",
                  date="2026-08-19", labels=["Alternative Rock","Central Park","City Parks","Concerts","Live","New York","New York City","Photography","Pop","Pop Punk","Punk","Punk Rock","Reviews","Rock","Simple Plan","SummerStage"]),
            entry("3OH!3 @ SummerStage, New York City - August 19th, 2026",
                  "https://www.electriceyerock.com/2026/08/3oh3-capital-one-city-parks-foundation.html",
                  date="2026-08-19", labels=["3OH!3","Central Park","City Parks","Concerts","Electronic","Electropop","Hip-Hop","Live","New York","New York City","Photography","Pop","Reviews","Rock","SummerStage"]),
            entry("Bowling For Soup @ SummerStage, New York City - August 19th, 2026",
                  "https://www.electriceyerock.com/2026/08/bowling-for-soup-capital-one-city-parks.html",
                  date="2026-08-19", labels=["Bowling For Soup","Central Park","City Parks","Concerts","Live","New York","New York City","Photography","Pop","Pop Punk","Punk","Punk Rock","Reviews","Rock","SummerStage"]),
        ]
        articles, diagnostics = build_venue_article_associations(entries, include_diagnostics=True)
        venue = "SummerStage at Central Park"
        self.assertEqual(3, len(articles[venue]))
        self.assertEqual([], diagnostics["unresolvedReviews"])
        self.assertEqual([], diagnostics["resolvedOutsideRegistry"])
        self.assertEqual({e["link"][0]["href"] for e in entries},
                         {a["url"] for a in articles[venue]})
        index = build_venue_index([], articles=articles)
        self.assertTrue(index[venue]["mapReady"])
        self.assertEqual("New York", index[venue]["city"])
        self.assertEqual(3, len(index[venue]["articles"]))
        self.assertNotIn("SummerStage", index)
        self.assertEqual(venue, resolve_venue_name("Capital One City Parks Foundation SummerStage"))
        self.assertEqual(venue, resolve_venue_name("SummerStage at Central Park"))

    def test_summerstage_without_central_park_evidence_remains_unresolved(self):
        articles, diagnostics = build_venue_article_associations([
            entry("Artist @ SummerStage, New York City - August 19th, 2026",
                  "https://www.electriceyerock.com/other-summerstage.html",
                  labels=["Concert Review", "SummerStage", "Brooklyn"]),
        ], known_venues={"SummerStage at Central Park"}, include_diagnostics=True)
        self.assertEqual([], articles["SummerStage at Central Park"])
        self.assertEqual(1, len(diagnostics["unresolvedReviews"]))

    def test_non_review_is_ignored(self):
        entries = [
            entry(
                "Artist announces Paris show",
                "https://www.electriceyerock.com/2026/01/news.html",
                labels=["News"],
            )
        ]

        result, diagnostics = build_venue_article_associations(
            entries,
            known_venues={"Bataclan"},
            include_diagnostics=True,
        )

        self.assertEqual(result["Bataclan"], [])
        self.assertEqual(diagnostics["concertReviews"], 0)

    def test_unresolved_review_is_reported_not_guessed(self):
        entries = [
            entry(
                "Artist @ Imaginary Hall, Paris – March 1st, 2026",
                "https://www.electriceyerock.com/2026/03/unknown.html",
            )
        ]

        result, diagnostics = build_venue_article_associations(
            entries,
            known_venues={"Bataclan"},
            include_diagnostics=True,
        )

        self.assertEqual(result["Bataclan"], [])
        self.assertEqual(
            diagnostics["unresolvedReviews"],
            [
                {
                    "title": "Artist @ Imaginary Hall, Paris – March 1st, 2026",
                    "venue": "Imaginary Hall",
                    "city": "Paris",
                }
            ],
        )

    def test_news_signing_resolves_venue_without_changing_news_classification(self):
        from concert_calendar.content_index import classify_article
        from concert_calendar.venue_index import build_venue_index

        title = "Renaud (dédicaces) @ FNAC Bercy Village, Paris - 8 décembre, 2026"
        url = "https://www.electriceyerock.com/2026/12/renaud-dedicaces-fnac-bercy-village.html"
        labels = ["Dédicaces", "FNAC", "In-Store", "News", "Paris", "Renaud", "Signing"]
        articles, diagnostics = build_venue_article_associations([
            entry(title, url, date="2026-12-09", labels=labels),
        ], include_diagnostics=True)
        self.assertEqual("news", classify_article(title, labels))
        self.assertEqual([url], [a["url"] for a in articles["FNAC Bercy Village"]])
        self.assertEqual("2026-12-08", articles["FNAC Bercy Village"][0]["date"])
        self.assertEqual("2026-12-09", articles["FNAC Bercy Village"][0]["publishedDate"])
        self.assertEqual(0, diagnostics["concertReviews"])
        self.assertEqual(1, diagnostics["associatedVenueEventReports"])
        self.assertTrue(build_venue_index([], articles=articles)["FNAC Bercy Village"]["mapReady"])

    def test_all_requested_event_labels_are_eligible_but_not_ordinary_news(self):
        title = "Artist @ Salle Pleyel, Paris - May 20th, 2024"
        labels = ["Exposition", "Exhibit", "Exhibition", "Dédicaces", "Signing", "Convention"]
        for label in labels:
            with self.subTest(label=label):
                articles = build_venue_article_associations([
                    entry(title, "https://www.electriceyerock.com/event.html", labels=["News", label]),
                ], known_venues={"Salle Pleyel"})
                self.assertEqual(1, len(articles["Salle Pleyel"]))
        articles = build_venue_article_associations([
            entry(title, "https://www.electriceyerock.com/news.html", labels=["News"]),
            entry(title, "https://www.electriceyerock.com/related.html", labels=["News", "Signing announcement"]),
        ], known_venues={"Salle Pleyel"})
        self.assertEqual([], articles["Salle Pleyel"])

    def test_event_requires_a_complete_house_title_and_real_date(self):
        invalid_titles = [
            "Artist announces signing at Salle Pleyel",
            "Artist @ Salle Pleyel, Paris",
            "Artist @ Salle Pleyel - May 20th, 2024",
            "Artist @ Salle Pleyel, Paris - February 30th, 2024",
            "Artist @ Salle Pleyel, Paris - May 20th, 2024 and May 21st, 2024",
        ]
        articles = build_venue_article_associations([
            entry(title, "https://www.electriceyerock.com/event-" + str(i) + ".html", labels=["News", "Signing"])
            for i, title in enumerate(invalid_titles)
        ], known_venues={"Salle Pleyel"})
        self.assertEqual([], articles["Salle Pleyel"])

    def test_explicit_hellfest_review_without_at_sign(self):
        entries = [
            entry(
                "Hellfest 2026",
                "https://www.electriceyerock.com/2026/06/hellfest-2026.html",
            )
        ]

        result = build_venue_article_associations(
            entries,
            known_venues={"Hellfest"},
        )

        self.assertEqual(len(result["Hellfest"]), 1)


if __name__ == "__main__":
    unittest.main()
