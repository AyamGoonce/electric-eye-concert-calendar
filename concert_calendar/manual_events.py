"""Owner-submitted concert records: bounded one-page discovery, validation and storage.

The scheduled scraper reads only the committed registry; it never fetches a
submitted URL. A failed or ambiguous discovery leaves the registry unchanged.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from concert_calendar.geography import (
    find_ile_de_france_city, is_ile_de_france_department,
)
from concert_calendar.models import ConcertEvent
from concert_calendar.event_images import official_image_url, structured_image_url


REGISTRY = Path(__file__).with_name("manual_events.json")
PARIS = ZoneInfo("Europe/Paris")
MAX_HTML_BYTES = 2_500_000
FIELDS = ("artist", "date", "venue", "city", "postcode", "time", "support", "genre", "image_url")
REQUIRED = ("artist", "date", "venue", "city")
SENSITIVE_QUERY_KEYS = {"token", "access_token", "auth", "password", "secret", "api_key",
                        "apikey", "signature", "sig", "key", "code"}


class SubmissionError(ValueError):
    """An invalid, incomplete or ambiguous event submission."""


def clean(value, label, limit=500):
    if not isinstance(value, str):
        raise SubmissionError(f"{label} must be text.")
    value = " ".join(value.split())
    if len(value) > limit or any(c in value for c in "<>") or any(ord(c) < 32 for c in value):
        raise SubmissionError(f"{label} contains unsupported text or is too long.")
    return value


def manual_billing(value):
    """Treat only an explicit pipe as a separator; '+' can be part of a name."""
    if "|" not in value:
        return value, []
    names = [clean(part, "performer", 250) for part in value.split("|")]
    if any(not name for name in names):
        raise SubmissionError("Enter a performer name on both sides of each | separator.")
    names = list(dict.fromkeys(names))
    if len(names) < 2:
        raise SubmissionError("Enter distinct co-billed performer names.")
    if len(names) > 50:
        raise SubmissionError("Too many performer credits.")
    return " + ".join(names), names


def canonical_url(value):
    """Only public HTTPS event links; strip tracking, not identity parameters."""
    if not isinstance(value, str) or not value.strip() or len(value) > 2000:
        raise SubmissionError("Enter a public HTTPS event link.")
    if any(ord(c) < 32 for c in value) or any(c.isspace() for c in value.strip()):
        raise SubmissionError("The event URL contains whitespace or control characters.")
    try:
        parts = urlsplit(value.strip())
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise SubmissionError("Invalid event URL.") from exc
    if (parts.scheme != "https" or not host or parts.username is not None
            or parts.password is not None or port not in (None, 443)
            or "." not in host or host.endswith((".local", ".localhost", ".internal"))):
        raise SubmissionError("Enter a public HTTPS event link (no credentials or custom port).")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        raise SubmissionError("Use a public event website's hostname, not an IP address.")
    query = parse_qsl(parts.query, keep_blank_values=True)
    if any(k.casefold() in SENSITIVE_QUERY_KEYS for k, _ in query):
        raise SubmissionError("Use the public event link, not a private or signed URL.")
    query = [(k, v) for k, v in query
             if not k.casefold().startswith("utm_") and k.casefold() not in {"fbclid", "gclid"}]
    return urlunsplit(("https", host.lower(), parts.path or "/", urlencode(query), ""))


def approved_image_url(value):
    """Validate an owner-approved public promotional image URL; no download."""
    if not value:
        return ""
    try:
        candidate = canonical_url(value)
        if official_image_url(candidate):
            return candidate
    except (SubmissionError, ValueError):
        pass
    raise SubmissionError("Use a stable public HTTPS artwork URL (no credentials, signed links, SVGs or generic logos).")


def listing_image(value):
    """Accept only structured event artwork, not arbitrary page decorations."""
    try:
        candidate = structured_image_url(value)
        return approved_image_url(candidate) if candidate else ""
    except (SubmissionError, ValueError, TypeError):
        return ""


def assert_public_host(url):
    host = urlsplit(canonical_url(url)).hostname
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SubmissionError("The event site's public hostname could not be resolved.") from exc
    if not records or any(not ipaddress.ip_address(row[4][0]).is_global for row in records):
        raise SubmissionError("The event link did not resolve exclusively to public addresses.")


class PublicRedirects(HTTPRedirectHandler):
    max_redirections = 3
    max_repeats = 1

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        assert_public_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public_html(url):
    """One bounded, ordinary request; no login, challenge solving or retry."""
    assert_public_host(url)
    request = Request(url, headers={
        "User-Agent": "ElectricEyeCalendar/1.0 (manual public concert submission)",
        "Accept": "text/html,application/xhtml+xml",
    })
    try:
        with build_opener(PublicRedirects()).open(request, timeout=12) as response:
            if response.headers.get("x-vercel-mitigated") == "challenge":
                raise SubmissionError("The event site requires a browser challenge.")
            if response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
                raise SubmissionError("The event link did not return an HTML page.")
            raw = response.read(MAX_HTML_BYTES + 1)
            if len(raw) > MAX_HTML_BYTES:
                raise SubmissionError("The event page is too large for safe automatic extraction.")
            return raw.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
    except HTTPError as exc:
        raise SubmissionError(f"The event site returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise SubmissionError("The event page could not be reached.") from exc


class JsonLdParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.collecting = False
        self.parts = []
        self.documents = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and (dict(attrs).get("type") or "").lower() == "application/ld+json":
            self.collecting = True
            self.parts = []

    def handle_data(self, data):
        if self.collecting:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.collecting:
            self.collecting = False
            try:
                self.documents.append(json.loads("".join(self.parts)))
            except (ValueError, RecursionError):
                pass


def nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from nodes(item)
    elif isinstance(value, dict):
        yield value
        for key in ("@graph", "mainEntity"):
            if key in value:
                yield from nodes(value[key])


def schema_types(value):
    if isinstance(value, str):
        value = [value]
    return {item.rsplit("/", 1)[-1] for item in value
            if isinstance(item, str)} if isinstance(value, list) else set()


def start_parts(value):
    if not isinstance(value, str):
        return "", ""
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat(), ""
        if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", value):
            return "", ""
        start = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if start.tzinfo is not None:
            start = start.astimezone(PARIS)
        return start.date().isoformat(), start.strftime("%H:%M")
    except ValueError:
        return "", ""


def string(value):
    return value if isinstance(value, str) else ""


def event_metadata(html):
    parser = JsonLdParser()
    parser.feed(html)
    candidates = {}
    for document in parser.documents:
        for obj in nodes(document):
            types = schema_types(obj.get("@type"))
            if not (types & {"MusicEvent", "Event"}):
                continue
            if schema_types(obj.get("eventStatus")) & {"EventCancelled", "EventPostponed"}:
                continue
            if schema_types(obj.get("eventAttendanceMode")) & {"OnlineEventAttendanceMode"}:
                continue
            location = obj.get("location")
            if not isinstance(location, dict):
                continue
            address = location.get("address")
            if not isinstance(address, dict):
                address = {}
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name") or country.get("identifier")
            if country and string(country).casefold() not in {"fr", "fra", "france"}:
                continue
            event_date, event_time = start_parts(obj.get("startDate"))
            names = obj.get("performer") or obj.get("performers") or []
            if isinstance(names, dict):
                names = [names]
            if not isinstance(names, list):
                names = []
            performers = list(dict.fromkeys(
                string(item.get("name")).strip() for item in names
                if isinstance(item, dict) and string(item.get("name")).strip()
            ))
            # A generic schema:Event must explicitly name performers and its
            # musical nature still requires the submitter's artist field.
            artist = " + ".join(performers) if "MusicEvent" in types else ""
            metadata = {
                "artist": artist, "date": event_date, "time": event_time,
                "venue": string(location.get("name")), "city": string(address.get("addressLocality")),
                "postcode": string(address.get("postalCode")),
                "event_title": string(obj.get("name")), "performers": performers,
                "image_url": listing_image(obj.get("image")),
            }
            if event_date and metadata["venue"]:
                key = (event_date, event_time, metadata["venue"], metadata["city"],
                       metadata["event_title"])
                previous = candidates.get(key)
                if previous is None or (not previous["artist"] and metadata["artist"]):
                    candidates[key] = metadata
    if len(candidates) != 1:
        raise SubmissionError("The page did not identify exactly one dated event at one venue.")
    return next(iter(candidates.values()))


def validate_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        raise SubmissionError("Date must be YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise SubmissionError("Date is not a valid calendar date.") from exc


def validate_record(record):
    if not isinstance(record, dict):
        raise SubmissionError("Invalid manual registry row.")
    row = {"url": canonical_url(record.get("url", ""))}
    for field in FIELDS:
        row[field] = clean(record.get(field, ""), field, 2000 if field == "image_url" else 500)
    row["image_url"] = approved_image_url(row["image_url"])
    missing = [field for field in REQUIRED if not row[field]]
    if missing:
        raise SubmissionError("Missing required event details: " + ", ".join(missing) + ".")
    validate_date(row["date"])
    if row["time"] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", row["time"]):
        raise SubmissionError("Start time must be HH:MM (Paris local time).")
    postcode = row["postcode"]
    match = find_ile_de_france_city(row["city"])
    if postcode and (not re.fullmatch(r"\d{5}", postcode)
                     or not is_ile_de_france_department(postcode[:2])):
        raise SubmissionError("The postcode must be a five-digit Île-de-France postcode.")
    if match:
        city, department = match
        if postcode and postcode[:2] != department:
            raise SubmissionError("The city and postcode disagree.")
        row["city"] = city
    elif postcode:
        department = postcode[:2]
    else:
        raise SubmissionError("City not recognized as Île-de-France; supply its five-digit postcode.")
    row["department"] = department
    row["event_title"] = clean(record.get("event_title", ""), "event title")
    performers = record.get("performers", [])
    if not isinstance(performers, list):
        raise SubmissionError("Invalid performer list.")
    row["performers"] = list(dict.fromkeys(
        clean(item, "performer", 250) for item in performers if item
    ))
    if len(row["performers"]) > 50:
        raise SubmissionError("Too many performer credits.")
    return row


def read_registry(path=REGISTRY):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SubmissionError("The manual registry cannot be read; refusing to replace it.") from exc
    if not isinstance(data, list):
        raise SubmissionError("The manual registry must contain a list.")
    rows = [validate_record(row) for row in data]
    keys = [(row["url"], row["date"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise SubmissionError("The manual registry contains duplicate URL/date keys.")
    return rows


def update_registry(rows, action, url, fields, *, today=None, fetch=fetch_public_html):
    """Return a new registry after all validation; never mutate the original."""
    today = today or datetime.now(PARIS).date()
    url = canonical_url(url)
    values = {field: clean(fields.get(field, ""), field, 2000 if field == "image_url" else 500)
              for field in FIELDS}
    image_request = values.pop("image_url")
    if values["date"]:
        validate_date(values["date"])
    matches = [row for row in rows if row["url"] == url
               and (not values["date"] or row["date"] == values["date"])]
    if len(matches) > 1:
        raise SubmissionError("This URL represents multiple dates; enter the exact concert date.")
    existing = matches[0] if matches else None
    if action == "remove":
        if not existing:
            raise SubmissionError("No matching manual event was found for this URL/date.")
        return [row for row in rows if row is not existing]
    if action != "add-or-update":
        raise SubmissionError("Unknown submission action.")
    details = dict(existing or {})
    details["url"] = url
    if values["artist"]:
        values["artist"], manual_performers = manual_billing(values["artist"])
    for field, value in values.items():
        if value:
            details[field] = "" if field in {"postcode", "time", "support", "genre"} and value == "-" else value
    automatic = None
    if any(not details.get(field) for field in REQUIRED):
        try:
            automatic = event_metadata(fetch(url))
        except SubmissionError as exc:
            raise SubmissionError(
                f"Automatic extraction unavailable: {exc} "
                "Run the form again with Artist, Date, Venue and City (plus postcode if needed)."
            ) from None
        if details.get("date") and automatic["date"] != details["date"]:
            raise SubmissionError("The page's date differs from the submitted date; fill all required fields.")
        for field in (*FIELDS, "event_title", "performers"):
            if field != "image_url" and not details.get(field) and not values.get(field):
                details[field] = automatic.get(field, [] if field == "performers" else "")
    if values["artist"]:
        # Explicit manual billing supersedes any automatically extracted roster.
        # Only the deliberate list delimiter declares separate co-billed acts.
        details["performers"] = manual_performers
    if image_request == "-":
        details["image_url"] = ""
    elif image_request.casefold() == "auto":
        # Explicit owner opt-in only. Reuse an already fetched listing; if an
        # otherwise complete submission cannot fetch artwork, save the event
        # anyway, never silently replace previously approved artwork.
        try:
            if automatic is None:
                automatic = event_metadata(fetch(url))
            if automatic["date"] != details["date"]:
                raise SubmissionError("The listing date differs from the submitted date.")
            if clean(automatic["venue"], "venue").casefold() != clean(details["venue"], "venue").casefold():
                raise SubmissionError("The listing venue differs from the submitted venue.")
            if not automatic.get("image_url"):
                raise SubmissionError("No suitable structured event artwork found.")
            details["image_url"] = automatic["image_url"]
        except SubmissionError as exc:
            print(f"Optional artwork not changed: {exc} Enter an approved direct image URL instead.")
    elif image_request:
        details["image_url"] = approved_image_url(image_request)
    result = validate_record(details)
    if validate_date(result["date"]) < today:
        raise SubmissionError("Only today or future concerts can be added.")
    updated = [row for row in rows if (row["url"], row["date"]) != (url, result["date"])]
    return sorted([*updated, result], key=lambda row: (row["date"], row["url"]))


def registry_events(path=REGISTRY, *, today=None):
    today = today or datetime.now(PARIS).date()
    records = []
    seen = set()
    for row in read_registry(path):
        if validate_date(row["date"]) < today:
            continue
        key = (row["date"], row["artist"].casefold(), row["venue"].casefold(),
               row["city"].casefold(), row["time"])
        if key in seen:
            continue
        seen.add(key)
        openers = list(dict.fromkeys(
            part.strip() for part in row["support"].split("|") if part.strip()
        ))
        structured = row["performers"]
        headliner = row["artist"]
        co_headliners = []
        identity_aliases = None
        # The complete explicit roster must match the advertised bill. This
        # also handles schema.org MusicEvent performer arrays without needing
        # a catalogue match or guessing at punctuation in individual names.
        if len(structured) >= 2 and row["artist"] == " + ".join(structured):
            headliner = structured[0]
            support_keys = {name.casefold() for name in openers}
            co_headliners = [name for name in structured[1:]
                             if name.casefold() not in support_keys]
            # State migration only: preserve the existing public event ID
            # when a formerly flat bill becomes structured.
            identity_aliases = [row["artist"]]
        openers = [name for name in openers if name.casefold() != headliner.casefold()]
        performers = list(dict.fromkeys([*(structured or [headliner]), *openers]))
        records.append(ConcertEvent(
            date=row["date"], headliner=headliner, venue=row["venue"],
            city=row["city"], department=row["department"],
            openers=openers or None, co_headliners=co_headliners or None,
            identity_aliases=identity_aliases, genre=row["genre"] or None,
            ticket_url=row["url"], start_time=row["time"] or None,
            event_title=row["event_title"] or None, raw_title=row["event_title"] or row["artist"],
            event_type="concert", performers=performers,
            image_url=row["image_url"] or None,
            image_source="Manual submissions" if row["image_url"] else None,
        ))
    return records


def main():
    fields = {field: os.environ.get("EVENT_" + field.upper(), "") for field in FIELDS}
    rows = read_registry()
    try:
        updated = update_registry(rows, os.environ.get("EVENT_ACTION", ""),
                                  os.environ.get("EVENT_URL", ""), fields)
    except SubmissionError as exc:
        raise SystemExit(f"Submission not saved: {exc}") from None
    if updated != rows:
        temporary = REGISTRY.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        temporary.replace(REGISTRY)
        print("Manual event registry updated.")
    else:
        print("No changes to the manual event registry.")


if __name__ == "__main__":
    main()
