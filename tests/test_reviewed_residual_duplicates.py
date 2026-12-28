"""Regression coverage for independently corroborated residual duplicate bookings."""
import unittest
from copy import deepcopy

from concert_calendar.deduplication import (
    deduplicate_events, _reconcile_unique_cross_source_name_variants,
    _reconcile_verified_publication_survivors,
)
from concert_calendar.models import ConcertEvent


def event(title, source, **kwargs):
    return ConcertEvent("2027-01-21", title, "Petit Bain", "Paris", "75",
                        source_names=[source], **kwargs)


def pair():
    return [
        event("DesertTGirlz", "Petit Bain", openers=["Graphy-T", "Koj"],
              ticket_url="https://petitbain.org/evenement/desertgirlz/",
              image_url="https://petitbain.org/image.png", first_seen="2026-11-02"),
        event("DeserTGirlZ + Graphy-T + Koj", "DICE", start_time="19:30",
              ticket_url="https://dice.fm/event/6b0daaca092d87000120aca9",
              performers=["DeserTGirlZ + Graphy-T + Koj"]),
    ]


class ReviewedResidualDuplicates(unittest.TestCase):
    def test_exact_support_bill_corroborates_repeated_letter(self):
        official, other = pair()
        result = deduplicate_events([other, official])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].headliner.casefold(), "deserttgirlz")
        self.assertEqual(result[0].openers, ["Graphy-T", "Koj"])
        self.assertEqual(result[0].start_time, "19:30")
        self.assertEqual(result[0].image_url, official.image_url)
        self.assertEqual(result[0].ticket_url, official.ticket_url)
        self.assertEqual(set(result[0].source_names), {"DICE", "Petit Bain"})
        self.assertNotIn(other.headliner, result[0].performers or [])

    def test_requires_exact_two_supports_and_independent_source(self):
        for changes in (
            {"headliner": "DeserTGirlZ + Graphy-T + Another Act"},
            {"headliner": "DeserTGirlZ + Graphy-T"},
            {"headliner": "DeserXGirlZ + Graphy-T + Koj"},
            {"source_names": ["Petit Bain"]},
            {"performance_marker": "late show"},
            {"date": "2027-01-22"},
        ):
            with self.subTest(changes=changes):
                official, other = pair()
                for key, value in changes.items():
                    setattr(other, key, value)
                self.assertEqual(len(_reconcile_unique_cross_source_name_variants(
                    [official, other])), 2)

    def test_different_times_remain_separate(self):
        official, other = pair()
        official.start_time = "17:00"
        self.assertEqual(len(_reconcile_unique_cross_source_name_variants(
            [official, other])), 2)

    def test_no_merge_if_third_same_day_listing(self):
        official, other = pair()
        self.assertEqual(len(_reconcile_unique_cross_source_name_variants(
            [official, other, event("Unrelated show", "Petit Bain")])), 3)


# Snapshot of the affected published records; the source names are inferred
# from their venue/ticket routes for this regression fixture.
import json
SNAPSHOT = json.loads(r'''
[
    {"date":"2027-01-21","headliner":"DeserTGirlZ + Graphy-T + Koj","venue":"Petit Bain","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://dice.fm/event/6b0daaca092d87000120aca9","source_names":["DICE"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-12-01T00:10:51Z","event_title":null},
    {"date":"2027-01-21","headliner":"DesertTGirlz","venue":"Petit Bain","city":"Paris","department":"75","openers":["Graphy-T","Koj"],"co_headliners":null,"promoters":[],"ticket_url":"https://petitbain.org/evenement/desertgirlz/","source_names":["Petit Bain"],"start_time":null,"image_url":"https://petitbain.org/wp-content/uploads/2026/11/dtgz-tests-v5-plan-de-travail-1-02-800x800.png","image_source":"Petit Bain","first_seen":"2026-11-02T21:47:21Z","event_title":null},
    {"date":"2027-01-26","headliner":"Création Hommage À Laurent Voulzy – Voulzy Collection","venue":"Café de la Danse","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://billetterie.seetickets.fr/voulzy-collection-creation-hommage-concert-cafe-de-la-danse-paris-26-janvier-2027-css5-festivaldemarne-pg101-ri12005585.html","source_names":["Café de la Danse"],"start_time":"20:00","image_url":"https://www.cafedeladanse.com/app/uploads/2026/11/VISUEL_952x579px_LIGHT.png","image_source":"Café de la Danse","first_seen":"2026-11-12T11:25:48Z","event_title":null},
    {"date":"2027-01-26","headliner":"Voulzy Collection (création hommage)","venue":"Café de la Danse","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://dice.fm/event/6aedd6116d330600016e7841","source_names":["DICE"],"start_time":"20:00","image_url":null,"image_source":null,"first_seen":"2026-11-09T16:04:27Z","event_title":null},
    {"date":"2027-02-15","headliner":"The Tallest Man On Earth","venue":"La Gaîté Lyrique","city":"Paris","department":"75","openers":["Sofia HK"],"co_headliners":null,"promoters":["Radical Production"],"ticket_url":"https://radical-production.trium.fr/fr/t/-/event/69720","source_names":["Radical Production"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-09-08T14:10:31Z","event_title":null},
    {"date":"2027-02-15","headliner":"The Tallest Man On Earth (Just Beyond Endless Mountain)","venue":"La Gaîté Lyrique","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://www.gaite-lyrique.net/agenda/2027/the-tallest-man-on-earth/","source_names":["La Gaîté Lyrique"],"start_time":null,"image_url":"https://osuny-1b4da.kxcdn.com/n2rmu63tty2gu7kuwtuamx3kt17o?width=1280&height=720&fit=inside&quality=80","image_source":"La Gaîté Lyrique","first_seen":"2026-09-08T14:10:31Z","event_title":null},
    {"date":"2027-04-09","headliner":"Houle + Cân Bardd + Galibot","venue":"La Machine du Moulin Rouge","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":["Garmonbozia"],"ticket_url":"https://web.digitick.com/houle-can-bardd-galibot-concert-dark-metal-css5-garmonbozia-pg51-ei1136263.html","source_names":["Garmonbozia"],"start_time":null,"image_url":null,"image_source":null,"first_seen":"2026-10-14T12:03:31Z","event_title":null},
    {"date":"2027-04-09","headliner":"La Houle","venue":"La Machine du Moulin Rouge","city":"Paris","department":"75","openers":[],"co_headliners":["Galibot","Cân Bardd"],"promoters":[],"ticket_url":"https://www.lamachinedumoulinrouge.com/evenement/houle-can-bardd-galibot/","source_names":["La Machine du Moulin Rouge"],"start_time":"18:30","image_url":"https://www.lamachinedumoulinrouge.com/wp-content/uploads/2026/10/houle-paris-header-1000x523.png","image_source":"La Machine du Moulin Rouge","first_seen":"2026-10-14T12:03:31Z","event_title":null},
    {"date":"2027-05-08","headliner":"Thurston Moore - Nouvelle Date !","venue":"Bal Chavaux","city":"Montreuil","department":"93","openers":[],"co_headliners":null,"promoters":["La Marbrerie"],"ticket_url":"https://balchavaux.fr/agenda/thurston-moore-nouvelle-date","source_names":["Bal Chavaux"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-12-14T13:19:32Z","event_title":null},
    {"date":"2027-05-08","headliner":"Thurston Moore Group","venue":"Bal Chavaux","city":"Montreuil","department":"93","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://dice.fm/event/6b1bcb82fae8600001f2f05f","source_names":["DICE"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-12-11T18:05:52Z","event_title":null},
    {"date":"2027-05-09","headliner":"Thurston Moore Group","venue":"Bal Chavaux","city":"Montreuil","department":"93","openers":[],"co_headliners":null,"promoters":["La Marbrerie"],"ticket_url":"https://balchavaux.fr/agenda/gonzai-night-thurston-moore-group","source_names":["Bal Chavaux"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-12-01T12:07:53Z","event_title":"Gonzaï Night : Thurston Moore group"},
    {"date":"2027-12-11","headliner":"Camel Power Club","venue":"Le Trianon","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://www.letrianon.fr/fr/programmation/camel-power-club/","source_names":["Le Trianon"],"start_time":"20:00","image_url":"https://www.letrianon.fr/wp-content/uploads/camel-power-club-trianon.jpg","image_source":"Le Trianon","first_seen":"2026-12-10T11:51:46Z","event_title":null},
    {"date":"2027-12-11","headliner":"Camel Power Club in Paris","venue":"Le Trianon","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":[],"ticket_url":"https://dice.fm/event/6ad75569221cc5000130f53e","source_names":["DICE"],"start_time":"19:30","image_url":null,"image_source":null,"first_seen":"2026-11-09T16:04:27Z","event_title":null},
    {"date":"2027-12-13","headliner":"Theodora","venue":"Accor Arena","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":["AEG Presents France"],"ticket_url":"https://billetterie.accorarena.com/fr/manifestation/theodora-billet/idmanif/681963/codtypadh/FTT/numadh/01/codeconf/FTMS01","source_names":["Accor Arena"],"start_time":"20:00","image_url":"https://www.accorarena.com/uploads/aha/originals/59a6aa8c-4e02-472c-8299-1ef4a0659f95.jpg","image_source":"Accor Arena","first_seen":"2026-12-14T13:19:32Z","event_title":null},
    {"date":"2027-12-13","headliner":"THEODORA – Paris","venue":"Accor Arena","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":["AEG Presents France"],"ticket_url":"https://www.aegpresents.fr/event/theodora-paris/","source_names":["AEG Presents France"],"start_time":null,"image_url":null,"image_source":null,"first_seen":"2026-12-16T11:33:49Z","event_title":null},
    {"date":"2027-12-14","headliner":"Theodora","venue":"Accor Arena","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":["AEG Presents France"],"ticket_url":"https://billetterie.accorarena.com/fr/manifestation/theodora-billet/idmanif/681963/codtypadh/FTT/numadh/01/codeconf/FTMS01","source_names":["Accor Arena"],"start_time":"20:00","image_url":"https://www.accorarena.com/uploads/aha/originals/59a6aa8c-4e02-472c-8299-1ef4a0659f95.jpg","image_source":"Accor Arena","first_seen":"2026-12-14T13:19:32Z","event_title":null},
    {"date":"2027-12-14","headliner":"THEODORA – Paris","venue":"Accor Arena","city":"Paris","department":"75","openers":[],"co_headliners":null,"promoters":["AEG Presents France"],"ticket_url":"https://www.aegpresents.fr/event/theodora-paris/","source_names":["AEG Presents France"],"start_time":null,"image_url":null,"image_source":null,"first_seen":"2026-12-16T11:33:49Z","event_title":null}
]
''')


class ReviewedSourcePairs(unittest.TestCase):
    def test_snapshot_reconciles_eight_duplicates_and_keeps_both_dates(self):
        events = [ConcertEvent(**fields) for fields in deepcopy(SNAPSHOT)]
        result = deduplicate_events(events)
        self.assertEqual(len(result), len(events) - 8)
        self.assertEqual({e.date for e in result if "thurston moore" in e.headliner.lower()},
                         {"2027-05-08", "2027-05-09"})
        self.assertEqual({e.date for e in result if "theodora" in e.headliner.lower()},
                         {"2027-12-13", "2027-12-14"})
        houle = next(e for e in result if e.date == "2027-04-09")
        self.assertEqual(houle.headliner, "Houle")
        self.assertEqual(houle.co_headliners, ["Cân Bardd", "Galibot"])
        tallest = next(e for e in result if e.date == "2027-02-15")
        self.assertEqual(tallest.openers, ["Sofia HK"])
        self.assertIsNotNone(tallest.image_url)

    def test_reviewed_pairs_protect_other_date_and_new_route(self):
        rows = [r for r in deepcopy(SNAPSHOT) if r["date"] == "2027-12-11"]
        for change in ({"date": "2027-12-12"}, {"ticket_url": "https://dice.fm/event/different"},
                       {"start_time": "22:30"}, {"performance_marker": "late show"}):
            with self.subTest(change=change):
                events = [ConcertEvent(**fields) for fields in deepcopy(rows)]
                for key, value in change.items():
                    setattr(events[1], key, value)
                self.assertEqual(len(_reconcile_verified_publication_survivors(events)), 2)


if __name__ == "__main__":
    unittest.main()
