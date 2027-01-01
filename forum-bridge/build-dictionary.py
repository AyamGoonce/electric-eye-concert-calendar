"""Lossless compact projection of authoritative artist identity matching fields."""
import argparse
import hashlib
import json
from pathlib import Path
import re

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
CLASSES = {"distinctive", "ambiguous", "common_word"}


def build(index):
    if index.get("schemaVersion") != 1 or not isinstance(index.get("artists"), list) or not index["artists"]:
        raise ValueError("Invalid or empty artist index")
    records, seen = [], set()
    for a in index["artists"]:
        slug, name, ambiguity = a["slug"], a["canonicalName"], a["ambiguityClass"]
        aliases, spellings = a.get("aliases", []), a.get("alternateSpellings", [])
        hidden = a.get("hideFromArtistIndex", False)
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or slug in seen:
            raise ValueError("Invalid/duplicate artist slug")
        if not isinstance(name, str) or not name.strip() or ambiguity not in CLASSES or not isinstance(hidden, bool):
            raise ValueError("Invalid identity fields: " + slug)
        for group in (aliases, spellings):
            if not isinstance(group, list) or any(not isinstance(n, str) for n in group):
                raise ValueError("Invalid aliases: " + slug)
        seen.add(slug)
        records.append([slug, name, ambiguity, int(hidden), aliases, spellings])
    records.sort(key=lambda r:r[0])
    if not any(r[3] == 0 for r in records):
        raise ValueError("Refusing to export empty visible dictionary")
    return {"schemaVersion": 1, "format": "ee-forum-dictionary", "sourceGeneratedAt": index.get("generatedAt"), "records": records}


def write_atomic(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(payload)
    temp.replace(path)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    src = args.index.read_bytes()
    compact = build(json.loads(src))
    payload = (json.dumps(compact, ensure_ascii=False, separators=(",", ":"))+"\n").encode()
    write_atomic(args.output, payload)
    print(json.dumps({"records": len(compact["records"]),
                      "visible": sum(r[3] == 0 for r in compact["records"]),
                      "source_bytes": len(src), "dictionary_bytes": len(payload),
                      "source_sha256": hashlib.sha256(src).hexdigest(),
                      "dictionary_sha256": hashlib.sha256(payload).hexdigest()}))
