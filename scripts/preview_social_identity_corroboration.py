"""Preview exact social-account corroboration from two independent archives.
No network calls, registry mutation, or automatic acceptance of post/video IDs.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from urllib.parse import urlsplit

from artist_external_links import editorial_direct_articles, safe_url, validate_registry
from artist_archive_apple import direct_article
from artist_musicbrainz_core import audit_candidates, candidate_name

SOCIAL = {"facebook", "instagram", "youtube"}
ACCOUNT_KINDS = {"profile_reference", "post_owner_hint"}


def account_key(platform, url):
    if platform not in SOCIAL or not safe_url(platform, url):
        return None
    path = urlsplit(url).path.rstrip("/")
    if platform in {"facebook", "instagram"} or path.startswith("/@"):
        path = path.casefold()
    return platform, path


def preview(registry, authored, rows, candidates):
    artists = registry["artists"]
    accounts = defaultdict(set)
    owners = defaultdict(set)
    mbid_owners = defaultdict(set)
    names = defaultdict(set)
    for slug, record in artists.items():
        names[candidate_name(record["name"])].add(slug)
        for platform, item in record["links"].items():
            if key := account_key(platform, item["url"]):
                owners[key].add(slug)
        for mbid in (record.get("musicbrainz"), record.get("anchors", {}).get("musicbrainz")):
            if mbid:
                mbid_owners[mbid].add(slug)
    for mbid, candidate in candidates.items():
        for platform, values in candidate["links"].items():
            for value in values:
                if key := account_key(platform, value):
                    accounts[key].add(mbid)
    proposed = defaultdict(list)
    stats = Counter()
    for row in rows:
        slug = row.get("slug")
        record = artists.get(slug)
        if not record or record["links"] or record.get("anchors") or record.get("musicbrainz") or record.get("wikidata"):
            stats["not_unresolved"] += 1
            continue
        if row.get("candidateOnly") is not True or not direct_article(row, authored):
            stats["stale_or_invalid_article"] += 1
            continue
        name = candidate_name(record["name"])
        if names[name] != {slug}:
            stats["shared_index_name"] += 1
            continue
        for ref in row.get("refs", []):
            platform = ref.get("platform")
            if ref.get("kind") not in ACCOUNT_KINDS or (ref.get("kind") == "post_owner_hint" and platform != "facebook"):
                stats["owner_not_available"] += 1
                continue
            key = account_key(platform, ref.get("url"))
            if not key:
                stats["invalid_account"] += 1
                continue
            ids = accounts[key]
            if len(ids) != 1:
                stats["no_unique_typed_account"] += 1
                continue
            mbid = next(iter(ids))
            candidate = candidates[mbid]
            if candidate_name(candidate["name"]) != name:
                stats["different_account_owner_name"] += 1
                continue
            if owners[key] - {slug} or mbid_owners[mbid] - {slug}:
                stats["already_owned"] += 1
                continue
            if len({account_key(platform, v) for v in candidate["links"].get(platform, [])}) != 1:
                stats["competing_platform_accounts"] += 1
                continue
            evidence = {k: row[k] for k in ("slug", "name", "postId", "title", "articleUrl")}
            evidence.update(platform=platform, kind=ref["kind"], url=ref["url"], mbid=mbid)
            proposed[slug].append(evidence)
    # Reject conflicting MBIDs and accounts associated with two indexed subjects.
    new_owners = defaultdict(set)
    new_ids = defaultdict(set)
    for slug, evidence in proposed.items():
        for e in evidence:
            new_owners[account_key(e["platform"], e["url"])].add(slug)
            new_ids[e["mbid"]].add(slug)
    accepted = []
    for slug, evidence in sorted(proposed.items()):
        ids = {e["mbid"] for e in evidence}
        if len(ids) != 1 or any(len(new_ids[i]) != 1 for i in ids) or any(
                len(new_owners[account_key(e["platform"], e["url"])]) != 1 for e in evidence):
            stats["conflicting_corroboration"] += 1
            continue
        accepted.append({"slug": slug, "name": artists[slug]["name"], "mbid": next(iter(ids)),
                         "evidence": evidence, "previewOnly": True})
    stats["corroborated_candidate_artists"] = len(accepted)
    return accepted, dict(stats)


def main():
    parser = argparse.ArgumentParser()
    for arg in ("proof", "registry", "social", "musicbrainz", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    registry = validate_registry(json.loads(args.registry.read_text()))
    authored = editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    rows = json.loads(args.social.read_text())
    candidates = audit_candidates(args.musicbrainz)
    accepted, stats = preview(registry, authored, rows, candidates)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "social-corroboration-preview.json").write_text(json.dumps(accepted, ensure_ascii=False, indent=2))
    (args.output / "social-corroboration-stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
