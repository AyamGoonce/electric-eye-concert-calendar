"""Resolve direct authored archive album references using public Apple metadata.
No name search, previews, music downloads, or MusicBrainz requests."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from .artist_external_links import (DIGITS, apple_url, editorial_direct_articles,
                                       entry_link, normalized, validate_registry)
    from .apple_index_recovery import catalogue_name_key, linked_album_row
except ImportError:
    from artist_external_links import (DIGITS, apple_url, editorial_direct_articles,
                                      entry_link, normalized, validate_registry)
    from apple_index_recovery import catalogue_name_key, linked_album_row

SOURCE = "Electric Eye authored Apple album embed"
TODAY = date.today()
COUNTRY = re.compile(r"[a-z]{2}\Z")
LOOKUP = "https://itunes.apple.com/lookup"


def direct_article(row, authored):
    name, posts = authored.get(row.get("slug"), ("", {}))
    post = posts.get(str(row.get("postId")), {})
    key = catalogue_name_key(name)
    return bool(key and name == row.get("name") and
                row.get("articleUrl") == post.get("u") and
                normalized(row.get("title")) == normalized(post.get("t")) and
                key in {catalogue_name_key(v) for v in post.get("l", [])} and
                re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])",
                          catalogue_name_key(post.get("t"))))


def valid_card(card, album, country):
    if not isinstance(card, dict) or not DIGITS.fullmatch(str(card.get("appleArtistId", ""))):
        return False
    # Revalidate cached positive metadata by the same strict source parser.
    row = {"wrapperType": "collection", "collectionId": album,
           "artistId": card["appleArtistId"], "artistName": card.get("creator"),
           "collectionName": card.get("title"), "collectionViewUrl": card.get("canonicalAppleUrl"),
           "artworkUrl100": card.get("artworkUrl")}
    return bool(linked_album_row(row, album, country) and
                card.get("stableId") == album and card.get("storefront") == country.upper())


def retained_evidence(slug, record, authored):
    aid = record.get("anchors", {}).get("apple")
    link = record.get("links", {}).get("appleMusic", {})
    if not aid or link.get("url") != apple_url(aid) or link.get("source") != SOURCE:
        return []
    return [e for e in record.get("editorialAppleEvidence", [])
            if e.get("slug") == slug and e.get("name") == record.get("name")
            and direct_article(e, authored)
            and DIGITS.fullmatch(str(e.get("albumId", "")))
            and COUNTRY.fullmatch(str(e.get("storefront", "")))
            and valid_card(e.get("card"), e["albumId"], e["storefront"])
            and e["card"]["appleArtistId"] == aid
            and catalogue_name_key(e["card"]["creator"]) == catalogue_name_key(record["name"])]


def lookup(country, ids):
    request = Request(LOOKUP + "?" + urlencode({"id": ",".join(ids), "country": country,
                      "entity": "album", "limit": 200}),
                      headers={"Accept": "application/json", "User-Agent": "ElectricEyeEditorialAlbumIdentity/1.0"})
    with urlopen(request, timeout=40) as response:
        payload = json.load(response)
    if not isinstance(payload.get("results"), list) or payload.get("resultCount") != len(payload["results"]):
        raise ValueError("Invalid Apple lookup response")
    found = defaultdict(dict)
    for row in payload["results"]:
        album = str(row.get("collectionId", ""))
        if album in ids:
            card = linked_album_row(row, album, country)
            if card:
                found[album][card["appleArtistId"]] = card
    return {album: list(found[album].values()) for album in ids}


def fresh(cache, key):
    value = cache.get(key, {})
    try:
        # Positive metadata is retained; negatives are periodically retryable.
        country, album = key.split(":")
        cards = value["cards"]
        return isinstance(cards, list) and (bool(cards) or
               date.fromisoformat(value["checkedOn"]) >= TODAY - timedelta(days=30)) and all(
               valid_card(c, album, country) for c in cards)
    except (KeyError, ValueError, TypeError):
        return False


def fill_cache(refs, cache, max_batches=100, request=lookup, pause=time.sleep):
    groups = defaultdict(list)
    for country, album in sorted(refs):
        if not fresh(cache, country + ":" + album):
            groups[country].append(album)
    batches = 0
    for country, albums in groups.items():
        for offset in range(0, len(albums), 10):
            if batches >= max_batches:
                return
            ids = albums[offset:offset+10]
            if batches:
                pause(3.5)
            batches += 1
            try:
                result = request(country, ids)
            except HTTPError as exc:
                print("Apple HTTP", exc.code, "storefront", country, "batch", batches, flush=True)
                if exc.code in (403, 429):
                    return  # Do not evade a rate limit; leave unanswered refs pending.
                continue
            except (URLError, TimeoutError, ValueError, OSError) as exc:
                print("Apple batch unavailable:", type(exc).__name__, flush=True)
                continue
            for album in ids:
                if album in result and all(valid_card(c, album, country) for c in result[album]):
                    cache[country + ":" + album] = {"checkedOn": TODAY.isoformat(), "cards": result[album]}
            print("Apple metadata batch", batches, "storefront", country, "IDs", len(ids), flush=True)


def apply(registry, rows, authored, cache):
    artists = registry["artists"]
    owners = defaultdict(set)
    name_owners = defaultdict(set)
    for slug, record in artists.items():
        name_owners[catalogue_name_key(record["name"])].add(slug)
        if aid := record.get("anchors", {}).get("apple"):
            owners[aid].add(slug)
        if url := record.get("links", {}).get("appleMusic", {}).get("url"):
            owners[url.rstrip("/").rsplit("/", 1)[-1]].add(slug)
    candidates = defaultdict(list)
    pending = set()
    eligible = set()
    stats = Counter()
    for row in rows:
        slug = row.get("slug")
        record = artists.get(slug)
        if not record or record["name"] != row.get("name") or record.get("anchors", {}).get("apple"):
            continue
        if not direct_article(row, authored):
            stats["stale_article_rows"] += 1
            continue
        if name_owners[catalogue_name_key(record["name"])] != {slug}:
            stats["ambiguous_index_name_rows"] += 1
            continue
        eligible.add(slug)
        for album, country in row["albumRefs"].items():
            if not DIGITS.fullmatch(album) or not COUNTRY.fullmatch(country):
                continue
            key = country + ":" + album
            if not fresh(cache, key):
                pending.add(slug)
                continue
            for card in cache[key]["cards"]:
                if catalogue_name_key(card["creator"]) != catalogue_name_key(record["name"]):
                    continue
                evidence = {k: row[k] for k in ("slug", "name", "postId", "articleUrl", "title")}
                evidence.update(albumId=album, storefront=country, card=card)
                candidates[slug].append(evidence)
                owners[card["appleArtistId"]].add(slug)
    stats["eligible_artists"] = len(eligible)
    stats["pending_artists"] = len(pending)
    for slug, evidence in candidates.items():
        if slug in pending:
            continue
        aids = {e["card"]["appleArtistId"] for e in evidence}
        if len(aids) != 1:
            stats["conflicting_artist_ids"] += 1
            continue
        aid = next(iter(aids))
        if owners[aid] != {slug}:
            stats["shared_artist_id"] += 1
            continue
        record = artists[slug]
        if record.get("musicbrainz") or record.get("anchors", {}).get("musicbrainz") or record.get("wikidata"):
            stats["existing_independent_identity"] += 1
            continue
        old = record.get("links", {}).get("appleMusic")
        if old:
            # Do not modify verified links or provenance from another resolver.
            stats["existing_apple_link"] += 1
            continue
        record.setdefault("anchors", {})["apple"] = aid
        record["links"]["appleMusic"] = entry_link(
            apple_url(aid), SOURCE, sorted({e["articleUrl"] + " (Apple album " + e["albumId"] + ")" for e in evidence}))
        record["editorialAppleEvidence"] = evidence
        stats["new_anchors"] += 1
    stats["no_exact_creator"] = len(eligible - pending - set(candidates))
    return validate_registry(registry), dict(stats)


def main():
    parser = argparse.ArgumentParser()
    for arg in ("proof", "registry", "audit", "cache", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--max-batches", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.max_batches <= 100:
        parser.error("max-batches must be 1–100")
    registry = validate_registry(json.loads(args.registry.read_text()))
    authored = editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    rows = json.loads(args.audit.read_text())
    cache = json.loads(args.cache.read_text()) if args.cache.exists() else {}
    refs = {(country, album) for row in rows if direct_article(row, authored)
            and row["slug"] in registry["artists"]
            and not registry["artists"][row["slug"]].get("anchors", {}).get("apple")
            for album, country in row["albumRefs"].items()
            if DIGITS.fullmatch(album) and COUNTRY.fullmatch(country)}
    fill_cache(refs, cache, args.max_batches)
    result, stats = apply(registry, rows, authored, cache)
    stats.update(unresolved_refs=sum(not fresh(cache, c + ":" + a) for c, a in refs),
                 exact_refs=len(refs), cached_refs=len(cache))
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, data in (("artist-links.json", result), ("editorial-apple-lookup-cache.json", cache),
                           ("archive-anchor-stats.json", stats)):
        (args.output / filename).write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
