"""Bounded additive pre-publication discovery for fresh concert bills.

Only factual, explicit programme genres and identity-anchored CC0 Wikidata
claims qualify. No name-only provider match, guesses from prose, or network
dependency for publication. The last-known-good reviewed bill/artist mappings,
source evidence and prior-publication genres always precede this pass.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from concert_calendar.artist_identity_catalog import artist_candidate
from concert_calendar.deduplication import normalize_artist_component
from concert_calendar.genre_editorial import ROOT_TO_PUBLIC, _safe_standalone_name
from concert_calendar.genres import (
    EXACT_RAW_MAPPINGS, PUBLIC_GENRES, canonicalize_genre_term,
    genre_coverage_breakdowns, genre_lookup_artist_identity, genre_parent_chain,
    load_reviewed_mappings, mapping_for_artist, normalize_raw,
)
from concert_calendar.genre_reviewed_bills import load_reviewed_bills
from concert_calendar.genre_core_crosswalk import PATH as CORE_PATH, core_plans
from concert_calendar.genre_programme_tags import structured_programme_genres
from scripts.artist_external_links import (
    API, MBID, QID, claim_values, entity_names, safe_url, validate_registry,
)
from scripts.artist_wikidata_exact_ids import anchors_for

CACHE_PATH = Path("output/automatic-concert-genre-cache.json")
REGISTRY = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/artist-links-public/artist-links.json"
ALBUM_OWNED = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-album-releases/main/data/owned_artist_genres.json"
POLICY = 1
METHOD_ARTIST = "automatic_verified_bill"
METHOD_PROGRAMME = "automatic_official_programme"
LICENSE = "Wikidata CC0"
GENRE_SOURCES = {"artist_label", "official_artist", "official_artist_booking",
                 "official_venue_artist_bio", "artist_booking_profile", "independent_artist_or_label"}
MUSIC_TYPES = {"Q215380", "Q2088357", "Q5741069"}
# Conservative explicit musical occupations for a human; reject generic
# people with a P136 claim unrelated to a performance.
MUSIC_OCCUPATIONS = {"Q177220", "Q639669", "Q488205", "Q753110", "Q183945",
                     "Q386854", "Q2252262", "Q15981151", "Q36834", "Q855091",
                     "Q1415090", "Q158852", "Q584301", "Q12800682", "Q130857"}
LANGS = "en|fr|de|es|it|pt|nl"
UA = "ElectricEyeConcertGenre/1.0 (https://www.electriceyerock.com)"
SUP_HOSTS = {"supersonic-club.fr", "www.supersonic-club.fr"}
SUP_VENUES = {"supersonic", "supersonic club", "supersonic records"}
NM_HOSTS = {"newmorning.com", "www.newmorning.com"}


def name_key(value):
    """Case/space only: accents and punctuation remain meaningful."""
    return " ".join((value or "").casefold().split())


def distinct_name(value):
    key = name_key(value)
    return (artist_candidate(value) and _safe_standalone_name(value)
            and len(key) >= 6 and len(key.split()) >= 2
            and not re.search(r"[:|()]|\s-\s|\b(?:tribute|hommage|tour|festival|in paris|guest|jam session)\b", key))


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def exact_genre(value):
    """Map a structured label, not a token searched inside free prose."""
    if not isinstance(value, str) or not value.strip() or len(value) > 90:
        return None
    raw = normalize_raw(value)
    exact = {normalize_raw(label): label for label in PUBLIC_GENRES}
    if raw in exact:
        return exact[raw]
    # Source-specific, explicitly observed labels (not substring rules).
    source_labels = {
        "grunge rock": "Rock / Indie / Punk", "alt-rock": "Rock / Indie / Punk",
        "alt rock": "Rock / Indie / Punk", "heavy blues": "Jazz / Blues",
        "rap / hip-hop": "Hip-hop / Rap",
        "garage rock": "Rock / Indie / Punk",
    }
    if raw in source_labels:
        return source_labels[raw]
    if raw in EXACT_RAW_MAPPINGS:
        return EXACT_RAW_MAPPINGS[raw]
    term = canonicalize_genre_term(raw)
    if not term:
        return None
    chain = genre_parent_chain(term)
    return ROOT_TO_PUBLIC.get(chain[-1]) if chain else None


def _genres(values):
    if (not isinstance(values, list) or not values
            or any(not isinstance(v, str) or v not in PUBLIC_GENRES for v in values)
            or len(set(values)) != len(values)):
        return None
    return values


def _bill(event):
    """Return all actual billing roles, or None for ambiguous programmes."""
    if (event.genre_public or event.genres_public or event.genre
            or event.genre_evidence or event.festival_name or event.series_name):
        return None
    names = [event.headliner, *(event.co_headliners or []), *(event.openers or [])]
    if not names or any(not artist_candidate(n) for n in names):
        return None
    keys = [name_key(n) for n in names]
    if len(set(keys)) != len(keys):
        return None
    # Explicit separate performers, when present, must agree exactly with
    # resolved public billing. Never split a flat string to create identities.
    if event.performers:
        if set(map(name_key, event.performers)) != set(keys):
            return None
    if event.event_title:
        title = name_key(event.event_title)
        if title not in {keys[0], " + ".join(keys)}:
            return None
    # Artist mapping may cover an ampersand in a verified band name, but no
    # automatic lookup for a still-opaque bill or an unrecognized collaboration.
    if any(not _safe_standalone_name(n) for n in names):
        return None
    return names


def _artist_source_url(url):
    """Only independently reviewed artist/label/booking evidence, not events."""
    try:
        p = urlsplit(url)
        host = p.hostname or ""
        if p.scheme != "https" or not host:
            return False
        if host in {"music.apple.com", "itunes.apple.com", "podcasts.apple.com", "shotgun.live", "dice.fm"}:
            return False
        if re.search(r"/(?:events?|agenda|shows?|spectacles?|concerts?|evenements?|billetterie|programmes?)(?:/|$)",
                     p.path, re.I):
            return False
        return True
    except ValueError:
        return False


def reviewed_artist_seeds(records):
    """Promote explicitly artist-scoped facts, never programme classifications.

    Independently reviewed artist facts are reusable for exact distinctive
    identities. Multi-bucket evidence additionally needs two independent
    artist/label domains or a paired verified CC0 artist+master. A repeated
    standalone event classification qualifies only when at least two separate
    performances from different official source domains agree.
    """
    all_proposals = defaultdict(list)
    candidate = defaultdict(list)
    event_facts = defaultdict(list)
    for entry, artists in records.values():
        for a in artists.values():
            if a.get("scope", "artist") != "artist":
                continue
            key = name_key(a["artist"])
            all_proposals[key].append(tuple(sorted(a["genres"])))
            if not distinct_name(a["artist"]):
                continue
            ev = a["evidence"]
            primary = []
            for proof in ev:
                if proof["type"] not in GENRE_SOURCES or not _artist_source_url(proof["url"]):
                    continue
                fact = proof.get("fact", "")
                path = urlsplit(proof["url"]).path.casefold()
                release_path = bool(re.search(r"/(?:albums?|tracks?|releases?|singles?)(?:/|$)", path))
                release_only = bool(re.search(r"\b(?:album|release|track) (?:tags?|metadata|genre)\b", fact, re.I))
                artist_description = bool(re.search(
                    r"\b(?:artist|band|duo|trio|project|group|act|singer|songwriter|"
                    r"musician|lutenist|vocalist|drummer|guitarist|composer)\b", fact, re.I))
                if release_only or (release_path and not artist_description):
                    continue
                primary.append(proof)
            discogs_artist = [e for e in ev if e["type"].startswith("discogs_cc0_artist_")]
            discogs_master = [e for e in ev if e["type"].startswith("discogs_cc0_master_")]
            paired = discogs_artist + discogs_master if discogs_artist and discogs_master else []
            evidence = primary + paired
            domains = {urlsplit(e["url"]).hostname for e in primary}
            direct_primary = any(not re.search(r"/(?:albums?|tracks?|releases?|singles?)(?:/|$)",
                                                urlsplit(e["url"]).path, re.I)
                                 or re.search(r"\b(?:band|duo|trio|project|group|act|singer|songwriter|"
                                              r"musician|lutenist|vocalist|drummer|composer)\b", e["fact"], re.I)
                                 for e in primary)
            if evidence and (len(a["genres"]) == 1 or paired or len(domains) >= 2 or direct_primary):
                source = tuple(sorted({e["url"] for e in evidence}))
                candidate[key].append((tuple(a["genres"]), source))
            # Event-specific source evidence is weaker; only independent
            # standalone, separate performances with the same single bucket.
            bill = entry.get("bill", {})
            url = entry.get("event_source", "")
            if (len(a["genres"]) == 1 and len(artists) == 1 and bill.get("d")
                    and bill.get("v") and not bill.get("f") and not bill.get("sn")
                    and name_key(bill.get("h")) == key
                    and name_key(bill.get("et") or bill["h"]) == key
                    and any(e["type"] in {"official_event", "official_venue_billing",
                                          "official_event_or_promoter"}
                            for e in ev) and urlsplit(url).scheme == "https"):
                event_facts[key].append((a["genres"][0], url, bill["d"], bill["v"]))
    out = {}
    for key, items in candidate.items():
        # Reject any disagreeing event evidence; different artist-source URLs
        # without an overlapping identity anchor may be homonyms.
        if len(set(all_proposals[key])) != 1 or len({tuple(sorted(v[0])) for v in items}) != 1:
            continue
        shared = set(items[0][1])
        for _, urls in items[1:]:
            shared.intersection_update(urls)
        if not shared:
            continue
        out[key] = {"genres": list(items[0][0]), "source": "Reviewed artist evidence " +
                    " ".join(sorted(shared)), "kind": "reviewed_artist"}
    for key, items in event_facts.items():
        if (key in out or len(set(all_proposals[key])) != 1
                or len({v[0] for v in items}) != 1
                or len({(v[2], v[3]) for v in items}) < 2
                or len({urlsplit(v[1]).hostname.removeprefix("www.") for v in items
                        if urlsplit(v[1]).hostname}) < 2):
            continue
        out[key] = {"genres": [items[0][0]], "source": "Independent reviewed performances " +
                    " ".join(sorted({v[1] for v in items})[:4]), "kind": "reviewed_artist"}
    return out


def _source_artist_consensus(events):
    """Current independently tagged standalone performances may seed full bills."""
    votes = defaultdict(list)
    for e in events:
        key = name_key(e.headliner)
        if (not distinct_name(e.headliner) or not e.genre_public
                or e.genre_method not in {"source_explicit", "source_mapping"}
                or e.co_headliners or e.openers or e.festival_name or e.series_name
                or name_key(e.event_title or e.headliner) != key
                or (e.performers and set(map(name_key, e.performers)) != {key})
                or len(e.genres_public or [e.genre_public]) != 1):
            continue
        evidence = e.genre_evidence or []
        if not evidence or any(
            x.get("classification") == "official_multi_select_taxonomy"
            or exact_genre(x.get("raw")) != e.genre_public
            for x in evidence
        ):
            continue
        sources = {x.get("source") for x in evidence if x.get("source")
                   and x.get("source") not in {"DICE", "unknown", "Manual submissions"}}
        if sources:
            votes[key].append((e.genre_public, (e.date[:10], e.venue), sources))
    accepted, conflicts = {}, set()
    for key, rows in votes.items():
        if len({r[0] for r in rows}) != 1:
            conflicts.add(key)
            continue
        sources = set().union(*(r[2] for r in rows))
        if len(sources) >= 2 and len({r[1] for r in rows}) >= 2:
            accepted[key] = {"genres": [rows[0][0]],
                             "source": "Independent explicit source genres: " + ", ".join(sorted(sources)),
                             "kind": "source_consensus"}
    return accepted, conflicts


def _read_cache(path):
    try:
        if path.stat().st_size > 15_000_000:
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw["entries"] if raw.get("version") == POLICY and isinstance(raw.get("entries"), dict) else {}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def _save_cache(path, entries):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Keep a rolling bounded cache; no source-page HTML, descriptions or
        # artist catalogue content is persisted.
        ordered = sorted(entries.items(), key=lambda item: (
            item[1].get("checked", 0) if isinstance(item[1], dict) and
            type(item[1].get("checked")) in (float, int) else 0), reverse=True)[:5000]
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"version": POLICY, "entries": dict(ordered)},
                                        ensure_ascii=False, sort_keys=True), encoding="utf-8")
        temporary.replace(path)
    except (OSError, ValueError, TypeError):
        pass


class Deferred(Exception):
    """Unavailable provider, exhausted budget or transient response."""


class Client:
    """Short timeouts, one retry for transport/5xx, rate pacing, hard request cap."""
    def __init__(self, *, budget=30, seconds=75, session=None):
        self.budget = budget
        self.end = time.monotonic() + seconds
        self.count = 0
        self.last = {}
        self.blocked = set()
        self.session = session or requests.Session()

    def get(self, url, *, params=None, limit=2_000_000, kind="json", max_attempts=2):
        host = urlsplit(url).hostname
        if host in self.blocked:
            raise Deferred("provider_backoff")
        interval = 2 if host in SUP_HOSTS | NM_HOSTS else 1.2
        for attempt in range(min(2,max_attempts)):
            wait = max(0, interval - (time.monotonic() - self.last.get(host, -1e9)))
            if self.count >= self.budget or time.monotonic() + wait + 1 >= self.end:
                raise Deferred("request_budget")
            time.sleep(wait)
            self.last[host] = time.monotonic()
            self.count += 1
            try:
                with self.session.get(url, params=params,
                                      timeout=min(6, max(1, self.end - time.monotonic())),
                                      stream=True, allow_redirects=False,
                                      headers={"User-Agent": UA, "Accept": (
                                          "application/json" if kind == "json" else "text/html")}) as r:
                    # Do not retry a rate-limit response in this run.
                    if r.status_code == 429:
                        self.blocked.add(host)
                        raise Deferred("throttled")
                    if r.status_code in {404, 410}:
                        return None
                    if r.status_code != 200:
                        if r.status_code >= 500 and attempt+1 < max_attempts and not r.headers.get("Retry-After"):
                            continue
                        self.blocked.add(host)
                        raise Deferred("http_" + str(r.status_code))
                    chunks = bytearray()
                    for chunk in r.iter_content(chunk_size=65536):
                        chunks.extend(chunk)
                        if len(chunks) > limit or time.monotonic() > self.end:
                            raise Deferred("response_budget")
                    return (json.loads(chunks) if kind == "json"
                            else bytes(chunks).decode("utf-8", "replace"))
            except (requests.RequestException, ValueError, UnicodeError) as exc:
                if attempt+1 >= max_attempts:
                    self.blocked.add(host)
                    raise Deferred(type(exc).__name__) from exc
        raise Deferred("unavailable")

    def wikidata(self, **params):
        payload = self.get(API, params={**params, "format": "json",
                                        "formatversion": 2, "maxlag": 5})
        if not isinstance(payload, dict) or "error" in payload:
            self.blocked.add(urlsplit(API).hostname)
            raise Deferred("wikidata_response")
        return payload


def _cached(cache, key, fetch, diagnostics, *, valid, now, positive_days=30, negative_days=3):
    previous = cache.get(key)
    if isinstance(previous, dict) and type(previous.get("checked")) in (int, float):
        value = previous.get("value")
        age = now - previous["checked"]
        ttl = (positive_days if value else negative_days) * 86400
        if 0 <= age < ttl and (value is None or valid(value)):
            diagnostics["cache_hits"] += 1
            return value
    try:
        value = fetch()
    except (Deferred, OSError, ValueError, TypeError, KeyError, AttributeError):
        diagnostics["provider_deferred"] += 1
        # A previously validated positive tied to the identical source
        # fingerprint survives a transient outage, but never indefinitely.
        if (isinstance(previous, dict) and type(previous.get("checked")) in (int, float)
                and 0 <= now - previous["checked"] < 90 * 86400
                and previous.get("value") and valid(previous["value"])):
            diagnostics["stale_positive_hits"] += 1
            return previous["value"]
        return None
    if value is not None and not valid(value):
        diagnostics["invalid_provider_evidence"] += 1
        return None
    cache[key] = {"checked": now, "value": value}
    return value


def _qid_values(entity, prop):
    out = set()
    rows = [c for c in entity.get("claims", {}).get(prop, [])
            if c.get("rank") != "deprecated" and not c.get("qualifiers", {}).get("P582")]
    preferred = [c for c in rows if c.get("rank") == "preferred"]
    for row in preferred or rows:
        v = row.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if isinstance(v, dict) and QID.fullmatch(str(v.get("id", ""))):
            out.add(v["id"])
    return out


def _valid_artist(entity, name, anchors):
    if not name_key(name) in entity_names(entity):
        return False
    types = _qid_values(entity, "P31")
    if not (types & MUSIC_TYPES or ("Q5" in types and
                                  _qid_values(entity, "P106") & MUSIC_OCCUPATIONS)):
        return False
    observed = {
        "musicbrainz": set(claim_values(entity, "P434")),
        "apple": set(claim_values(entity, "P2850")),
        "website": {u.rstrip("/") for v in claim_values(entity, "P856")
                    if (u := safe_url("website", v))},
    }
    hits = 0
    for kind, value in anchors.items():
        if kind == "website":
            value = value.rstrip("/")
        # Explicit incompatible active identifiers are conflicts, not votes.
        if observed[kind] and observed[kind] != {value}:
            return False
        hits += value in observed[kind]
    return hits > 0


def _anchor_plan(content_index, registry):
    """Only direct indexed identities and independent typed registry anchors."""
    if not isinstance(registry, dict) or registry.get("schemaVersion") != 1:
        return {}
    try:
        artists = validate_registry(registry)["artists"]
    except (ValueError, TypeError, KeyError, AttributeError):
        return {}
    index = (content_index or {}).get("artists") or {}
    by_key = defaultdict(list)
    owner = defaultdict(set)
    anchors_by_slug = {}
    for slug, record in artists.items():
        if not isinstance(record, dict):
            continue
        try:
            anchors = anchors_for(record)
            web = record.get("links", {}).get("website", {})
            site = safe_url("website", web.get("url"))
            if (site and web.get("confidence") in {"verified", "corroborated"}
                    and web.get("source") not in {None, "Wikidata"}):
                anchors["website"] = site.rstrip("/")
            qid = record.get("wikidata")
            if QID.fullmatch(str(qid)):
                owner["qid", qid].add(slug)
            for k, v in anchors.items():
                owner[k, v].add(slug)
            anchors_by_slug[slug] = anchors
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    for slug, entry in index.items():
        if not isinstance(entry, dict):
            continue
        identity = entry.get("identity") or {}
        name = entry.get("n") or ""
        by_key[name_key(name)].append(slug)
        # Alias collisions block automatic name-based links, even if a
        # canonical artist with that spelling exists.
        for alias in entry.get("al") or []:
            if name_key(alias) != name_key(name):
                by_key[name_key(alias)].append(slug)
    result = {}
    for slug, entry in index.items():
        if not isinstance(entry, dict):
            continue
        identity = entry.get("identity") or {}
        name = entry.get("n") or ""
        key = name_key(name)
        record = artists.get(slug)
        if (not distinct_name(name) or not isinstance(record, dict)
                or name_key(record.get("name")) != key or set(by_key[key]) != {slug}
                or identity.get("ambiguityClass", "distinctive") != "distinctive"
                or identity.get("hideFromArtistIndex") or not entry.get("da")
                or record.get("musicbrainzConflicts")):
            continue
        anchors = anchors_by_slug.get(slug, {})
        if not anchors or any(owner[k, v] != {slug} for k, v in anchors.items()):
            continue
        qid = record.get("wikidata") if QID.fullmatch(str(record.get("wikidata"))) else None
        if qid and owner["qid", qid] != {slug}:
            continue
        # Prefer reviewed QID. Otherwise a structured name search must be
        # corroborated by the same independently validated typed anchor.
        result[key] = {"name": name, "anchors": anchors, "qid": qid}
    return result


def _owned_album_artists(payload):
    """Reuse only the other Electric Eye calendar's reviewed artist MBIDs.

    The releases section is deliberately ignored, even when a release's row
    documents an artist fallback. Release-scoped facts cannot classify a new
    concert, and this reader never uses test-publication or private state.
    """
    if (not isinstance(payload, dict) or payload.get("schema_version") != 1
            or not isinstance(payload.get("artists"), dict)):
        raise Deferred("album_artist_schema")
    artists={}
    for mbid,r in payload["artists"].items():
        if (not MBID.fullmatch(str(mbid)) or not isinstance(r,dict)
                or r.get("scope") != "artist"
                or r.get("confidence") not in {"confirmed","strongly_supported"}
                or not isinstance(r.get("name"),str) or not r["name"]
                or not r.get("identity_evidence") or not r.get("reviewed_at")
                or not isinstance(r.get("labels"),list) or not r["labels"]):
            continue
        try:
            url=urlsplit(r.get("source_url",""))
            if (url.scheme!="https" or not url.hostname or url.username or url.password):
                continue
            datetime.strptime(r["reviewed_at"],"%Y-%m-%d")
        except (ValueError,TypeError):
            continue
        labels=[exact_genre(label) for label in r["labels"]]
        if not all(labels):
            continue
        artists[mbid]={"name":r["name"],"genres":list(dict.fromkeys(labels)),
                       "source_url":r["source_url"],"reviewed_at":r["reviewed_at"]}
    return {"artists":artists}


def _valid_album_artist_cache(value):
    if not isinstance(value,dict) or not isinstance(value.get("artists"),dict):
        return False
    for mbid,r in value["artists"].items():
        if (not MBID.fullmatch(str(mbid)) or not isinstance(r,dict)
                or not isinstance(r.get("name"),str) or not r["name"]
                or not _genres(r.get("genres")) or not r.get("reviewed_at")):
            return False
        try:
            u=urlsplit(r.get("source_url",""))
            if u.scheme!="https" or not u.hostname or u.username or u.password:
                return False
            datetime.strptime(r["reviewed_at"],"%Y-%m-%d")
        except (TypeError,ValueError):
            return False
    return True


def _album_artist_record(plan, owned):
    mbid=plan["anchors"].get("musicbrainz")
    row=(owned or {}).get("artists",{}).get(mbid)
    if not row or name_key(row["name"]) != name_key(plan["name"]):
        return None
    return {"genres":row["genres"],"kind":"owner_reviewed_album_artist",
            "source":f"Electric Eye owner-reviewed artist MBID {mbid}: {row['source_url']}"}


def _wikidata_genre(client, plan):
    qid = plan["qid"]
    if qid:
        ids = [qid]
    else:
        response = client.wikidata(action="wbsearchentities", search=plan["name"],
                                   language="en", type="item", limit=10)
        ids = [r["id"] for r in response.get("search", [])
               if QID.fullmatch(str(r.get("id", "")))]
        if "search-continue" in response:
            # Search results may be incomplete; typed-anchor matching is
            # still required, but no claim of uniqueness from a truncated list.
            return None
    if not ids:
        return None
    entities = client.wikidata(action="wbgetentities", ids="|".join(ids),
                               props="labels|aliases|claims", languages=LANGS).get("entities")
    if not isinstance(entities, dict):
        raise Deferred("missing_entities")
    matches = [e for e in entities.values() if QID.fullmatch(str(e.get("id", "")))
               and _valid_artist(e, plan["name"], plan["anchors"])]
    if len(matches) != 1:
        return None
    e = matches[0]
    genre_ids = sorted(_qid_values(e, "P136"))
    if not genre_ids or len(genre_ids) > 15:
        return None
    genres = client.wikidata(action="wbgetentities", ids="|".join(genre_ids),
                             props="labels", languages="en|fr").get("entities")
    if not isinstance(genres, dict):
        raise Deferred("missing_genre_entities")
    buckets = []
    for gid in genre_ids:
        labels = (genres.get(gid) or {}).get("labels", {})
        raw = (labels.get("en") or labels.get("fr") or {}).get("value")
        if canonicalize_genre_term(raw) in set(plan.get("reviewExclusions") or []):
            continue
        bucket = exact_genre(raw)
        if not bucket:
            return None
        buckets.append(bucket)
    # Ambiguous cross-bucket artist evidence is a review item; never guess
    # which genre applies to a particular future show.
    if not buckets or len(set(buckets)) != 1:
        return None
    return {"genres": [buckets[0]], "qid": e["id"], "genre_ids": genre_ids,
            "source": _wd_source(e["id"], plan),
            "kind": "wikidata"}


def _wd_source(qid, plan):
    source = f"{LICENSE} https://www.wikidata.org/wiki/{qid} P136"
    if plan.get("snapshot"):
        source += f"; MusicBrainz CC0 core {plan['snapshot']} https://musicbrainz.org/artist/{plan['anchors']['musicbrainz']}"
    return source


def _valid_wikidata(value, plan):
    return (isinstance(value, dict) and value.get("kind") == "wikidata"
            and _genres(value.get("genres")) and len(value["genres"]) == 1
            and QID.fullmatch(str(value.get("qid", "")))
            and (not plan["qid"] or value["qid"] == plan["qid"])
            and isinstance(value.get("genre_ids"), list) and value["genre_ids"]
            and all(QID.fullmatch(str(g)) for g in value["genre_ids"])
            and value.get("source") == _wd_source(value["qid"], plan))


def _programme_route(event):
    try:
        u = urlsplit(event.ticket_url or "")
        if (u.scheme != "https" or u.port or u.username or u.password or u.query or u.fragment):
            return None
        if (u.hostname in SUP_HOSTS
                and re.fullmatch(r"/evenement/[a-zA-Z0-9._%~-]+/?", u.path)
                and name_key(event.venue) in SUP_VENUES
                and "Supersonic" in (event.source_names or [])):
            return "supersonic", event.ticket_url
        if (u.hostname in NM_HOSTS
                and re.fullmatch(r"/[0-9]{8}-[0-9]+-[a-zA-Z0-9._%~-]+\.html", u.path)
                and name_key(event.venue) == "new morning"
                and "New Morning" in (event.source_names or [])):
            return "new_morning", event.ticket_url
    except ValueError:
        pass
    return None


SUP_STYLE_GENRES = {
    # These exact labels were observed on the existing official programme
    # and independently reviewed against the same act/event in the backfill.
    "funk rock": ["Rock / Indie / Punk", "R&B / Soul / Funk"],
    "electro rock": ["Rock / Indie / Punk", "Electronic"],
    "alt dream pop": ["Pop"],
    "hard blues rock": ["Rock / Indie / Punk", "Jazz / Blues"],
    "punk reggae": ["Rock / Indie / Punk", "Reggae / Dub / Ska"],
    "grungecore": ["Rock / Indie / Punk"],
    "post rock": ["Rock / Indie / Punk"],
    "post rock alternatif": ["Rock / Indie / Punk"],
    "melodic punk rock": ["Rock / Indie / Punk"],
}


def _source_name(value):
    # The same apostrophe printed by two fields on the same authoritative
    # webpage may be curly vs straight. Accents remain significant.
    return name_key(value).replace("’", "'").replace("‘", "'")


def parse_supersonic_programme(html, event, names):
    """Explicit artist headings and adjacent genre/label/country field only.

    The official source's structured description uses e.g. 🚀 ARTIST (22h30)
    followed immediately by (Indie rock – label – country). Do not use prose,
    artist influences, tour marketing, or generic programme tags. Require the
    exact date, exact full title AND all named performers before acceptance.
    """
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one(".wrap-event h1.evenement-title")
    date = soup.select_one(".wrap-event .evenement-date time[datetime]")
    venue = soup.select_one(".wrap-event .evenement-venue")
    if (not title or not date or not venue
            or date.get("datetime", "")[:10] != event.date[:10]
            or name_key(venue.get_text(" ", strip=True)) != name_key(event.venue)
            or name_key(title.get_text(" ", strip=True)) not in {
                " + ".join(map(name_key, names)), name_key(event.raw_title or "")}):
        return None
    # A raw-title match cannot be used to bypass a changed bill: the distinct
    # per-act genre headings below must independently cover precisely the bill.
    wanted = {_source_name(n):name_key(n) for n in names}
    if len(wanted)!=len(names):
        return None
    rows = {}
    paragraphs = soup.select(".evenement-description > p")
    for idx, p in enumerate(paragraphs):
        heading = p.get_text(" ", strip=True)
        match = re.fullmatch(r"(?:🚀\s*)?(.+?)\s*\(\d{1,2}h\d{0,2}\)", heading, re.I)
        if not match:
            continue
        normalized = _source_name(match[1])
        if normalized not in wanted or wanted[normalized] in rows or idx + 1 >= len(paragraphs):
            return None
        name = wanted[normalized]
        text = paragraphs[idx + 1].get_text(" ", strip=True)
        field = re.fullmatch(r"\(([^()]{2,130})\)", text)
        if not field:
            return None
        # This is the explicitly positioned genre/label/country field.
        descriptor = re.split(r"\s+[–—-]\s+", field[1], maxsplit=1)[0].strip()
        descriptor = re.sub(r"\s+(?:19|20)?\d{2}(?:['’]?s)$", "", descriptor, flags=re.I)
        # First resolve exact compound taxonomy terms, then explicit slashes
        # or commas. No arbitrary word search, and every component must map.
        genres = SUP_STYLE_GENRES.get(normalize_raw(descriptor)) or [exact_genre(descriptor)]
        if not genres[0]:
            parts = re.split(r"\s*(?:/|,)\s*", descriptor)
            genres = [exact_genre(part) for part in parts]
        if not all(genres):
            return None
        rows[name] = list(dict.fromkeys(genres))
    if set(rows) != set(wanted.values()):
        return None
    return {"genres": [g for g in PUBLIC_GENRES if any(g in gs for gs in rows.values())],
            "kind": "supersonic", "artists": rows,
            "source": event.ticket_url}


def parse_new_morning_programme(html, event, names):
    """Only official exact-date JSON-LD billing and dedicated formation tags."""
    soup = BeautifulSoup(html, "html.parser")
    wanted = {name_key(n) for n in names}
    matches = []
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            body = json.loads(node.string or node.get_text())
        except (ValueError, TypeError):
            continue
        records = body.get("@graph", [body]) if isinstance(body, dict) else body
        for row in records if isinstance(records, list) else []:
            if not isinstance(row, dict) or row.get("@type") not in {"Event", "MusicEvent"}:
                continue
            performers = row.get("performer") or []
            if isinstance(performers, dict):
                performers = [performers]
            if (not isinstance(performers, list)
                    or any(not isinstance(p, dict) or not p.get("name")
                           or p.get("@type") not in {"MusicGroup", "Person", "PerformingGroup"}
                           for p in performers)):
                continue
            location = row.get("location") or {}
            if (str(row.get("startDate", ""))[:10] == event.date[:10]
                    and isinstance(location, dict) and name_key(location.get("name")) == "new morning"
                    and len(performers) == len(wanted)
                    and {name_key(p["name"]) for p in performers} == wanted
                    and name_key(row.get("name")) in {
                        " + ".join(map(name_key, names)), name_key(event.raw_title or "")}):
                matches.append(row)
    if len(matches) != 1:
        return None
    rows = {}
    tagged = soup.select(".ev-formation-entete")
    def parse_styles(block):
        values = []
        for link in block.select(".ev-styles a[href]"):
            from urllib.parse import parse_qs
            u = urlsplit(link["href"])
            label = link.get_text(" ", strip=True)
            query = parse_qs(u.query)
            if (u.scheme or u.netloc or u.path not in {"recherche", "/recherche"}
                    or set(query) != {"s"} or query["s"] != [label]):
                return None
            # Official 'Groove' is a broad programme descriptor, not a
            # universal genre. Require another explicit mapped tag.
            if name_key(label) == "groove":
                continue
            g = exact_genre(label)
            if not g:
                return None
            values.append(g)
        return list(dict.fromkeys(values)) or None
    for block in tagged:
        heading = block.select_one("h3.ev-formation-nom")
        key = name_key(heading.get_text(" ", strip=True)) if heading else ""
        genres = parse_styles(block)
        if key not in wanted or key in rows or not genres:
            return None
        rows[key] = genres
    if not tagged and len(names) == 1:
        block = soup.select_one(".ev-hero-corps")
        genres = parse_styles(block) if block else None
        if genres:
            rows[name_key(names[0])] = genres
    if set(rows) != wanted:
        return None
    return {"genres": [g for g in PUBLIC_GENRES if any(g in gs for gs in rows.values())],
            "kind": "new_morning", "artists": rows, "source": event.ticket_url}


def _valid_programme(value, event, names):
    route = _programme_route(event)
    if (not route or not isinstance(value, dict) or value.get("kind") != route[0]
            or value.get("source") != route[1]
            or not _genres(value.get("genres"))
            or not isinstance(value.get("artists"), dict)):
        return False
    rows = value["artists"]
    return (set(rows) == set(map(name_key, names)) and all(_genres(g) for g in rows.values())
            and set(value["genres"]) == {g for gs in rows.values() for g in gs})


def enrich_automatic_genres(events, content_index, report, candidate_state, *,
                            enabled=None, cache_path=CACHE_PATH, client=None,
                            registry=None, seed_records=None, now=None, core_path=CORE_PATH):
    """Every genuine no-evidence blank is examined before export.

    All local evidence is evaluated even without connectivity. Optional network
    work is budgeted over unresolved bills, prioritizing never-seen snapshots;
    stable positives/temporarily negative results survive refreshes. The
    original calendar, IDs, billing, raw evidence and previously trusted
    classifications are not altered.
    """
    enabled = os.environ.get("EE_AUTO_GENRE_DISCOVERY") == "1" if enabled is None else enabled
    now = time.time() if now is None else now
    stats = Counter()
    unresolved = Counter()
    assignments = []
    counts = Counter()
    methods = Counter()
    mappings = load_reviewed_mappings()
    from concert_calendar.genre_review import reviewed_rules, reviewed_corrections
    from concert_calendar.genres import load_genre_taxonomy
    taxonomy = load_genre_taxonomy()
    rules = reviewed_rules(content_index, taxonomy)
    corrections = reviewed_corrections(content_index, taxonomy)
    from concert_calendar.content_index import normalize_artist
    # Public event buckets are deliberately broader than artist detail. A
    # removed subgenre is not a blanket ban on its broad bucket.
    excluded_roots = {}
    keep_roots = {}
    for key, rule in rules.items():
        excluded_roots[key] = {ROOT_TO_PUBLIC[g] for g in rule.get("remove", set()) if g in ROOT_TO_PUBLIC}
        approved = rule.get("keep", set()) | set(corrections.get(key, {}).get("genres", []))
        keep_roots[key] = {ROOT_TO_PUBLIC[chain[-1]] for g in approved
                           if (chain := genre_parent_chain(g, taxonomy)) and chain[-1] in ROOT_TO_PUBLIC}

    def artist_bucket_safe(name, row):
        if not row:
            return None
        key = normalize_artist(name)
        blocked = excluded_roots.get(key, set()) - keep_roots.get(key, set())
        if set(row.get("genres") or []) & blocked:
            return None
        return row

    seeds = reviewed_artist_seeds(load_reviewed_bills() if seed_records is None else seed_records)
    index_names = defaultdict(set)
    ambiguous_names = set()
    for slug, entry in (content_index or {}).get("artists", {}).items():
        identity = entry.get("identity") or {}
        for name in {entry.get("n") or "", *(entry.get("al") or [])}:
            key = name_key(name)
            index_names[key].add(slug)
            if (identity.get("ambiguityClass", "distinctive") != "distinctive"
                    or identity.get("hideFromArtistIndex")):
                ambiguous_names.add(key)
    ambiguous_names.update(k for k, ids in index_names.items() if len(ids) != 1)
    seeds = {k:v for k,v in seeds.items() if k not in ambiguous_names}
    source_seeds, source_conflicts = _source_artist_consensus(events)
    source_conflicts.update(k for k in seeds.keys() & source_seeds.keys()
                            if set(seeds[k]["genres"]) != set(source_seeds[k]["genres"]))
    blocked_names = ambiguous_names | source_conflicts
    cache_path = Path(cache_path)
    cache = _read_cache(cache_path) if enabled else {}
    client = (client or Client()) if enabled else None
    candidates = []
    unresolved_rows = []
    def withheld(event, reason, missing=None):
        unresolved[reason] += 1
        if len(unresolved_rows) < 250:
            unresolved_rows.append({"id": getattr(event, "_public_id", None),
                                    "artist": event.headliner, "date": event.date[:10],
                                    "reason": reason, "missing_artists": missing or []})
    for event in events:
        if event.genre_public:
            continue
        stats["blank_examined"] += 1
        names = _bill(event)
        identifier = getattr(event, "_public_id", None)
        state_row = candidate_state.get("events", {}).get(getattr(event, "_state_identity", None))
        if not names:
            withheld(event, "raw_conflict_or_opaque_bill")
        elif not identifier or not state_row or state_row.get("public_id") != identifier:
            withheld(event, "unverified_event_state")
        else:
            candidates.append((event, names, state_row))
    plan = {}
    lookup = {}
    registry_available = False
    core_snapshot = None

    def artist_record(name):
        key = name_key(name)
        mapped = mapping_for_artist(name, mappings)
        if mapped:
            return {"genres": [mapped["genre"], *mapped.get("secondary_genres", [])],
                    "source": "Reviewed mapping: " + mapped["evidence_source"], "kind": "manual"}
        if key in blocked_names:
            return None
        if key in seeds:
            return artist_bucket_safe(name, seeds[key])
        if key in source_seeds:
            return artist_bucket_safe(name, source_seeds[key])
        return artist_bucket_safe(name, lookup.get(key))

    def assign(event, names, state_row, record, method):
        genres = record["genres"]
        event.genre_public = genres[0]
        event.genres_public = list(genres)
        event.genre_method = method
        event.genre_source = record["source"]
        state_row["genre"] = genres[0]
        counts[normalize_artist_component(genre_lookup_artist_identity(event.headliner))] += 1
        methods[method] += 1
        if len(assignments) < 100:
            assignments.append({"id": state_row["public_id"], "artists": names,
                                "genres": genres, "method": method,
                                "source": record["source"]})

    def all_artist_records(names):
        rows = [artist_record(n) for n in names]
        if not all(rows):
            return None
        return {"genres": list(dict.fromkeys(g for row in rows for g in row["genres"])),
                "source": " | ".join(sorted({row["source"] for row in rows}))}

    pending = []
    # Consume already-scraped, exact-card programme facts before making any
    # network requests. They are never promoted to universal artist genres.
    for event, names, state_row in candidates:
        programme = structured_programme_genres(event, names)
        if programme:
            trusted = artist_record(names[0])
            if trusted and set(trusted["genres"]) != set(programme["genres"]):
                withheld(event, "trusted_artist_programme_conflict")
                stats["programme_conflicts"] += 1
            else:
                assign(event, names, state_row, programme, METHOD_PROGRAMME)
                stats["source_card_programme_hits"] += 1
        else:
            pending.append((event, names, state_row))
    if enabled and pending:
        # Official exact event programme first; no additional external source
        # domains. Fresh snapshots and previously unresolved dates get priority.
        def programme_key(event, names):
            return "programme:" + _fingerprint([POLICY, event.date[:10], event.venue,
                                                 event.ticket_url, names, event.raw_title])
        pending.sort(key=lambda t: (programme_key(t[0], t[1]) in cache,
                                    str(t[0].date), str(t[0].headliner)))
        remaining = []
        for event, names, state_row in pending:
            route = _programme_route(event)
            record = None
            if route:
                kind, url = route
                key = programme_key(event, names)
                def fetch():
                    if client.count >= 12:
                        raise Deferred("programme_request_budget")
                    data = client.get(url, kind="html", max_attempts=min(2,12-client.count))
                    parser = parse_supersonic_programme if kind == "supersonic" else parse_new_morning_programme
                    return parser(data, event, names) if data else None
                record = _cached(cache, key, fetch, stats, now=now,
                                 positive_days=7, negative_days=1,
                                 valid=lambda v: _valid_programme(v, event, names))
                # Protect existing artist mapping if an artist has a known
                # conflicting genre; this source never overrules trusted facts.
                if record and any(artist_record(n) and
                                  set(artist_record(n)["genres"]) != set(record["artists"][name_key(n)])
                                  for n in names):
                    stats["programme_conflicts"] += 1
                    withheld(event, "trusted_artist_programme_conflict")
                    continue
            if record:
                assign(event, names, state_row, record, METHOD_PROGRAMME)
            else:
                remaining.append((event, names, state_row))
        pending = remaining

    # With no direct programme evidence, apply complete artist-level evidence.
    remaining = []
    for event, names, state_row in pending:
        record = all_artist_records(names)
        if record:
            assign(event, names, state_row, record, METHOD_ARTIST)
        else:
            remaining.append((event, names, state_row))
    pending = remaining

    if enabled and pending:
        try:
            registry = registry if registry is not None else client.get(REGISTRY, limit=10_000_000)
            plan = _anchor_plan(content_index, registry)
            registry_available = isinstance(registry, dict)
        except (Deferred, OSError, ValueError, TypeError, KeyError, AttributeError):
            stats["registry_unavailable"] += 1
        demand = {name_key(n) for _, names, _ in pending for n in names
                  if not artist_record(n)}
        stats["unresolved_artist_identities"] = len(demand)
        # Monthly complete CC0 names/typed relations admit new performers not
        # yet in Electric Eye. No name-only Wikidata or MusicBrainz API lookup.
        core, core_snapshot = core_plans(demand, core_path,
                                         now=datetime.fromtimestamp(now, timezone.utc))
        stats["core_identity_anchors"] = len(core)
        # Registry can establish an existing identity. Never override an
        # explicit registry conflict with a fresh catalogue name.
        if registry_available and isinstance(registry.get("artists"), dict):
            for r in registry["artists"].values():
                if isinstance(r, dict) and (r.get("musicbrainzConflict") or r.get("musicbrainzConflicts")):
                    blocked_names.add(name_key(r.get("name")))
        for key, core_item in core.items():
            reg_item = plan.get(key)
            if reg_item:
                if ((reg_item["qid"] and reg_item["qid"] != core_item["qid"])
                        or (reg_item["anchors"].get("musicbrainz")
                            and reg_item["anchors"]["musicbrainz"] != core_item["anchors"]["musicbrainz"])):
                    blocked_names.add(key)
                    stats["registry_core_conflicts"] += 1
                continue
            plan[key] = core_item
        targets = []
        for key in demand:
            if key not in plan or key in blocked_names:
                continue
            item = plan[key]
            exclusions = rules.get(normalize_artist(item["name"]), {}).get("remove", set())
            targets.append((key, {**item, "reviewExclusions": sorted(exclusions)} if exclusions else item))
        stats["identity_anchored"] = len(targets)
        owned = None
        if any(item["anchors"].get("musicbrainz") for _,item in targets):
            owned = _cached(cache,"owned-album-artists-v1",
                            lambda: _owned_album_artists(client.get(ALBUM_OWNED,limit=2_000_000)),
                            stats,now=now,positive_days=1,negative_days=1,
                            valid=_valid_album_artist_cache)
        targets.sort(key=lambda item: ("artist:" + _fingerprint([POLICY, item[1]]) in cache, item[0]))
        for identity, item in targets:
            owned_record = _album_artist_record(item,owned)
            if owned_record:
                lookup[identity]=owned_record
                stats["owner_reviewed_album_artist_hits"]+=1
                continue
            key = "artist:" + _fingerprint([POLICY, item])
            lookup[identity] = _cached(cache, key, lambda: _wikidata_genre(client, item), stats,
                                       now=now, valid=lambda v: _valid_wikidata(v, item))
        for event, names, state_row in pending:
            record = all_artist_records(names)
            if record:
                assign(event, names, state_row, record, METHOD_ARTIST)
            else:
                missing = [n for n in names if not artist_record(n)]
                withheld(event, "missing_verified_full_bill", missing)
    if enabled:
        _save_cache(cache_path, cache)
    else:
        for event, names, _ in pending:
            withheld(event, "network_disabled_or_no_verified_full_bill",
                     [n for n in names if not artist_record(n)])
    count = sum(counts.values())
    if count:
        report["populated"] += count
        report["blank"] -= count
        report["blank_no_raw"] -= count
        report["coverage_percentage"] = round(100 * report["populated"] / report["total"], 2)
        report["unresolved_artists"] = [
            {**row, "affected_events": row["affected_events"] -
             counts[normalize_artist_component(genre_lookup_artist_identity(row["artist"]))]}
            for row in report.get("unresolved_artists", [])
            if row["affected_events"] >
            counts[normalize_artist_component(genre_lookup_artist_identity(row["artist"]))]]
        report.update(genre_coverage_breakdowns(events))
    for method in (METHOD_ARTIST, METHOD_PROGRAMME):
        report[method] = methods[method]
    report["automatic_genre_discovery"] = {
        "enabled": enabled, "reviewed_artist_seeds": len(seeds),
        "independent_current_source_seeds": len(source_seeds),
        "blocked_artist_names": len(blocked_names),
        "eligible_bills": len(candidates), "requests": client.count if client else 0,
        "registry_available": registry_available, "core_snapshot": core_snapshot,
        "assigned_events": count,
        "method_counts": dict(methods), "diagnostics": dict(stats),
        "unresolved": dict(unresolved), "unresolved_rows": unresolved_rows,
        "assignments": assignments,
    }
    return report
