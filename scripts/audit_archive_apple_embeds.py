"""Inventory authored Apple album embeds in the archive; no Apple or MusicBrainz lookups."""
import argparse
from collections import defaultdict, Counter
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from artist_external_links import editorial_direct_articles, normalized
from apple_index_recovery import linked_apple_albums, catalogue_name_key

FEED="https://www.electriceyerock.com/feeds/posts/default"
def posts(max_pages=100, page_size=100):
    seen=set()
    start=1
    for page in range(max_pages):
        url=FEED+"?"+urlencode({"alt":"json","orderby":"published","max-results":page_size,"start-index":start})
        request=Request(url,headers={"User-Agent":"ElectricEyeArtistAnchorArchive/1.0","Accept":"application/json"})
        with urlopen(request,timeout=60) as response:
            data=json.load(response)["feed"]
        entries=data.get("entry",[])
        for entry in entries:
            pid=str(entry.get("id",{}).get("$t","")).rsplit("post-",1)[-1]
            if not pid.isdigit() or pid in seen:
                continue
            seen.add(pid)
            yield pid,entry
        total_raw=data.get("openSearch$totalResults",{}).get("$t")
        total=int(total_raw) if str(total_raw).isdigit() else None
        next_link=any(link.get("rel")=="next" for link in data.get("link",[]))
        print("Archive feed page",page+1,"start",start,"returned",len(entries),"unique articles",len(seen),"reported total",total,flush=True)
        if not entries:
            if total is not None and len(seen)<total:
                raise RuntimeError("Archive feed stopped before reported total")
            return
        start+=len(entries)
        if total is not None and start>total:
            if len(seen)<total:
                raise RuntimeError("Archive feed returned duplicate or skipped articles")
            return
        if total is None and not next_link:
            raise RuntimeError("Archive feed has no completeness evidence")
        time.sleep(1)
    raise RuntimeError("Archive feed exceeded bounded page limit; inventory incomplete")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--proof",type=Path,required=True)
    p.add_argument("--registry",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    registry=json.loads(args.registry.read_text())["artists"]
    directs=editorial_direct_articles(args.proof)
    by_pid=defaultdict(list)
    for slug,(name,articles) in directs.items():
        rec=registry.get(slug)
        if not rec or rec["name"]!=name or rec.get("anchors",{}).get("apple"):
            continue
        for pid,article in articles.items():
            by_pid[pid].append((slug,name,article))
    rows=[]
    scanned=0
    for pid,entry in posts():
        if pid not in by_pid:
            continue
        scanned+=1
        raw=(entry.get("content") or entry.get("summary") or {}).get("$t","")
        refs=linked_apple_albums(raw)
        if not refs:
            continue
        title=entry.get("title",{}).get("$t","")
        labels={catalogue_name_key(x.get("term","")) for x in entry.get("category",[])}
        keytitle=catalogue_name_key(title)
        for slug,name,article in by_pid[pid]:
            key=catalogue_name_key(name)
            if normalized(title)!=normalized(article.get("t")) or key not in labels or not re.search(r"(?<![a-z0-9])"+re.escape(key)+r"(?![a-z0-9])",keytitle):
                continue
            rows.append({"slug":slug,"name":name,"postId":pid,"title":title,"articleUrl":article["u"],"albumRefs":refs})
    counts=Counter(r["slug"] for r in rows)
    refs={(a,c) for r in rows for a,c in r["albumRefs"].items()}
    lines=["# Archive Apple embed evidence audit (not published)","",
           f"Missing-anchor artists with direct indexed articles: **{len({slug for items in by_pid.values() for slug,_,_ in items})}**",
           f"Matching archive articles examined: **{scanned}**",
           f"Artists with explicit album links and authored subject title + label: **{len(counts)}**",
           f"Articles with candidate explicit links: **{len(rows)}**",
           f"Unique album/storefront references requiring exact metadata validation: **{len(refs)}**",
           "", "These are prospective identity anchors only. No Apple or MusicBrainz requests were made and no registry was changed."]
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"README.md").write_text("\n".join(lines)+"\n")
    (args.output/"embed-candidates.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    print("\n".join(lines))

if __name__=="__main__":
    main()
