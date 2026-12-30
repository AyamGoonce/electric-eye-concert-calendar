"""Independently publish country overlays; never rewrite French payloads.

Only local catalogue evidence can produce a regional card. Expensive artist
queries and exact product lookups are shared across articles per territory.
A bounded queue gradually covers the archive, including independently discovered
books with the established Toolbox tracking format.
"""
from __future__ import annotations

import argparse
import hashlib
import gzip
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from .apple_index_recovery import (AFFILIATE_TOKEN, affiliate_link, normalize, catalogue_name_key,
        verified_artist_ids, article_excluded_names, cross_media_item, merge_cards,
        card_key, _AppleArtwork, synopsis_is_film_subject, playlist_focus_ids, is_playlist_focus_card, rank_playlist_focus,
        filter_watch_relevance, watch_relevance_kind, watch_priority, REGIONAL_REVIEWED_TV)
    from .apple_read_pilot import PILOT_SUBJECTS, book_card, is_pilot_link, read_subjects, read_query, rank_read_cards, read_language_allowed, read_language_priority, PRIORITY_READ_ARTISTS
except ImportError:
    from apple_index_recovery import (AFFILIATE_TOKEN, affiliate_link, normalize, catalogue_name_key,
        verified_artist_ids, article_excluded_names, cross_media_item, merge_cards,
        card_key, _AppleArtwork, synopsis_is_film_subject, playlist_focus_ids, is_playlist_focus_card, rank_playlist_focus,
        filter_watch_relevance, watch_relevance_kind, watch_priority, REGIONAL_REVIEWED_TV)
    from apple_read_pilot import PILOT_SUBJECTS, book_card, is_pilot_link, read_subjects, read_query, rank_read_cards, read_language_allowed, read_language_priority, PRIORITY_READ_ARTISTS

try:
    from .apple_editorial_themes import SOURCE as THEME_SOURCE, payload_themes, parameters as theme_parameters, cache_key as theme_cache_key, theme_card, collect as collect_themes, apply_cards as apply_theme_cards
except ImportError:
    from apple_editorial_themes import SOURCE as THEME_SOURCE, payload_themes, parameters as theme_parameters, cache_key as theme_cache_key, theme_card, collect as collect_themes, apply_cards as apply_theme_cards

try:
    from .apple_retired_posts import RETIRED_POST_IDS, is_retired
except ImportError:
    from apple_retired_posts import RETIRED_POST_IDS, is_retired

COUNTRIES = ("us", "gb", "ca", "de", "au")
PILOT_POSTS = ("5790701607339442535", "3094638451486709593",
               "4868829360120189881", "4762478676979091786",
               "2073130613575012966", "5991223662652039773")
VERSION = 1
DAY = 86400
HOSTS = {"music.apple.com","geo.music.apple.com","itunes.apple.com","tv.apple.com","books.apple.com"}

class Deferred(Exception):
    pass

def local_product(url, country, identifier=None):
    """No blind storefront rewriting or arbitrary redirects."""
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        path = p.path.strip("/").split("/")
        return (p.scheme == "https" and p.netloc in HOSTS and len(path) >= 3
                and path[0] == country and
                (identifier is None or path[-1].removeprefix("id") == str(identifier)))
    except ValueError:
        return False

def local_art(url):
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        return p.scheme == "https" and bool(p.hostname and p.hostname.endswith(".mzstatic.com")) and not p.username and not p.password
    except ValueError:
        return False

def raw_id(card):
    path = urllib.parse.urlsplit(str(card.get("canonicalAppleUrl") or card.get("url") or "")).path
    ident = path.rstrip("/").rsplit("/",1)[-1].removeprefix("id")
    return ident if re.fullmatch(r"[0-9]+|umc\.(?:cmc|cmr\.its\.bun)\.[a-z0-9]{15,32}", ident) else None

def media_kind(card, category):
    if category == "READ":
        return "audiobook" if "audio" in normalize(card.get("mediaType")) else "ebook"
    if category == "LISTEN":
        return "album"
    return "music-video" if "music video" in normalize(card.get("mediaType")) else "feature-movie"

def kind(row):
    return "album" if row.get("wrapperType") == "collection" and row.get("collectionType") in (None,"Album") else row.get("kind") or row.get("wrapperType")

def row_id(row):
    return str(row.get("collectionId") if kind(row) == "album" else (row.get("trackId") or row.get("collectionId")))

def row_url(row):
    return (row.get("collectionViewUrl") if kind(row) == "album" else (row.get("trackViewUrl") or row.get("collectionViewUrl"))) or ""

def regional_card(row, country, category, expected_kind, prior=None):
    if kind(row) != expected_kind:
        return None
    ident = row_id(row)
    url = row_url(row)
    art = row.get("artworkUrl100") or ""
    title = row.get("collectionName") if expected_kind == "album" else row.get("trackName") or row.get("collectionName")
    if not ident.isdigit() or not local_product(url,country,ident) or not local_art(art) or not title:
        return None
    parsed=urllib.parse.urlsplit(url)
    expected_path={"album":"album","music-video":"music-video","feature-movie":"movie"}.get(expected_kind)
    if expected_path and parsed.path.strip("/").split("/")[1]!=expected_path:
        return None
    if expected_kind in {"album","music-video"} and parsed.hostname not in {"music.apple.com","geo.music.apple.com","itunes.apple.com"}:
        return None
    if expected_kind=="feature-movie" and parsed.hostname not in {"tv.apple.com","itunes.apple.com"}:
        return None
    if category == "READ":
        # Separate pilot-only discovery; do not launder a link by changing its country.
        return None
    link_source=urllib.parse.urlunsplit(("https","geo.music.apple.com",parsed.path,parsed.query,"")) if expected_kind in {"album","music-video"} else url
    link = affiliate_link(link_source, category)
    if not link:
        return None
    result = dict(prior or {})
    result.update(stableId=ident, category=category, title=title,
                  mediaType={"album":"Album","music-video":"music-video","feature-movie":"Film"}[expected_kind],
                  creator=(prior or {}).get("creator") if expected_kind=="feature-movie" and prior else row.get("artistName") or "",
                  url=link, canonicalAppleUrl=url, artworkUrl=art,
                  storefront=country.upper(), regionalEvidence="CATALOGUE_LOOKUP",
                  releaseDate=row.get("releaseDate"), description=row.get("longDescription") or row.get("description") or "",
                  price=None)
    if expected_kind in {"album","music-video"}:
        result["appleArtistId"] = str(row.get("artistId") or "")
    else:
        result["director"] = row.get("artistName") or (prior or {}).get("director","")
    price = row.get("collectionPrice") if expected_kind=="album" else row.get("trackPrice")
    if isinstance(price,(int,float)) and not isinstance(price,bool) and price >= 0 and re.fullmatch(r"[A-Z]{3}", str(row.get("currency") or "")):
        result["price"] = {"value":price,"currency":row["currency"],"formatted":None}
    return result

_last_request = 0.0

def fetch_json(url):
    global _last_request
    # Apple documents a roughly 20-request/minute Search API limit.
    time.sleep(max(0, 3.2-(time.monotonic()-_last_request)))
    _last_request=time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"ElectricEyeStorefront/1.0"}),timeout=12) as res:
        data=json.load(res)
    if not isinstance(data.get("results"),list):
        raise ValueError("Invalid catalogue response")
    return data["results"]

class TVMetadata(_AppleArtwork):
    def __init__(self, country="fr"):
        super().__init__()
        self.country=country
        self.title=""
        self.desc=""
        self.people=set()
        self.movies=set()
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        a=dict(attrs)
        if tag=="meta" and a.get("property")=="og:title":
            self.title=(a.get("content") or "").split(" - Apple")[0].strip()
        if tag=="meta" and a.get("property")=="og:description":
            self.desc=a.get("content") or ""
        if tag=="a":
            link=urllib.parse.urlsplit(urllib.parse.urljoin("https://tv.apple.com",a.get("href") or ""))
            parts=link.path.strip("/").split("/")
            if link.scheme=="https" and link.netloc=="tv.apple.com" and len(parts)>=3 and parts[0]==self.country:
                if parts[1]=="person" and re.fullmatch(r"umc\.cpc\.[a-z0-9]{15,32}",parts[-1]):
                    self.people.add(parts[-1])
                if parts[1]=="movie" and re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}",parts[-1]):
                    self.movies.add(parts[-1])

def fetch_tv_person(country,ident):
    url="https://tv.apple.com/"+country+"/person/"+ident
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"text/html"}),timeout=12) as res:
            actual=res.geturl()
            if not local_product(actual,country,ident) or urllib.parse.urlsplit(actual).netloc!="tv.apple.com" or not urllib.parse.urlsplit(actual).path.startswith("/"+country+"/person/"):
                return None
            parser=TVMetadata(country)
            parser.feed(res.read(5*1024*1024).decode("utf-8","replace"))
    except urllib.error.HTTPError as e:
        if e.code in {404,410}: return None
        raise
    if not parser.title or normalize(parser.title) in {"apple tv","apple"}:
        return None
    return {"title":parser.title,"movies":sorted(parser.movies)}

def fetch_tv(country, ident):
    bundle=ident.startswith("umc.cmr.its.bun.")
    url="https://tv.apple.com/"+country+("/movie-bundle/" if bundle else "/movie/")+ident
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Accept":"text/html"}),timeout=12) as res:
            actual=res.geturl()
            if not local_product(actual,country,ident) or urllib.parse.urlsplit(actual).netloc!="tv.apple.com" or not urllib.parse.urlsplit(actual).path.startswith("/"+country+("/movie-bundle/" if bundle else "/movie/")):
                return None
            parser=TVMetadata(country)
            parser.feed(res.read(5*1024*1024).decode("utf-8","replace"))
    except urllib.error.HTTPError as e:
        if e.code in {404,410}: return None
        raise
    if not parser.title or not local_art(parser.image) or normalize(parser.title) in {"apple tv","apple"}:
        return None
    # This proves a local product page exists, NOT a purchase or streaming entitlement.
    return {"stableId":ident,"category":"WATCH","mediaType":"Movie Bundle" if bundle else "Film","title":parser.title,
            "description":parser.desc,"canonicalAppleUrl":actual,"url":affiliate_link(actual,"WATCH"),
            "artworkUrl":parser.image,"storefront":country.upper(),"price":None,
            "regionalEvidence":"LOCAL_TV_PRODUCT_PAGE","tvPersonIds":sorted(parser.people)}

WATCH_DISCOVERY_VERSION = 2
WATCH_ROLLOUT_POSTS = {"9026119614484493666", "6762678792352595545", "3978641594581631474", "6688351780588991041", "1917154051994941750", "1388763038165282254", "341795797691608547", "8541967892231220410", "1498468518662435532", "5345421111066808879", "8651833606385881831", "3469800381023921396", "7926973378583288561", "2984808427202524265", "5772372457744582490"}

def film_evidence(row, name):
    """Only explicit subject or performer evidence, never soundtrack mentions."""
    desc = row.get("longDescription") or row.get("description") or ""
    if synopsis_is_film_subject(name, desc):
        evidence = cross_media_item(row, name, "movie")
        if evidence and evidence.get("relevanceTier") == "DIRECT":
            return evidence
    # Concert films often describe a performance rather than a documentary
    # subject. Require the exact artist credit in the title AND an explicit
    # artist-as-performer relationship in the synopsis.
    key = normalize(name)
    if not key or len(key) < 4:
        return None
    n = r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])"
    title = normalize(row.get("trackName"))
    body = normalize(desc)
    performance = r"(?:perform(?:s|ed|ing)?|plays?|live in concert|live on stage|concert performance|en concert|sur scene)"
    if (re.search(n,title) and
        (re.search(n+r" (?:\w+ ){0,3}"+performance,body) or
         re.search(r"(?:concert|performance|concert film) (?:by|of|from|de) "+n,body))):
        evidence = cross_media_item(row,name,"movie") or {}
        return dict(evidence, creator=name, filmSubjectArtist=name, relevanceTier="DIRECT",
                    relevanceScore=116, relevanceReason="Concert performance — "+name,
                    discoverySource="VERIFIED_FILM_SUBJECT")
    return None

def query_key(country, endpoint, params, artist_id=None, film_subject=None):
    key="|".join([country,endpoint,urllib.parse.urlencode(sorted(params.items())),artist_id or ""])
    if params.get("media")=="movie":
        key+="|subject-v2" if film_subject is None else "|watch-v2|"+film_subject
    if params.get("media") in {"ebook","audiobook"}: key+="|read-v3"
    return key

class Catalogue:
    def __init__(self,state, fetch=fetch_json, tv=fetch_tv, max_requests=100, now=None, people=fetch_tv_person):
        self.state=state;self.fetch=fetch;self.tv=tv;self.people=people;self.remaining=max_requests
        self.now=int(time.time()) if now is None else now
    def request(self,country,endpoint,params,artist_id=None,cache_query=True,film_subject=None):
        key=query_key(country,endpoint,params,artist_id,film_subject)
        def query():
            rows=self.fetch("https://itunes.apple.com/"+endpoint+"?"+urllib.parse.urlencode(dict(params,country=country)))
            result=[]
            fields={"wrapperType","kind","collectionType","trackId","collectionId","trackName","collectionName",
                "artistId","artistName","collectionViewUrl","trackViewUrl","artworkUrl100","artworkUrl60",
                "description","longDescription","genres","primaryGenreName","releaseDate","collectionPrice","trackPrice","currency","language","languageCode","bookLanguage"}
            for row in rows:
                if not isinstance(row,dict): continue
                if artist_id and str(row.get("artistId"))!=artist_id: continue
                if params.get("media")=="movie":
                    if film_subject is not None:
                        if not film_evidence(row,film_subject): continue
                    elif not synopsis_is_film_subject(params["term"],row.get("longDescription") or row.get("description") or ""): continue
                if not local_product(row_url(row),country,row_id(row)): continue
                if params.get("media") in {"ebook","audiobook"}:
                    term=params["term"]
                    # Search term may be either a musical artist or genre query.
                    if not (book_card(row,term,"artist",params["media"],country) or
                            (term.endswith(" music") and book_card(row,term[:-6],"genre",params["media"],country))):
                        continue
                result.append({k:(v[:6000] if isinstance(v,str) and k in {"description","longDescription"} else v) for k,v in row.items() if k in fields})
            return result
        if cache_query:
            return self.cached(key,query,positive_days=30,empty_days=14) if (
                params.get("entity")=="musicVideo" or film_subject is not None) else self.cached(key,query)
        rows=self.cached(key,query)
        self.state.pop(key,None)
        return rows
    def cached(self,key,fn,positive_days=14,empty_days=2):
        entry=self.state.get(key,{})
        if entry.get("expires",0)>self.now:
            return entry["value"]
        if self.remaining<=0: raise Deferred("request budget reached")
        self.remaining-=1
        try:
            value=fn()
        except Exception as exc:
            # Failed requests never count as a definitive empty catalogue.
            if "value" in entry and entry["expires"]+7*DAY>self.now:
                return entry["value"]
            raise Deferred(str(exc)) from exc
        self.state[key]={"expires":self.now+(positive_days if value else empty_days)*DAY,"value":value}
        return value
    def lookup(self,country,ids):
        result={}
        # Cache each product independently of article and request grouping.
        missing=[]
        for ident in sorted(set(ids)):
            entry=self.state.get(country+"|product|"+ident,{})
            if entry.get("expires",0)>self.now:
                result[ident]=entry["value"]
            else: missing.append(ident)
        for start in range(0,len(missing),40):
            chunk=missing[start:start+40]
            rows=self.request(country,"lookup",{"id":",".join(chunk)},cache_query=False)
            found={row_id(r):r for r in rows if isinstance(r,dict) and row_id(r) in chunk and local_product(row_url(r),country,row_id(r))}
            for ident in chunk:
                value=found.get(ident)
                self.state[country+"|product|"+ident]={"expires":self.now+(14 if value else 2)*DAY,"value":value}
                result[ident]=value
        return result
    def film(self,country,ident):
        return self.cached(country+"|tv|"+ident,lambda:self.tv(country,ident))

class CachedRegionalCatalogue:
    """Read verified products only; incomplete cache entries are not negative results."""
    def __init__(self, state, now):
        self.state=state
        self.cache=Catalogue(state,max_requests=0,now=now)
        self.now=now
    def lookup(self,country,ids):
        return {ident:entry["value"] for ident in set(ids)
                if (entry:=self.state.get(country+"|product|"+ident,{})).get("expires",0)>self.now}
    def request(self,*args,**kwargs):
        try: return self.cache.request(*args,**kwargs)
        except Deferred: return []
    def film(self,*args,**kwargs):
        try: return self.cache.film(*args,**kwargs)
        except Deferred: return None

def theme_lookup(cache, theme, entity, params, country, cached_only=False):
    key = theme_cache_key(theme,entity,params,country)
    entry = cache.state.get(key,{})
    if cached_only or entry.get("retryAt",0)>cache.now:
        return entry.get("value",[])
    def query():
        rows = cache.fetch("https://itunes.apple.com/search?"+urllib.parse.urlencode(dict(params,country=country)))
        return [c for row in rows if isinstance(row,dict) and (c:=theme_card(row,theme,entity,country))]
    try:
        return cache.cached(key,query)
    except Deferred:
        # A failed lookup isn't a verified negative catalogue result.
        if cache.remaining>0:
            cache.state[key]=dict(entry,retryAt=cache.now+3600)
        return entry.get("value",[])


def seed_regional_themes(payloads,cache,budget,countries=COUNTRIES):
    themes=sorted({theme for p in payloads.values() for theme in payload_themes(p)})
    start=cache.remaining
    # Interleave themes, query variants and territories. New missing entries
    # precede refreshes so an old popular subject cannot starve the others.
    queue=[]
    for theme in themes:
        for country in countries:
            for i,(entity,params) in enumerate(theme_parameters(theme,country)):
                key=theme_cache_key(theme,entity,params,country)
                old=cache.state.get(key,{})
                if max(old.get("expires",0),old.get("retryAt",0))<=cache.now:
                    queue.append((bool(old),i,countries.index(country),theme,country,entity,params))
    for _,_,_,theme,country,entity,params in sorted(queue,key=lambda x:x[:4]):
        if start-cache.remaining>=budget or cache.remaining<=0: break
        theme_lookup(cache,theme,entity,params,country)
    return start-cache.remaining


def publish_regional_themes(payloads,jobs,cache,target,now,countries=COUNTRIES):
    """Update already existing overlays without rebuilding their artist media."""
    changed=0
    for pid,p in payloads.items():
        active=payload_themes(p)
        for country in countries:
            job=jobs.get(country+"|"+pid,{})
            if not active and not job.get("editorialThemes"): continue
            path=target/country/(pid+".js")
            try:
                prior=json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split("window.__eeAppleRegionalReceive(",1)[1])[0]
            except (OSError,ValueError,IndexError): continue
            # The article's current labels, not its possibly stale overlay.
            rows=collect_themes(p,country,lambda *args:theme_lookup(cache,*args,cached_only=True))
            revised=apply_theme_cards(prior,rows,active)
            job["editorialThemes"]=active
            if revised==prior: continue
            revised["generatedAt"]=now
            write_overlay(path,revised)
            if job.get("fingerprint"):
                job["categories"]={g["category"]:len(g["items"]) for g in revised["categories"]}
            else:
                job["partialCount"]=sum(len(g["items"]) for g in revised["categories"])
            changed+=1
    return changed


def seed_repertoire_films(payloads, cache, budget, countries=COUNTRIES):
    """Discover films in each local catalogue, without requiring a French edition.
    One query per verified repertoire artist and territory; shared by every article.
    """
    from collections import Counter
    sources=Counter()
    for pid,p in payloads.items():
        for name,aid in (p.get("identity") or {}).get("repertoireArtistIds",{}).items():
            if str(aid).isdigit() and normalize(name) not in article_excluded_names(pid):
                sources[name]+=1
    used=0
    for name,_ in sources.most_common():
        for country in countries:
            if used>=budget or cache.remaining<=0: return used
            before=cache.remaining
            try:
                cache.request(country,"search",{"term":name,"media":"movie","entity":"movie","limit":200},film_subject=name)
            except Deferred as exc:
                print("Regional repertoire film search deferred",country,name,str(exc)[:180])
            used+=before-cache.remaining
    return used


def seed_regional_books(payloads, cache, budget, countries=COUNTRIES):
    """Independent queue for READ that cannot hold up album/film completion."""
    from collections import Counter
    counts, specs, priorities = Counter(), {}, {}
    for pid, p in payloads.items():
        for name, mode, priority in read_subjects(p, pid):
            for entity in ("ebook", "audiobook"):
                for country in countries:
                    params = read_query(name, mode, entity)
                    key = (country, name, mode, entity)
                    specs[key] = params
                    counts[key] += 1
                    priorities[key] = min(priorities.get(key,3), -1 if priority == 1 else priority)
    used=0
    # Uncached searches first, then expired entries; avoid exhausting the
    # budget on the same popular titles before reaching the archive.
    def cache_key(key):
        return "|".join([key[0],"search",urllib.parse.urlencode(sorted(specs[key].items())),"","read-v3"])
    keys = sorted(specs, key=lambda k: (normalize(k[1]) not in PRIORITY_READ_ARTISTS, priorities[k]!=-1, bool(cache.state.get(cache_key(k))), priorities[k], -counts[k], k))
    for key in keys:
        if used>=budget or cache.remaining<=0: break
        entry=cache.state.get(cache_key(key),{})
        if max(entry.get("expires",0),entry.get("retryAt",0))>cache.now: continue
        before=cache.remaining
        try:
            cache.request(key[0],"search",specs[key])
        except Deferred as exc:
            cache.state[cache_key(key)]=dict(entry,expires=entry.get("expires",cache.now),retryAt=cache.now+3600)
            print("Regional READ search deferred",key[0],key[1],str(exc)[:180])
        used+=before-cache.remaining
    return used


def regional_read_cards(payload,country,catalogue):
    pairs=[]
    for name,mode,priority in read_subjects(payload):
        for entity in ("ebook","audiobook"):
            for row in catalogue.request(country,"search",read_query(name,mode,entity)):
                card=book_card(row,name,mode,entity,country=country)
                if card: pairs.append((priority,card))
    return rank_read_cards(pairs,country)


def publish_completed_read(payloads,jobs,cache,target,now,countries=COUNTRIES):
    """Add verified cached books to completed overlays without rebuilding media.
    Do not replace existing books with a smaller, only partially searched set."""
    cached=CachedRegionalCatalogue(cache.state,now)
    changed=0
    for pid,p in payloads.items():
        subject_fp=editorial_subject_fingerprint(p)
        for country in countries:
            job=jobs.get(country+"|"+pid,{})
            complete=bool(job.get("fingerprint") and not job.get("identityRepairPending") and job.get("subjectFingerprint")==subject_fp)
            # Even an incomplete overlay may carry a now-disproven language
            # from an earlier cache. Clean it without adding new products.
            if not complete and not job.get("partialCount"): continue
            path=target/country/(pid+".js")
            try:
                prior=json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split("window.__eeAppleRegionalReceive(",1)[1])[0]
            except (OSError,ValueError,IndexError): continue
            old=next((g["items"] for g in prior["categories"] if g["category"]=="READ"),[])
            retained=[c for c in old if read_language_allowed(c,country)]
            rows=regional_read_cards(p,country,cached) if complete else retained
            if len(rows)<len(retained):
                rows=merge_cards(rows,retained)
                rows.sort(key=lambda c:read_language_priority(c,country))
            if rows==old: continue
            prior["categories"]=[g for g in prior["categories"] if g["category"]!="READ"]+([{"category":"READ","items":rows}] if rows else [])
            prior["readPilotOnly"]=False
            prior["generatedAt"]=now
            write_overlay(path,prior)
            if complete:
                job.setdefault("categories",{})["READ"]=len(rows)
            else:
                job["partialCount"]=sum(len(g["items"]) for g in prior["categories"])
            changed+=1
    return changed


def seed_regional_products(payloads, jobs, cache, budget, countries=COUNTRIES):
    """Prioritize products that unlock the largest number of unserved articles.
    Batch exact numeric products across articles, not one article at a time.
    No extra requests beyond the existing shared Apple quota.
    """
    from collections import Counter
    pending={}
    film_pending={}
    subject_fps={pid:editorial_subject_fingerprint(p) for pid,p in payloads.items()}
    for country in countries:
        counts=Counter()
        films=Counter()
        corrected=set()
        for pid,p in payloads.items():
            existing=jobs.get(country+"|"+pid,{})
            previous=existing.get("partialSubjectFingerprint") or existing.get("subjectFingerprint")
            repaired=bool(existing.get("identityRepairPending") or (previous and previous!=subject_fps[pid]))
            focused=playlist_focus_ids(p)
            focus_due=bool(focused and existing.get("playlistFocus")!=focused)
            if not repaired and not focus_due and (existing.get("fingerprint") or existing.get("partialCount",0)>=8):
                continue
            linked=(p.get("identity") or {}).get("linkedAlbumIds",{})
            for ident in linked:
                if cache.state.get(country+"|product|"+ident,{}).get("expires",0)<=cache.now:
                    counts[ident]+=1
                    corrected.add(ident)
            # A small starting set per section gives breadth without allowing
            # a single huge discography to monopolize the queue.
            for group in p.get("categories",[]):
                if group.get("category") not in {"LISTEN","WATCH"}: continue
                ids=list(dict.fromkeys(i for item in group.get("items",[])
                           if item.get("discoverySource")!=THEME_SOURCE and (i:=raw_id(item)) and i.isdigit()))[:8]
                missing=[i for i in ids if cache.state.get(country+"|product|"+i,{}).get("expires",0)<=cache.now]
                counts.update(missing)
                if repaired or focus_due:
                    corrected.update(i for item in group["items"] if (item.get("relevanceTier")=="DIRECT" or is_playlist_focus_card(item,focused,group["category"]))
                                     and (i:=raw_id(item)) in missing)
                if group.get("category")=="WATCH":
                    for item in group["items"][:8]:
                        i=raw_id(item)
                        if (i and i.startswith("umc.") and item.get("relevanceTier")=="DIRECT"
                                and cache.state.get(country+"|tv|"+i,{}).get("expires",0)<=cache.now):
                            films[i]+=1
        film_pending[country]=[i for i,_ in films.most_common()]
        pending[country]=sorted(counts,key=lambda i:(i not in corrected,-counts[i],i))
    used=0
    # Reserve a small part of the coverage budget for popular direct films,
    # whose Apple TV product pages require individual local verification.
    film_budget=budget//4
    while used<film_budget and cache.remaining>0 and any(film_pending.values()):
        for country in countries:
            if used>=film_budget or cache.remaining<=0: break
            if not film_pending[country]: continue
            before=cache.remaining
            try: cache.film(country,film_pending[country].pop(0))
            except Deferred as exc:
                print("Regional film seed deferred",country,str(exc)[:180])
                film_pending[country]=[]
            used+=before-cache.remaining
    # Round-robin all countries, then continue where more work remains.
    while used<budget and cache.remaining>0 and any(pending.values()):
        for country in countries:
            if used>=budget or cache.remaining<=0: break
            ids=pending[country][:40]
            del pending[country][:40]
            if not ids: continue
            before=cache.remaining
            try: cache.lookup(country,ids)
            except Deferred as exc:
                print("Regional seed deferred",country,str(exc)[:180])
                pending[country]=[]
            used+=before-cache.remaining
    return used

def publish_cached_coverage(payloads,jobs,cache,target,now,countries=COUNTRIES):
    """Publish a verified subset early, then let full jobs finish enrichment.
    Never overwrite a full overlay or replace a richer partial with a smaller one.
    """
    cached=CachedRegionalCatalogue(cache.state,now)
    # Skip articles without any possible cached evidence for the country,
    # avoiding thousands of fruitless catalogue builds on the first runs.
    available={c:set() for c in countries}
    for key,entry in cache.state.items():
        if entry.get("expires",0)<=now or not entry.get("value"): continue
        parts=key.split("|")
        if len(parts)==3 and parts[0] in available and parts[1] in {"product","tv"}:
            available[parts[0]].add(parts[2])
    count=0
    for pid,p in payloads.items():
        ids={ident for group in p.get("categories",[]) for item in group.get("items",[])
             if (ident:=raw_id(item))}
        ids.update((p.get("identity") or {}).get("linkedAlbumIds",{}))
        fp=fingerprint(p)
        subject_fp=editorial_subject_fingerprint(p)
        for country in countries:
            key=country+"|"+pid
            old=jobs.get(key,{})
            if old.get("fingerprint") and not old.get("identityRepairPending"):
                continue
            if old.get("partialSubjectFingerprint") and old["partialSubjectFingerprint"]!=subject_fp:
                (target/country/(pid+".js")).unlink(missing_ok=True)
                old={k:v for k,v in old.items() if not k.startswith("partial")}
                jobs[key]=old
            repertoire=(p.get("identity") or {}).get("repertoireArtistIds",{})
            local_films=any(cached.request(country,"search",{"term":name,"media":"movie","entity":"movie","limit":200},film_subject=name)
                            for name in set(repertoire) | set(verified_artist_ids(p)))
            if not (ids & available[country]) and not local_films and not regional_read_cards(p,country,cached) and not collect_themes(p,country,lambda *args:theme_lookup(cache,*args,cached_only=True)): continue
            overlay=build_overlay(p,country,cached)
            size=sum(len(g["items"]) for g in overlay["categories"])
            if not size: continue
            if old.get("partialSubjectFingerprint")==subject_fp and (size<old.get("partialCount",0) or (size==old.get("partialCount",0) and old.get("partialGeneratedAt",0)+7*DAY>now)):
                continue
            overlay.update(generatedAt=now,regionalAvailability="CATALOGUE_VERIFIED_PARTIAL")
            write_overlay(target/country/(pid+".js"),overlay)
            jobs[key]=dict(old,partialCount=size,partialFingerprint=fp,partialSubjectFingerprint=subject_fp,partialGeneratedAt=now,editorialThemes=payload_themes(p))
            count+=1
    return count


def watch_artists(payload):
    pid=str(payload["postId"])
    ids=verified_artist_ids(payload)
    subject=payload.get("subject") or {}
    playlist=bool(subject.get("playlistArtists") or "playlist" in normalize(subject.get("title") or payload.get("title")) or "fridays-playlist" in str(payload.get("url") or ""))
    focus=playlist_focus_ids(payload)
    candidates=focus if playlist else {**(payload.get("identity") or {}).get("repertoireArtistIds",{}), **ids}
    return {name:str(aid) for name,aid in candidates.items()
            if normalize(name) not in article_excluded_names(pid) and str(aid).isdigit()}

def watch_queries(name, aid):
    # Always do both video discovery methods; a nonempty ID lookup is not
    # proof that the search catalogue contains no additional music videos.
    yield "lookup", {"id":aid,"entity":"musicVideo","limit":200}, aid, None
    yield "search", {"term":name,"media":"music","entity":"musicVideo","limit":200}, aid, None
    for term in (name, name+" concert"):
        yield "search", {"term":term,"media":"movie","entity":"movie","limit":200}, None, name

def watch_discovery(payload,country,catalogue):
    ids=verified_artist_ids(payload)
    cards=[]
    for name,aid in watch_artists(payload).items():
        related=name not in ids
        relation = {"relevanceTier":"CLOSELY_RELATED","relevanceScore":85,
                    "relevanceReason":"Repertoire performed by the article artist.",
                    "relationshipContext":"Repertoire performed by the article artist — "+name,
                    "discoverySource":"REPERTOIRE_ARTIST","recommendationProvenance":"REPERTOIRE_ARTIST"} if related else {}
        for endpoint,params,artist_id,film_subject in watch_queries(name,aid):
            for row in catalogue.request(country,endpoint,params,artist_id=artist_id,film_subject=film_subject):
                if film_subject:
                    evidence=film_evidence(row,name)
                    card=regional_card(row,country,"WATCH","feature-movie",evidence) if evidence else None
                else:
                    if str(row.get("artistId"))!=aid or catalogue_name_key(row.get("artistName"))!=catalogue_name_key(name): continue
                    card=regional_card(row,country,"WATCH","music-video")
                    if card:
                        card.update(relevanceTier="DIRECT",relevanceScore=99,relevanceReason="Official release by the verified article artist.",relationshipContext="Official release by "+name)
                if card:
                    card.update(relation, regionalDiscovery="ARTIST_CATALOGUE")
                    cards.append(card)
    return merge_cards(cards,cached_tv_watch(payload,country,catalogue))

def tv_name_match(name,title):
    key=normalize(name)
    return bool(key and len(key)>=4 and re.search(r"(?<![a-z0-9])"+re.escape(key)+r"(?![a-z0-9])",normalize(title)))

def tv_credit_card(card,name,person,country,movie):
    if not card or person not in card.get("tvPersonIds",[]) or not local_product(card.get("canonicalAppleUrl"),country,movie) or not local_art(card.get("artworkUrl")):
        return None
    # Reciprocal credit proves identity, but not relevance. Only artist-centred
    # films enter the independent regional queue; unrelated cast is not enough.
    if not (tv_name_match(name,card.get("title")) or synopsis_is_film_subject(name,card.get("description") or "")):
        return None
    return dict(card,creator=name,relevanceTier="DIRECT",relevanceScore=118,
                relevanceReason="Film subject — "+name,relationshipContext="Film subject — "+name,
                discoverySource="VERIFIED_FILM_SUBJECT",regionalDiscovery="APPLE_TV_FILMOGRAPHY")

def seed_local_tv_catalogues(payloads,cache,budget,fr_state,ranked=None,countries=COUNTRIES):
    ranked=ranked or {}
    artists={}
    for pid,p in payloads.items():
        for name,aid in watch_artists(p).items():
            entry=fr_state.get("tvperson|"+aid,{})
            person=entry.get("person","")
            if entry.get("identityVersion")!=2 or not re.fullmatch(r"umc\.cpc\.[a-z0-9]{15,32}",person or ""):
                continue
            key=(aid,name,person)
            artists[key]=min(artists.get(key,10**9),-50 if pid in WATCH_ROLLOUT_POSTS else ranked.get(pid,10**9))
    start=cache.remaining
    # Existing verified Music↔TV identity is a seed, not proof of regional
    # availability. First discover local filmography, then verify local films.
    pending=[]
    for (aid,name,person),rank in artists.items():
        for country in countries:
            pk=country+"|tvperson|"+aid+"|"+person
            entry=cache.state.get(pk,{})
            if max(entry.get("expires",0),entry.get("retryAt",0))<=cache.now:
                pending.append((rank,0,country,aid,name,person,pk,""))
            page=entry.get("value") or {}
            if entry.get("expires",0)<=cache.now or not tv_name_match(name,page.get("title")):
                continue
            french=set(fr_state.get("tvperson|"+aid,{}).get("movies",[]))
            # The first three unchecked candidates per artist/country per run;
            # regional-only IDs before those already known in France.
            movies=sorted(set(page.get("movies",[])),key=lambda m:(m in french,m))
            count=0
            for movie in movies:
                if not re.fullmatch(r"umc\.cmc\.[a-z0-9]{15,32}",movie): continue
                key=country+"|tvcredit|"+aid+"|"+person+"|"+movie
                old=cache.state.get(key,{})
                if max(old.get("expires",0),old.get("retryAt",0))>cache.now: continue
                pending.append((rank,1 if movie not in french else 2,country,aid,name,person,key,movie))
                count+=1
                if count==3: break
    for _,_,country,aid,name,person,key,movie in sorted(pending):
        if start-cache.remaining>=budget or cache.remaining<=0: break
        try:
            if movie:
                cache.cached(key,lambda:tv_credit_card(cache.tv(country,movie),name,person,country,movie),30,14)
            else:
                def checked_person():
                    page=cache.people(country,person)
                    return page if page and tv_name_match(name,page.get("title")) else None
                cache.cached(key,checked_person,30,14)
        except Deferred as exc:
            cache.state[key]=dict(cache.state.get(key,{}),retryAt=cache.now+1800)
            print("Regional TV deferred",country,str(exc)[:180])
    if hasattr(cache,"tv_credit_index"): del cache.tv_credit_index
    return start-cache.remaining

def cached_tv_watch(payload,country,catalogue):
    cards=[]
    direct=verified_artist_ids(payload)
    # Index once per cache instead of scanning the entire queue per article.
    if not hasattr(catalogue,"tv_credit_index"):
        index={}
        for key,entry in catalogue.state.items():
            parts=key.split("|")
            if len(parts)!=5 or parts[1]!="tvcredit" or entry.get("expires",0)<=catalogue.now or not entry.get("value"): continue
            index.setdefault((parts[0],parts[2]),[]).append(entry["value"])
        catalogue.tv_credit_index=index
    for name,aid in watch_artists(payload).items():
        reviewed=[]
        for ident,title in REGIONAL_REVIEWED_TV.get(normalize(name),[]):
            entry=catalogue.state.get(country+"|tv|"+ident,{})
            card=entry.get("value")
            if entry.get("expires",0)<=catalogue.now or not card or not local_product(card.get("canonicalAppleUrl"),country,ident) or not local_art(card.get("artworkUrl")): continue
            # The verified global ID is only a seed; a local Apple product
            # page with its own artwork must be checked before publishing.
            reviewed.append(dict(card,creator=name,relevanceTier="DIRECT",relevanceScore=123,
                relevanceReason="Concert film / documentary — "+name,relationshipContext=name+": verified film",
                discoverySource="REVIEWED_APPLE_TV",regionalDiscovery="APPLE_TV_FILMOGRAPHY"))
        for card in reviewed+catalogue.tv_credit_index.get((country,aid),[]):
            if normalize(name)!=normalize(card.get("creator")): continue
            if name in direct:
                cards.append(card)
            else:
                cards.append(dict(card,relevanceTier="CLOSELY_RELATED",relevanceScore=85,
                    discoverySource="REPERTOIRE_ARTIST",recommendationProvenance="REPERTOIRE_ARTIST",
                    relevanceReason="Repertoire performed by the article artist — "+name))
    return merge_cards(cards)

def watch_coverage(payload,country,cache):
    specs={(query_key(country,*spec[:3],film_subject=spec[3]))
           for name,aid in watch_artists(payload).items() for spec in watch_queries(name,aid)}
    checked=sum(cache.state.get(key,{}).get("expires",0)>cache.now for key in specs)
    return checked,len(specs)

def seed_artist_watch(payloads,cache,budget,ranked=None,countries=COUNTRIES):
    """Demand-ranked queue of unique artist-country queries, not article jobs."""
    ranked=ranked or {}
    specs={}
    for pid,p in payloads.items():
        for name,aid in watch_artists(p).items():
            for country in countries:
                for order,spec in enumerate(watch_queries(name,aid)):
                    endpoint,params,artist_id,film_subject=spec
                    key=query_key(country,endpoint,params,artist_id,film_subject)
                    if key not in specs:
                        specs[key]=[country,spec,0,10**9,order]
                    specs[key][2]+=1
                    specs[key][3]=min(specs[key][3],(-50 if pid in WATCH_ROLLOUT_POSTS else ranked.get(pid,10**9)))
    start=cache.remaining
    # Missing queries first, recent articles and repeated artists next.
    # Rotate query types/countries through equal-priority jobs.
    # Complete a bounded artist/country group before advancing, instead of
    # spreading one request across hundreds of artists and leaving them partial.
    # Retain recent/repeated-artist prioritization and prefer absent to expired.
    pending=sorted(specs.items(),key=lambda kv:(bool(cache.state.get(kv[0],{}).get("expires")),
                   kv[1][3]//50,-kv[1][2],kv[1][3],kv[1][0],kv[1][4],kv[0]))
    for key,(country,spec,_,_,_) in pending:
        if start-cache.remaining>=budget or cache.remaining<=0: break
        entry=cache.state.get(key,{})
        if max(entry.get("expires",0),entry.get("retryAt",0))>cache.now: continue
        endpoint,params,artist_id,film_subject=spec
        try:
            cache.request(country,endpoint,params,artist_id=artist_id,film_subject=film_subject)
        except Deferred as exc:
            cache.state[key]=dict(entry,retryAt=cache.now+1800)
            print("Artist WATCH deferred",country,str(exc)[:180])
    return start-cache.remaining

def rank_watch(payload,cards):
    """Rank verified direct/related/fallback evidence before incidental credits."""
    french={raw_id(c) for g in payload.get("categories",[]) if g["category"]=="WATCH" for c in g["items"]}
    cards=filter_watch_relevance(payload,cards)
    def rank(c):
        return (watch_priority(c),-float(c.get("relevanceScore") or 0),
                not (c.get("regionalDiscovery") in {"ARTIST_CATALOGUE","APPLE_TV_FILMOGRAPHY"} and raw_id(c) not in french))
    return merge_cards(sorted(cards,key=rank))


def watch_fallback_candidates(payload):
    rows=[c for g in payload.get("categories",[]) if g["category"]=="WATCH"
          for c in g["items"] if watch_relevance_kind(c) in {"genre","related"}]
    return filter_watch_relevance(payload,merge_cards(rows,payload.get("_regionalGenreFallback",[])))

def local_watch_fallback(payload,country,catalogue):
    """Reuse only currently region-verified fallback products; never rewrite URLs."""
    candidates=watch_fallback_candidates(payload)
    lookup=catalogue.lookup(country,[i for c in candidates if (i:=raw_id(c)) and i.isdigit()])
    rows=[]
    for c in candidates:
        ident=raw_id(c)
        if not ident: continue
        if ident.isdigit():
            row=lookup.get(ident)
            card=regional_card(row,country,"WATCH",media_kind(c,"WATCH"),c) if row else None
        else:
            local=catalogue.film(country,ident)
            card=dict(c,**local) if local else None
        if card: rows.append(card)
    return rows

def seed_watch_fallback(payloads,cache,budget,countries=COUNTRIES):
    """Share a bounded film-verification budget for genre-only articles."""
    from collections import Counter
    counts=Counter()
    for pid,p in payloads.items():
        for name in watch_artists(p):
            for ident,_ in REGIONAL_REVIEWED_TV.get(normalize(name),[]):
                for country in countries:
                    if cache.state.get(country+"|tv|"+ident,{}).get("expires",0)<=cache.now:
                        counts[country,ident]+=30
        candidates=watch_fallback_candidates(p)
        for c in candidates:
            if watch_relevance_kind(c) not in {"genre","related"}: continue
            ident=raw_id(c)
            if not ident: continue
            for country in countries:
                key=country+("|product|" if ident.isdigit() else "|tv|")+ident
                if cache.state.get(key,{}).get("expires",0)<=cache.now:
                    counts[country,ident]+=10 if pid in WATCH_ROLLOUT_POSTS else 1
    start=cache.remaining
    for (country,ident),_ in counts.most_common():
        if start-cache.remaining>=budget or cache.remaining<=0: break
        try:
            if ident.isdigit(): cache.lookup(country,[ident])
            else: cache.film(country,ident)
        except Deferred: continue
    return start-cache.remaining


def publish_artist_watch(payloads,jobs,cache,target,now,countries=COUNTRIES):
    """Fan out cached artist discoveries without invalidating existing shelves."""
    cached=CachedRegionalCatalogue(cache.state,now)
    changed=0
    metrics={}
    for country in countries:
        counts={"complete":0,"partial":0,"pending":0,"verifiedEmpty":0,"regionalNewProducts":0,"tvSubjectProducts":0}
        for pid,p in payloads.items():
            checked,total=watch_coverage(p,country,cache)
            if not total: continue
            status="complete" if checked==total else "partial" if checked else "pending"
            counts[status]+=1
            fresh=watch_discovery(p,country,cached) if checked else cached_tv_watch(p,country,cached)
            if status=="complete" and not fresh: counts["verifiedEmpty"]+=1
            fr={raw_id(c) for g in p.get("categories",[]) if g["category"]=="WATCH" for c in g["items"]}
            counts["regionalNewProducts"]+=sum(raw_id(c) not in fr for c in fresh)
            counts["tvSubjectProducts"]+=sum(c.get("regionalDiscovery")=="APPLE_TV_FILMOGRAPHY" for c in fresh)
            key=country+"|"+pid
            job=jobs.get(key,{})
            if job.get("identityRepairPending"): continue
            path=target/country/(pid+".js")
            try:
                prior=json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split("window.__eeAppleRegionalReceive(",1)[1])[0]
            except (OSError,ValueError,IndexError):
                if not fresh and not local_watch_fallback(p,country,cached): continue
                prior=build_overlay(p,country,cached)
                prior["regionalAvailability"]="CATALOGUE_VERIFIED_PARTIAL"
            if editorial_subject_fingerprint(prior)!=editorial_subject_fingerprint(p): continue
            old=next((g["items"] for g in prior.get("categories",[]) if g["category"]=="WATCH"),[])
            # Don't discard previously verified products on a partial query
            # or transient failure. Full article rebuild handles availability.
            rows=rank_watch(p,merge_cards(old,fresh))
            if not any(watch_relevance_kind(c) in {"direct","repertoire"} for c in rows):
                rows=rank_watch(p,merge_cards(rows,local_watch_fallback(p,country,cached)))
            groups=[g for g in prior["categories"] if g["category"]!="WATCH"]
            if rows: groups.append({"category":"WATCH","items":rows})
            groups.sort(key=lambda g:("LISTEN","WATCH","READ").index(g["category"]))
            revised=rank_playlist_focus(dict(prior,categories=groups))
            if revised==prior and path.exists(): continue
            revised["generatedAt"]=now
            write_overlay(path,revised)
            if job.get("fingerprint"):
                job["categories"]={g["category"]:len(g["items"]) for g in revised["categories"]}
            else:
                job.update(partialCount=sum(len(g["items"]) for g in revised["categories"]),
                           partialSubjectFingerprint=editorial_subject_fingerprint(p),partialGeneratedAt=now)
            jobs[key]=job
            changed+=1
        metrics[country]=counts
    return changed,metrics

def build_overlay(payload,country,catalogue,read_cached_only=False):
    pid=str(payload["postId"])
    ids=verified_artist_ids(payload)
    exclusions=article_excluded_names(pid)
    ids={n:a for n,a in ids.items() if normalize(n) not in exclusions}
    existing={g["category"]:g["items"] for g in payload.get("categories",[])}
    existing["WATCH"]=filter_watch_relevance(payload,existing.get("WATCH",[]))
    numeric=[ident for cat,cards in existing.items() if cat!="READ" for c in cards if c.get("discoverySource")!=THEME_SOURCE and (ident:=raw_id(c)) and ident.isdigit()]
    linked=(payload.get("identity") or {}).get("linkedAlbumIds",{})
    numeric.extend(i for i in linked if str(i).isdigit())
    localized=catalogue.lookup(country,numeric)
    out={"LISTEN":[],"WATCH":[],"READ":[]}
    # Existing relevance ordering survives, but only region-verified products are retained.
    for cat in ("LISTEN","WATCH"):
        for card in existing.get(cat,[]):
            if card.get("discoverySource")==THEME_SOURCE: continue
            ident=raw_id(card)
            if not ident: continue
            if ident.isdigit() and localized.get(ident):
                row=localized[ident]
                expected=media_kind(card,cat)
                if expected in {"album","music-video"} and card.get("appleArtistId") and str(row.get("artistId"))!=str(card["appleArtistId"]):
                    continue
                new=regional_card(row,country,cat,expected,card)
            elif cat=="WATCH" and ident.startswith(("umc.cmc.","umc.cmr.its.bun.")):
                local=catalogue.film(country,ident)
                new=dict(card,**local) if local else None
            else: new=None
            if new: out[cat].append(new)
    for ident,aid in linked.items():
        row=localized.get(ident)
        if not row or str(row.get("artistId"))!=str(aid) or not any(str(a)==str(aid) and catalogue_name_key(n)==catalogue_name_key(row.get("artistName")) for n,a in ids.items()): continue
        card=regional_card(row,country,"LISTEN","album")
        if card:
            card.update(relevanceTier="DIRECT",relevanceScore=125,relevanceReason="Release explicitly linked in the article",recommendationProvenance="EDITORIAL_APPLE_RELEASE")
            out["LISTEN"]=merge_cards([card],out["LISTEN"])
    # Independent regional catalogue discovery: exact verified artists only.
    # Playlist track evidence remains confined to its actual tracks/albums.
    subject=payload.get("subject") or {}
    playlist=bool(subject.get("playlistArtists") or "playlist" in normalize(subject.get("title") or payload.get("title")) or "fridays-playlist" in str(payload.get("url") or ""))
    focus=playlist_focus_ids(payload)
    if not playlist or focus:
        discover_ids=focus if playlist else {**(payload.get("identity") or {}).get("repertoireArtistIds",{}), **ids}
        for name,aid in discover_ids.items():
            related = name not in ids
            if normalize(name) in exclusions or not str(aid).isdigit():
                continue
            relation = {"relevanceTier":"CLOSELY_RELATED","relevanceScore":85,
                        "relevanceReason":"Repertoire performed by the article artist.",
                        "relationshipContext":"Repertoire performed by the article artist — "+name,
                        "discoverySource":"REPERTOIRE_ARTIST","recommendationProvenance":"REPERTOIRE_ARTIST"} if related else {}
            direct={"LISTEN":[],"WATCH":[]}
            for cat,entity,expected in (("LISTEN","album","album"),):
                rows=catalogue.request(country,"lookup",{"id":aid,"entity":entity,"limit":200},artist_id=aid)
                for row in rows:
                    if str(row.get("artistId"))!=aid or catalogue_name_key(row.get("artistName"))!=catalogue_name_key(name): continue
                    card=regional_card(row,country,cat,expected)
                    if card:
                        card.update(relevanceTier="DIRECT",relevanceScore=99,relevanceReason="Official release by the verified article artist.",relationshipContext="Official release by "+name)
                        card.update(relation)
                        direct[cat].append(card)
                # Search when the ID lookup is unexpectedly sparse.
                if len(direct[cat])<3:
                    for row in catalogue.request(country,"search",{"term":name,"media":"music","entity":entity,"limit":200},artist_id=aid):
                        if str(row.get("artistId"))!=aid or catalogue_name_key(row.get("artistName"))!=catalogue_name_key(name): continue
                        card=regional_card(row,country,cat,expected)
                        if card:
                            card.update(relevanceTier="DIRECT",relevanceScore=99,relevanceReason="Official release by the verified article artist.",relationshipContext="Official release by "+name)
                            card.update(relation)
                            direct[cat].append(card)
            for cat in direct:
                direct_existing=[c for c in out[cat] if c.get("relevanceTier")=="DIRECT"]
                rest=[c for c in out[cat] if c not in direct_existing]
                out[cat]=merge_cards(direct_existing,direct[cat],rest)
    out["WATCH"]=rank_watch(payload,merge_cards(out["WATCH"],watch_discovery(payload,country,catalogue)))
    if not any(watch_relevance_kind(c) in {"direct","repertoire"} for c in out["WATCH"]):
        fallback_cache=CachedRegionalCatalogue(catalogue.state,catalogue.now)
        out["WATCH"]=rank_watch(payload,merge_cards(out["WATCH"],local_watch_fallback(payload,country,fallback_cache)))
    book_catalogue=CachedRegionalCatalogue(catalogue.state,catalogue.now) if read_cached_only else catalogue
    out["READ"]=regional_read_cards(payload,country,book_catalogue)
    for cat in ("LISTEN","WATCH"):
        if any(c.get("discoverySource")=="REPERTOIRE_ARTIST" for c in out[cat]):
            out[cat]=[c for c in out[cat] if c.get("discoverySource")!="GENRE_ARTIST_FILM"]
        if cat=="LISTEN":
            out[cat].sort(key=lambda c:(0 if c.get("relevanceTier")=="DIRECT" else 1 if c.get("discoverySource")=="REPERTOIRE_ARTIST" else 2))
    groups=[{"category":cat,"items":merge_cards(cards)} for cat,cards in out.items() if cards]
    overlay={"schemaVersion":1,"storefrontVersion":VERSION,"postId":pid,"storefront":country.upper(),
            "subject":subject,"identity":payload.get("identity",{}),"categories":groups,
            "regionalAvailability":"CATALOGUE_VERIFIED","readPilotOnly":False}
    return rank_playlist_focus(apply_theme_cards(overlay,collect_themes(payload,country,lambda *args:theme_lookup(catalogue.cache if isinstance(catalogue,CachedRegionalCatalogue) else catalogue,*args,cached_only=True))))

def read_payload(path):
    raw=path.read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(raw.split("window.__EE_APPLE_STATIC_PAYLOAD__=",1)[1])[0]

def editorial_subject_fingerprint(payload):
    return hashlib.sha256(json.dumps({"primary":(payload.get("subject") or {}).get("primaryArtists",[]),
        "ids":verified_artist_ids(payload)},sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def fingerprint(payload):
    return hashlib.sha256(json.dumps({k:payload.get(k) for k in ("subject","identity","categories")},sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    tmp.replace(path)

def write_overlay(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    js="window.__eeAppleRegionalReceive&&window.__eeAppleRegionalReceive("+json.dumps(value,ensure_ascii=True,separators=(",",":"))+");\n"
    tmp.write_text(js,encoding="utf-8")
    tmp.replace(path)

def publish_cached_playlist_focus(payloads,jobs,cache,target,now,countries=COUNTRIES):
    """Add independently localized focused media to existing overlays
    immediately, without clearing or marking unrelated jobs complete."""
    cached=CachedRegionalCatalogue(cache.state,now)
    changed=0
    for pid,p in payloads.items():
        focus=playlist_focus_ids(p)
        if not focus:
            continue
        for country in countries:
            job=jobs.get(country+"|"+pid,{})
            if job.get("identityRepairPending"):
                continue
            path=target/country/(pid+".js")
            try:
                prior=json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split("window.__eeAppleRegionalReceive(",1)[1])[0]
            except (OSError,ValueError,IndexError):
                continue
            if editorial_subject_fingerprint(prior)!=editorial_subject_fingerprint(p):
                continue
            # CachedRegionalCatalogue cannot issue a single network request.
            local=build_overlay(p,country,cached)
            subject=dict(prior.get("subject") or {},editorialPrimaryArtists=list(focus))
            groups=[]
            for category in ("LISTEN","WATCH","READ"):
                old=next((g["items"] for g in prior.get("categories",[]) if g["category"]==category),[])
                fresh=next((g["items"] for g in local.get("categories",[]) if g["category"]==category),[])
                additions=[c for c in fresh if is_playlist_focus_card(c,focus,category)]
                rows=merge_cards(old,additions)
                if rows:
                    groups.append({"category":category,"items":rows})
            revised=rank_playlist_focus(dict(prior,subject=subject,categories=groups))
            if revised==prior:
                continue
            revised["generatedAt"]=now
            write_overlay(path,revised)
            if job.get("fingerprint"):
                job["categories"]={g["category"]:len(g["items"]) for g in revised["categories"]}
            else:
                job["partialCount"]=sum(len(g["items"]) for g in revised["categories"])
            changed+=1
    return changed


def run(proof,max_requests=100,max_posts=100):
    target=proof/"storefronts"
    state_path=target/"queue.json.gz"
    try: state=json.loads(gzip.decompress(state_path.read_bytes()))
    except FileNotFoundError: state={}
    queries=state.setdefault("queries",{})
    jobs=state.setdefault("jobs",{})
    now=int(time.time())
    cache=Catalogue(queries,max_requests=max_requests,now=now)
    payloads={}
    for path in proof.glob("apple-payload-*.js"):
        try:
            p=read_payload(path)
            if str(p.get("postId","")).isdigit() and not is_retired(p["postId"]) and (p.get("categories") or verified_artist_ids(p) or payload_themes(p)): payloads[str(p["postId"])]=p
        except (ValueError,KeyError,IndexError): continue
    ranked={}
    try:
        with (proof/"apple-publication-status.csv").open(newline="",encoding="utf-8") as handle:
            for index,row in enumerate(csv.DictReader(handle)):
                ranked[row["Blogger post ID"].removeprefix("post-")]=index
    except (OSError,KeyError): pass
    work=[]
    for pid,p in payloads.items():
        fp=fingerprint(p)
        subject_fp=editorial_subject_fingerprint(p)
        for country in COUNTRIES:
            key=country+"|"+pid
            old=jobs.get(key,{})
            previous_subject=old.get("subjectFingerprint") or old.get("partialSubjectFingerprint")
            # Existing version-one queues did not store subject fingerprints;
            # recover the old identity from the actual published overlay.
            if not previous_subject and old.get("fingerprint") and old.get("fingerprint")!=fp:
                try:
                    raw=(target/country/(pid+".js")).read_text(encoding="utf-8")
                    prior=json.JSONDecoder().raw_decode(raw.split("window.__eeAppleRegionalReceive(",1)[1])[0]
                    previous_subject=editorial_subject_fingerprint(prior)
                except (OSError,ValueError,IndexError,TypeError):
                    pass
            identity_repaired=(bool(old.get("identityRepairPending")) or bool(previous_subject and previous_subject!=subject_fp)
                  or ((p.get("identity") or {}).get("verificationSource")=="EDITORIAL_INDEX_EXACT_CATALOGUE"
                      and previous_subject!=subject_fp))
            if identity_repaired and old.get("fingerprint") and not old.get("identityRepairPending"):
                # The previous regional cards were based on the wrong or
                # unresolved identity. Fall back to the repaired French
                # payload until the regional lookup completes.
                (target/country/(pid+".js")).unlink(missing_ok=True)
                jobs[key]=dict(old,identityRepairPending=True)
            focus=playlist_focus_ids(p)
            focus_due=bool(focus and old.get("playlistFocus")!=focus)
            if not identity_repaired and not focus_due and old.get("fingerprint")==fp and old.get("retryAt",0)>now: continue
            if not identity_repaired and not focus_due and old.get("fingerprint") and old.get("lastComplete",0)+6*3600>now: continue
            if old.get("deferUntil",0)>now and not identity_repaired: continue
            # Initial pilot first; older unprocessed archive units then oldest refresh.
            priority=-1 if identity_repaired or focus_due else 0 if pid in PILOT_POSTS else 1 if not old.get("fingerprint") else 2
            rank=PILOT_POSTS.index(pid) if priority==0 else ranked.get(pid,10**9)
            # Finish each recent article across all target countries before
            # proceeding to older articles, with bounded, retryable work.
            work.append((priority,rank,old.get("retryAt",0),COUNTRIES.index(country),key,pid,country,fp))
    work.sort()
    pilot=[w for w in work if w[0]<=0]
    new=[w for w in work if w[0]==1]
    refreshing=[w for w in work if w[0]==2]
    # One refresh per four new units avoids leaving completed storefronts
    # untouched throughout a long historical backfill.
    interleaved=[]
    while new or refreshing:
        interleaved.extend(new[:4]); del new[:4]
        if refreshing: interleaved.append(refreshing.pop(0))
    work=pilot+interleaved
    # Make the selector useful across the archive before exhaustive film
    # lookups finish. Share batches across articles and preserve half the
    # network budget for complete overlays, including independent discovery.
    theme_seed_requests=seed_regional_themes(payloads,cache,max_requests//10)
    film_seed_requests=seed_artist_watch(payloads,cache,max_requests//3,ranked)
    try:
        fr_tv_state=json.loads((proof/"apple-cross-media-queue.json").read_text(encoding="utf-8")).get("queries",{})
    except (OSError,ValueError,AttributeError):
        fr_tv_state={}
    if not isinstance(fr_tv_state,dict): fr_tv_state={}
    for pid,p in payloads.items():
        reserve=fr_tv_state.get("watch-genre-fallback|"+pid,{})
        if reserve.get("artistIds")==verified_artist_ids(p) and reserve.get("retryAt",0)>now:
            p["_regionalGenreFallback"]=reserve.get("items",[])
    tv_seed_requests=seed_local_tv_catalogues(payloads,cache,max_requests//12,fr_tv_state,ranked)
    fallback_seed_requests=seed_watch_fallback(payloads,cache,max_requests//12)
    book_seed_requests=seed_regional_books(payloads,cache,max_requests//8)
    seed_requests=theme_seed_requests+film_seed_requests+tv_seed_requests+fallback_seed_requests+book_seed_requests+seed_regional_products(payloads,jobs,cache,max_requests//12)
    completed=0
    for _,_,_,_,key,pid,country,fp in work:
        if completed>=max_posts or cache.remaining<=0: break
        try:
            overlay=build_overlay(payloads[pid],country,cache,read_cached_only=True)
        except Deferred as exc:
            if cache.remaining<=0: break
            jobs[key]=dict(jobs.get(key,{}),deferUntil=now+1800)
            print("Deferred",country,pid,str(exc)[:180])
            continue
        overlay["generatedAt"]=now
        # The independent READ queue may have incomplete/expired results
        # while music and films refresh. Retain the previously verified books
        # only if the article's subject, repertoire and genres are unchanged.
        path=target/country/(pid+".js")
        try:
            previous=json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8").split("window.__eeAppleRegionalReceive(",1)[1])[0]
            # Theme books are governed by current label evidence, not by
            # the stale artist-book preservation policy.
            prev_read=[c for c in next((g["items"] for g in previous["categories"] if g["category"]=="READ"),[]) if c.get("discoverySource")!=THEME_SOURCE and read_language_allowed(c,country)]
            next_read=[c for c in next((g["items"] for g in overlay["categories"] if g["category"]=="READ"),[]) if c.get("discoverySource")!=THEME_SOURCE]
            if (read_subjects(previous)==read_subjects(overlay) and len(prev_read)>len(next_read)
                    and all(is_pilot_link(c["url"],country) for c in prev_read)):
                overlay["categories"]=[g for g in overlay["categories"] if g["category"]!="READ"]+[{"category":"READ","items":prev_read}]
                overlay=apply_theme_cards(overlay,collect_themes(payloads[pid],country,lambda *args:theme_lookup(cache,*args,cached_only=True)))
        except (OSError,ValueError,IndexError,KeyError): pass
        write_overlay(path,overlay)
        jobs[key]={"fingerprint":fp,"subjectFingerprint":editorial_subject_fingerprint(payloads[pid]),"lastComplete":now,"retryAt":now+7*DAY,"categories":{g["category"]:len(g["items"]) for g in overlay["categories"]},"editorialThemes":payload_themes(payloads[pid]),"playlistFocus":playlist_focus_ids(payloads[pid])}
        completed+=1
        print("Storefront",country,pid,jobs[key]["categories"])
    partial_written=publish_cached_coverage(payloads,jobs,cache,target,now)
    watch_written,watch_metrics=publish_artist_watch(payloads,jobs,cache,target,now)
    print("Artist WATCH catalogue fanout:",watch_written)
    print("Completed overlays enriched with READ:",publish_completed_read(payloads,jobs,cache,target,now))
    print("Regional thematic updates:",publish_regional_themes(payloads,jobs,cache,target,now))
    print("Regional playlist subject updates:",publish_cached_playlist_focus(payloads,jobs,cache,target,now))
    # Remove overlays when source articles are withdrawn; preserve existing
    # verified results during temporary lookup failure, but never mix currencies.
    for key in list(jobs):
        country,pid=key.split("|",1)
        if pid not in payloads:
            (target/country/(pid+".js")).unlink(missing_ok=True)
            jobs.pop(key)
    # Explicit retirement also removes files without a queue entry.
    for country in COUNTRIES:
        for pid in RETIRED_POST_IDS:
            (target/country/(pid+".js")).unlink(missing_ok=True)
    # Prune expired query results; compressed cache is never visitor data.
    for key in list(queries):
        if max(queries[key].get("expires",0),queries[key].get("retryAt",0))+7*DAY<now: queries.pop(key)
    target.mkdir(parents=True,exist_ok=True)
    tmp=state_path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(state,ensure_ascii=False,separators=(",",":")).encode(),mtime=0))
    tmp.replace(state_path)
    write_json(target/"manifest.json",{"version":VERSION,"countries":list(COUNTRIES),"updatedAt":now,"watchDiscoveryVersion":WATCH_DISCOVERY_VERSION,"watchDiscovery":watch_metrics,"completed":sum(bool(v.get("fingerprint")) for v in jobs.values()),"pending":len(work)-completed,"partial":sum(bool(v.get("partialCount")) and (not v.get("fingerprint") or v.get("identityRepairPending")) for v in jobs.values())})
    print(json.dumps({"completed":completed,"partialWritten":partial_written,"seedRequests":seed_requests,"requests":max_requests-cache.remaining,"pending":len(work)-completed}))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--proof",type=Path,required=True)
    parser.add_argument("--max-requests",type=int,default=80)
    parser.add_argument("--max-posts",type=int,default=100)
    args=parser.parse_args()
    run(args.proof,args.max_requests,args.max_posts)

