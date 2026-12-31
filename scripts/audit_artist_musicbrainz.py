"""Read-only comparison of current identity gates and candidate evidence.
No requests to MusicBrainz API; no profile publication.
"""
import argparse
from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
import re
import sqlite3
import tarfile
import tempfile
from urllib.parse import urlsplit, urlunsplit

from artist_musicbrainz_core import COUNTS, NULL, TYPES, enrich
from artist_external_links import MBID, PLATFORMS, QID, normalized, safe_url, validate_registry

def profile_urls(value):
    """Diagnostic normalization, not authorization to publish."""
    result = {}
    try:
        u = urlsplit(value)
        if u.scheme not in ("http", "https") or u.username or u.password or u.port:
            return result
        host = u.hostname or ""
        path = u.path.rstrip("/")
        if host in {"music.apple.com", "itunes.apple.com"}:
            match = re.fullmatch(r"/(?:[a-z]{2}/)?artist/(?:[^/]+/)?(?:id)?([1-9][0-9]{0,19})", path)
            if match:
                result["appleMusic"] = "https://music.apple.com/artist/" + match.group(1)
            return result
        if host in {"wikidata.org", "www.wikidata.org"}:
            q = path.rsplit("/", 1)[-1]
            if path.startswith("/wiki/") and QID.fullmatch(q):
                result["wikidata"] = q
            return result
        # Do not strip arbitrary query strings from website paths.
        clean = urlunsplit(("https", host, path, "", ""))
        for platform in ("facebook", "instagram", "youtube"):
            if safe_url(platform, clean):
                result[platform] = clean
        if not result and not u.query and not u.fragment and safe_url("website", clean):
            result["website"] = clean
    except (ValueError, TypeError):
        pass
    return result

def extract(archive, names, ids, db):
    db.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA max_page_count=524288;
        CREATE TABLE artist(id INTEGER PRIMARY KEY, mbid TEXT, name TEXT);
        CREATE TABLE edge(artist INTEGER, link INTEGER, url INTEGER);
        CREATE TABLE link(id INTEGER PRIMARY KEY, type INTEGER);
        CREATE TABLE type(id INTEGER PRIMARY KEY, kind TEXT, guid TEXT);
        CREATE TABLE url(id INTEGER PRIMARY KEY, value TEXT);
    """)
    seen = set()
    candidate_ids = set()
    link_ids = set()
    url_ids = set()
    with tarfile.open(archive, mode="r|bz2") as stream:
        for member in stream:
            name = member.name.removeprefix("./")
            if not name.startswith("mbdump/") or name.count("/") != 1:
                continue
            table = name.split("/")[-1]
            if table not in COUNTS:
                continue
            if not member.isfile() or table in seen:
                raise ValueError("Invalid core table: " + table)
            batch = []
            target = {"l_artist_url": "edge", "link_type": "type"}.get(table, table)
            for raw in stream.extractfile(member):
                row = raw.decode("utf-8").rstrip("\n").split("\t")
                if len(row) != COUNTS[table]:
                    raise ValueError(f"Unexpected MusicBrainz {table} table schema: {len(row)} columns")
                if table == "artist":
                    if normalized(row[2]) not in names and row[1] not in ids:
                        continue
                    item = (int(row[0]), row[1], row[2])
                    candidate_ids.add(item[0])
                elif table == "l_artist_url":
                    item = (int(row[2]), int(row[1]), int(row[3]))
                    if "artist" in seen and item[0] not in candidate_ids:
                        continue
                    link_ids.add(item[1])
                    url_ids.add(item[2])
                elif table == "link":
                    if row[10] != "f" or any(v != NULL for v in row[5:8]):
                        continue
                    item = (int(row[0]), int(row[1]))
                    if "l_artist_url" in seen and item[0] not in link_ids:
                        continue
                elif table == "link_type":
                    if row[4:6] != ["artist", "url"] or row[12] != "f":
                        continue
                    item = (int(row[0]), row[6], row[3])
                else:
                    item = (int(row[0]), row[2])
                    if "l_artist_url" in seen and item[0] not in url_ids:
                        continue
                    # Keep only candidate-profile URLs, not album/video/review URLs.
                    if not profile_urls(item[1]) and not any(safe_url(p, item[1]) for p in PLATFORMS):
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
            if set(COUNTS) == seen:
                break
    if seen != set(COUNTS):
        raise ValueError("Missing MusicBrainz core tables: " + ", ".join(sorted(set(COUNTS) - seen)))
    if not db.execute("SELECT COUNT(*) FROM type").fetchone()[0]:
        raise ValueError("No recognized MusicBrainz relation types")
    result = defaultdict(lambda: {"links": defaultdict(set), "qid": set()})
    for mbid, name in db.execute("SELECT mbid,name FROM artist"):
        result[mbid]["name"] = name
        result[mbid]["raw"] = []
    for mbid, name, relation, guid, value in db.execute("""
        SELECT artist.mbid, artist.name, type.kind, type.guid, url.value
        FROM artist JOIN edge ON edge.artist=artist.id JOIN link ON link.id=edge.link
        JOIN type ON type.id=link.type JOIN url ON url.id=edge.url
    """):
        if not MBID.fullmatch(mbid):
            continue
        row = result[mbid]
        row["name"] = name
        row["raw"].append((relation, guid, value))
        kind = TYPES.get(guid, "wikidata" if relation == "wikidata" else None)
        if kind == "wikidata":
            q = value.rstrip("/").rsplit("/", 1)[-1]
            if QID.fullmatch(q):
                row["qid"].add(q)
        else:
            for p in (("facebook", "instagram") if kind == "social" else (kind,)):
                if safe_url(p, value):
                    row["links"][p].add(value)
    return result



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    registry = validate_registry(json.loads(args.registry.read_text()))
    index = json.loads(args.index.read_text())
    rows = registry["artists"]
    artists = {a["slug"]: a for a in index["artists"] if a["slug"] in rows}
    names = {normalized(n) for a in artists.values() for n in [a["canonicalName"], *a.get("aliases", [])]}
    ids = {x for r in rows.values() for x in (r.get("anchors", {}).get("musicbrainz"), r.get("musicbrainz")) if x}
    with tempfile.TemporaryDirectory() as d:
        db = sqlite3.connect(Path(d) / "core.sqlite")
        try:
            candidates = extract(args.archive, names, ids, db)
        finally:
            db.close()
    by_name = defaultdict(set)
    relations = Counter()
    for mbid, c in candidates.items():
        by_name[normalized(c["name"])].add(mbid)
        c["preview"] = defaultdict(set)
        for relation, guid, value in c["raw"]:
            for platform, clean in profile_urls(value).items():
                relations[(relation, guid, platform)] += 1
                c["preview"][platform].add(clean)
    baseline = enrich(copy.deepcopy(registry), index, candidates, "audit")
    states = Counter()
    details = []
    for slug, r in sorted(rows.items()):
        a = artists.get(slug)
        if not a:
            states["missing index entry"] += 1
            continue
        options = set()
        for name in [a["canonicalName"], *a.get("aliases", [])]:
            options.update(by_name[normalized(name)])
        anchor = r.get("anchors", {})
        explicit = anchor.get("musicbrainz") or r.get("musicbrainz")
        if explicit in candidates:
            options.add(explicit)
        matches = []
        conflicts = 0
        apple = anchor.get("apple")
        for mbid in sorted(options):
            c = candidates[mbid]
            p = c["preview"]
            aids = {v.rsplit("/", 1)[-1] for v in p["appleMusic"]}
            qids = p["wikidata"]
            sites = {v.rstrip("/") for v in p["website"]}
            if (apple and aids and apple not in aids) or (explicit and explicit != mbid) or (r.get("wikidata") and qids and r["wikidata"] not in qids):
                conflicts += 1
                continue
            if (apple and apple in aids) or explicit == mbid or (r.get("wikidata") and r["wikidata"] in qids) or (anchor.get("website") and anchor["website"].rstrip("/") in sites):
                matches.append(mbid)
        has_profiles = any(any(candidates[m]["preview"].get(p) for p in PLATFORMS) for m in options)
        if not options:
            state = "no exact-name candidate"
        elif not has_profiles:
            state = "candidate without profile URLs"
        elif not anchor and not r.get("wikidata") and not explicit:
            state = "profile candidate but no independent anchor"
        elif len(matches) > 1:
            state = "multiple anchored candidates"
        elif not matches:
            state = "anchor not corroborated"
        else:
            state = "unique normalized anchor match"
        states[state] += 1
        base = baseline["artists"][slug]
        potential = []
        if len(matches) == 1:
            c = candidates[matches[0]]
            potential = [p for p in PLATFORMS if p not in r["links"] and len(c["preview"][p]) == 1]
        details.append(dict(slug=slug, name=r["name"], state=state, anchor=anchor,
                            candidates=len(options), conflicts=conflicts, matched=matches,
                            currentMusicbrainz=base.get("musicbrainz"), potential=potential,
                            options=[dict(mbid=m, name=candidates[m]["name"],
                                          profiles={p: sorted(v) for p,v in candidates[m]["preview"].items() if v},
                                          raw=candidates[m]["raw"]) for m in sorted(options)]))
    samples = {"black-sabbath", "the-rolling-stones", "king-crimson", "alice-cooper", "metallica", "ac-dc", "guns-n-roses", "sugar"}
    lines = ["# MusicBrainz matching diagnostic (read-only)", "",
             f"Registry artists: **{len(rows)}**; exact-name/ID MusicBrainz records: **{len(candidates)}**",
             f"Existing strict matcher corroborates **{sum(bool(r.get('musicbrainz')) for r in baseline['artists'].values())}** identities.",
             f"Normalized URL preview could add at least one profile link for **{sum(bool(d['potential']) for d in details)}** artists (not yet approved for publication).",
             "", "| Diagnostic state | Artists |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k,v in states.most_common()]
    lines += ["", "## Monitoring sample", "", "| Artist | Exact candidates | Outcome | Potential new links |", "|---|---:|---|---|"]
    lines += [f"| {d['name']} | {d['candidates']} | {d['state']} | {', '.join(d['potential']) or '—'} |" for d in details if d["slug"] in samples]
    lines += ["", "## Relationship types by profile destination", "", "| Relationship | GUID | Platform | Count |", "|---|---|---|---:|"]
    lines += [f"| {r} | {g} | {p} | {n} |" for (r,g,p),n in relations.most_common()]
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "audit.json").write_text(json.dumps(details, ensure_ascii=False, indent=2))
    (args.output / "README.md").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
