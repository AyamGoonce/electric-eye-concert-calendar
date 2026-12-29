"""Publish a compact, public-only operational view of the existing Apple payloads."""
import argparse
import csv
import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter

try:
    from .apple_retired_posts import is_retired
    from .apple_index_recovery import watch_relevance_kind
except ImportError:
    from apple_retired_posts import is_retired
    from apple_index_recovery import watch_relevance_kind

COUNTRIES=("fr","us","gb","ca","de","au")
CATS=("LISTEN","WATCH","READ")

def load(path,default=None):
    if not path.exists(): return default if default is not None else {}
    return json.loads(path.read_text(encoding="utf-8"))

def payload(path,marker):
    return json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split(marker,1)[1])[0]

def snapshot(p,status):
    groups={g["category"]:g.get("items",[]) for g in p.get("categories",[])}
    counts=[len(groups.get(c,[])) for c in CATS]
    # Compare recommendation content/order, not regeneration timestamp or price.
    evidence=[[[(i.get("stableId"),i.get("canonicalAppleUrl") or i.get("url"),i.get("title"),i.get("creator")) for i in groups.get(c,[])] for c in CATS],status]
    digest=hashlib.sha256(json.dumps(evidence,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]
    watch=Counter(watch_relevance_kind(i) for i in groups.get("WATCH",[]))
    watch["regionalDiscovery"]=sum(bool(i.get("regionalDiscovery")) for i in groups.get("WATCH",[]))
    return {"counts":counts,"status":status,"signature":digest,"watchEvidence":dict(watch)}

def build(proof, now=None):
    now=now or datetime.now(timezone.utc).isoformat()
    old=load(proof/"apple-progress.json")
    prior={r["id"]:r for r in old.get("articles",[])}
    rows={}
    with (proof/"apple-publication-status.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pid=r["Blogger post ID"].removeprefix("post-")
            if is_retired(pid): continue
            rows[pid]={"id":pid,"title":r["Article title"],"url":r["Article URL"],"method":r["Recovery / correction method"],"stores":{}}
    static=load(proof/"apple-payload-manifest.json")
    regional=load(proof/"storefronts/manifest.json")
    discovery=load(proof/"apple-backfill-status.json")
    for path in proof.glob("apple-payload-*.js"):
        p=payload(path,"window.__EE_APPLE_STATIC_PAYLOAD__=")
        pid=str(p["postId"])
        if is_retired(pid): continue
        if pid not in rows:
            rows[pid]={"id":pid,"title":(p.get("subject") or {}).get("title",p.get("title","")),"url":p.get("url",""),"method":"","stores":{}}
        rows[pid]["stores"]["fr"]=snapshot(p,"published" if any(g.get("items") for g in p.get("categories",[])) else "identity only")
    for country in COUNTRIES[1:]:
        for path in (proof/"storefronts"/country).glob("*.js"):
            p=payload(path,"window.__eeAppleRegionalReceive(")
            pid=str(p["postId"])
            if pid not in rows or str(p.get("storefront","")).lower()!=country: continue
            status="partial" if p.get("regionalAvailability")=="CATALOGUE_VERIFIED_PARTIAL" else "complete"
            rows[pid]["stores"][country]=snapshot(p,status)
    totals={country:{"published":0,"partial":0,"complete":0,"identity only":0,"pending":0,"readArticles":0,"watchArticles":0,"watchEvidence":{},"cards":[0,0,0]} for country in COUNTRIES}
    events=[]
    for pid,row in rows.items():
        prev=prior.get(pid,{}).get("stores",{})
        for country in COUNTRIES:
            item=row["stores"].get(country,{"counts":[0,0,0],"status":"pending","signature":""})
            old_item=prev.get(country)
            # First run establishes a baseline, not a fictional history.
            changed=bool(old) and (old_item or {}).get("signature","")!=item["signature"]
            item["lastChanged"]=now if changed else (old_item or {}).get("lastChanged")
            if changed:
                before=(old_item or {}).get("counts",[0,0,0])
                events.append({"id":pid,"country":country,"at":now,"before":before,"after":item["counts"],"status":item["status"]})
            row["stores"][country]=item
            t=totals[country]
            t[item["status"]]+=1
            t["readArticles"]+=int(item["counts"][2]>0)
            t["watchArticles"]+=int(item["counts"][1]>0)
            for k,n in item.get("watchEvidence",{}).items():
                t["watchEvidence"][k]=t["watchEvidence"].get(k,0)+n
            t["cards"]=[a+b for a,b in zip(t["cards"],item["counts"])]
    # READ queue counters represent searches, not products or article count.
    read={}
    try:
        try: from .apple_read_pilot import read_subjects,read_key,read_query
        except ImportError: from apple_read_pilot import read_subjects,read_key,read_query
        import urllib.parse, time
        fr_cache=load(proof/"apple-cross-media-queue.json").get("queries",{})
        queue=proof/"storefronts/queue.json.gz"
        rg_cache=json.loads(gzip.decompress(queue.read_bytes())).get("queries",{}) if queue.exists() else {}
        fr_keys=set(); rg_keys={c:set() for c in COUNTRIES[1:]}
        for path in proof.glob("apple-payload-*.js"):
            p=payload(path,"window.__EE_APPLE_STATIC_PAYLOAD__=")
            if is_retired(p["postId"]): continue
            for name,mode,_ in read_subjects(p):
                for entity in ("ebook","audiobook"):
                    fr_keys.add(read_key(name,mode,entity))
                    params=urllib.parse.urlencode(sorted(read_query(name,mode,entity).items()))
                    for c in rg_keys: rg_keys[c].add("|".join([c,"search",params,"","read-v3"]))
        stamp=time.time()
        read["fr"]={"known":len(fr_keys),"cached":sum("items" in fr_cache.get(k,{}) for k in fr_keys),
                    "due":sum(fr_cache.get(k,{}).get("retryAt",0)<=stamp for k in fr_keys)}
        for c,keys in rg_keys.items():
            read[c]={"known":len(keys),"cached":sum("value" in rg_cache.get(k,{}) for k in keys),
                     "due":sum(max(rg_cache.get(k,{}).get("expires",0),rg_cache.get(k,{}).get("retryAt",0))<=stamp for k in keys)}
    except Exception as exc:
        print("READ queue metrics unavailable:",repr(exc))
    history=(events+[e for e in old.get("history",[]) if not is_retired(e.get("id"))])[:1000]
    return {"updatedAt":now,"baselineAt":old.get("baselineAt",now),"articleCount":len(rows),
            "static":static,"regional":regional,"discovery":discovery,"read":read,"totals":totals,
            "articles":list(rows.values()),"history":history}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--proof",type=Path,required=True)
    args=parser.parse_args()
    result=build(args.proof)
    path=args.proof/"apple-progress.json"
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    tmp.replace(path)
    print("Dashboard:",result["articleCount"],"articles,",len(result["history"]),"recent changes")

if __name__=="__main__": main()

