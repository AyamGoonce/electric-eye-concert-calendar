"""Build a compact name → MBID → Wikidata index from the existing CC0 core dump.

Run only as optional maintenance after the monthly, checksum-verified core
snapshot import. No MusicBrainz API, Wikidata API, or additional download.
All name and QID owners in the full snapshot participate in collision checks.
Only factual typed IDs are retained, never biographies or release content.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import tarfile
import tempfile

from scripts.artist_external_links import MBID, QID
from scripts.artist_musicbrainz_core import COUNTS, NULL
from concert_calendar.artist_identity_catalog import artist_candidate
from concert_calendar.genre_editorial import _safe_standalone_name

WIKIDATA_RELATION = "689870a4-a1e4-4912-b17f-7b2664215698"
SOURCE = "MusicBrainz CC0 core snapshot"
VERSION = 1
INDEX = "artist-crosswalk.jsonl.gz"
MANIFEST = "manifest.json"
MAX_ROWS = 2_000_000
MAX_COMPRESSED = 80_000_000
TABLE_COUNTS = {**COUNTS, "artist_alias":16}


def name_key(value):
    return " ".join((value or "").casefold().split())


def distinctive(value):
    key = name_key(value)
    return (artist_candidate(value) and _safe_standalone_name(value)
            and len(key) >= 6 and len(key.split()) >= 2
            and not re.search(r"[:|()]|\s-\s|\b(?:tribute|hommage|tour|festival|in paris|guest|jam session)\b", key))


def digest(path):
    h = sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def extract_crosswalk(archive, db):
    db.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA max_page_count=393216;
        CREATE TABLE artist(id INTEGER PRIMARY KEY, mbid TEXT, name TEXT, namekey TEXT);
        CREATE TABLE alias(artist INTEGER, namekey TEXT);
        CREATE TABLE edge(artist INTEGER, link INTEGER, url INTEGER);
        CREATE TABLE link(id INTEGER PRIMARY KEY, type INTEGER);
        CREATE TABLE type(id INTEGER PRIMARY KEY);
        CREATE TABLE url(id INTEGER PRIMARY KEY, qid TEXT);
    """)
    seen=set()
    # The official dump's observed artist -> l_artist_url -> link -> link_type
    # order allows pruning the global relationship table without another
    # decompression pass. The reverse-order fixture also works when the
    # Wikidata relationship type is already known.
    artist_url_links=set()
    wikidata_types=set()
    with tarfile.open(archive, mode="r|bz2") as stream:
        for member in stream:
            name=member.name.removeprefix("./")
            if not name.startswith("mbdump/") or name.count("/")!=1:
                continue
            table=name.split("/")[-1]
            if table not in TABLE_COUNTS:
                continue
            if not member.isfile() or table in seen:
                raise ValueError(f"Invalid table {table}")
            target={"l_artist_url":"edge","link_type":"type","artist_alias":"alias"}.get(table,table)
            batch=[]
            for raw in stream.extractfile(member):
                row=raw.decode("utf-8").rstrip("\n").split("\t")
                if len(row)!=TABLE_COUNTS[table]:
                    raise ValueError(f"Changed core table schema: {table}")
                if table=="artist":
                    if not MBID.fullmatch(row[1]) or not row[2]:
                        raise ValueError("Malformed core artist")
                    item=(int(row[0]),row[1],row[2],name_key(row[2]))
                elif table=="artist_alias":
                    if not row[2]:
                        continue
                    item=(int(row[1]),name_key(row[2]))
                elif table=="l_artist_url":
                    item=(int(row[2]),int(row[1]),int(row[3]))
                    artist_url_links.add(item[1])
                elif table=="link":
                    if row[10]!="f" or any(v!=NULL for v in row[5:8]):
                        continue
                    item=(int(row[0]),int(row[1]))
                    if (("l_artist_url" in seen and item[0] not in artist_url_links)
                            or ("link_type" in seen and item[1] not in wikidata_types)):
                        continue
                elif table=="link_type":
                    if (row[3]!=WIKIDATA_RELATION or row[4:6]!=["artist","url"]
                            or row[12]!="f"):
                        continue
                    item=(int(row[0]),)
                    wikidata_types.add(item[0])
                else:
                    match=re.fullmatch(r"https://www\.wikidata\.org/wiki/(Q[1-9][0-9]*)/?",row[2])
                    if not match:
                        continue
                    item=(int(row[0]),match[1])
                batch.append(item)
                if len(batch)==10000:
                    db.executemany(f"INSERT INTO {target} VALUES ({','.join('?' for _ in item)})",batch)
                    batch.clear()
            if batch:
                db.executemany(f"INSERT INTO {target} VALUES ({','.join('?' for _ in batch[0])})",batch)
            db.commit()
            seen.add(table)
            print("Crosswalk extracted CC0 table",table,flush=True)
            if set(TABLE_COUNTS)==seen:
                break
    if seen!=set(TABLE_COUNTS) or db.execute("SELECT COUNT(*) FROM type").fetchone()[0]!=1:
        raise ValueError("Missing or ambiguous typed core Wikidata relation")
    db.executescript("""
        CREATE INDEX artist_name ON artist(namekey);
        CREATE INDEX alias_name ON alias(namekey);
        CREATE INDEX edge_url ON edge(url);
        CREATE TABLE verified AS
        SELECT DISTINCT edge.artist AS artist,url.qid AS qid
        FROM url JOIN edge ON edge.url=url.id
        JOIN link ON link.id=edge.link JOIN type ON type.id=link.type;
        CREATE INDEX verified_artist ON verified(artist);
        CREATE INDEX verified_qid ON verified(qid);
    """)
    # Important: check global name/QID ownership before filtering out generic
    # or unsearchable names. No one-to-many or many-to-one identity is admitted.
    return db.execute("""
        WITH owners AS (
            SELECT id AS artist,namekey FROM artist UNION
            SELECT artist,namekey FROM alias
        ), unique_names AS (
            SELECT namekey FROM owners GROUP BY namekey HAVING COUNT(DISTINCT artist)=1
        ), unique_qids AS (
            SELECT qid FROM verified GROUP BY qid HAVING COUNT(DISTINCT artist)=1
        ), unique_ids AS (
            SELECT artist FROM verified GROUP BY artist HAVING COUNT(DISTINCT qid)=1
        )
        SELECT artist.namekey,artist.name,artist.mbid,verified.qid
        FROM artist JOIN unique_names USING(namekey)
        JOIN verified ON verified.artist=artist.id JOIN unique_qids USING(qid)
        JOIN unique_ids ON unique_ids.artist=artist.id
        ORDER BY artist.namekey
    """)


def build(archive, expected_sha, snapshot, output):
    if (not re.fullmatch(r"[a-f0-9]{64}",expected_sha)
            or not re.fullmatch(r"\d{8}-\d{6}",snapshot)
            or digest(archive)!=expected_sha):
        raise ValueError("Unverified core archive")
    datetime.strptime(snapshot,"%Y%m%d-%H%M%S")
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    # The cache is saved only after successful full generation; never expose
    # partial artifacts if the optional extraction hits a disk/time bound.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp=Path(tmp)
        with sqlite3.connect(tmp/"core.sqlite") as db:
            cursor=extract_crosswalk(archive,db)
            count=0
            with (tmp/INDEX).open("wb") as raw, gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as out:
                for key,name,mbid,qid in cursor:
                    if not distinctive(name) or not QID.fullmatch(qid) or len(name)>120 or "\\" in name:
                        continue
                    out.write((json.dumps([key,name,mbid,qid],ensure_ascii=False,separators=(",",":"))+"\n").encode())
                    count+=1
                    if count>MAX_ROWS:
                        raise ValueError("Crosswalk record bound exceeded")
        size=(tmp/INDEX).stat().st_size
        if not count or not 1<=size<=MAX_COMPRESSED:
            raise ValueError("Empty or oversized crosswalk")
        manifest={"schema_version":VERSION,"source":SOURCE,"snapshot":snapshot,
                  "archive_sha256":expected_sha,"asset":INDEX,"sha256":digest(tmp/INDEX),
                  "size":size,"records":count}
        (tmp/MANIFEST).write_text(json.dumps(manifest,sort_keys=True)+"\n")
        (tmp/INDEX).replace(output/INDEX)
        (tmp/MANIFEST).replace(output/MANIFEST)
    print(json.dumps(manifest),flush=True)
    return manifest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",required=True,type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--snapshot",required=True)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    build(a.archive,a.sha256,a.snapshot,a.output)
