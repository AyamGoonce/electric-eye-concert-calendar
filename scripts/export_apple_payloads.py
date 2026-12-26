#!/usr/bin/env python3

from __future__ import annotations

import base64
import csv
import re
import gzip
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from apple_index_recovery import recover_missing, repair_reviewed_ready, repair_indexed_festivals, recover_archive, normalize, REVIEWED_ARTIST_IDS, enrich_cross_media, affiliate_link, repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS, reviewed_theme_payloads, filter_article_exclusions, fetch_playlist_posts, recover_playlist_tracklists, enrich_film_graph, enrich_genre_music, enrich_direct_catalogues, enrich_genre_artist_films, enrich_film_subjects, enrich_apple_tv_catalogues, enrich_direct_music_videos, corroborate_index_identities, reconcile_editorial_subjects, enrich_repertoire_catalogues, recover_linked_releases, enrich_linked_article_context, annotate_playlist_focus, rank_playlist_focus, filter_structural_genre_fallback

from apple_read_pilot import enrich_read_pilot, enforce_read_tracking, editorial_read_genres
try:
    from .apple_retired_posts import is_retired
except ImportError:
    from apple_retired_posts import is_retired
try:
    from .apple_editorial_themes import enrich_editorial_themes, refresh_theme_labels
except ImportError:
    from apple_editorial_themes import enrich_editorial_themes, refresh_theme_labels

ENDPOINT = (
    "https://script.google.com/macros/s/"
    "AKfycbyxbAkw_Mcl_iXwV_N-JHS2rTf_KBwZlJKsD1RVECUlXR7WNXBt0eUAEIevZOiHXJpcaA"
    "/exec"
)

BATCH_SIZE = 100
MAX_ATTEMPTS = 6
ALLOWED_CATEGORIES = {"LISTEN", "WATCH", "READ"}


OUTPUT_DIR = Path("output/automation")

def fetch_json(params: dict[str, str | int]) -> dict:
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    last_error: Exception | None = None

    for attempt in range(MAX_ATTEMPTS):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "ElectricEyeStaticPayloadExporter/1.0",
                },
            )

            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read()

            text = raw.decode("utf-8", errors="replace").lstrip()

            if not text.startswith("{"):
                raise RuntimeError(
                    "Apps Script returned non-JSON content"
                )

            value = json.loads(text)

            if not isinstance(value, dict):
                raise RuntimeError("Apps Script returned non-object JSON")

            return value

        except Exception as error:
            last_error = error

            if attempt >= MAX_ATTEMPTS - 1:
                break

            time.sleep(min(20, 2 ** (attempt + 1)))

    raise RuntimeError(
        f"Unable to fetch static payload export: {last_error}"
    )


def decode_payload_cell(stored: str) -> dict:
    stored = str(stored or "")

    if stored.startswith("GZIP64:"):
        compressed = base64.b64decode(stored[7:])
        stored = gzip.decompress(compressed).decode("utf-8")

    value = json.loads(stored)

    if not isinstance(value, dict):
        raise ValueError("payload is not an object")

    return value


def sanitize_payload(payload: dict) -> dict:
    allowed_top = (
        "schemaVersion",
        "generationVersion",
        "postId",
        "title",
        "url",
        "storefront",
        "generatedAt",
        "subject",
        "identity",
    )

    result = {
        key: payload[key]
        for key in allowed_top
        if key in payload
    }

    groups = []

    for raw_group in payload.get("categories") or []:
        if not isinstance(raw_group, dict):
            continue

        category = str(raw_group.get("category") or "").upper()

        if category not in ALLOWED_CATEGORIES:
            continue

        items = raw_group.get("items") or []

        if not isinstance(items, list) or not items:
            continue

        groups.append(
            {
                "category": category,
                "items": items,
            }
        )

    result["categories"] = groups
    return result


def generated_sort_key(value: str, row_number: int) -> tuple[str, int]:
    return (str(value or ""), int(row_number or 0))


def load_previous_recoveries(directory: Path, best: dict) -> int:
    """Reuse only prior index-verified recoveries, never arbitrary stale READY rows."""
    count = 0
    for path in directory.glob("apple-payload-*.js"):
        try:
            raw = path.read_text(encoding="utf-8")
            payload = json.JSONDecoder().raw_decode(raw.split("window.__EE_APPLE_STATIC_PAYLOAD__=", 1)[1])[0]
            pid = str(payload.get("postId") or "")
            if not pid.isdigit() or path.name != f"apple-payload-{pid}.js" or pid in best or is_retired(pid):
                continue
            identity = payload.get("identity") or {}
            if identity.get("level") != "INDEX_VERIFIED":
                continue
            ids = {str(v) for v in (identity.get("artistIds") or {}).values() if v}
            if identity.get("artistId"):
                ids.add(str(identity["artistId"]))
            items = [i for g in payload.get("categories", []) if g.get("category") == "LISTEN" for i in g.get("items", [])
                     if i.get("recommendationProvenance") not in {"THEME_LISTEN", "GENRE_LISTEN"}]
            if not ids or (not items and identity.get("source") != "EDITORIAL_APPLE_RELEASE") or any(str(i.get("appleArtistId") or "") not in ids for i in items if i.get("recommendationProvenance")!="ARTICLE_MUSICAL_CONTEXT"):
                continue
            if any(REVIEWED_ARTIST_IDS.get(normalize(i.get("creator"))) not in (None, str(i.get("appleArtistId"))) for i in items):
                continue
            best[pid] = (("retained-index-recovery", 0), payload)
            count += 1
        except (ValueError, KeyError, TypeError, IndexError, OSError):
            continue
    return count


def write_publication_status(path, best, methods, published_at, archive_dir):
    """Public-only inventory; private Apps Script status is joined inside Sheets."""
    articles = {}
    try:
        pointer = (archive_dir / "electric-eye-content-current.js").read_text(encoding="utf-8")
        filename = json.JSONDecoder().raw_decode(pointer.split("Object.freeze(", 1)[1])[0]["data"]
        if not re.fullmatch(r"electric-eye-content\.[0-9a-f]+\.js", filename):
            raise ValueError("Unexpected content index filename")
        source = (archive_dir / filename).read_text(encoding="utf-8")
        index = json.JSONDecoder().raw_decode(source.split("Object.freeze(", 1)[1])[0]
        articles = {str(a["pi"]): a for a in index["articles"] if str(a.get("pi", "")).isdigit()}
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print("Publication report index unavailable:", error, file=sys.stderr)
    def safe(value):
        value = str(value or "")
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Blogger post ID", "Article title", "Article URL", "Published status", "Resolved artists", "Apple artist IDs", "Listen", "Watch", "Read", "Recovery / correction method", "Export timestamp UTC", "Outstanding issues"])
        for pid in sorted(set(articles) | set(best), key=lambda p: (articles.get(p, {}).get("d", ""), p), reverse=True):
            if is_retired(pid):
                continue
            article = articles.get(pid, {})
            payload = best.get(pid, (None, {}))[1]
            subject = payload.get("subject") or {}
            counts = {c: 0 for c in ("LISTEN", "WATCH", "READ")}
            artists, ids = set(), set()
            for group in payload.get("categories", []):
                category = group.get("category")
                if category in counts:
                    counts[category] += len(group.get("items", []))
                for item in group.get("items", []):
                    if category != "READ" and item.get("creator"):
                        artists.add(str(item["creator"]))
                    if item.get("appleArtistId"):
                        ids.add(str(item["appleArtistId"]))
            available = sum(counts.values()) > 0
            writer.writerow(["post-" + pid, safe(article.get("t") or subject.get("title") or payload.get("title")), safe(article.get("u") or payload.get("url")), "PUBLISHED" if available else "NO STATIC RECOMMENDATIONS", safe(" | ".join(sorted(artists))), safe(" | ".join(sorted(ids))), counts["LISTEN"], counts["WATCH"], counts["READ"], methods.get(pid, "Apps Script export" if available else ""), published_at if available else "", "" if available else "No nonempty static payload"])


def main() -> int:
    start_row = 2
    best: dict[str, tuple[tuple[str, int], dict]] = {}
    pages = 0

    while True:
        page = fetch_json(
            {
                "action": "payload-export",
                "startRow": start_row,
                "limit": BATCH_SIZE,
            }
        )

        if page.get("kind") != "APPLE_STATIC_PAYLOAD_EXPORT":
            raise RuntimeError(
                "Production Apps Script does not yet expose payload-export. "
                "Deploy the new Code.gs first."
            )

        pages += 1

        for record in page.get("records") or []:
            try:
                post_id = str(record.get("postId") or "")
                row_number = int(record.get("rowNumber") or 0)
                generated_at = str(record.get("generatedAt") or "")

                if not post_id.isdigit() or is_retired(post_id):
                    continue

                payload = sanitize_payload(
                    decode_payload_cell(
                        str(record.get("payloadCell") or "")
                    )
                )

                if not payload.get("categories"):
                    continue

                key = generated_sort_key(
                    generated_at,
                    row_number,
                )

                prior = best.get(post_id)

                if prior is None or key > prior[0]:
                    best[post_id] = (key, payload)

            except Exception as error:
                print(
                    "Skipping malformed READY row:",
                    record.get("postId"),
                    error,
                    file=sys.stderr,
                )

        if bool(page.get("complete")):
            break

        next_row = int(page.get("nextRow") or 0)

        if next_row <= start_row:
            raise RuntimeError(
                "Static export cursor did not advance."
            )

        start_row = next_row

    # Retain previously recovered, validated public payloads across bounded runs.
    # Fresh Apps Script rows always take precedence.
    original_ids = set(best)
    print(json.dumps({"retainedIndexRecoveries": load_previous_recoveries(Path("archive-site/proof"), best)}))
    methods = {pid: "Retained index recovery" for pid in set(best) - original_ids}

    # Reviewed exclusions apply to both fresh and retained payloads.
    for pid, (rank, payload) in list(best.items()):
        cleaned = filter_article_exclusions(payload)
        if cleaned is None:
            best.pop(pid)
            methods.pop(pid, None)
        elif cleaned is not payload:
            best[pid] = (rank, cleaned)
            methods[pid] = methods.get(pid, "Apps Script export") + " + reviewed exclusion"

    index = {}
    # Corroborate MEDIUM identities before costly recovery and discovery.
    # This combines the exact public editorial artist with existing direct
    # Apple catalogue records, preserving the original recommendation rows.
    try:
        archive_dir = Path("archive-site/proof")
        pointer = (archive_dir / "electric-eye-content-current.js").read_text(encoding="utf-8")
        filename = json.JSONDecoder().raw_decode(pointer.split("Object.freeze(", 1)[1])[0]["data"]
        if not re.fullmatch(r"electric-eye-content\.[0-9a-f]+\.js", filename):
            raise ValueError("Unexpected content index filename")
        source = (archive_dir / filename).read_text(encoding="utf-8")
        index = json.JSONDecoder().raw_decode(source.split("Object.freeze(", 1)[1])[0]
        if not isinstance(index.get("artists"), dict) or not isinstance(index.get("articles"), list):
            raise ValueError("Unexpected content index format")
        identity_repairs = corroborate_index_identities(best, index)
        for pid, payload in identity_repairs.items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + corroborated artist identity"
        print(json.dumps({"corroboratedArtistIdentities": len(identity_repairs)}))
    except Exception as error:
        print("Index identity corroboration unavailable:", error, file=sys.stderr)

    # The independent public artist index can recover a verified named artist
    # when the Apps Script resolver produced an EMPTY or unverified READY
    # row. Existing verified artist and playlist payloads are preserved.
    try:
        recovered = recover_missing(best)
        for post_id, payload in recovered.items():
            methods[post_id] = "Verified title and artist label repair" if post_id in best else "Recent index recovery"
            best[post_id] = (("index-recovered", 0), payload)
        print(json.dumps({"indexRecovered": len(recovered), "postIds": sorted(recovered)}))
    except Exception as error:
        # Never destroy the healthy READY payload export if the secondary
        # index, Blogger feed, or Apple lookup is temporarily unavailable.
        print("Index recovery unavailable:", error, file=sys.stderr)

    repairs = repair_reviewed_ready(best)
    for post_id, payload in repairs.items():
        best[post_id] = (best[post_id][0], payload)
        methods[post_id] = "Reviewed artist identity"
    print(json.dumps({"reviewedIdentityRepairs": sorted(repairs)}))

    festival_repairs = repair_indexed_festivals(best)
    for post_id, payload in festival_repairs.items():
        best[post_id] = (best.get(post_id, (("index-repaired", 0), {}))[0], payload)
        methods[post_id] = "Reviewed multi-artist recovery"
    print(json.dumps({"indexedFestivalRepairs": sorted(festival_repairs)}))

    queue_path = Path("archive-site/proof/apple-recovery-queue.json")
    queue = {}
    playlist_state = {}
    if queue_path.exists():
        try:
            state = json.loads(queue_path.read_text(encoding="utf-8"))
            if state.get("schemaVersion") == 1 and isinstance(state.get("artists"), dict):
                queue = {k: v for k, v in state["artists"].items() if isinstance(v, dict) and isinstance(v.get("retryAt"), int)}
                raw_playlist_state = state.get("playlistTracklists") or {}
                if (isinstance(raw_playlist_state, dict)
                        and isinstance(raw_playlist_state.get("playlists", {}), dict)
                        and isinstance(raw_playlist_state.get("articles", {}), dict)):
                    playlist_state = raw_playlist_state
        except (OSError, ValueError, TypeError, AttributeError) as error:
            print("Recovery queue unreadable:", error, file=sys.stderr)
    # Discover playlist articles once, sharing the feed between the
    # tracklist-based recovery and the older text/index fallback.
    playlist_posts = []
    try:
        playlist_posts.extend(fetch_playlist_posts())
    except Exception as error:
        print("Playlist feed incomplete:", error, file=sys.stderr)
    try:
        for pid, payload in recover_playlist_tracklists(best, playlist_posts, playlist_state).items():
            best[pid] = (best.get(pid, (("playlist-tracklist", 0), {}))[0], payload)
            methods[pid] = "Verified public Apple playlist tracklist"
    except Exception as error:
        print("Playlist tracklist recovery unavailable:", error, file=sys.stderr)
    try:
        archive_repairs = recover_archive(best, queue=queue, playlist_posts=playlist_posts)
        for post_id, payload in archive_repairs.items():
            best[post_id] = (best.get(post_id, (("archive-recovered", 0), {}))[0], payload)
            methods[post_id] = "Archive / playlist recovery"
        print(json.dumps({"archiveRecovered": sorted(archive_repairs)}))
    except Exception as error:
        print("Archive recovery unavailable:", error, file=sys.stderr)

    # Reviewed corrections supersede even a stale READY Apps Script row. Read
    # the previous published payload independently so retryable lookup errors
    # do not cause a verified correction to disappear again.
    previous_reviewed = {}
    for pid in REVIEWED_ARTICLE_REPAIRS:
        try:
            raw = (Path("archive-site/proof") / f"apple-payload-{pid}.js").read_text(encoding="utf-8")
            previous_reviewed[pid] = json.JSONDecoder().raw_decode(raw.split("window.__EE_APPLE_STATIC_PAYLOAD__=", 1)[1])[0]
        except (OSError, ValueError, IndexError):
            pass
    for pid, payload in repair_reviewed_articles(best, previous=previous_reviewed).items():
        if payload is None:
            best.pop(pid, None)
            methods.pop(pid, None)
        else:
            best[pid] = (("reviewed-article", 0), payload)
            methods[pid] = "Reviewed article identity / repertoire"

    media_path = Path("archive-site/proof/apple-cross-media-queue.json")
    media_state = {}
    if media_path.exists():
        try:
            media_state = json.loads(media_path.read_text(encoding="utf-8")).get("queries", {})
            if not isinstance(media_state, dict):
                media_state = {}
        except (OSError, ValueError, AttributeError):
            print("Cross-media state unreadable", file=sys.stderr)
    try:
        for pid, payload in recover_linked_releases(best, media_state).items():
            best[pid] = (best.get(pid, (("editorial-release", 0), {}))[0], payload)
            methods[pid] = "Verified editorial Apple Music release"
    except Exception as error:
        print("Editorial release recovery unavailable:", error, file=sys.stderr)
    try:
        for pid, payload in reconcile_editorial_subjects(best, index, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + reconciled editorial subject"
    except Exception as error:
        print("Editorial subject reconciliation unavailable:", error, file=sys.stderr)
    for pid, payload in annotate_playlist_focus(best, playlist_posts, media_state).items():
        best[pid] = (best[pid][0], payload)
        methods[pid] = methods.get(pid, "Apps Script export") + " + explicit playlist editorial subject"
    try:
        for pid, payload in enrich_direct_catalogues(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + direct catalogue"
    except Exception as error:
        print("Direct catalogue enrichment unavailable:", error, file=sys.stderr)
    try:
        for pid, payload in enrich_cross_media(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + cross-media"
    except Exception as error:
        print("Cross-media enrichment unavailable:", error, file=sys.stderr)

    # Reviewed theme items receive top placement, not exclusive ownership.
    for pid, payload in reviewed_theme_payloads(best, media_state).items():
        best[pid] = (best.get(pid, (("reviewed-theme", 0), {}))[0], payload)
        methods[pid] = methods.get(pid, "Apps Script export") + " + reviewed editorial theme"

    # Genre context is supplemental, and artist film credits are independent
    # of the source of the music recommendations.
    for pid, payload in enrich_genre_music(best).items():
        best[pid] = (best[pid][0], payload)
        methods[pid] = methods.get(pid, "Apps Script export") + " + genre context"
    try:
        for pid, payload in enrich_film_graph(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + verified film relationships"
    except Exception as error:
        print("Film relationship enrichment unavailable:", error, file=sys.stderr)

    try:
        for pid, payload in enrich_film_subjects(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + verified dramatized film subjects"
    except Exception as error:
        print("Film subject enrichment unavailable:", error, file=sys.stderr)

    try:
        for pid, payload in enrich_apple_tv_catalogues(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + Apple TV verified filmography"
    except Exception as error:
        print("Apple TV filmography enrichment unavailable:", error, file=sys.stderr)

    # Transfer verified musical films across exact editorial genres. Use
    # the freshly checked-out content index; fail closed if it is unavailable.
    try:
        archive_dir = Path("archive-site/proof")
        pointer = (archive_dir / "electric-eye-content-current.js").read_text(encoding="utf-8")
        filename = json.JSONDecoder().raw_decode(pointer.split("Object.freeze(", 1)[1])[0]["data"]
        if not re.fullmatch(r"electric-eye-content\.[0-9a-f]+\.js", filename):
            raise ValueError("Unexpected content index filename")
        source = (archive_dir / filename).read_text(encoding="utf-8")
        index = json.JSONDecoder().raw_decode(source.split("Object.freeze(", 1)[1])[0]
        if not isinstance(index.get("artists"), dict) or not isinstance(index.get("articles"), list):
            raise ValueError("Unexpected content index format")
        for pid, payload in enrich_genre_artist_films(best, media_state, index).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + verified genre artist films"
    except Exception as error:
        print("Genre artist film enrichment unavailable:", error, file=sys.stderr)

    # Final WATCH priority: artist-centred films, verified own music videos,
    # then looser associations. Discover missing videos independently.
    try:
        for pid, payload in enrich_direct_music_videos(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + verified artist music videos"
    except Exception as error:
        print("Direct music-video enrichment unavailable:", error, file=sys.stderr)

    # Explicit repertoire relationships outrank genre fallback and retain separate IDs.
    for pid, payload in enrich_repertoire_catalogues(best, media_state).items():
        best[pid] = (best[pid][0], payload)
        methods[pid] = methods.get(pid, "Apps Script export") + " + verified repertoire catalogue"

    for pid, payload in enrich_linked_article_context(best, index).items():
        best[pid] = (best[pid][0], payload)

    # Reviewed exclusions apply to both fresh and retained payloads.
    for pid, (rank, payload) in list(best.items()):
        cleaned = filter_article_exclusions(payload)
        if cleaned is None:
            best.pop(pid)
            methods.pop(pid, None)
        elif cleaned is not payload:
            best[pid] = (rank, cleaned)
            methods[pid] = methods.get(pid, "Apps Script export") + " + reviewed exclusion"

    # Explicit archive genre labels enrich READ without changing music/film
    # genre inference. Persist the evidence for independent regional discovery.
    read_labels = {str(a.get("pi")): editorial_read_genres(a.get("l", []))
                   for a in index.get("articles", [])} if isinstance(index, dict) else {}
    for pid, (rank, payload) in list(best.items()):
        if read_labels.get(pid):
            best[pid] = (rank, dict(payload, subject=dict(payload.get("subject") or {}, readGenres=read_labels[pid])))
    # Shared, bounded site-wide READ catalogue discovery; tracking gate remains.
    try:
        for pid, payload in enrich_read_pilot(best, media_state).items():
            best[pid] = (best[pid][0], payload)
            methods[pid] = methods.get(pid, "Apps Script export") + " + Apple Books catalogue"
    except Exception as error:
        print("READ catalogue temporarily unavailable:", error, file=sys.stderr)
    for pid, (rank, payload) in list(best.items()):
        cleaned = enforce_read_tracking(payload)
        if cleaned is not payload:
            if not cleaned.get("categories") and (cleaned.get("identity") or {}).get("source")!="EDITORIAL_APPLE_RELEASE":
                best.pop(pid)
                methods.pop(pid, None)
            else:
                best[pid] = (rank, cleaned)

    # The opt-in thematic channel is strictly supplemental, after artist discovery.
    refresh_theme_labels(index, media_state)
    for pid, payload in enrich_editorial_themes(best, index, media_state).items():
        best[pid] = (best.get(pid, (("editorial-theme", 0), {}))[0], payload)
        methods[pid] = methods.get(pid, "Apps Script export") + " + editorial theme"

    for pid, (rank, payload) in list(best.items()):
        best[pid] = (rank, rank_playlist_focus(payload))

    # Reassert exclusive reviewed themes after all supplemental discovery.
    for pid, payload in reviewed_theme_payloads(best, media_state, exclusive_only=True).items():
        best[pid] = (best.get(pid, (("reviewed-theme", 0), {}))[0], payload)
        methods[pid] = "Exclusive reviewed editorial theme"
    for pid, (rank, payload) in list(best.items()):
        cleaned = filter_structural_genre_fallback(payload)
        if cleaned is not payload:
            if cleaned.get("categories"):
                best[pid] = (rank, cleaned)
            else:
                best.pop(pid)
                methods.pop(pid, None)

    # Final gate also covers recovery from stale article indexes and label feeds.
    for pid in list(best):
        if is_retired(pid):
            best.pop(pid)
            methods.pop(pid, None)

    # Audit all outgoing Apple music and movie links, including recovered ones.
    for _, payload in best.values():
        for group in payload.get("categories", []):
            for item in group.get("items", []):
                if group.get("category") in {"LISTEN", "WATCH"}:
                    tracked = affiliate_link(item.get("url") or item.get("canonicalAppleUrl"), group["category"])
                    if tracked:
                        item["url"] = tracked

    output_dir = OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = output_dir / ".apple-payloads.tmp"

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    temp_dir.mkdir(parents=True, exist_ok=True)

    for post_id, (_, payload) in sorted(best.items()):
        body = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        javascript = (
            "window.__EE_APPLE_STATIC_PAYLOAD__="
            + body
            + ";"
            + "if(window.__eeAppleStaticReceive)"
            + "window.__eeAppleStaticReceive("
            + "window.__EE_APPLE_STATIC_PAYLOAD__"
            + ");\n"
        )

        (temp_dir / f"apple-payload-{post_id}.js").write_text(
            javascript,
            encoding="utf-8",
        )

    manifest = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "payloadCount": len(best),
        "sourcePages": pages,
    }

    (temp_dir / "apple-payload-manifest.json").write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )

    (temp_dir / "apple-recovery-queue.json").write_text(
        json.dumps({"schemaVersion": 1, "artists": queue, "playlistTracklists": playlist_state}, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    (temp_dir / "apple-cross-media-queue.json").write_text(
        json.dumps({"schemaVersion": 1, "queries": media_state}, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    write_publication_status(temp_dir / "apple-publication-status.csv", best, methods, manifest["generatedAt"], Path("archive-site/proof"))

    for stale in output_dir.glob("apple-payload-*.js"):
        stale.unlink()

    manifest_path = output_dir / "apple-payload-manifest.json"

    if manifest_path.exists():
        manifest_path.unlink()

    for generated in temp_dir.iterdir():
        generated.replace(output_dir / generated.name)

    shutil.rmtree(temp_dir)

    print(
        json.dumps(
            {
                "status": "OK",
                "payloads": len(best),
                "pages": pages,
                "output": str(output_dir),
            },
            separators=(",", ":"),
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
