"""Read-only replay of a digest-verified published snapshot and novel event IDs.

Never publishes or changes source assets. Optional --network uses the exact
production bounded provider/client policy on real unresolved current events,
then on a small, deliberately held-out official programme sample.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import argparse
import json
from pathlib import Path
import tempfile
import time

from concert_calendar.automation import (
    read_pointer, read_published_calendar_events, read_published_source_state,
    load_published_content_index,
)
from concert_calendar.event_state import load_state, reconcile_state
from concert_calendar.genre_automatic import (
    Client, _bill, _programme_route, enrich_automatic_genres,
)
from concert_calendar.genre_reviewed_bills import load_reviewed_bills
from concert_calendar.genres import enrich_event_genres
from concert_calendar.models import ConcertEvent
from concert_calendar.production_export import event_to_data


def report_for(events):
    blanks=[e for e in events if not e.genre_public]
    by=Counter(e.headliner for e in blanks)
    return {"total":len(events),"populated":len(events)-len(blanks),"blank":len(blanks),
            "blank_no_raw":sum(not e.genre and not e.genre_evidence and not e.festival_name for e in blanks),
            "unresolved_artists":[{"artist":name,"affected_events":count} for name,count in by.items()]}


def exact_replay(pointer):
    manifest=read_pointer(pointer)
    for name,key in [(manifest["data"],"sha256"),(manifest["state"],"stateSha256")]:
        if Path(name).name!=name or sha256((pointer.parent/name).read_bytes()).hexdigest()!=manifest[key]:
            raise ValueError("Public digest mismatch")
    rows=read_published_calendar_events(pointer)
    if len(rows)!=manifest["count"] or len({r["i"] for r in rows})!=len(rows):
        raise ValueError("Public inventory mismatch")
    sources=read_published_source_state(pointer)["sources"]
    state=load_state(pointer.parent/manifest["state"])
    state_owner={r["public_id"]:key for key,r in state["events"].items() if r.get("public_id")}
    by_id=defaultdict(list)
    for source,info in sources.items():
        for record in info["events"]:
            by_id[record.get("public_id")].append((source,record))
    events={}
    skipped=Counter()
    for row in rows:
        i=row["i"]
        for src,record in by_id[i]:
            e=ConcertEvent(**record["event"])
            if i not in state_owner:
                break
            e._public_id=i
            e._state_identity=state_owner[i]
            e.first_seen=row["fs"]
            e.electric_eye_links=row.get("ee")
            e.source_names=list(dict.fromkeys(source for source,_ in by_id[i]))
            # Only exact source-state serializations of the public row are
            # admissible. Any retained-only/mismatched row remains untouched.
            if event_to_data(e)==row:
                events[i]=e
                break
        if i not in events:
            skipped["classified" if row["x"] else "blank"]+=1
    return manifest,rows,events,state,dict(skipped),load_published_content_index(pointer)


def dry_pass(events,state,index,cache_path,*,network,budget=30,seconds=75):
    old_rows={e._public_id:event_to_data(e) for e in events}
    old_raw={e._public_id:(e.genre,deepcopy(e.genre_evidence)) for e in events}
    expected_state=deepcopy(state)
    start=time.monotonic()
    report=enrich_automatic_genres(events,index,report_for(events),state,enabled=network,
        cache_path=cache_path,client=Client(budget=budget,seconds=seconds) if network else None)
    elapsed=round(time.monotonic()-start,2)
    after={e._public_id:event_to_data(e) for e in events}
    for e in events:
        i=e._public_id
        a,b=after[i],old_rows[i]
        if {k:v for k,v in a.items() if k not in {"x","gx"}}!={k:v for k,v in b.items() if k not in {"x","gx"}}:
            raise ValueError("Non-genre public field changed")
        if old_raw[i]!=(e.genre,e.genre_evidence) or (b["x"] and b["x"]!=a["x"]):
            raise ValueError("Existing genre evidence changed")
        if not b["x"] and a["x"]:
            expected_state["events"][e._state_identity]["genre"]=a["x"][0]
    if state!=expected_state:
        raise ValueError("Non-genre persistent state changed")
    return after,report["automatic_genre_discovery"],elapsed


def uncertain_future(rows):
    reviewed=load_reviewed_bills()
    events=[]
    for offset,row in enumerate(r for r in rows if r["i"] in reviewed):
        # A novel date and no event URL or raw source classification: only
        # reusable artist knowledge, not the exact reviewed event, may apply.
        d=(datetime(2028,1,1,tzinfo=timezone.utc)+timedelta(days=offset)).date().isoformat()
        e=ConcertEvent(date=d,headliner=row["h"],venue=row["v"],city=row["c"],department="75",
                       openers=row.get("o"),co_headliners=row.get("ch"),
                       event_title=row.get("et"),series_name=row.get("sn"),
                       festival_name=row.get("fn"),start_time=row.get("st"),
                       genre_evidence=[])
        events.append(e)
    preliminary=enrich_event_genres(events)
    state=reconcile_state(events,None,now=datetime(2027,1,1,tzinfo=timezone.utc))
    if any(e._public_id in reviewed for e in events):
        raise ValueError("Novel event ID equals a reviewed event ID")
    return events,state,preliminary


def run(pointer,network=False):
    manifest,rows,source_events,state,skipped,index=exact_replay(pointer)
    verified={r["i"]:r for r in rows}
    initial={i:deepcopy(e) for i,e in source_events.items()}
    reviewed=load_reviewed_bills()
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        after,diag,elapsed=dry_pass(list(source_events.values()),state,index,tmp/"current.json",network=network)
        overlay={**verified,**after}
        assert len(overlay)==len(rows)
        protected=sum(bool(verified[i]["x"]) for i in overlay)
        assert all(not verified[i]["x"] or verified[i]==overlay[i] for i in overlay)
        assert all({k:v for k,v in verified[i].items() if k not in ("x","gx")}==
                   {k:v for k,v in overlay[i].items() if k not in ("x","gx")} for i in overlay)
        future,novel_state,pre=uncertain_future(rows)
        _,reuse,reuse_time=dry_pass(future,novel_state,index,tmp/"new-date.json",network=False)
        # Exact live official pages, NOT hypothetical future URLs. Withhold
        # the hand-reviewed event value only in this nonpublishing sample.
        probe=[]
        counts=Counter()
        for i,e in initial.items():
            if i not in reviewed or not _programme_route(e) or e.genre or e.genre_evidence:
                continue
            e.genre_public=None
            e.genres_public=None
            e.genre_method=None
            e.genre_source=None
            if not _bill(e):
                continue
            kind=_programme_route(e)[0]
            if counts[kind]>=6:
                continue
            counts[kind]+=1
            probe.append(e)
        if probe:
            # First-seen/state identities remain exact even though we are doing
            # a counterfactual, local-only evidence-discovery experiment.
            pr_state={"events":{e._state_identity:deepcopy(state["events"][e._state_identity]) for e in probe}}
            for e in probe:
                pr_state["events"][e._state_identity]["genre"]=""
            pr_after,pr_diag,pr_time=dry_pass(probe,pr_state,index,tmp/"heldout.json",
                                                network=network,budget=20,seconds=50)
            pr_results=[{"id":e._public_id,"source":_programme_route(e)[0],"artist":e.headliner,
                         "reviewed":verified[e._public_id]["x"],"automatic":pr_after[e._public_id]["x"],
                         "method":e.genre_method} for e in probe]
        else:
            pr_diag,pr_time,pr_results={},0,[]
    return {"asset":manifest["data"],"sha256":manifest["sha256"],
            "live_count":len(rows),"live_classified":protected,
            "exact_source_rows":len(source_events),"skipped_unverifiable_rows":skipped,
            "protected_classified_rows":protected,"protected_reviewed_rows":sum(i in reviewed for i in overlay),
            "current_after_classified":sum(bool(r["x"]) for r in overlay.values()),
            "current_preview_seconds":elapsed,"current_discovery":diag,
            "novel_count":len(future),"novel_before_classified":pre["populated"],
            "novel_after_classified":sum(bool(e.genre_public) for e in future),
            "novel_discovery_seconds":reuse_time,"novel_discovery":reuse,
            "heldout_source_counts":dict(counts),"heldout_source_results":pr_results,
            "heldout_source_seconds":pr_time,"heldout_source_discovery":pr_diag}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pointer",type=Path)
    p.add_argument("--network",action="store_true")
    args=p.parse_args()
    print(json.dumps(run(args.pointer,args.network),ensure_ascii=False,indent=2))
