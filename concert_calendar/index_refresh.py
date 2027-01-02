"""Rebuild editorial indexes against an immutable, published calendar snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlparse

from concert_calendar.automation import (
    ProductionValidationError, fetch, git_timestamp, load_published_content_index,
    read_pointer, read_published_calendar_events,
)
from concert_calendar.content_index import (
    build_index, fetch_entries, load_concert_review_associations, write_assets,
)
from concert_calendar.genre_export import write_genre_assets
from concert_calendar.genre_index import build_genre_index
from concert_calendar.production_export import write_clean_routes
from concert_calendar.venue_articles import build_venue_article_associations
from concert_calendar.venue_export import write_venue_assets
from concert_calendar.venue_index import build_venue_index

POINTERS = {
    "electric-eye-content-current.js": (
        r"ElectricEyeContentManifest\s*=\s*Object\.freeze\((\{.*?\})\)",
        "electric-eye-content.",
    ),
    "genre-current.js": (r"var manifest = Object\.freeze\((\{.*?\})\);", "genre-data."),
    "venue-current.js": (r"var manifest = Object\.freeze\((\{.*?\})\);", "venue-data."),
}
# The two shared artist-page presentation assets are owned by this index as
# well as the full calendar publisher. Include them in candidates, verification,
# promotion, the exact-path allowlist, and rollback snapshots.
ARTIST_PAGE_ASSETS = ("artist-page.js", "artist-page.css", "genre-page.js",
                      "archive-index.js", "archive-index.css",
                      "venue-sidebar.js", "venue-sidebar.css")
EXPORTS = ("electric-eye-artist-lookup.js", "artist-index.json", "artist-index.csv",
           "artist-article-associations.csv", *ARTIST_PAGE_ASSETS)
ROUTES = ("artist", "genre")
# Legacy rollback snapshots may predate the sitemap. New builds always emit it.
OPTIONAL_EXPORTS = ("archive-sitemap.xml",)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory, name):
    pattern, prefix = POINTERS[name]
    match = re.search(pattern, (directory / name).read_text(encoding="utf-8"))
    if not match:
        raise ProductionValidationError(f"Invalid index pointer: {name}")
    result = json.loads(match.group(1))
    sha = result.get("sha256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", sha) or result.get("data") != f"{prefix}{sha[:16]}.js":
        raise ProductionValidationError(f"Invalid index asset name/hash: {name}")
    if digest(directory / result["data"]) != sha:
        raise ProductionValidationError(f"Invalid index asset digest: {name}")
    return result


def calendar_snapshot(proof):
    pointer = proof / "calendar-current.js"
    data = read_pointer(pointer)
    files = {pointer.name: digest(pointer)}
    for name_key, hash_key, pattern in (
        ("data", "sha256", r"calendar-data\.[0-9a-f]+\.js"),
        ("state", "stateSha256", r"calendar-state\.json"),
        ("sourceState", "sourceStateSha256", r"calendar-source-state\.json"),
    ):
        name = data.get(name_key, "")
        if not re.fullmatch(pattern, name) or digest(proof / name) != data.get(hash_key):
            raise ProductionValidationError(f"Invalid published calendar {name_key}")
        files[name] = data[hash_key]
    events = read_published_calendar_events(pointer)
    if len(events) != data["count"] or not events:
        raise ProductionValidationError("Published calendar count mismatch")
    return files, events


def validate_content(old, new):
    # This fast path is intended for additions and metadata edits, not removal
    # of published articles. Fail closed if a feed regression loses anything.
    def key(article):
        return urlparse(article["u"]).path.rstrip("/")
    previous = {key(a) for a in old["articles"]}
    current = {key(a) for a in new["articles"]}
    if not previous or len(current) != len(new["articles"]) or previous - current:
        raise ProductionValidationError(
            f"Index lost {len(previous - current)} prior articles or contains duplicate URLs; "
            "use the full guarded publication for intentional removals."
        )
    if len(new["artists"]) < 0.9 * len(old["artists"]):
        raise ProductionValidationError("Unexpected artist index contraction")


def publication_files(directory):
    files = list(EXPORTS) + [n for n in OPTIONAL_EXPORTS if (directory / n).is_file()]
    for name in POINTERS:
        files += [name, manifest(directory, name)["data"]]
    for name in files:
        if not (directory / name).is_file() or not (directory / name).stat().st_size:
            raise ProductionValidationError(f"Missing index export: {name}")
    for route in ROUTES:
        pages = sorted((directory / route).glob("*/index.html"))
        if not pages:
            raise ProductionValidationError(f"No {route} routes")
        files.extend(str(page.relative_to(directory)) for page in pages)
    return files


def build(pages, output):
    proof = pages / "proof"
    baseline, events = calendar_snapshot(proof)
    old = load_published_content_index(proof / "calendar-current.js")
    for name in POINTERS:
        manifest(proof, name)
    entries = fetch_entries()
    content = build_index(entries, concert_review_associations=load_concert_review_associations())
    validate_content(old, content)
    from concert_calendar.live_photos import enrich_live_photos
    enrich_live_photos(content, entries, old)
    output.mkdir(parents=True, exist_ok=False)
    write_assets(output, content)
    static = Path(__file__).with_name("static")
    for filename in ARTIST_PAGE_ASSETS:
        shutil.copyfile(static / filename, output / filename)
    genre_file = proof / manifest(proof, "genre-current.js")["data"]
    match = re.search(
        r"window\.ElectricEyeGenreData\s*=\s*Object\.freeze\((\{.*\})\);",
        genre_file.read_text(encoding="utf-8"), re.DOTALL,
    )
    if not match:
        raise ProductionValidationError("Published genre index payload is malformed")
    prior = json.loads(match.group(1))
    diagnostics = prior.get("diagnostics", {})
    if not isinstance(diagnostics.get("genreEvidence"), dict):
        raise ProductionValidationError("Published genre evidence is unavailable")
    evidence = diagnostics.get("genreExternalEvidenceBySlug", {})
    if not isinstance(evidence, dict):
        raise ProductionValidationError("Published anchored genre evidence is malformed")
    from concert_calendar.archive_seo import verified_registry
    profile_registry = verified_registry()
    genres = build_genre_index(content_index=content, published_external_evidence=evidence,
                               profile_registry=profile_registry)
    write_genre_assets(output, genres)
    venue_articles = build_venue_article_associations(entries)
    venues = build_venue_index(events, articles=venue_articles)
    write_venue_assets(output, venues)
    write_clean_routes(output, content, events, genre_index=genres, profile_registry=profile_registry)
    # Clean route generation also emits the calendar's concert routes and
    # archive landing page; those are not owned by an editorial refresh.
    shutil.rmtree(output / "concert", ignore_errors=True)
    (output / "index.html").unlink()
    publication_files(output)
    (output / "baseline.json").write_text(json.dumps(baseline, sort_keys=True))
    print(f"Built {len(content['articles'])} articles, {len(content['artists'])} artists, "
          f"{len(genres['genres'])} genres, {len(venues)} venues; reused {len(events)} events.")


def stage(output, candidate):
    files = publication_files(output)
    candidate.mkdir(parents=True, exist_ok=False)
    for filename in [*files, "baseline.json"]:
        target = candidate / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output / filename, target)


def promote(candidate, pages):
    proof = pages / "proof"
    files = publication_files(candidate)
    baseline = json.loads((candidate / "baseline.json").read_text())
    if calendar_snapshot(proof)[0] != baseline:
        raise ProductionValidationError("Calendar snapshot changed during index refresh")
    previous = {name: manifest(proof, name)["data"] for name in POINTERS}
    for filename in files:
        if filename.startswith(("artist/", "genre/")):
            continue
        target = proof / filename
        shutil.copyfile(candidate / filename, target)
    for route in ROUTES:
        target = pages / route
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(candidate / route, target)
    # Retain the current, former current and newest remaining hashed asset.
    for name, (_, prefix) in POINTERS.items():
        current = manifest(proof, name)["data"]
        keep = {current, previous[name]}
        old = [p for p in proof.glob(prefix + "*.js")
               if re.fullmatch(re.escape(prefix) + r"[0-9a-f]{16}\.js", p.name)
               and p.name not in keep]
        old.sort(key=lambda p: (git_timestamp(pages, p.relative_to(pages)), p.name), reverse=True)
        keep.update(p.name for p in old[:3-len(keep)])
        for p in old:
            if p.name not in keep:
                p.unlink()
    if calendar_snapshot(proof)[0] != baseline:
        raise ProductionValidationError("Index promotion modified calendar data")


def assert_index_paths(paths, candidate):
    for path in paths:
        if path.startswith(candidate.rstrip("/") + "/"):
            continue
        if path.startswith("proof/"):
            name = path.removeprefix("proof/")
            if name in (*EXPORTS, *OPTIONAL_EXPORTS, *POINTERS) or any(
                re.fullmatch(re.escape(prefix) + r"[0-9a-f]{16}\.js", name)
                for _, prefix in POINTERS.values()
            ):
                continue
        if re.fullmatch(r"(artist|genre)/[a-z0-9]+(?:-[a-z0-9]+)*/index\.html", path):
            continue
        raise ProductionValidationError(f"Index publication attempted to modify protected path: {path}")


def check_diff(pages, candidate):
    if not re.fullmatch(r"proof/candidates/index-[0-9]+-[0-9]+", candidate):
        raise ProductionValidationError("Invalid candidate path")
    raw = subprocess.check_output(
        ["git", "-C", str(pages), "diff", "--cached", "--name-only", "--no-renames", "-z"]
    )
    assert_index_paths(raw.decode().split("\0")[:-1], candidate)


def snapshot_index(pages, output):
    proof = pages / "proof"
    baseline, _ = calendar_snapshot(proof)
    output.mkdir(parents=True, exist_ok=False)
    for name in (*EXPORTS, *(n for n in OPTIONAL_EXPORTS if (proof / n).is_file())):
        shutil.copyfile(proof / name, output / name)
    for name in POINTERS:
        data = manifest(proof, name)["data"]
        for filename in (name, data):
            shutil.copyfile(proof / filename, output / filename)
    for route in ROUTES:
        shutil.copytree(pages / route, output / route)
    (output / "baseline.json").write_text(json.dumps(baseline, sort_keys=True))
    publication_files(output)


def verify(output, base_url, *, live=False, timeout=600):
    files = publication_files(output)
    # Check every data export and pointer byte-for-byte; route templates are
    # validated locally and the first route of each family is checked hosted.
    selected = [f for f in files if "/" not in f]
    selected += [next(f for f in files if f.startswith(route + "/")) for route in ROUTES]
    baseline = json.loads((output / "baseline.json").read_text())
    deadline = time.monotonic() + timeout
    while True:
        try:
            nonce = time.time_ns()
            for filename in selected:
                if live:
                    url = base_url.rstrip("/") + ("/" if "/" in filename else "/proof/") + filename
                else:
                    url = base_url.rstrip("/") + "/" + filename
                body, _ = fetch(f"{url}?verify={nonce}")
                if hashlib.sha256(body).hexdigest() != digest(output / filename):
                    raise ProductionValidationError(f"Hosted index mismatch: {filename}")
            if live:
                for filename, sha in baseline.items():
                    body, _ = fetch(f"{base_url.rstrip('/')}/proof/{filename}?verify={nonce}")
                    if hashlib.sha256(body).hexdigest() != sha:
                        raise ProductionValidationError(f"Hosted calendar changed: {filename}")
            print("Verified hosted index exports, sample routes" + (" and unchanged calendar" if live else ""))
            return
        except (OSError, ProductionValidationError) as error:
            if time.monotonic() >= deadline:
                raise
            print(f"Waiting for Pages: {error}", flush=True)
            time.sleep(10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command, args in (
        ("build", ("pages", "output")), ("stage", ("output", "candidate")),
        ("promote", ("candidate", "pages")), ("verify", ("output", "base-url")),
        ("check-diff", ("pages", "candidate")), ("snapshot", ("pages", "output")),
    ):
        p = sub.add_parser(command)
        for arg in args:
            p.add_argument("--" + arg, required=True, type=str if arg == "base-url" or command == "check-diff" and arg == "candidate" else Path)
        if command == "verify":
            p.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        build(args.pages, args.output)
    elif args.command == "stage":
        stage(args.output, args.candidate)
    elif args.command == "promote":
        promote(args.candidate, args.pages)
    elif args.command == "check-diff":
        check_diff(args.pages, args.candidate)
    elif args.command == "snapshot":
        snapshot_index(args.pages, args.output)
    else:
        verify(args.output, args.base_url, live=args.live)


if __name__ == "__main__":
    main()

