from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from scripts.build_concert_artist_crosswalk import build, digest, WIKIDATA_RELATION
from concert_calendar.genre_core_crosswalk import core_plans
from tests.test_genre_automatic import (
    FixtureClient, concert, MBID, ROCK,
)

SNAPSHOT="20270101-003000"
NOW=datetime(2027,1,1,12,tzinfo=timezone.utc)


def fixture(path, *, fresh_mbid=MBID, reverse=True):
    def row(n, fields):
        x=[r"\N"]*n
        for k,v in fields.items(): x[k]=str(v)
        return "\t".join(x)+"\n"
    names=["Future Alpha","Duplicate Name","Duplicate Name","Shared Entity",
           "Other Entity","Conflicting Entity","Mononym","Ended Artist","Alias Collision"]
    ids=[fresh_mbid,*[f"12345678-1234-1234-1234-12345678901{i}" for i in range(1,len(names))]]
    edges=[(1,1),(2,2),(4,3),(5,3),(6,4),(6,5),(7,6),(8,7),(9,8)]
    tables={
        "artist":"".join(row(19,{0:n+1,1:ids[n],2:name}) for n,name in enumerate(names)),
        "artist_alias":row(16,{0:1,1:7,2:"Alias Collision",6:3,15:"t"}),
        "l_artist_url":"".join(row(9,{0:n+1,1:n+1,2:artist,3:url}) for n,(artist,url) in enumerate(edges)),
        "link":"".join(row(11,{0:n+1,1:31,10:"t" if artist==8 else "f"}) for n,(artist,url) in enumerate(edges)) + row(11,{0:97,1:31,10:"f"}) + row(11,{0:98,1:99,10:"f"}),
        "link_type":row(16,{0:31,3:WIKIDATA_RELATION,4:"artist",5:"url",12:"f"}),
        "url":"".join(row(5,{0:n+1,2:f"https://www.wikidata.org/wiki/Q{123+n}"}) for n in range(8)),
    }
    # Reversed table order proves extraction does not rely on tar ordering.
    with tarfile.open(path,"w:bz2") as stream:
        for name,value in (reversed(list(tables.items())) if reverse else tables.items()):
            b=value.encode()
            info=tarfile.TarInfo("mbdump/"+name)
            info.size=len(b)
            stream.addfile(info,io.BytesIO(b))


class CoreCrosswalkTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.archive=self.root/"core.tar.bz2"
        self.path=self.root/"index"
        fixture(self.archive)

    def test_full_snapshot_ownership_and_staleness(self):
        manifest=build(self.archive,digest(self.archive),SNAPSHOT,self.path)
        self.assertEqual(manifest["records"],1)
        result,snapshot=core_plans(["Future Alpha","Duplicate Name","Shared Entity",
                                    "Other Entity","Conflicting Entity","Mononym","Ended Artist","Alias Collision"],
                                   self.path,now=NOW)
        self.assertEqual(list(result),["future alpha"])
        self.assertEqual(result["future alpha"]["qid"],"Q123")
        self.assertEqual(result["future alpha"]["anchors"],{"musicbrainz":MBID})
        self.assertEqual(snapshot,SNAPSHOT)
        self.assertEqual(core_plans(["Future Alpha"],self.path,now=NOW+timedelta(days=46)),({},None))
        (self.path/manifest["asset"]).write_bytes(b"corrupt")
        self.assertEqual(core_plans(["Future Alpha"],self.path,now=NOW),({},None))

    def test_actual_core_order_prunes_unrelated_global_links(self):
        import sqlite3
        from scripts.build_concert_artist_crosswalk import extract_crosswalk
        fixture(self.archive,reverse=False)
        with sqlite3.connect(":memory:") as db:
            rows=list(extract_crosswalk(self.archive,db))
            self.assertNotIn(97,[r[0] for r in db.execute("SELECT id FROM link")])
            self.assertNotIn(98,[r[0] for r in db.execute("SELECT id FROM link")])
            self.assertIn(("future alpha","Future Alpha",MBID,"Q123"),rows)

    def test_wrong_archive_checksum_is_not_cached(self):
        with self.assertRaises(ValueError):
            build(self.archive,"0"*64,SNAPSHOT,self.path)
        self.assertFalse(self.path.exists())

    def test_unindexed_future_artist_using_typed_reciprocal_cc0_identity(self):
        build(self.archive,digest(self.archive),SNAPSHOT,self.path)
        # Brand-new calendar performance without an archive/index artist.
        # The monthly complete core crosswalk gives the independent typed
        # identity; Wikidata must reciprocate with the exact MBID.
        e=concert()
        e.venue="Le Trianon"
        from concert_calendar.genre_automatic import enrich_automatic_genres
        from concert_calendar.genres import enrich_event_genres
        from concert_calendar.event_state import reconcile_state
        report=enrich_event_genres([e])
        state=reconcile_state([e],None,now=NOW)
        result=enrich_automatic_genres([e],{},report,state,enabled=True,
                    registry={"schemaVersion":1,"artists":{}},seed_records={},
                    cache_path=self.root/"cache.json",client=FixtureClient(),core_path=self.path,now=NOW.timestamp())
        self.assertEqual(e.genre_public,ROCK)
        self.assertIn("MusicBrainz CC0 core",e.genre_source)
        self.assertEqual(result["automatic_genre_discovery"]["core_snapshot"],SNAPSHOT)

if __name__=="__main__":
    unittest.main()
