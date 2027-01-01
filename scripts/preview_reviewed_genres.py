#!/usr/bin/env python3
"""Read-only projection against verified public calendar, state and source state."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from concert_calendar.automation import read_pointer,read_published_calendar_events,read_published_source_state
from concert_calendar.genres import load_reviewed_mappings
from concert_calendar.genre_reviewed_bills import load_reviewed_bills,reviewed_genres_for_row

def preview(path,records_path=None):
    pointer=read_pointer(path)
    data=path.parent/pointer["data"]
    if data.parent!=path.parent or hashlib.sha256(data.read_bytes()).hexdigest()!=pointer["sha256"]:
        raise ValueError("Published data SHA-256 mismatch")
    state_path=path.parent/"calendar-state.json"
    if pointer.get("state")!=state_path.name or hashlib.sha256(state_path.read_bytes()).hexdigest()!=pointer.get("stateSha256"):
        raise ValueError("Published persistent state SHA-256 mismatch")
    rows=read_published_calendar_events(path)
    if len(rows)!=pointer["count"] or len({r.get("i") for r in rows})!=len(rows):
        raise ValueError("Published row count or identity mismatch")
    state=json.loads(state_path.read_text(encoding="utf-8"))
    persistent=defaultdict(list)
    for row in state["events"].values():persistent[row.get("public_id")].append(row)
    source_state=read_published_source_state(path)
    if not source_state:raise ValueError("Verified source state required")
    by_id=defaultdict(list)
    for source in source_state["sources"].values():
        for row in source["events"]:by_id[row.get("public_id")].append(row["event"])
    records=load_reviewed_bills(records_path);mappings=load_reviewed_mappings();changed=[];skipped=Counter()
    for row in rows:
        i=row["i"]
        if i not in records:continue
        if len(persistent[i])!=1 or persistent[i][0].get("genre"):
            skipped["persistent_state_missing_ambiguous_or_classified"]+=1;continue
        variants=by_id[i]
        if variants:
            options=[reviewed_genres_for_row(row,records,mappings,raw_event=e) for e in variants]
            genres=options[0] if all(g==options[0] for g in options) else []
        else:genres=reviewed_genres_for_row(row,records,mappings)
        if not genres:
            skipped["raw_source_evidence_or_review_mismatch"]+=1;continue
        changed.append({"id":i,"date":row["d"],"artist":row["h"],"venue":row["v"],
                        "before":row["x"],"after":genres,"source_state_hit":bool(variants)})
    total=len(rows);blank=sum(not r.get("x") for r in rows)
    return {"publication_data_sha256":pointer["sha256"],"total":total,"reviewed_records":len(records),
            "before_blank":blank,"projected_blank":blank-len(changed),
            "before_coverage_percentage":round(100*(total-blank)/total,2),
            "projected_coverage_percentage":round(100*(total-blank+len(changed))/total,2),
            "changed_rows":len(changed),"direct_source_state_hits":sum(e["source_state_hit"] for e in changed),
            "deferred":dict(skipped),"assignments":changed,
            "note":"Projection only. Production revalidates exact performance, current source evidence and all prior genre stages."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--pointer",type=Path,required=True);p.add_argument("--records",type=Path);a=p.parse_args()
    print(json.dumps(preview(a.pointer,a.records),ensure_ascii=False,indent=2))
