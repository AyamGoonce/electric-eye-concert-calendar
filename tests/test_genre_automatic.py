import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from concert_calendar.genre_automatic import (
    METHOD_ARTIST, METHOD_PROGRAMME, ALBUM_OWNED, Deferred, _anchor_plan, _cached,
    _valid_artist, _wikidata_genre, enrich_automatic_genres,
    parse_supersonic_programme, reviewed_artist_seeds,
)
from concert_calendar.genres import enrich_event_genres
from concert_calendar.genre_release_audit import genre_release_audit
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data
from concert_calendar.event_state import reconcile_state

ROCK = "Rock / Indie / Punk"
JAZZ = "Jazz / Blues"
MBID = "7d3b1b5b-039a-4102-906f-221c2d5a4969"
URL = "https://supersonic-club.fr/evenement/test-original-lineup/"
DATE = "2027-10-10"


def seed(name, genre=ROCK, *, scope="artist", source="artist_label", url=None):
    return {"artist":name, "identity": "Reviewed identity " + name,
            "confidence":"high", "scope":scope, "genres":[genre],
            "evidence":[{"url":url or "https://label.example/" + name.replace(" ", "-"),
                         "type":source, "fact":"Verified artist genre"}]}


def seeds(*rows):
    return {"historical-event": ({}, {row["artist"]:row for row in rows})}


def concert(name="Future Alpha", **kwargs):
    e=ConcertEvent(date=DATE, headliner=name, venue="Supersonic", city="Paris",
                   department="75", ticket_url=URL, source_names=["Supersonic"],
                   sold_out=True, ticket_status="sold_out", **kwargs)
    return e


def claim(value):
    return {"rank":"normal", "mainsnak":{"datavalue":{"value":value}}}


def wd_artist(name="Future Alpha", *, mbid=MBID, genres=("Q1",), klass="Q215380"):
    return {"id":"Q123", "labels":{"en":{"value":name}}, "claims":{
        "P31":[claim({"id":klass})], "P434":[claim(mbid)],
        "P136":[claim({"id":g}) for g in genres],
    }}


def index(name="Future Alpha", slug="future-alpha"):
    return {"artists":{slug:{"n":name, "al":[], "da":[0],
                             "identity":{"ambiguityClass":"distinctive"}}}}


def registry(name="Future Alpha", slug="future-alpha"):
    return {"schemaVersion":1, "artists":{slug:{"name":name,
        "anchors":{"musicbrainz":MBID}, "musicbrainz":MBID, "wikidata":"Q123", "links":{}}}}


class FixtureClient:
    def __init__(self, *, html=None, wd=None, fail=False):
        self.html=html
        self.wd=wd or wd_artist()
        self.fail=fail
        self.count=0

    def get(self, url, **kwargs):
        self.count+=1
        if self.fail: raise Deferred("provider unavailable")
        if kwargs.get("kind")=="html": return self.html
        if url==ALBUM_OWNED: return {"schema_version":1,"artists":{},"releases":{}}
        return registry()

    def wikidata(self, **params):
        self.count+=1
        if self.fail: raise Deferred("provider unavailable")
        if params["ids"]=="Q123": return {"entities":{"Q123":self.wd}}
        return {"entities":{"Q1":{"labels":{"en":{"value":"indie rock"}}},
                            "Q2":{"labels":{"en":{"value":"jazz"}}}}}


def page(title="Future Alpha + Future Beta", date=DATE, extra="", second=True,
         label="Grunge rock 2000’s – Test Records – France", duplicate=False):
    return f'''<div class="wrap-event"><h1 class="evenement-title">{title}</h1>
             <div class="evenement-date"><time datetime="{date}"></time></div>
             <div class="evenement-venue">Supersonic</div></div>
             <div class="evenement-description">
             <p>Cette soirée plaira aux fans de… Metallica</p>
             <p>🚀 FUTURE ALPHA (22h30)</p><p>({label})</p>
             {"<p>🚀 FUTURE BETA (21h30)</p><p>(Heavy blues – Paris, FR)</p>" if second else ""}
             {"<p>🚀 FUTURE ALPHA (19h30)</p><p>(Jazz – Paris, FR)</p>" if duplicate else ""}
             {extra}</div>'''


class AutomaticGenre(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache=Path(self.tmp.name)/"cache.json"

    def run_pass(self, events, *, seed_records=None, enabled=False, client=None,
                 content_index=None, reg=None, now=1800000000, prior=None):
        report=enrich_event_genres(events)
        state=reconcile_state(events, prior, now=datetime(2027,1,1,tzinfo=timezone.utc))
        before=[event_to_data(e) for e in events]
        old=copy.deepcopy(state)
        result=enrich_automatic_genres(events, content_index or {}, report, state,
                    enabled=enabled, cache_path=self.cache,
                    client=client, registry=reg, seed_records=seed_records or {}, now=now)
        after=[event_to_data(e) for e in events]
        for a,b in zip(after,before):
            self.assertEqual({k:v for k,v in a.items() if k not in ("x","gx")},
                             {k:v for k,v in b.items() if k not in ("x","gx")})
        for e in events:
            if e.genre_method in (METHOD_ARTIST, METHOD_PROGRAMME):
                old["events"][e._state_identity]["genre"]=e.genre_public
        self.assertEqual(state,old)
        self.assertFalse(genre_release_audit(events,result,after,before)["provenance_defects"])
        return result,state

    def test_change_date_and_venue_reuses_artist_specific_fact_not_event_review(self):
        first=concert()
        first.venue="Le Trianon"
        rows=seeds(seed("Future Alpha"))
        r,state=self.run_pass([first],seed_records=rows)
        self.assertEqual(first.genre_public,ROCK)
        self.assertEqual(r[METHOD_ARTIST],1)
        second=concert()
        second.date="2027-12-01"
        second.venue="La Maroquinerie"
        r,_=self.run_pass([second],seed_records=rows)
        self.assertNotEqual(first._public_id,second._public_id)
        self.assertEqual(second.genre_public,ROCK)
        # Exact event review, unlike an artist profile, may not seed the next show.
        self.assertEqual(reviewed_artist_seeds(seeds(seed("Future Alpha",source="official_event"))),{})

    def test_complete_bill_union_and_incomplete_bill_remains_blank(self):
        rows=seeds(seed("Future Alpha"),seed("Future Beta",JAZZ))
        e=concert(co_headliners=["Future Beta"],performers=["Future Alpha","Future Beta"])
        r,_=self.run_pass([e],seed_records=rows)
        self.assertEqual(e.genres_public,[ROCK,JAZZ])
        self.assertEqual(r["blank"],0)
        e=concert(co_headliners=["Future Beta"],openers=["Unknown Support"])
        r,_=self.run_pass([e],seed_records=rows)
        self.assertEqual(r["blank"],1)
        self.assertIsNone(e.genre_public)

    def test_withhold_conflicting_seed_and_programme_and_mononym(self):
        one=seed("Future Alpha")
        other=seed("Future Alpha",JAZZ)
        self.assertEqual(reviewed_artist_seeds({
            "a":({},{"a":one}), "b":({},{"b":other})}),{})
        self.assertEqual(reviewed_artist_seeds(seeds(seed("Future Alpha",scope="event_programme"))),{})
        self.assertEqual(reviewed_artist_seeds(seeds(seed("Future"))),{})
        e=concert()
        self.run_pass([e],seed_records=seeds(one),content_index={"artists":{
            "future-alpha":{"n":"Future Alpha","identity":{"ambiguityClass":"homonym"}}}})
        self.assertIsNone(e.genre_public)

    def test_retained_source_manual_raw_conflict_and_changed_support(self):
        rows=seeds(seed("Future Alpha"))
        source=concert(genre="Jazz")
        conflict=concert(genre="unrecognized taxonomy")
        festival=concert(festival_name="Festival")
        opaque=concert(co_headliners=["Unknown Support"],performers=["Future Alpha"])
        for event in (source,conflict,festival,opaque):
            self.run_pass([event],seed_records=rows)
            self.assertNotIn(event.genre_method,(METHOD_ARTIST,METHOD_PROGRAMME))
        self.assertEqual(source.genre_public,JAZZ)

    def test_official_programme_strict_date_bill_and_explicit_labels(self):
        e=concert(co_headliners=["Future Beta"],performers=["Future Alpha","Future Beta"])
        names=["Future Alpha","Future Beta"]
        result=parse_supersonic_programme(page(),e,names)
        self.assertEqual(set(result["genres"]),{ROCK,JAZZ})
        for html in (page(date="2027-11-10"),page(title="Future Alpha"),
                     page(second=False),page(duplicate=True),
                     page(label="Inspired by grunge rock"),
                     page(extra="<p>🚀 EXTRA ACT (21h30)</p><p>(Rock – France)</p>")):
            self.assertIsNone(parse_supersonic_programme(html,e,names))
        client=FixtureClient(html=page())
        r,_=self.run_pass([e],enabled=True,client=client)
        self.assertEqual(e.genre_method,METHOD_PROGRAMME)
        self.assertEqual(set(e.genres_public),{ROCK,JAZZ})
        self.assertEqual(client.count,1)
        e=concert(co_headliners=["Future Beta"],performers=["Future Alpha","Future Beta"])
        offline=FixtureClient(fail=True)
        self.run_pass([e],enabled=True,client=offline,now=1800000100)
        self.assertEqual(e.genre_method,METHOD_PROGRAMME)
        self.assertEqual(offline.count,0) # positive exact bill cache

    def test_new_morning_per_formation_genres_and_exact_full_event(self):
        import json
        from concert_calendar.genre_automatic import parse_new_morning_programme
        e=concert(co_headliners=["Future Beta"], performers=["Future Alpha","Future Beta"])
        e.venue="New Morning"
        e.source_names=["New Morning"]
        e.ticket_url="https://www.newmorning.com/20271010-1234-future-alpha.html"
        event={"@type":"Event","name":"Future Alpha + Future Beta","startDate":DATE+"T20:30",
               "location":{"name":"New Morning"},
               "performer":[{"@type":"MusicGroup","name":n} for n in ["Future Alpha","Future Beta"]]}
        def markup(current):
            return '<script type="application/ld+json">'+json.dumps(current)+'</script>'+"""
            <div class="ev-formation-entete"><h3 class="ev-formation-nom">Future Alpha</h3>
            <div class="ev-styles"><a href="recherche?s=Groove">Groove</a><a href="recherche?s=Jazz">Jazz</a></div></div>
            <div class="ev-formation-entete"><h3 class="ev-formation-nom">Future Beta</h3>
            <div class="ev-styles"><a href="recherche?s=Rap%20%2F%20Hip-Hop">Rap / Hip-Hop</a></div></div>"""
        html=markup(event)
        rec=parse_new_morning_programme(html,e,["Future Alpha","Future Beta"])
        self.assertEqual(set(rec["genres"]),{JAZZ,"Hip-hop / Rap"})
        for bad in (dict(event,startDate="2027-10-11"),dict(event,performer=event["performer"][:1]),
                    dict(event,location={"name":"Wrong Venue"})):
            self.assertIsNone(parse_new_morning_programme(markup(bad),e,["Future Alpha","Future Beta"]))
        self.assertIsNone(parse_new_morning_programme(html.replace("Future Beta</h3>","Unknown Act</h3>"),
                                                      e,["Future Alpha","Future Beta"]))
        r,_=self.run_pass([e],enabled=True,client=FixtureClient(html=html))
        self.assertEqual(r[METHOD_PROGRAMME],1)

    def test_two_independent_source_dates_feed_new_complete_bill(self):
        a=concert(genre="Rock")
        a.date="2027-10-01"
        a.venue="Le Trianon"
        a.genre_evidence=[{"raw":"Rock","source":"Le Trianon"}]
        b=concert(genre="Rock")
        b.date="2027-10-02"
        b.venue="La Maroquinerie"
        b.genre_evidence=[{"raw":"Rock","source":"La Maroquinerie"}]
        fresh=concert(co_headliners=["Future Beta"])
        r,_=self.run_pass([a,b,fresh],seed_records=seeds(seed("Future Beta",JAZZ)))
        self.assertEqual(fresh.genres_public,[ROCK,JAZZ])
        self.assertEqual(r["automatic_genre_discovery"]["independent_current_source_seeds"],1)

    def test_boule_noire_already_scraped_card_tags_follow_only_same_single_event(self):
        from bs4 import BeautifulSoup
        from concert_calendar.scrapers.boule_noire import parse_card
        markup="""<article class="elementor-post tag-pop tag-rap category-en-cours">
        <div class="elementor-post__card"><span class="elementor-post__badge">En cours</span>
        <h3 class="elementor-post__title"><a href="https://laboule-noire.fr/fixture-artist/">Future Bound Artist</a></h3>
        <div class="elementor-post__excerpt">MARDI 8 FÉVRIER 2099 – 19H30</div>
        </div></article>"""
        e=parse_card(BeautifulSoup(markup,"html.parser").select_one(".elementor-post__card"))
        self.assertIsNotNone(e)
        e.source_names=["La Boule Noire"]
        self.assertTrue(e.tags)
        r,_=self.run_pass([e])
        self.assertEqual(r[METHOD_PROGRAMME],1)
        self.assertEqual(set(e.genres_public),{"Pop","Hip-hop / Rap"})
        for field,value in (("date","2099-02-09"),("openers",["New Opener"]),
                            ("headliner","Different Artist"),("ticket_url","https://laboule-noire.fr/other/")):
            e=parse_card(BeautifulSoup(markup,"html.parser").select_one(".elementor-post__card"))
            e.source_names=["La Boule Noire"]
            setattr(e,field,value)
            self.run_pass([e])
            self.assertIsNone(e.genre_public)

    def test_actual_production_build_enriches_new_event_before_export(self):
        import contextlib,io,json,os
        from types import SimpleNamespace
        from concert_calendar import automation
        from concert_calendar.sources import PipelineReport
        start=datetime.now(timezone.utc)+timedelta(days=400)
        sources=sorted(automation.CORE_SOURCES)
        events=[ConcertEvent(date=(start+timedelta(days=i)).date().isoformat(),
                    headliner=f"Fixture Artist {i:03}",venue="Le Trianon",city="Paris",
                    department="75",genre="Rock",source_names=[sources[i%len(sources)]],
                    genre_source=sources[i%len(sources)],ticket_url=f"https://example.com/event/{i}")
                for i in range(100)]
        fresh=ConcertEvent(date=(start+timedelta(days=101)).date().isoformat(),
                    headliner="Ina Forsman",venue="Le Trianon",city="Paris",
                    department="75",source_names=["Le Trianon"],ticket_url="https://example.com/future-ina")
        events.append(fresh)
        genres=enrich_event_genres(events)
        self.assertIsNone(fresh.genre_public)
        counts=__import__("collections").Counter(s for e in events for s in e.source_names)
        source_health=[{"source_name":name,"status":"ok","allow_empty":False} for name in sources]
        report=PipelineReport(configured_sources=sources,source_health=source_health,
                    source_counts=dict(counts),source_failures={},registration_failures={},
                    raw_count=len(events),geography_normalized_count=len(events),idf_count=len(events),
                    normalized_count=len(events),final_count=len(events),package_product_count=0,
                    festival_days_aggregated=0,festival_artist_rows_collapsed=0,opener_enriched_records=0,
                    billing_variants_merged=0,artist_billing_resolution={},artist_identity_catalog={},
                    unresolved_deduplication_candidates=[],suspicious_near_duplicate_candidates=[],
                    genre_report=genres,source_diagnostics=[],retained_snapshots={},retention_details=[])
        output=Path(self.tmp.name)/"build"
        args=SimpleNamespace(output_dir=str(output),published_pointer=None,published_state=None,
                             allow_large_count_change=False,simulate_validation_failure=False)
        with patch.object(automation,"load_events_with_report",return_value=(events,report)), \
             patch.object(automation,"fetch_entries",return_value=[]), \
             patch.dict(os.environ,{"EE_AUTO_GENRE_DISCOVERY":"0","GITHUB_OUTPUT":""}), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(automation.build(args),0)
        rows=automation.read_published_calendar_events(output/"calendar-current.js")
        future=next(r for r in rows if r["h"]=="Ina Forsman")
        self.assertEqual(set(future["x"]),{JAZZ,"R&B / Soul / Funk"})
        result=json.loads((output/"automation-report.json").read_text())
        self.assertEqual(result["genre_report"][METHOD_ARTIST],1)
        self.assertEqual(result["genre_acceptance"]["provenance_defects"],[])
        self.assertEqual(result["event_count"],101)
        self.assertEqual(result["published_genre_report"]["populated"],101)

    def test_programme_conflict_does_not_fall_back_to_artist_guess(self):
        e=concert(co_headliners=["Future Beta"])
        r,_=self.run_pass([e],seed_records=seeds(seed("Future Alpha",JAZZ),seed("Future Beta",JAZZ)),
                          enabled=True,client=FixtureClient(html=page()))
        self.assertIsNone(e.genre_public)
        self.assertEqual(r["automatic_genre_discovery"]["unresolved"]["trusted_artist_programme_conflict"],1)

    def test_wikidata_anchor_and_positive_cache_reuses_on_future_date(self):
        e=concert()
        e.venue="La Maroquinerie"
        wd=FixtureClient()
        r,_=self.run_pass([e],enabled=True,client=wd,content_index=index(),reg=registry())
        self.assertEqual(r[METHOD_ARTIST],1)
        self.assertIn("Wikidata CC0",e.genre_source)
        self.assertEqual(wd.count,3) # album owner table, WD identity, WD genres
        e=concert()
        e.venue="Le Trianon"
        e.date="2027-12-02"
        broken=FixtureClient(fail=True)
        self.run_pass([e],enabled=True,client=broken,content_index=index(),reg=registry(),now=1800000100)
        self.assertEqual(e.genre_public,ROCK)
        self.assertEqual(broken.count,0)

    def test_album_owned_artist_mbid_scope_and_identity_only(self):
        from concert_calendar.genre_automatic import _owned_album_artists,_album_artist_record
        artist={"name":"Future Alpha","scope":"artist","confidence":"strongly_supported",
                "identity_evidence":"independent exact identity","labels":["indie rock"],
                "source_url":"https://artist.example/biography","reviewed_at":"2027-01-01"}
        provider={"schema_version":1,"artists":{MBID:artist},"releases":{
            MBID:{**artist,"labels":["jazz"]}}}
        plan=list(_anchor_plan(index(),registry()).values())[0]
        accepted=_owned_album_artists(provider)
        self.assertEqual(_album_artist_record(plan,accepted)["genres"],[ROCK])
        self.assertIsNone(_album_artist_record({**plan,"name":"Other"},accepted))
        self.assertIsNone(_album_artist_record(plan,_owned_album_artists(
            {"schema_version":1,"artists":{MBID:{**artist,"scope":"release"}},"releases":{}})))
        self.assertIsNone(_album_artist_record(plan,_owned_album_artists(
            {"schema_version":1,"artists":{},"releases":{MBID:artist}})))
        # Actual pipeline fallback consumes trusted artist-scope data first,
        # without requesting Wikidata for already reviewed facts.
        class AlbumClient(FixtureClient):
            def get(self,url,**kwargs):
                if url==ALBUM_OWNED:
                    self.count+=1
                    return provider
                return super().get(url,**kwargs)
        e=concert();e.venue="Le Trianon"
        client=AlbumClient()
        result,_=self.run_pass([e],enabled=True,client=client,content_index=index(),reg=registry())
        self.assertEqual(e.genre_public,ROCK)
        self.assertEqual(client.count,1)
        self.assertEqual(result["automatic_genre_discovery"]["diagnostics"]["owner_reviewed_album_artist_hits"],1)

    def test_anchor_mismatch_ambiguous_genre_and_unmusical_identity(self):
        item=list(_anchor_plan(index(),registry()).values())[0]
        self.assertTrue(_valid_artist(wd_artist(),"Future Alpha",item["anchors"]))
        self.assertFalse(_valid_artist(wd_artist(mbid="different"),"Future Alpha",item["anchors"]))
        self.assertFalse(_valid_artist(wd_artist(klass="Q11385"),"Future Alpha",item["anchors"]))
        self.assertIsNone(_wikidata_genre(FixtureClient(wd=wd_artist(genres=("Q1","Q2"))),item))
        duplicate=registry()
        duplicate["artists"]["other"]=copy.deepcopy(duplicate["artists"]["future-alpha"])
        self.assertEqual(_anchor_plan(index(),duplicate),{})
        disputed=index()
        disputed["artists"]["other"]={"n":"Other Artist","al":["Future Alpha"],"da":[2]}
        self.assertEqual(_anchor_plan(disputed,registry()),{})
        self.assertEqual(_anchor_plan(index(),{"schemaVersion":1,"artists":{}}),{})

    def test_no_negative_cache_on_provider_failure_and_snapshot_invalidation(self):
        stats=__import__("collections").Counter()
        cache={}
        fail=lambda:(_ for _ in ()).throw(Deferred("503"))
        self.assertIsNone(_cached(cache,"a",fail,stats,valid=lambda x:True,now=100))
        self.assertEqual(cache,{})
        self.assertIsNone(_cached(cache,"a",lambda:None,stats,valid=lambda x:True,now=100))
        self.assertIn("a",cache)
        self.assertIsNone(_cached(cache,"a",fail,stats,valid=lambda x:True,now=101))
        self.assertEqual(stats["cache_hits"],1)
        # Identity fingerprint changes => clean query; negative results expire.
        self.assertEqual(_cached(cache,"b",lambda:"positive",stats,valid=lambda x:True,now=101),"positive")
        self.assertEqual(_cached(cache,"a",lambda:"positive",stats,valid=lambda x:True,
                                 now=100+4*86400),"positive")

    def test_provider_failure_makes_no_data_changes_and_no_permanent_negative(self):
        e=concert()
        r,_=self.run_pass([e],enabled=True,client=FixtureClient(fail=True),
                          content_index=index(),reg=registry())
        self.assertIsNone(e.genre_public)
        self.assertEqual(r["blank"],1)
        self.assertEqual(__import__("json").loads(self.cache.read_text())["entries"],{})

    def test_repository_reviewed_data_is_reusable_but_not_opaque_event_review(self):
        from concert_calendar.genre_reviewed_bills import load_reviewed_bills
        accepted=reviewed_artist_seeds(load_reviewed_bills())
        self.assertGreater(len(accepted),10)
        self.assertIn("ina forsman",accepted)
        self.assertNotIn("quicksand",accepted) # ambiguous single-word identity

if __name__=="__main__":
    unittest.main()
