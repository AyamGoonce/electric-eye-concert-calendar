"""Audit original editorial website links against typed MusicBrainz homepage relations.
Read-only, no requests to external artist sites or MusicBrainz.
"""
import argparse
from collections import Counter, defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlsplit

from artist_external_links import editorial_direct_articles, normalized, safe_url, validate_registry
from artist_archive_apple import direct_article
from artist_musicbrainz_core import audit_candidates, candidate_name
from audit_archive_apple_embeds import posts
from apple_index_recovery import catalogue_name_key


def site_key(value):
    if not isinstance(value,str):
        return None
    try:
        u=urlsplit(value)
        if u.scheme not in {"https","http"} or u.username or u.password or u.port or u.query or u.fragment:
            return None
        canonical="https://"+(u.hostname or "")+u.path
        if not safe_url("website",canonical):
            return None
        return (u.hostname or "").removeprefix("www."),u.path.rstrip("/")
    except ValueError:
        return None


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sites=set()

    def handle_starttag(self,tag,attrs):
        if tag=="a" and (key:=site_key(dict(attrs).get("href"))):
            self.sites.add(key)


def plan(registry,authored,candidates):
    names=defaultdict(set)
    sites=defaultdict(set)
    owned=defaultdict(set)
    mbowners=defaultdict(set)
    for mbid,c in candidates.items():
        names[candidate_name(c["name"])].add(mbid)
        for url in c["links"].get("website",[]):
            if key:=site_key(url):
                sites[key].add(mbid)
    for slug,r in registry["artists"].items():
        if url:=r["links"].get("website",{}).get("url"):
            owned[site_key(url)].add(slug)
        if mbid:=r.get("musicbrainz") or r.get("anchors",{}).get("musicbrainz"):
            mbowners[mbid].add(slug)
    result=defaultdict(list)
    for slug,r in registry["artists"].items():
        if r["links"] or r.get("anchors") or r.get("musicbrainz") or r.get("wikidata"):
            continue
        name,articles=authored.get(slug,("",{}))
        if name!=r["name"]:
            continue
        for mbid in names[candidate_name(name)]:
            if mbowners[mbid]-{slug}:
                continue
            for url in candidates[mbid]["links"].get("website",[]):
                key=site_key(url)
                if not key or sites[key]!={mbid} or owned[key]-{slug}:
                    continue
                for pid,p in articles.items():
                    row=dict(slug=slug,name=name,postId=pid,title=p["t"],articleUrl=p["u"],website=url,mbid=mbid)
                    if direct_article(row,authored):
                        result[pid].append(row)
    return result


def audit(registry,authored,candidates,entries):
    bypid=plan(registry,authored,candidates)
    found=defaultdict(list)
    counts=Counter()
    for pid,entry in entries:
        counts["archive_entries"]+=1
        if pid not in bypid:
            continue
        counts["matching_articles"]+=1
        raw=(entry.get("content") or {}).get("$t","")
        parser=Links()
        parser.feed(raw)
        parser.close()
        labels={catalogue_name_key(x.get("term","")) for x in entry.get("category",[])}
        title=entry.get("title",{}).get("$t","")
        for r in bypid[pid]:
            if normalized(title)!=normalized(r["title"]) or catalogue_name_key(r["name"]) not in labels:
                continue
            if site_key(r["website"]) in parser.sites:
                found[r["slug"]].append(r)
    accepted=[]
    owners=defaultdict(set)
    ids=defaultdict(set)
    for slug,rows in found.items():
        for r in rows:
            owners[site_key(r["website"])].add(slug)
            ids[r["mbid"]].add(slug)
    for slug,rows in sorted(found.items()):
        if len({r["mbid"] for r in rows})!=1 or len({site_key(r["website"]) for r in rows})!=1 or any(
                owners[site_key(r["website"])]!={slug} or ids[r["mbid"]]!={slug} for r in rows):
            counts["conflicting_artist_matches"]+=1
            continue
        accepted.append(dict(slug=slug,mbid=rows[0]["mbid"],website=rows[0]["website"],evidence=rows,previewOnly=True))
    counts.update(eligible_artists=len({r["slug"] for v in bypid.values() for r in v}),
                  exact_website_artists=len(accepted))
    return accepted,dict(counts)


def main():
    p=argparse.ArgumentParser()
    for arg in ("proof","registry","audit","output"):
        p.add_argument("--"+arg,required=True,type=Path)
    args=p.parse_args()
    reg=validate_registry(json.loads(args.registry.read_text()))
    authored=editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    result,stats=audit(reg,authored,audit_candidates(args.audit),posts())
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"website-anchor-preview.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (args.output/"website-audit-stats.json").write_text(json.dumps(stats,indent=2))
    print(json.dumps(stats,indent=2))

if __name__=="__main__":
    main()
