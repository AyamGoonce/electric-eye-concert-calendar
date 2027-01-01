import copy
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from concert_calendar.genre_reviewed_bills import (
    METHOD, enrich_from_reviewed_bills, load_reviewed_bills, reviewed_genres_for_row,
)
from concert_calendar.genres import load_reviewed_mappings, enrich_event_genres
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data
from concert_calendar.genre_release_audit import genre_release_audit

ROCK = "Rock / Indie / Punk"
JAZZ = "Jazz / Blues"


class ReviewedBills(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "review.json"

    def setup_fixture(self, single=False):
        e = ConcertEvent(date="2027-01-02",headliner="Reviewed Test Trio",
            venue="Venue",city="Paris",department="75",
            co_headliners=[] if single else ["Guest A"],
            openers=[] if single else ["Guest A","Opening Act"],
            sold_out=True,ticket_status="sold_out",ticket_url="https://example.com/ticket",
            genre_evidence=[])
        e._public_id="abc";e._state_identity="statekey"
        row=event_to_data(e)
        artist=lambda a,gs:{"artist":a,"identity":f"Exact {a}","confidence":"high",
            "genres":gs,"evidence":[{"url":"https://example.com/catalogue","type":"official_bio","fact":"Verified identity and genre"}]}
        entry={"bill":{k:row[k] for k in ("i","d","h","v","c","st","o","ch","f") if k in row},
            "event_source":"https://example.com/event","review_date":"2027-01-01",
            "artists":[artist(e.headliner,[ROCK])]+([] if single else [artist("Guest A",[JAZZ]),artist("Opening Act",[ROCK])])}
        self.save(entry)
        report={"total":1,"blank":1,"populated":0,"blank_no_raw":1,"conflict_count":0,
                "unresolved_artists":[{"artist":e.headliner,"affected_events":1}]}
        state={"events":{"statekey":{"public_id":"abc","genre":None,"first_seen":"preserve"}}}
        return e,row,entry,report,state

    def save(self,entry):
        self.path.write_text(json.dumps({"version":1,"events":[entry]}))

    def test_fill_complete_bill_only_and_preserve_every_other_public_field(self):
        e,before,entry,report,state=self.setup_fixture()
        prior=copy.deepcopy(state)
        result=enrich_from_reviewed_bills([e],report,state,self.path)
        after=event_to_data(e)
        self.assertEqual(after["x"],[ROCK,JAZZ])
        self.assertEqual({k:v for k,v in after.items() if k not in ("x","gx")},
                         {k:v for k,v in before.items() if k not in ("x","gx")})
        prior["events"]["statekey"]["genre"]=ROCK
        self.assertEqual(state,prior)
        self.assertEqual(result[METHOD],1)
        self.assertEqual(result["blank"],0)
        self.assertEqual(result["blank_no_raw"],0)
        self.assertFalse(genre_release_audit([e],result,[after],[before])["provenance_defects"])

    def test_changed_identity_source_evidence_and_existing_classification_fail_closed(self):
        for field,value in (("genre","Rock"),("genre_evidence",[{"raw":"Rock"}]),
          ("festival_name","Festival"),("_public_id","different"),("date","2027-01-03"),
          ("headliner","Different act"),("venue","Different venue"),("openers",["Unknown"]),
          ("start_time","20:30"),("genre_public",JAZZ),("_state_identity","missing")):
            with self.subTest(field=field):
                e,_,_,report,state=self.setup_fixture()
                setattr(e,field,value)
                before=copy.deepcopy(e);state_before=copy.deepcopy(state)
                result=enrich_from_reviewed_bills([e],report,state,self.path)
                self.assertEqual(e,before)
                self.assertEqual(state,state_before)
                self.assertEqual(result[METHOD],0)

    def test_manual_conflict_blocks(self):
        _,row,entry,_,_=self.setup_fixture()
        mappings=load_reviewed_mappings()
        from concert_calendar.deduplication import normalize_artist_component
        mappings["overrides"][normalize_artist_component(entry["bill"]["h"]) ]={"genre":JAZZ}
        self.assertEqual(reviewed_genres_for_row(row,load_reviewed_bills(self.path),mappings),[])

    def test_invalid_missing_duplicate_or_unknown_genres(self):
        for failure in ("incomplete","duplicate_artist","duplicate_event","unknown"):
            with self.subTest(failure=failure):
                _,_,entry,_,_=self.setup_fixture()
                rows=[entry]
                if failure=="incomplete":entry["artists"].pop()
                elif failure=="duplicate_artist":entry["artists"].append(entry["artists"][0])
                elif failure=="duplicate_event":rows.append(entry)
                else:entry["artists"][0]["genres"]=["unknown"]
                self.path.write_text(json.dumps({"version":1,"events":rows}))
                with self.assertRaises(ValueError):load_reviewed_bills(self.path)

    def test_composite_distinct_member_union_manual_guard(self):
        e,_,entry,_,_=self.setup_fixture()
        e.headliner="Artist One + Artist Two";e.co_headliners=[];e.openers=[]
        row=event_to_data(e)
        entry["bill"]={k:row[k] for k in ("i","d","h","v","c","st","o","f")}
        parts=copy.deepcopy(entry["artists"][:2]);parts[0]["artist"]="Artist One";parts[1]["artist"]="Artist Two"
        group=copy.deepcopy(parts[0]);group.update(artist=e.headliner,scope="composite_billing",genres=[ROCK,JAZZ],components=parts)
        entry["artists"]=[group];self.save(entry)
        records=load_reviewed_bills(self.path);mappings=load_reviewed_mappings()
        self.assertEqual(reviewed_genres_for_row(row,records,mappings),[ROCK,JAZZ])
        from concert_calendar.deduplication import normalize_artist_component
        mappings["overrides"][normalize_artist_component("Artist Two")]={"genre":ROCK}
        self.assertEqual(reviewed_genres_for_row(row,records,mappings),[])
        group["genres"]=[ROCK];self.save(entry)
        with self.assertRaises(ValueError):load_reviewed_bills(self.path)

    def test_exact_reviewed_raw_conflict_preserves_raw_evidence(self):
        e,_,entry,_,state=self.setup_fixture(single=True)
        e.genre="Rock";e.genre_evidence=[{"raw":"Rock","source":"Promoter"},{"raw":"Pop","source":"Venue"}]
        report=enrich_event_genres([e]);self.assertEqual(report["conflict_count"],1)
        before=event_to_data(e);raw_before=copy.deepcopy(e.genre_evidence)
        entry["artists"][0]["genres"]=[ROCK,"Pop"]
        entry["reconcile_raw"]={"genre":"Rock","evidence":raw_before,"reason":"Official exact event identifies both styles."}
        self.save(entry)
        result=enrich_from_reviewed_bills([e],report,state,self.path)
        self.assertEqual(e.genre,"Rock");self.assertEqual(e.genre_evidence,raw_before)
        self.assertEqual(e.genres_public,[ROCK,"Pop"])
        self.assertEqual(result["conflict_count"],0);self.assertEqual(result["blank_no_raw"],0)
        self.assertEqual(result["blank"],0);self.assertEqual(result["conflicts"],[])
        self.assertFalse(genre_release_audit([e],result,[event_to_data(e)],[before])["provenance_defects"])

    def test_raw_conflict_requires_exact_source_and_no_manual(self):
        e,_,entry,_,_=self.setup_fixture(single=True)
        e.genre="Rock";e.genre_evidence=[{"raw":"Rock","source":"Promoter"},{"raw":"Pop","source":"Venue"}]
        enrich_event_genres([e]);row=event_to_data(e)
        entry["artists"][0]["genres"]=[ROCK,"Pop"];entry["reconcile_raw"]={"genre":"Rock","evidence":copy.deepcopy(e.genre_evidence),"reason":"Exact venue confirms both."}
        self.save(entry);records=load_reviewed_bills(self.path);mappings=load_reviewed_mappings()
        raw={"genre":e.genre,"genre_evidence":e.genre_evidence}
        self.assertEqual(reviewed_genres_for_row(row,records,mappings,raw),[ROCK,"Pop"])
        self.assertEqual(reviewed_genres_for_row(row,records,mappings),[])
        new=copy.deepcopy(raw);new["genre_evidence"][1]["source"]="Changed"
        self.assertEqual(reviewed_genres_for_row(row,records,mappings,new),[])
        from concert_calendar.deduplication import normalize_artist_component
        mappings["overrides"][normalize_artist_component(e.headliner)]={"genre":ROCK}
        self.assertEqual(reviewed_genres_for_row(row,records,mappings,raw),[])
        entry["reconcile_raw"]["evidence"][1]["raw"]="Unmapped taxonomy";self.save(entry)
        with self.assertRaises(ValueError):load_reviewed_bills(self.path)

    def test_repository_reviewed_data(self):
        self.assertGreater(len(load_reviewed_bills()),0)
