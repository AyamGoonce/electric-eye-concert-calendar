"""Promote authored review search evidence only after exact artist-ID lookup.
No MusicBrainz API, music downloads, or name-only search.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, urlopen

try:
    from .artist_external_links import DIGITS, apple_url, editorial_direct_articles, entry_link, validate_registry
    from .artist_archive_apple import direct_article, valid_card
    from .apple_index_recovery import catalogue_name_key, normalize
    from .preview_authored_release_identity import inventory, COUNTRIES
except ImportError:
    from artist_external_links import DIGITS, apple_url, editorial_direct_articles, entry_link, validate_registry
    from artist_archive_apple import direct_article, valid_card
    from apple_index_recovery import catalogue_name_key, normalize
    from preview_authored_release_identity import inventory, COUNTRIES

SOURCE = "Electric Eye authored album review and exact Apple artist metadata"


def artist_metadata(row, aid, country):
    if row.get("wrapperType") != "artist" or str(row.get("artistId")) != aid:
        return None
    if not DIGITS.fullmatch(aid) or not row.get("artistName"):
        return None
    url = row.get("artistLinkUrl") or row.get("artistViewUrl") or ""
    try:
        u = urlsplit(url)
        if (u.scheme != "https" or u.hostname not in {"music.apple.com","itunes.apple.com"}
                or u.username or u.password or u.port or u.fragment):
            return None
        if not re.fullmatch(r"/"+country+r"/artist/(?:[^/]+/)?(?:id)?"+aid+r"/?",u.path):
            return None
    except ValueError:
        return None
    return {"artistId":aid,"artistName":row["artistName"],"artistUrl":url,"storefront":country}


def valid_metadata(m, aid, country, name):
    if not isinstance(m,dict) or m.get("storefront") != country:
        return False
    return bool(artist_metadata({"wrapperType":"artist","artistId":m.get("artistId"),
                                 "artistName":m.get("artistName"),"artistLinkUrl":m.get("artistUrl")},aid,country)
                and catalogue_name_key(m["artistName"]) == catalogue_name_key(name))


def lookup(ids, country):
    req=Request("https://itunes.apple.com/lookup?"+urlencode({"id":",".join(ids),"country":country}),
                headers={"Accept":"application/json","User-Agent":"ElectricEyeAuthoredReviewIdentity/1.0"})
    with urlopen(req, timeout=40) as response:
        payload=json.load(response)
    if not isinstance(payload.get("results"),list) or payload.get("resultCount") != len(payload["results"]):
        raise ValueError("Invalid artist lookup response")
    found=defaultdict(list)
    for row in payload["results"]:
        aid=str(row.get("artistId",""))
        if aid in ids and (m:=artist_metadata(row,aid,country)):
            found[aid].append(m)
    return {aid:found[aid] for aid in ids}


def valid_review(e, slug, name, aid, authored):
    if e.get("slug") != slug or e.get("name") != name or not direct_article(e,authored):
        return False
    synthetic={"artists":{slug:{"name":name,"links":{}}}}
    if not any(r["postId"]==e.get("postId") and r["releaseTitle"]==e.get("releaseTitle")
               for r in inventory(synthetic,authored)):
        return False
    card=e.get("card",{})
    country=e.get("storefront")
    if country not in COUNTRIES or card.get("appleArtistId") != aid or not valid_card(card,card.get("stableId"),country):
        return False
    if catalogue_name_key(card["creator"]) != catalogue_name_key(name) or normalize(card["title"]) != normalize(e["releaseTitle"]):
        return False
    meta=e.get("artistMetadata",{})
    return all(c in meta and isinstance(meta[c],list) for c in COUNTRIES) and any(meta[c] for c in COUNTRIES) and all(
        valid_metadata(m,aid,c,name) for c in COUNTRIES for m in meta[c])


def retained_review_evidence(slug, record, authored):
    aid=record.get("anchors",{}).get("apple")
    link=record.get("links",{}).get("appleMusic",{})
    if not aid or link.get("url")!=apple_url(aid) or link.get("source")!=SOURCE:
        return []
    return [e for e in record.get("editorialReviewTitleEvidence",[]) if valid_review(e,slug,record["name"],aid,authored)]


def apply(registry, rows, authored, metadata):
    owners=defaultdict(set)
    artists=registry["artists"]
    for slug,r in artists.items():
        if aid:=r.get("anchors",{}).get("apple"):
            owners[aid].add(slug)
        if url:=r["links"].get("appleMusic",{}).get("url"):
            owners[url.rstrip("/").rsplit("/",1)[-1]].add(slug)
    proposals=defaultdict(list)
    stats=Counter()
    for row in rows:
        slug=row.get("slug")
        r=artists.get(slug)
        aid=row.get("appleArtistId")
        if not r or r["links"] or r.get("anchors") or r.get("musicbrainz") or r.get("wikidata") or not DIGITS.fullmatch(str(aid)):
            stats["not_unresolved"]+=1
            continue
        meta={c:metadata.get(c,{}).get(aid) for c in COUNTRIES}
        if any(v is None for v in meta.values()):
            stats["metadata_pending"]+=1
            continue
        evidence=[dict(e,artistMetadata=meta) for e in row.get("evidence",[])]
        if not evidence or not all(valid_review(e,slug,r["name"],aid,authored) for e in evidence):
            stats["creator_or_evidence_rejected"]+=1
            continue
        proposals[slug].extend(evidence)
        owners[aid].add(slug)
    for slug,evidence in proposals.items():
        aids={e["card"]["appleArtistId"] for e in evidence}
        if len(aids)!=1 or owners[next(iter(aids))]!={slug}:
            stats["conflicting_or_shared_id"]+=1
            continue
        aid=next(iter(aids))
        r=artists[slug]
        r.setdefault("anchors",{})["apple"]=aid
        r["links"]["appleMusic"]=entry_link(apple_url(aid),SOURCE,sorted({e["articleUrl"]+" (exact reviewed release "+e["releaseTitle"]+")" for e in evidence}))
        r["editorialReviewTitleEvidence"]=evidence
        stats["new_artists"]+=1
    return validate_registry(registry),dict(stats)


def main():
    p=argparse.ArgumentParser()
    for arg in ("proof","registry","preview","output"):
        p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--cache",type=Path)
    args=p.parse_args()
    registry=validate_registry(json.loads(args.registry.read_text()))
    authored=editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    rows=json.loads(args.preview.read_text())
    ids=sorted({r["appleArtistId"] for r in rows if DIGITS.fullmatch(str(r.get("appleArtistId")))})
    if len(ids)>40:
        raise ValueError("Bounded exact lookup supports at most 40 IDs")
    metadata=json.loads(args.cache.read_text()) if args.cache and args.cache.exists() else {}
    args.output.mkdir(parents=True,exist_ok=True)
    for c in COUNTRIES:
        missing=[aid for aid in ids if aid not in metadata.get(c,{})]
        if missing:
            if c != COUNTRIES[0]:
                time.sleep(3.5)
            metadata.setdefault(c,{}).update(lookup(missing,c))
        (args.output/"review-artist-metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2))
    result,stats=apply(registry,rows,authored,metadata)
    (args.output/"artist-links.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (args.output/"review-anchor-stats.json").write_text(json.dumps(stats,indent=2))
    print(json.dumps(stats,indent=2))


if __name__=="__main__":
    main()
