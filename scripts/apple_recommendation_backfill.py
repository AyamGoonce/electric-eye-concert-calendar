"""Resumable public recommendation discovery; never writes article payloads.

Discovery runs against an immutable Pages checkout. Publication merges only
non-conflicting per-entry cache changes into the latest Pages checkout.
The regular Apple publisher consumes these caches and renders articles.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from scripts.apple_retired_posts import is_retired
from scripts.apple_index_recovery import (
    enrich_cross_media, enrich_direct_catalogues, enrich_film_graph, enrich_film_subjects, enrich_apple_tv_catalogues, enrich_direct_music_videos, corroborate_index_identities,
    enrich_genre_artist_films, fetch_playlist_posts, filter_article_exclusions,
    recover_archive, recover_playlist_tracklists, verified_artist_ids,
)

RECOVERY = "apple-recovery-queue.json"
MEDIA = "apple-cross-media-queue.json"
STATUS = "apple-backfill-status.json"
SCOPES = ("artists", "playlists", "articles", "queries")
TERMINAL = {"FIRST_PASS_COMPLETE", "BATCH_LIMIT"}
MAX_BATCHES = 144


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_caches(proof):
    recovery, media = read(proof / RECOVERY), read(proof / MEDIA)
    if recovery.get("schemaVersion") != 1 or media.get("schemaVersion") != 1:
        raise ValueError("Unexpected public cache schema")
    playlist = recovery.get("playlistTracklists", {})
    data = {"artists": recovery["artists"], "playlists": playlist.get("playlists", {}),
            "articles": playlist.get("articles", {}), "queries": media["queries"]}
    if any(not isinstance(v, dict) or any(not isinstance(e, dict) for e in v.values())
           for v in data.values()):
        raise ValueError("Malformed public cache")
    return data


def make_delta(before, after):
    # No deletions: an incomplete remote feed cannot erase prior evidence.
    return {scope: {k: {"old": before[scope].get(k), "new": v}
                    for k, v in after[scope].items() if before[scope].get(k) != v}
            for scope in SCOPES}


def apply_delta(current, delta):
    applied, conflicts = 0, 0
    for scope in SCOPES:
        for key, change in delta[scope].items():
            old, new = change["old"], change["new"]
            if not isinstance(new, dict):
                raise ValueError("Invalid cache delta")
            if current[scope].get(key) == new:
                continue
            if current[scope].get(key) != old:
                conflicts += 1
                continue
            current[scope][key] = new
            applied += 1
    return applied, conflicts


def load_articles(proof):
    best = {}
    for path in proof.glob("apple-payload-*.js"):
        try:
            p = json.JSONDecoder().raw_decode(path.read_text(encoding="utf-8")
                    .split("window.__EE_APPLE_STATIC_PAYLOAD__=", 1)[1])[0]
            pid = str(p.get("postId", ""))
            if not pid.isdigit() or is_retired(pid) or path.name != f"apple-payload-{pid}.js":
                continue
            p = filter_article_exclusions(p)
            if p is not None:
                best[pid] = (("published", 0), p)
        except (ValueError, KeyError, TypeError, IndexError, OSError):
            continue
    if not best:
        raise ValueError("No published article payloads; refusing empty backfill")
    return best


def load_index(proof):
    pointer = (proof / "electric-eye-content-current.js").read_text(encoding="utf-8")
    name = json.JSONDecoder().raw_decode(pointer.split("Object.freeze(", 1)[1])[0]["data"]
    if not re.fullmatch(r"electric-eye-content\.[0-9a-f]+\.js", name):
        raise ValueError("Unexpected content index pointer")
    index = json.JSONDecoder().raw_decode((proof / name).read_text(encoding="utf-8")
                                                .split("Object.freeze(", 1)[1])[0]
    if not isinstance(index.get("artists"), dict) or not isinstance(index.get("articles"), list):
        raise ValueError("Invalid content index")
    return index


class StageStop(BaseException):
    """Stop safely before the existing recovery routines mark a false failure."""


class Pacer:
    include_soundtracks = True

    def __init__(self):
        self.lock = threading.Lock()
        self.next = {}
        self.blocked = set()
        self.deadline = 0
        self.calls = Counter()
        self.errors = Counter()

    def __call__(self, url):
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
        delay = 6.0 if host == "itunes.apple.com" else 3.0 if host == "query.wikidata.org" else 1.0
        with self.lock:
            if host in self.blocked:
                raise StageStop("Host rate limited: " + host)
            wait = max(0, self.next.get(host, 0) - time.monotonic())
            if time.monotonic() + wait + 3 >= self.deadline:
                raise StageStop("Stage time budget exhausted")
            time.sleep(wait)
            self.next[host] = time.monotonic() + delay
            self.calls[host] += 1
        accept = ("application/sparql-results+json" if host == "query.wikidata.org"
                  else "text/html,application/json" if host in {"tv.apple.com", "music.apple.com", "snapshot.apple.com"}
                  else "*/*")
        request = urllib.request.Request(url, headers={"Accept": accept,
            "User-Agent": ("Mozilla/5.0 (compatible; ElectricEyeAppleBackfill/1.0)" if host in {"tv.apple.com", "music.apple.com", "snapshot.apple.com"} else "ElectricEyeAppleBackfill/1.0 (https://www.electriceyerock.com)")})
        try:
            timeout = max(1, min(25, self.deadline - time.monotonic()))
            with urllib.request.urlopen(request, timeout=timeout) as response:
                final = urllib.parse.urlsplit(response.geturl())
                # French products stay French. Only the identity-only Apple
                # Music artist and Snapshot person page may use the US locale.
                identity_page = ((host == "music.apple.com" and re.fullmatch(r"/us/artist/[0-9]+", parsed.path))
                                 or (host == "snapshot.apple.com" and re.fullmatch(r"/us/person/[0-9]+", parsed.path)))
                if identity_page:
                    if (final.hostname != host or not final.path.startswith("/us/")
                            or final.path.rstrip("/").rsplit("/", 1)[-1] != parsed.path.rsplit("/", 1)[-1]):
                        raise ValueError("Unexpected Apple identity redirect")
                elif host in {"tv.apple.com", "music.apple.com", "snapshot.apple.com"} and (
                        final.hostname != host or not final.path.startswith("/fr/")):
                    raise ValueError("Unexpected Apple storefront redirect")
                if host == "tv.apple.com" and parsed.path.rsplit("/", 1)[-1] != final.path.rsplit("/", 1)[-1]:
                    raise ValueError("Unexpected Apple product redirect")
                raw = response.read(16 * 1024 * 1024 + 1)
                if len(raw) > 16 * 1024 * 1024:
                    raise ValueError("Response exceeds size bound")
                return raw.decode("utf-8-sig")
        except Exception as exc:
            with self.lock:
                if getattr(exc, "code", None) != 404:
                    self.errors[host] += 1
                if getattr(exc, "code", None) in {429, 503}:
                    self.blocked.add(host)
                    raise StageStop("Remote service throttled: " + host) from exc
            raise

    def playlist(self, ref):
        if not re.fullmatch(r"pl\.[a-zA-Z0-9._-]+", ref):
            raise ValueError("Invalid playlist identifier")
        return self("https://music.apple.com/fr/playlist/" + ref + "?l=en")


def update_articles(best, repairs):
    for pid, payload in repairs.items():
        if not is_retired(pid):
            best[pid] = (best.get(pid, (("recovered", 0), {}))[0], payload)


def discover(proof, output, minutes, restart=False):
    old_status = read(proof / STATUS) if (proof / STATUS).exists() else {}
    if old_status.get("state") in TERMINAL and not restart:
        print("Previous backfill finished; regular publishing continues.")
        return False
    if restart and old_status.get("state") in TERMINAL:
        old_status = {}
    before = load_caches(proof)
    cache = copy.deepcopy(before)
    best = load_articles(proof)
    index = load_index(proof)
    update_articles(best, corroborate_index_identities(best, index))
    pacer = Pacer()
    batch = old_status.get("batch", 0) + 1
    start = time.monotonic()
    overall = start + minutes * 60
    stage_stops = []
    feeds = []
    playlist = {"playlists": cache["playlists"], "articles": cache["articles"]}
    pilot = minutes <= 5

    def stage(name, seconds, fn):
        pacer.deadline = min(overall, time.monotonic() + seconds)
        try:
            fn()
        except StageStop as exc:
            stage_stops.append(name)
            print(name, str(exc), flush=True)
        except Exception as exc:
            stage_stops.append(name)
            print(name, "failed:", repr(exc), flush=True)

    def film():
        for _ in range(1 if pilot else 6):
            if time.monotonic() + 10 >= pacer.deadline:
                raise StageStop("Film stage time budget exhausted")
            prior = len(cache["queries"])
            update_articles(best, enrich_film_graph(best, cache["queries"],
                graph_fetch=pacer, film_fetch=pacer, relationship_fetch=pacer,
                max_ids=12, max_films=22, max_relationship_ids=12))
            update_articles(best, enrich_genre_artist_films(best, cache["queries"],
                index, profile_fetch=pacer, max_profile_ids=16))
            if len(cache["queries"]) == prior:
                break

    def archive():
        update_articles(best, recover_archive(best, queue=cache["artists"],
            playlist_posts=feeds, fetch=pacer, max_lookups=5 if pilot else 20))

    def playlists():
        feeds.extend(fetch_playlist_posts(pacer, max_pages=20))
        update_articles(best, recover_playlist_tracklists(best, feeds, playlist,
            fetch=pacer.playlist, max_lookups=4 if pilot else 24))

    # Each stage has its own time budget so no slow provider starves another.
    total = minutes * 60
    stage("film-subjects", total * .12, lambda: update_articles(best,
        enrich_film_subjects(best, cache["queries"], fetch=pacer, film_fetch=pacer,
                             max_lookups=3 if pilot else 12, max_films=6 if pilot else 24)))
    stage("apple-tv-filmographies", total * .12, lambda: update_articles(best,
        enrich_apple_tv_catalogues(best, cache["queries"], graph_fetch=pacer, film_fetch=pacer,
                                   max_people=3 if pilot else 12, max_movies=6 if pilot else 24,
                                   max_identity_lookups=3 if pilot else 8)))
    stage("music-videos", total * .10, lambda: update_articles(best,
        enrich_direct_music_videos(best, cache["queries"], fetch=pacer,
                                   max_lookups=3 if pilot else 20)))
    stage("films-and-genres", total * .18, film)
    stage("playlists", total * .10, playlists)
    stage("archive", total * .10, archive)
    stage("catalogues", total * .14, lambda: update_articles(best,
        enrich_direct_catalogues(best, cache["queries"], fetch=pacer,
                                 max_lookups=5 if pilot else 30)))
    stage("cross-media", max(0, overall-time.monotonic()), lambda: update_articles(best,
        enrich_cross_media(best, cache["queries"], fetch=pacer,
                           max_lookups=8 if pilot else 90, movies_first=True)))
    delta = make_delta(before, cache)
    changed = sum(map(len, delta.values()))
    meaningful = sum(1 for scope in SCOPES for change in delta[scope].values()
        if {k:v for k,v in (change["old"] or {}).items() if k != "retryAt"} !=
           {k:v for k,v in change["new"].items() if k != "retryAt"} or change["old"] is None)
    quiet = old_status.get("quietBatches", 0) + 1 if not meaningful and not stage_stops and not pacer.errors and not pilot else 0
    state = "FIRST_PASS_COMPLETE" if quiet >= 4 else "BATCH_LIMIT" if batch >= MAX_BATCHES else "RUNNING"
    status = {"schemaVersion": 1, "state": state, "batch": batch,
              "startedAt": old_status.get("startedAt", int(time.time())),
              "updatedAt": int(time.time()), "quietBatches": quiet,
              "articlePayloads": len(best), "indexedArticles": len(index["articles"]),
              "verifiedArtistIds": len({aid for _, p in best.values() for aid in verified_artist_ids(p).values()}),
              "cacheEntries": {s: len(cache[s]) for s in SCOPES},
              "queryTypes": dict(Counter(k.split("|", 1)[0] if k.startswith(
                  ("catalogue|", "musicvideo|", "tvidentity|", "tvperson|", "tvcredit|", "filmgraph|", "artistrelations|", "genreprofile|", "filmcard|", "filmsubject|", "filmsubjectcard|")) else "other"
                   for k in cache["queries"])),
              "changedEntries": changed, "meaningfulChanges": meaningful,
              "requests": dict(pacer.calls), "requestErrors": dict(pacer.errors),
              "interruptedStages": stage_stops}
    write(output, {"schemaVersion": 1, "delta": delta, "status": status})
    print(json.dumps(status), flush=True)
    return True


def publish(proof, delta_path):
    artifact = read(delta_path)
    if artifact["schemaVersion"] != 1:
        raise ValueError("Unexpected delta schema")
    latest = load_caches(proof)
    status = artifact["status"]
    if (proof / STATUS).exists():
        existing = read(proof / STATUS)
        if existing.get("updatedAt", 0) > status["updatedAt"]:
            raise ValueError("Refusing to overwrite newer backfill checkpoint")
    applied, conflicts = apply_delta(latest, artifact["delta"])
    status.update(appliedEntries=applied, concurrentChangesPreserved=conflicts,
                  cacheEntries={s:len(latest[s]) for s in SCOPES})
    if conflicts:
        status["quietBatches"] = 0
        if status["state"] == "FIRST_PASS_COMPLETE":
            status["state"] = "RUNNING"
    write(proof / RECOVERY, {"schemaVersion": 1, "artists": latest["artists"],
          "playlistTracklists": {"playlists": latest["playlists"], "articles": latest["articles"]}})
    write(proof / MEDIA, {"schemaVersion": 1, "queries": latest["queries"]})
    write(proof / STATUS, status)
    print(json.dumps(status), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["discover", "publish"])
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--delta", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=22)
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    if args.mode == "discover":
        discover(args.proof, args.delta, args.minutes, args.restart)
    else:
        publish(args.proof, args.delta)


if __name__ == "__main__":
    main()
