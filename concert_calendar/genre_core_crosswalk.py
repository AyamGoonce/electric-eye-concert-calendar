"""Read-only, bounded demand lookup from the optional monthly CC0 core cache."""
from datetime import datetime, timezone, timedelta
import gzip
import json
from pathlib import Path
import re

from scripts.artist_external_links import MBID,QID
from scripts.build_concert_artist_crosswalk import (
    INDEX,MANIFEST,VERSION,SOURCE,MAX_ROWS,MAX_COMPRESSED,digest,name_key,distinctive,
)

PATH=Path("output/concert-identity-core")


def core_plans(names, path=PATH, *, now=None):
    """No provider access; reject corrupt/stale/unverified cache in its entirety."""
    now=now or datetime.now(timezone.utc)
    path=Path(path)
    try:
        if (path/MANIFEST).stat().st_size>10000:
            return {},None
        m=json.loads((path/MANIFEST).read_text(encoding="utf-8"))
        if (m.get("schema_version")!=VERSION or m.get("source")!=SOURCE
                or m.get("asset")!=INDEX or not re.fullmatch(r"[a-f0-9]{64}",m.get("archive_sha256",""))
                or not re.fullmatch(r"[a-f0-9]{64}",m.get("sha256",""))
                or type(m.get("records")) is not int or not 1<=m["records"]<=MAX_ROWS
                or type(m.get("size")) is not int or not 1<=m["size"]<=MAX_COMPRESSED
                or (path/INDEX).stat().st_size!=m["size"] or digest(path/INDEX)!=m["sha256"]
                or not re.fullmatch(r"\d{8}-\d{6}",m.get("snapshot",""))):
            return {},None
        snapshot=datetime.strptime(m["snapshot"],"%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
        if not timedelta(0)<=now-snapshot<timedelta(days=45):
            return {},None
        wanted={name_key(n) for n in names if distinctive(n)}
        if not wanted:
            return {},m["snapshot"]
        result={}
        last=""
        mbids=set()
        qids=set()
        count=expanded=0
        with gzip.open(path/INDEX,"rb") as f:
            while line:=f.readline(4097):
                count+=1
                expanded+=len(line)
                if len(line)>4096 or count>m["records"] or expanded>300_000_000:
                    return {},None
                row=json.loads(line)
                if (not isinstance(row,list) or len(row)!=4 or not all(isinstance(s,str) for s in row)
                        or row[0]!=name_key(row[1]) or row[0]<=last or not distinctive(row[1])
                        or not MBID.fullmatch(row[2]) or not QID.fullmatch(row[3])
                        or row[2] in mbids or row[3] in qids):
                    return {},None
                last=row[0]
                mbids.add(row[2]);qids.add(row[3])
                if row[0] in wanted:
                    result[row[0]]={"name":row[1],"anchors":{"musicbrainz":row[2]},
                                     "qid":row[3],"snapshot":m["snapshot"],
                                     "identity_source":SOURCE}
        if count!=m["records"]:
            return {},None
        return result,m["snapshot"]
    except (OSError,ValueError,TypeError,KeyError,AttributeError,UnicodeError,EOFError):
        return {},None
