"""Add missing Wikidata links only via already corroborated artist identities.
Reuses typed MusicBrainz snapshot audit; never queries MusicBrainz.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .artist_external_links import (DIGITS, MBID, PLATFORMS, QID, Wikidata, claim_values,
        eligible_entities, entry_link, report, validate_registry, wikidata_links)
    from .artist_musicbrainz_core import audit_candidates
except ImportError:
    from artist_external_links import (DIGITS, MBID, PLATFORMS, QID, Wikidata, claim_values,
        eligible_entities, entry_link, report, validate_registry, wikidata_links)
    from artist_musicbrainz_core import audit_candidates


def link_key(platform, url):
    u = urlsplit(url)
    path = u.path.rstrip("/")
    if platform == "appleMusic":
        return platform, path.rsplit("/", 1)[-1]
    if platform in {"facebook", "instagram"} or path.startswith("/@"):
        path = path.casefold()
    return platform, (u.hostname or "").removeprefix("www."), path


def plan(registry, index, candidates):
    artists = {a["slug"]: a for a in index["artists"]}
    qid_owners = defaultdict(set)
    mbid_owners = defaultdict(set)
    for mbid, c in candidates.items():
        for qid in c["qid"]:
            qid_owners[qid].add(mbid)
    for slug, r in registry["artists"].items():
        if mbid := r.get("musicbrainz") or r.get("anchors", {}).get("musicbrainz"):
            mbid_owners[mbid].add(slug)
    result = {}
    for slug, r in registry["artists"].items():
        a = artists.get(slug)
        mbid = r.get("musicbrainz") or r.get("anchors", {}).get("musicbrainz")
        if not a or a["canonicalName"] != r["name"] or not r["links"] or len(r["links"]) == len(PLATFORMS):
            continue
        if not MBID.fullmatch(str(mbid)) or mbid_owners[mbid] != {slug}:
            continue
        qids = candidates.get(mbid, {}).get("qid", set())
        if len(qids) != 1:
            continue
        qid = next(iter(qids))
        if not QID.fullmatch(qid) or qid_owners[qid] != {mbid} or (r.get("wikidata") and r["wikidata"] != qid):
            continue
        result[slug] = (qid, mbid, a)
    return result


def apply(registry, plans, entities):
    owners = defaultdict(set)
    proposed = defaultdict(dict)
    stats = Counter()
    for slug, r in registry["artists"].items():
        for platform, item in r["links"].items():
            owners[link_key(platform, item["url"])].add(slug)
        if r.get("wikidata"):
            owners[("qid", r["wikidata"])].add(slug)
    for slug, (qid, mbid, a) in plans.items():
        r = registry["artists"][slug]
        e = entities.get(qid, {})
        anchor = dict(r.get("anchors", {}))
        if mbid:
            anchor["musicbrainz"] = mbid
        aid = anchor.get("apple")
        if not aid and (url := r["links"].get("appleMusic", {}).get("url")):
            aid = url.rstrip("/").rsplit("/", 1)[-1]
            if DIGITS.fullmatch(aid):
                anchor["apple"] = aid
        apple = set(claim_values(e, "P2850"))
        mb = set(claim_values(e, "P434"))
        # Backlink to independently verified MBID or Apple ID, no name-only match.
        if (mbid and mb and mb != {mbid}) or (anchor.get("apple") and apple and apple != {anchor["apple"]}):
            stats["identity_conflict"] += 1
            continue
        if not ((mbid and mb == {mbid}) or (anchor.get("apple") and apple == {anchor["apple"]})):
            stats["no_exact_backlink"] += 1
            continue
        if len(eligible_entities(a, [e], anchor)[1]) != 1:
            stats["name_or_anchor_mismatch"] += 1
            continue
        if owners[("qid", qid)] - {slug}:
            stats["qid_owned_elsewhere"] += 1
            continue
        owners[("qid", qid)].add(slug)
        for platform, url in wikidata_links(e).items():
            if platform in r["links"]:
                if link_key(platform, r["links"][platform]["url"]) != link_key(platform, url):
                    stats["existing_link_conflicts"] += 1
                continue
            key = link_key(platform, url)
            owners[key].add(slug)
            proposed[slug][platform] = url
    for slug, items in proposed.items():
        qid, mbid, _ = plans[slug]
        if owners[("qid", qid)] != {slug}:
            continue
        r = registry["artists"][slug]
        for platform, url in items.items():
            if owners[link_key(platform, url)] != {slug}:
                stats["shared_link_rejected"] += 1
                continue
            r["links"][platform] = entry_link(url, "Wikidata", ["https://www.wikidata.org/wiki/" + qid,
                ("Exact existing artist identity and typed MusicBrainz snapshot cross-reference " + mbid) if mbid else "Exact independently verified Apple artist ID"])
            r["wikidata"] = qid
            stats["added_" + platform] += 1
        if r.get("wikidata") == qid:
            stats["artists_improved"] += 1
    stats["eligible_artists"] = len(plans)
    return validate_registry(registry), dict(stats)


def main():
    p = argparse.ArgumentParser()
    for arg in ("registry", "index", "audit", "output"):
        p.add_argument("--" + arg, required=True, type=Path)
    p.add_argument("--cache", type=Path)
    args = p.parse_args()
    reg = validate_registry(json.loads(args.registry.read_text()))
    idx = json.loads(args.index.read_text())
    plans = plan(reg, idx, audit_candidates(args.audit))
    args.output.mkdir(parents=True, exist_ok=True)
    entities = json.loads(args.cache.read_text()) if args.cache and args.cache.exists() else {}
    ids = sorted({q for q, _, _ in plans.values()} - set(entities))
    client = Wikidata()
    for start in range(0, len(ids), 35):
        batch = ids[start:start+35]
        try:
            data = client.request(action="wbgetentities", ids="|".join(batch), props="labels|aliases|claims",
                                  languages="en|fr|de|es|it|nl", languagefallback=1)
        except (RuntimeError, OSError, ValueError) as exc:
            print("Wikidata batch deferred", type(exc).__name__, flush=True)
            break
        for q in batch:
            if q in data.get("entities", {}):
                entities[q] = data["entities"][q]
        (args.output / "wikidata-entity-cache.json").write_text(json.dumps(entities, ensure_ascii=False))
    result, stats = apply(reg, plans, entities)
    stats["unqueried_qids"] = len({q for q,_,_ in plans.values()} - set(entities))
    for filename, value in (("artist-links.json", result), ("wikidata-entity-cache.json", entities),
                            ("wikidata-stats.json", stats)):
        (args.output / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2))
    (args.output / "README.md").write_text(report(result))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
