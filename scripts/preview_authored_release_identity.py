"""Preview exact authored album-review title/creator metadata, without publishing."""
import argparse
from collections import defaultdict, Counter
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

try:
    from .artist_external_links import editorial_direct_articles, validate_registry
    from .artist_archive_apple import direct_article, valid_card
    from .apple_index_recovery import catalogue_name_key, linked_album_row, normalize
except ImportError:
    from artist_external_links import editorial_direct_articles, validate_registry
    from artist_archive_apple import direct_article, valid_card
    from apple_index_recovery import catalogue_name_key, linked_album_row, normalize

COUNTRIES = ("fr", "us")
SEARCH = "https://itunes.apple.com/search"


def inventory(registry, authored):
    rows = []
    owners = defaultdict(set)
    for slug, record in registry["artists"].items():
        owners[catalogue_name_key(record["name"])].add(slug)
    for slug, record in registry["artists"].items():
        if record["links"] or record.get("anchors") or record.get("musicbrainz") or record.get("wikidata"):
            continue
        name, posts = authored.get(slug, ("", {}))
        key = catalogue_name_key(name)
        if name != record["name"] or not key or owners[key] != {slug}:
            continue
        for pid, p in posts.items():
            if p.get("y") != "album_review":
                continue
            match = re.fullmatch(r"Album Review\s*:\s*(.+?)\s+[-–—]\s+(.+)", p.get("t", ""), re.I)
            if not match:
                continue
            creator, title = (v.strip() for v in match.groups())
            album = normalize(title)
            if catalogue_name_key(creator) != key or album == key or not album:
                continue
            labels = {catalogue_name_key(v) for v in p.get("l", [])}
            if len(album) < 8 and album not in labels:
                continue
            row = dict(slug=slug, name=name, postId=pid, title=p["t"], articleUrl=p["u"], releaseTitle=title)
            if direct_article(row, authored):
                rows.append(row)
    return rows


def search(country, name, title):
    url = SEARCH + "?" + urlencode({"term": name + " " + title, "country": country,
                                     "media": "music", "entity": "album", "limit": 50})
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "ElectricEyeEditorialReleaseIdentity/1.0"})
    with urlopen(req, timeout=40) as response:
        payload = json.load(response)
    if not isinstance(payload.get("results"), list) or payload.get("resultCount") != len(payload["results"]):
        raise ValueError("Invalid catalogue response")
    results = {}
    for raw in payload["results"]:
        if catalogue_name_key(raw.get("artistName")) != catalogue_name_key(name):
            continue
        if normalize(raw.get("collectionName")) != normalize(title):
            continue
        card = linked_album_row(raw, str(raw.get("collectionId", "")), country)
        if card and valid_card(card, card["stableId"], country):
            card.update(relevanceReason="Exact creator and release title from authored review", relationshipContext="Editorial title search preview, not an explicit embed", recommendationProvenance="EDITORIAL_REVIEW_TITLE_PREVIEW")
            results[(card["stableId"], card["appleArtistId"])] = card
    return list(results.values())


def preview(registry, rows, cache):
    owners = defaultdict(set)
    for slug, record in registry["artists"].items():
        aid = record.get("anchors", {}).get("apple")
        if aid:
            owners[aid].add(slug)
        url = record.get("links", {}).get("appleMusic", {}).get("url")
        if url:
            owners[url.rstrip("/").rsplit("/", 1)[-1]].add(slug)
    evidence = defaultdict(list)
    pending = set()
    eligible = {r["slug"] for r in rows}
    stats = Counter()
    for r in rows:
        for country in COUNTRIES:
            key = json.dumps([r["slug"], r["postId"], r["name"], r["releaseTitle"], country], ensure_ascii=False)
            if key not in cache:
                pending.add(r["slug"])
                continue
            for card in cache[key]:
                if (catalogue_name_key(card["creator"]) != catalogue_name_key(r["name"]) or
                        normalize(card["title"]) != normalize(r["releaseTitle"]) or
                        not valid_card(card, card["stableId"], country)):
                    continue
                aid = card["appleArtistId"]
                owners[aid].add(r["slug"])
                evidence[r["slug"]].append(dict(r, storefront=country, card=card))
    accepted = []
    for slug in sorted(eligible):
        if slug in pending:
            stats["pending"] += 1
            continue
        cards = evidence[slug]
        aids = {e["card"]["appleArtistId"] for e in cards}
        if not aids:
            stats["no_exact_release"] += 1
            continue
        if len(aids) != 1 or owners[next(iter(aids))] != {slug}:
            stats["conflicting_or_shared_id"] += 1
            continue
        accepted.append(dict(slug=slug, appleArtistId=next(iter(aids)), evidence=cards, previewOnly=True))
    stats.update(eligible_artists=len(eligible), candidate_artists=len(accepted), exact_review_rows=len(rows))
    return accepted, dict(stats)


def main():
    parser = argparse.ArgumentParser()
    for arg in ("proof", "registry", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--max-requests", type=int, default=60)
    args = parser.parse_args()
    if not 1 <= args.max_requests <= 60:
        parser.error("max-requests must be 1–60")
    registry = validate_registry(json.loads(args.registry.read_text()))
    authored = editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    rows = inventory(registry, authored)
    cache = json.loads(args.cache.read_text()) if args.cache and args.cache.exists() else {}
    args.output.mkdir(parents=True, exist_ok=True)
    count = 0
    stopped = False
    for row in rows:
        if stopped:
            break
        for country in COUNTRIES:
            key = json.dumps([row["slug"], row["postId"], row["name"], row["releaseTitle"], country], ensure_ascii=False)
            if key in cache:
                continue
            if count >= args.max_requests:
                stopped = True
                break
            if count:
                time.sleep(3.5)
            count += 1
            try:
                cache[key] = search(country, row["name"], row["releaseTitle"])
            except HTTPError as exc:
                print("Search deferred:", exc.code, flush=True)
                if exc.code in (403, 429):
                    stopped = True
                    break
            except (URLError, TimeoutError, ValueError, OSError) as exc:
                print("Lookup unavailable:", type(exc).__name__, flush=True)
            (args.output / "release-search-cache.json").write_text(json.dumps(cache, ensure_ascii=False))
    result, stats = preview(registry, rows, cache)
    for filename, data in (("release-search-cache.json", cache), ("release-review-inventory.json", rows),
                           ("release-corroboration-preview.json", result), ("release-stats.json", stats)):
        (args.output / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
