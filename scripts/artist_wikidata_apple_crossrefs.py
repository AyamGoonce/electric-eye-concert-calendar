"""Fill missing profiles by exact existing Apple IDs via Wikidata public SPARQL."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import time

from artist_external_links import DIGITS, PLATFORMS, Wikidata, eligible_entities, report, validate_registry
from artist_wikidata_crossrefs import apply


def targets(registry,index):
    byslug={a["slug"]:a for a in index["artists"]}
    owners=defaultdict(set)
    for slug,r in registry["artists"].items():
        if aid:=r.get("anchors",{}).get("apple"):
            owners[aid].add(slug)
        if url:=r["links"].get("appleMusic",{}).get("url"):
            owners[url.rstrip("/").rsplit("/",1)[-1]].add(slug)
    result={}
    for slug,r in registry["artists"].items():
        a=byslug.get(slug)
        aid=r.get("anchors",{}).get("apple")
        if (not a or a["canonicalName"]!=r["name"] or not r["links"] or len(r["links"])==len(PLATFORMS)
                or r.get("wikidata") or not DIGITS.fullmatch(str(aid)) or owners[aid]!={slug}):
            continue
        result[slug]=(aid,a)
    return result


def plan(registry,targets,cache):
    result={}
    qids=defaultdict(set)
    entities={}
    for slug,(aid,a) in targets.items():
        r=registry["artists"][slug]
        mbid=r.get("musicbrainz") or r.get("anchors",{}).get("musicbrainz")
        anchor=dict(r.get("anchors",{}))
        if mbid:
            anchor["musicbrainz"]=mbid
        exact,matches=eligible_entities(a,cache.get(aid,[]),anchor)
        if len(matches)!=1:
            continue
        e=matches[0]
        qid=e["id"]
        qids[qid].add(slug)
        result[slug]=(qid,mbid,a)
        entities[qid]=e
    return {s:v for s,v in result.items() if qids[v[0]]=={s}},entities


def main():
    p=argparse.ArgumentParser()
    for arg in ("registry","index","output"):
        p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--cache",type=Path)
    args=p.parse_args()
    reg=validate_registry(json.loads(args.registry.read_text()))
    idx=json.loads(args.index.read_text())
    target=targets(reg,idx)
    args.output.mkdir(parents=True,exist_ok=True)
    cache=json.loads(args.cache.read_text()) if args.cache and args.cache.exists() else {}
    ids=sorted({v[0] for v in target.values()}-set(cache))
    client=Wikidata()
    for start in range(0,len(ids),30):
        batch=ids[start:start+30]
        if start:
            time.sleep(3)
        try:
            values=client.batch_candidates(batch)
        except (RuntimeError,OSError,ValueError) as exc:
            print("Wikidata query deferred:",type(exc).__name__,flush=True)
            break
        for aid in batch:
            cache[aid]=values.get(aid,[])
        (args.output/"wikidata-apple-cache.json").write_text(json.dumps(cache,ensure_ascii=False))
    plans,entities=plan(reg,target,cache)
    result,stats=apply(reg,plans,entities)
    stats.update(target_artists=len(target),unqueried_ids=len({v[0] for v in target.values()}-set(cache)))
    for filename,value in (("artist-links.json",result),("wikidata-apple-cache.json",cache),("wikidata-stats.json",stats)):
        (args.output/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2))
    (args.output/"README.md").write_text(report(result))
    print(json.dumps(stats,indent=2))

if __name__=="__main__":
    main()
