"""One-off or monthly enrichment using ONLY MusicBrainz's CC0 core dump.

The hosted MusicBrainz API is never contacted. Five relevant tables are
streamed into a bounded temporary SQLite database; the dump itself is not
published. Matches require an existing exact identity anchor.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
from urllib.parse import urlsplit
from pathlib import Path
import sqlite3
import tarfile
import tempfile

try:
    from scripts.artist_external_links import (
        MBID, PLATFORMS, QID, apple_url, entry_link, normalized, report, safe_url, validate_registry,
    )
except ModuleNotFoundError:
    from artist_external_links import (
        MBID, PLATFORMS, QID, apple_url, entry_link, normalized, report, safe_url, validate_registry,
    )

TYPES = {
    "fe33d22f-c3b0-4d68-bd53-a856badf2b15": "website",
    "99429741-f3f6-484b-84f8-23af51991770": "social",
    "6a540e5b-58c6-4192-b6ba-dbc71ec8fcf0": "youtube",
    "d86c9450-b6d0-4760-a275-e7547495b48b": "youtube",
    "64785d6c-2eeb-4f86-9418-b6c2d6c53c13": "appleMusic",
    # Historical artist-level links use these generic relationship types.
    # Host + exact artist path are still required; album URLs never qualify.
    "63cc5d1f-f096-4c94-a43f-ecb32ea94161": "appleMusic",
    "f8319a2f-f824-4617-81c8-be6560b3b203": "appleMusic",
    "689870a4-a1e4-4912-b17f-7b2664215698": "wikidata",
}
COUNTS = {"artist": 19, "l_artist_url": 9, "link": 11, "link_type": 16, "url": 5}
NULL = r"\N"
MEMBER_GUID = "5be4c609-9afa-4ea0-910b-12ffb71e3821"

def candidate_name(value):
    return normalized(value).replace("’", "'").replace("‘", "'")


def apple_profile(value):
    """Collapse artist IDs across storefronts and historic iTunes URLs only."""
    if not isinstance(value, str) or len(value) > 400 or any(ord(c) < 33 or ord(c) > 126 for c in value) or "\\" in value:
        return None
    try:
        u = urlsplit(value)
        if u.scheme != "https" or u.hostname not in {"music.apple.com", "itunes.apple.com"} or u.username or u.password or u.port or u.query or u.fragment:
            return None
        m = re.fullmatch(r"/(?:[a-z]{2}/)?artist/(?:[^/]+/)?(?:id)?([1-9][0-9]{0,19})/?", u.path)
        return apple_url(m.group(1)) if m else None
    except ValueError:
        return None


def add_relation(row, kind, value):
    if kind == "wikidata":
        m = re.fullmatch(r"https://www\.wikidata\.org/wiki/(Q[1-9][0-9]*)/?", value)
        if m:
            row["qid"].add(m.group(1))
    elif kind == "appleMusic":
        canonical = apple_profile(value)
        if canonical:
            row["links"]["appleMusic"].add(canonical)
    else:
        for p in (("facebook", "instagram") if kind == "social" else (kind,)):
            if safe_url(p, value):
                row["links"][p].add(value)


def audit_candidates(path):
    """Reuse the raw, typed, active relationships extracted by the read-only audit.
    Do not use the report's broad preview URLs or its matching decisions."""
    result = {}
    for artist in json.loads(path.read_text()):
        for c in artist["options"]:
            mbid = c["mbid"]
            if not MBID.fullmatch(mbid):
                raise ValueError("Invalid audited MBID")
            row = result.setdefault(mbid, {"name": c["name"], "links": defaultdict(set), "qid": set()})
            if row["name"] != c["name"]:
                raise ValueError("Conflicting audited artist names")
            for relation, guid, value in c["raw"]:
                kind = TYPES.get(guid)
                if kind:
                    add_relation(row, kind, value)
    return result


def extract(archive, names, ids, db, member_names=None):
    counts = dict(COUNTS)
    if member_names is not None:
        counts["l_artist_artist"] = 9
    names = {candidate_name(n) for n in names} | {candidate_name(n) for n in (member_names or set())}
    db.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA max_page_count=524288;
        CREATE TABLE artist(id INTEGER PRIMARY KEY, mbid TEXT, name TEXT);
        CREATE TABLE edge(artist INTEGER, link INTEGER, url INTEGER);
        CREATE TABLE link(id INTEGER PRIMARY KEY, type INTEGER, active INTEGER);
        CREATE TABLE membership(member INTEGER, link INTEGER, band INTEGER);
        CREATE TABLE type(id INTEGER PRIMARY KEY, kind TEXT);
        CREATE TABLE url(id INTEGER PRIMARY KEY, value TEXT);
    """)
    seen = set()
    candidate_ids = set()
    link_ids = set()
    url_ids = set()
    member_link_ids = set()
    with tarfile.open(archive, mode="r|bz2") as stream:
        for member in stream:
            name = member.name.removeprefix("./")
            if not name.startswith("mbdump/") or name.count("/") != 1:
                continue
            table = name.split("/")[-1]
            if table not in counts:
                continue
            if not member.isfile() or table in seen:
                raise ValueError("Invalid core table: " + table)
            batch = []
            target = {"l_artist_url": "edge", "l_artist_artist": "membership", "link_type": "type"}.get(table, table)
            for raw in stream.extractfile(member):
                row = raw.decode("utf-8").rstrip("\n").split("\t")
                if len(row) != counts[table]:
                    raise ValueError(f"Unexpected MusicBrainz {table} table schema: {len(row)} columns")
                if table == "artist":
                    if candidate_name(row[2]) not in names and row[1] not in ids:
                        continue
                    item = (int(row[0]), row[1], row[2])
                    candidate_ids.add(item[0])
                elif table == "l_artist_url":
                    item = (int(row[2]), int(row[1]), int(row[3]))
                    if "artist" in seen and item[0] not in candidate_ids:
                        continue
                    link_ids.add(item[1])
                    url_ids.add(item[2])
                elif table == "l_artist_artist":
                    item = (int(row[2]), int(row[1]), int(row[3]))
                    if "artist" in seen and (item[0] not in candidate_ids or item[2] not in candidate_ids):
                        continue
                    member_link_ids.add(item[1])
                elif table == "link":
                    active = row[10] == "f" and all(v == NULL for v in row[5:8])
                    if not active and member_names is None:
                        continue
                    item = (int(row[0]), int(row[1]), int(active))
                    if "l_artist_url" in seen and (member_names is None or "l_artist_artist" in seen) and item[0] not in link_ids and item[0] not in member_link_ids:
                        continue
                elif table == "link_type":
                    if row[12] != "f":
                        continue
                    if row[4:6] == ["artist", "artist"] and row[3] == MEMBER_GUID and member_names is not None:
                        kind = "member"
                    elif row[4:6] == ["artist", "url"]:
                        kind = TYPES.get(row[3])
                    else:
                        continue
                    if not kind:
                        continue
                    item = (int(row[0]), kind)
                else:
                    item = (int(row[0]), row[2])
                    if "l_artist_url" in seen and item[0] not in url_ids:
                        continue
                    # Keep only candidate-profile URLs, not album/video/review URLs.
                    if not apple_profile(item[1]) and not any(safe_url(p, item[1]) for p in PLATFORMS) and not item[1].startswith("https://www.wikidata.org/wiki/Q"):
                        continue
                batch.append(item)
                if len(batch) == 10_000:
                    db.executemany(f"INSERT INTO {target} VALUES ({','.join('?' for _ in item)})", batch)
                    batch.clear()
            if batch:
                db.executemany(f"INSERT INTO {target} VALUES ({','.join('?' for _ in batch[0])})", batch)
            db.commit()
            seen.add(table)
            print("Extracted CC0 table", table, flush=True)
            if set(counts) == seen:
                break
    if seen != set(counts):
        raise ValueError("Missing MusicBrainz core tables: " + ", ".join(sorted(set(counts) - seen)))
    if not db.execute("SELECT COUNT(*) FROM type").fetchone()[0]:
        raise ValueError("No recognized MusicBrainz relation types")
    result = defaultdict(lambda: {"links": defaultdict(set), "qid": set()})
    for mbid, name, kind, value in db.execute("""
        SELECT artist.mbid, artist.name, type.kind, url.value
        FROM artist JOIN edge ON edge.artist=artist.id JOIN link ON link.id=edge.link
        JOIN type ON type.id=link.type JOIN url ON url.id=edge.url
        WHERE link.active=1
    """):
        if not MBID.fullmatch(mbid):
            continue
        row = result[mbid]
        row["name"] = name
        add_relation(row, kind, value)
    if member_names is not None:
        for mbid, band_name, member_id, member_name in db.execute("""
            SELECT band.mbid, band.name, person.mbid, person.name
            FROM membership JOIN artist band ON band.id=membership.band
            JOIN artist person ON person.id=membership.member
            JOIN link ON link.id=membership.link JOIN type ON type.id=link.type
            WHERE type.kind='member'
        """):
            if MBID.fullmatch(mbid) and MBID.fullmatch(member_id):
                row = result[mbid]
                row["name"] = band_name
                row.setdefault("members", {}).setdefault(candidate_name(member_name), set()).add(member_id)
    return result


def enrich(registry, index, candidates, snapshot):
    by_name = defaultdict(list)
    for mbid, c in candidates.items():
        by_name[candidate_name(c["name"])].append((mbid, c))
    artists = {a["slug"]: a for a in index["artists"]}
    apple_owners = defaultdict(set)
    apple_mbid_owners = defaultdict(set)
    for mbid,c in candidates.items():
        for url in c["links"].get("appleMusic", set()):
            apple_mbid_owners[url.rstrip("/").rsplit("/",1)[-1]].add(mbid)
    for slug, record in registry["artists"].items():
        if aid := record.get("anchors", {}).get("apple"):
            apple_owners[aid].add(slug)
    for slug, record in registry["artists"].items():
        a = artists.get(slug)
        if not a or a["canonicalName"] != record["name"]:
            continue
        names = {candidate_name(a["canonicalName"]), *map(candidate_name, a.get("aliases", []))}
        anchor = record.get("anchors", {})
        options = {}
        for name in names:
            options.update(by_name.get(name, []))
        explicit = anchor.get("musicbrainz") or record.get("musicbrainz")
        if explicit in candidates:
            options[explicit] = candidates[explicit]
        editorial_members = {candidate_name(n) for n in [*a.get("members", []), *a.get("formerMembers", [])] if n}
        if not a.get("identityEvidence"):
            editorial_members = set()
        matches = []
        for mbid, c in options.items():
            aids = {v.rstrip("/").rsplit("/", 1)[-1] for v in c["links"].get("appleMusic", set())}
            sites = {v.rstrip("/") for v in c["links"].get("website", set())}
            if anchor.get("apple") and aids and aids != {anchor["apple"]}:
                continue
            if explicit and mbid != explicit:
                continue
            if record.get("wikidata") and c["qid"] and record["wikidata"] not in c["qid"]:
                continue
            if anchor.get("website") and sites and anchor["website"].rstrip("/") not in sites:
                continue
            members = sorted(n for n in editorial_members & c.get("members", {}).keys()
                             if len(c["members"][n]) == 1)
            member_ids = {next(iter(c["members"][n])) for n in members}
            member_match = len(member_ids) >= 2 and len(members) >= 2
            # A member-based anchor is independent of name, but cannot override existing conflicting IDs.
            if ((anchor.get("apple") in aids and apple_owners[anchor["apple"]] == {slug}) or explicit == mbid
                    or anchor.get("website", "").rstrip("/") in sites or record.get("wikidata") in c["qid"] or member_match):
                matches.append((mbid, c, members if member_match else []))
        if len(matches) != 1:
            continue
        mbid, c, members = matches[0]
        if record.get("musicbrainz") and record["musicbrainz"] != mbid:
            record["musicbrainzConflict"] = True
            continue
        record["musicbrainz"] = mbid
        if members:
            record["musicbrainzMemberEvidence"] = members
        for platform, values in c["links"].items():
            if len(values) != 1:
                continue
            url = next(iter(values))
            if platform == "appleMusic" and platform not in record["links"]:
                aid = url.rstrip("/").rsplit("/",1)[-1]
                if apple_owners.get(aid, set()) - {slug} or apple_mbid_owners[aid] != {mbid}:
                    continue
            if platform in record["links"]:
                if record["links"][platform]["url"].rstrip("/") != url.rstrip("/"):
                    if platform == "appleMusic" and record["links"][platform]["url"].rsplit("/", 1)[-1] == url.rsplit("/", 1)[-1]:
                        continue
                    record.setdefault("musicbrainzConflicts", [])
                    if platform not in record["musicbrainzConflicts"]:
                        record["musicbrainzConflicts"].append(platform)
                continue
            record["links"][platform] = entry_link(url, "MusicBrainz CC0 core snapshot",
                ["https://musicbrainz.org/artist/" + mbid, "Official core data snapshot " + snapshot,
                 "Corroborated with existing Electric Eye identity", *["Reviewed band member: " + name for name in members]])
    return validate_registry(registry)


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path)
    source.add_argument("--audit", type=Path)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--index", required=True, type=Path)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    registry = validate_registry(json.loads(args.registry.read_text()))
    index = json.loads(args.index.read_text())
    names = {candidate_name(n) for a in index["artists"] for n in [a["canonicalName"], *a.get("aliases", [])]}
    member_names = {candidate_name(n) for a in index["artists"] if a.get("identityEvidence") for n in [*a.get("members", []), *a.get("formerMembers", [])] if n}
    ids = {r["anchors"]["musicbrainz"] for r in registry["artists"].values() if r.get("anchors", {}).get("musicbrainz")}
    ids.update(r["musicbrainz"] for r in registry["artists"].values() if r.get("musicbrainz"))
    if args.audit:
        candidates = audit_candidates(args.audit)
        result = enrich(registry, index, candidates, args.snapshot)
    else:
        with tempfile.TemporaryDirectory() as d:
            db = sqlite3.connect(Path(d) / "core.sqlite")
            try:
                candidates = extract(args.archive, names, ids, db, member_names)
                result = enrich(registry, index, candidates, args.snapshot)
            finally:
                db.close()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "artist-links.json").write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    (args.output / "README.md").write_text(report(result))
    print(report(result).split("## Review queue")[0])


if __name__ == "__main__":
    main()

