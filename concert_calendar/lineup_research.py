"""Independent, bounded lineup research; no searches in the production scraper.

The optional provider is enabled only with explicit authorization. A roster
without role evidence is a review candidate, never an inferred opener.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit, urlencode, parse_qs
from urllib.request import urlopen, Request
from urllib.error import URLError
from html.parser import HTMLParser
import gzip
import io
import zipfile
from concert_calendar.artist_billings import _key, load_artist_identity_evidence, load_billing_reviews
from concert_calendar.support_billing import LABEL_RE, extract_support_from_blocks
from concert_calendar.venues import resolve_venue_name, normalize_venue_key

FEED_URL = "https://app.ticketmaster.com/discovery-feed/v2/events.json"
MAX_BYTES = 100 * 1024 * 1024
MAX_ROWS = 100000
MAX_AGE = timedelta(hours=36)
PROVIDER = "Ticketmaster Discovery Feed"


def _identity_keys():
    identities = load_artist_identity_evidence()
    for name, item in load_billing_reviews().get("canonicalIdentities", {}).items():
        identities[_key(name)] = name
        for alias in item.get("aliases", []):
            identities[_key(alias)] = name
    return identities


def _artist(name, identities):
    key = _key(name)
    return _key(identities.get(key, name))


def _event_key(day, venue, city, artist, identities):
    if not all(isinstance(value, str) and value.strip() for value in (day, venue, city, artist)):
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return None
    canonical = resolve_venue_name(venue, city) or venue
    return day, normalize_venue_key(canonical), _key(city), _artist(artist, identities)


def _time(value):
    return value[:5] if isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", value) else None


def _source_url(value):
    if not isinstance(value, str):
        return None
    try:
        split = urlsplit(value)
        if split.scheme != "https" or not split.hostname or not split.path or split.username:
            return None
        # Documented feed URLs may be affiliate redirects. Retain the actual
        # event-page destination rather than a tracking URL missing its target.
        if split.hostname.endswith(".evyy.net"):
            target = parse_qs(split.query).get("u", [""])[0]
            direct = urlsplit(target)
            if (direct.scheme != "https" or not direct.hostname or direct.username
                    or not re.fullmatch(r"(?:[a-z0-9-]+\.)*ticketmaster\.(?:fr|com|co\.uk)", direct.hostname)):
                return None
            split = direct
        # Do not retain API credentials or unrelated tracking parameters.
        return urlunsplit((split.scheme, split.netloc, split.path, "", ""))
    except ValueError:
        return None


def read_public_rows(pointer):
    pointer = Path(pointer)
    match = re.search(r"var manifest = Object\.freeze\((\{.*?\})\);", pointer.read_text(encoding="utf-8"))
    if not match:
        raise ValueError("Invalid calendar pointer")
    manifest = json.loads(match[1])
    filename = manifest["data"]
    if Path(filename).name != filename:
        raise ValueError("Invalid data asset name")
    body = (pointer.parent / filename).read_bytes()
    if hashlib.sha256(body).hexdigest() != manifest["sha256"]:
        raise ValueError("Calendar asset digest mismatch")
    match = re.search(r"window\.ElectricEyeConcertData\s*=\s*Object\.freeze\((\[.*\])\);", body.decode(), re.DOTALL)
    if not match:
        raise ValueError("Invalid calendar asset")
    rows = json.loads(match[1])
    if not isinstance(rows, list) or len(rows) != manifest["count"]:
        raise ValueError("Calendar asset count mismatch")
    return rows


def fetch_ticketmaster_feed(api_key, *, opener=urlopen):
    """Retrieve one France-wide snapshot. Never log response URLs or credentials."""
    try:
        request = Request(FEED_URL + "?" + urlencode({"apikey": api_key, "countryCode": "FR"}),
                          headers={"Accept-Encoding": "gzip", "Accept": "application/json"})
        with opener(request, timeout=90) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Feed exceeds size limit")
        if body.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                body = stream.read(MAX_BYTES + 1)
        elif body.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                files = [member for member in archive.infolist() if not member.is_dir()]
                if len(files) != 1 or files[0].file_size > MAX_BYTES:
                    raise ValueError("Unexpected feed archive")
                with archive.open(files[0]) as stream:
                    body = stream.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Decompressed feed exceeds size limit")
        return feed_rows(json.loads(body))
    except (OSError, URLError, ValueError, UnicodeError, zipfile.BadZipFile):
        raise RuntimeError("Ticketmaster feed unavailable or invalid") from None


class _TextBlocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "li", "div", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"p", "li", "div", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def text_blocks(value):
    parser = _TextBlocks()
    parser.feed(value)
    return "".join(parser.parts).splitlines()


def feed_rows(payload):
    # Feed documentation uses an event array. Reject unexpected envelopes.
    if isinstance(payload, dict):
        payload = payload.get("events", payload.get("Discovery Feed Events"))
    if not isinstance(payload, list) or len(payload) > MAX_ROWS:
        raise ValueError("Unsupported or oversized Ticketmaster feed")
    return payload


def parse_feed_event(item, identities):
    if not isinstance(item, dict):
        return None
    venue = item.get("venue")
    if (not isinstance(venue, dict) or venue.get("venueCountryCode") != "FR"
            or item.get("classificationSegment") != "Music"
            or str(item.get("eventStatus", "")).casefold() in {"cancelled", "canceled", "postponed", "rescheduled"}):
        return None
    artists = {}
    seen_ids = set()
    for wrapper in item.get("attractions") or []:
        if not isinstance(wrapper, dict):
            return None
        artist = wrapper.get("attraction")
        if not isinstance(artist, dict):
            return None
        name, aid = artist.get("attractionName"), artist.get("attractionId")
        if not isinstance(name, str) or not name.strip() or not isinstance(aid, str) or not aid:
            return None
        if artist.get("classificationSegment") not in (None, "Music"):
            continue
        key = _artist(name, identities)
        if not key or key in artists or aid in seen_ids:
            return None
        artists[key] = {"name": name.strip(), "id": aid}
        seen_ids.add(aid)
    if not artists:
        return None
    # Only explicit role labels on this event's own listing; every name must
    # ALSO be an independently supplied attraction. Narrative/tour claims
    # and neutral attraction ordering cannot establish an opening role.
    supports = set()
    for field in ("eventInfo", "eventNotes"):
        value = item.get(field)
        if not isinstance(value, str):
            continue
        for block in text_blocks(value):
            if LABEL_RE.match(block):
                for name in extract_support_from_blocks([block], ""):
                    key = _artist(name, identities)
                    if key in artists:
                        supports.add(key)
    url = _source_url(item.get("primaryEventUrl"))
    if not url or not item.get("eventId"):
        return None
    return {"date": item.get("eventStartLocalDate"), "venue": venue.get("venueName"),
            "city": venue.get("venueCity"), "time": _time(item.get("eventStartLocalTime")),
            "artists": artists, "support": supports, "url": url,
            "provider_id": str(item["eventId"])}


def research(rows, feed, *, now=None, identities=None):
    now = now or datetime.now(timezone.utc)
    identities = _identity_keys() if identities is None else identities
    from zoneinfo import ZoneInfo
    today = now.astimezone(ZoneInfo("Europe/Paris")).date().isoformat()
    rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("d"), str) and r["d"] >= today]
    indexed = defaultdict(list)
    for item in feed:
        parsed = parse_feed_event(item, identities)
        if not parsed:
            continue
        for artist in parsed["artists"].values():
            key = _event_key(parsed["date"], parsed["venue"], parsed["city"], artist["name"], identities)
            if key:
                indexed[key].append(parsed)
    keys = [_event_key(r.get("d"), r.get("v"), r.get("c"), r.get("h"), identities) for r in rows]
    multiplicity = Counter(keys)
    results, approved = [], []
    for row, key in zip(rows, keys):
        current = {_artist(n, identities) for n in [row.get("h"), *(row.get("o") or []), *(row.get("ch") or [])] if isinstance(n, str)}
        entry = {"id": row.get("i"), "date": row.get("d"), "venue": row.get("v"),
                 "city": row.get("c"), "headliner": row.get("h"),
                 "existing_additional_artists": len(current) - 1, "ticket_url": _source_url(row.get("t"))}
        matches = indexed.get(key, []) if key else []
        # A published row cannot distinguish two same-artist performances
        # unless both sources explicitly specify an identical time.
        if not key or multiplicity[key] > 1 or len(matches) > 1:
            entry["status"] = "ambiguous"
        elif not matches:
            entry["status"] = "no_provider_match"
        else:
            match = matches[0]
            current_time = _time(row.get("st"))
            if current_time and match["time"] and current_time != match["time"]:
                entry["status"] = "conflicting_time"
            else:
                missing = [artist for k, artist in match["artists"].items() if k not in current]
                entry["status"] = "candidate" if missing else "no_additional_artist"
                entry["source"] = PROVIDER
                entry["source_url"] = match["url"]
                entry["additional_artists"] = [dict(artist, role="opening_act" if _artist(artist["name"], identities) in match["support"] else "unverified") for artist in missing]
                # Do not add providers' extra artists if they don't even
                # corroborate the existing published principal/support roster.
                # No automatic enrichment of festivals or unverified roles.
                if (not row.get("f") and current <= set(match["artists"])
                        and key[-1] not in match["support"]):
                    # Include still-confirmed supports already in publication.
                    # Otherwise repeated daily research would remove evidence
                    # for the very acts it added on the previous publication.
                    confirmed = [a["name"] for k, a in match["artists"].items() if k in match["support"]]
                    if confirmed:
                        approved.append({"date": row["d"], "venue": row["v"], "city": row["c"],
                                         "headliner": row["h"], "time": match["time"],
                                         "provider_roster": sorted(match["artists"]), "openers": confirmed,
                                         "source": PROVIDER, "source_url": match["url"],
                                         "provider_id": match["provider_id"]})
        results.append(entry)
    return {"schema": 1, "created_at": now.isoformat(), "coverage": dict(Counter(r["status"] for r in results)),
            "events": results, "evidence": approved}


def apply_evidence(events, document, *, now=None, identities=None):
    """Local-only application of fresh explicit roles; never change event identity."""
    now = now or datetime.now(timezone.utc)
    identities = _identity_keys() if identities is None else identities
    if not isinstance(document, dict) or document.get("schema") != 1:
        return []
    try:
        created = datetime.fromisoformat(document["created_at"])
        if not timedelta(0) <= now - created <= MAX_AGE:
            return []
    except (KeyError, ValueError, TypeError):
        return []
    records = document.get("evidence")
    if not isinstance(records, list) or len(records) > MAX_ROWS:
        return []
    by_key, current = defaultdict(list), defaultdict(list)
    for entry in records:
        if not isinstance(entry, dict) or entry.get("source") != PROVIDER or not _source_url(entry.get("source_url")):
            continue
        key = _event_key(entry.get("date"), entry.get("venue"), entry.get("city"), entry.get("headliner"), identities)
        if key:
            by_key[key].append(entry)
    for event in events:
        key = _event_key(event.date[:10], event.venue, event.city, event.headliner, identities)
        if key:
            current[key].append(event)
    applied = []
    for key, matching in current.items():
        evidence = by_key.get(key, [])
        if len(matching) != 1 or len(evidence) != 1:
            continue
        event, entry = matching[0], evidence[0]
        if event.festival_name or event.authoritative_billing:
            continue
        time = _time(entry.get("time"))
        if event.start_time and time and _time(event.start_time) != time:
            continue
        opener_names = entry.get("openers")
        if (not isinstance(opener_names, list) or not opener_names or len(opener_names) > 30
                or not all(isinstance(n, str) and n.strip() and len(n) <= 85 for n in opener_names)):
            continue
        established = {_artist(n, identities) for n in [event.headliner, *(event.openers or []), *(event.co_headliners or []), *(event.performers or [])]}
        expected = entry.get("provider_roster")
        if not isinstance(expected, list) or not all(isinstance(n, str) for n in expected):
            continue
        # A new contradictory/expanded official bill requires fresh research.
        # A primary-source subset is allowed: the provider may be the only
        # place confirming an opener carried into yesterday's publication.
        candidates = {_artist(n, identities) for n in opener_names}
        if (not established <= set(expected) or not candidates <= set(expected)
                or key[-1] in candidates
                or candidates & {_artist(n, identities) for n in (event.co_headliners or [])}):
            continue
        added = []
        for name in opener_names:
            k = _artist(name, identities)
            if k and k not in established:
                added.append(identities.get(k, name))
                established.add(k)
        if not added:
            continue
        event.openers = [*(event.openers or []), *added]
        event.performers = list(dict.fromkeys([event.headliner, *(event.co_headliners or []),
                                              *(event.performers or []), *event.openers]))
        applied.append({"date": key[0], "venue": event.venue, "headliner": event.headliner,
                        "openers": added, "source_url": entry["source_url"]})
    return applied


def apply_configured_evidence(events):
    path = os.getenv("EE_LINEUP_EVIDENCE_FILE")
    if not path:
        return []
    try:
        return apply_evidence(events, json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        print("LINEUP EVIDENCE | unavailable or malformed; primary records unchanged")
        return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published-pointer", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    rows = read_public_rows(args.published_pointer)
    enabled = os.getenv("LINEUP_TICKETMASTER_APPROVED") == "true"
    key = os.getenv("TICKETMASTER_API_KEY")
    feed = []
    source_status = "not_authorized"
    if enabled and key:
        feed = fetch_ticketmaster_feed(key)
        source_status = "available"
    elif enabled:
        raise RuntimeError("Approved provider requires TICKETMASTER_API_KEY")
    result = research(rows, feed)
    result["provider_status"] = source_status
    if not enabled:
        for record in result["events"]:
            record["status"] = "provider_not_enabled"
        result["coverage"] = dict(Counter(r["status"] for r in result["events"]))
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("LINEUP RESEARCH |", source_status, result["coverage"], "explicit-role candidates:", len(result["evidence"]))


if __name__ == "__main__":
    main()
