import json
import re
import time
import threading
from pathlib import Path
from datetime import date, datetime

import requests
from bs4 import BeautifulSoup

from concert_calendar.models import ConcertEvent


SOURCE_NAME = "Le Trianon"
PROGRAMME_URL = "https://www.letrianon.fr/fr/programmation/"
REQUEST_TIMEOUT = 30
CRAWL_DELAY = 10
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST_FINISHED = None
DETAIL_CACHE_PATH = Path('output/trianon-detail-cache-v1.json')
DETAIL_CACHE_TTL = 24 * 60 * 60
NEAR_EVENT_CACHE_TTL = 3 * 60 * 60
# Refresh far-future times gradually; never extend the original timestamp.
DETAIL_SOFT_TTL = 12 * 60 * 60
DETAIL_HARD_TTL = 48 * 60 * 60
DETAIL_REFRESH_BUDGET = 16
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 Safari/537.36"
    ),
}

FRENCH_MONTHS = {
    "janvier": 1, "février": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
}
REVIEWED_BILLING = {
    "SAAZBUZZ JAZZ FESTIVAL": {
        "headliner": "SAAZBUZZ JAZZ FESTIVAL | 2nd édition",
    },
    "JAMES BAKER": {
        "headliner": "James Baker - Romy Tour",
    },
    "HASAN HATES RONNY | RONNY HATES HASAN": {
        "headliner": "Hasan Minhaj",
        "co_headliners": ["Ronny Chieng"],
    },
}


def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()


def parse_french_date(value):
    match = re.search(
        r"\b(\d{1,2})\s+(" + "|".join(FRENCH_MONTHS) + r")\s+(\d{4})\b",
        clean_text(value).casefold(),
    )
    if not match:
        return None
    return date(int(match.group(3)), FRENCH_MONTHS[match.group(2)], int(match.group(1)))


def parse_detail(session, url):
    response = session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    text = clean_text(soup.get_text(" ", strip=True))
    match = re.search(r"\b(?:à|a)\s+(\d{1,2})h(\d{2})\b", text, re.IGNORECASE)
    start_time = f"{int(match.group(1)):02d}:{match.group(2)}" if match else None
    return {"start_time": start_time}


class ThrottledSession:
    """Serial requests with a delay after every request, including failures."""
    def __init__(self, session):
        self.session = session

    def get(self, *args, **kwargs):
        global _LAST_REQUEST_FINISHED
        # The source retry loop creates a new session. Keep the delay across
        # those attempts too, not only between requests within one session.
        with _REQUEST_LOCK:
            last = _LAST_REQUEST_FINISHED
            if last is not None:
                remaining = CRAWL_DELAY - (time.monotonic() - last)
                if remaining > 0:
                    time.sleep(remaining)
            try:
                # Avoid reusing a connection the upstream may close during
                # the mandatory idle interval.
                headers = dict(kwargs.get("headers") or {})
                headers["Connection"] = "close"
                kwargs["headers"] = headers
                return self.session.get(*args, **kwargs)
            finally:
                _LAST_REQUEST_FINISHED = time.monotonic()


def read_detail_cache(path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        return {}


def write_detail_cache(path, entries):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(entries, sort_keys=True), encoding="utf-8")
        temporary.replace(path)
    except OSError as exc:
        print(f"Le Trianon detail cache write failed: {exc}")


def cached_detail(session, url, key, event_date, cache, fresh_cache, *, stats=None):
    now = time.time()
    entry = cache.get(key)
    near = (event_date - date.today()).days <= 2
    ttl = NEAR_EVENT_CACHE_TTL if near else (DETAIL_SOFT_TTL if stats is not None else DETAIL_CACHE_TTL)
    if isinstance(entry, dict):
        stamp = entry.get("fetched_at")
        value = entry.get("start_time")
        if (type(stamp) in (int, float) and 0 <= now - stamp
                and isinstance(value, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value)):
            age = now - stamp
            if age < ttl:
                if stats is not None:
                    stats["hits"] += 1
                fresh_cache[key] = entry
                return {"start_time": value}
            if stats is not None and not near and age < DETAIL_HARD_TTL:
                if stats["scheduled_refreshes"] >= DETAIL_REFRESH_BUDGET:
                    stats["deferred"] += 1
                    fresh_cache[key] = entry
                    return {"start_time": value}
                stats["scheduled_refreshes"] += 1
    if stats is not None:
        stats["requests"] += 1
    detail = parse_detail(session, url)
    value = detail.get("start_time")
    if isinstance(value, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        fresh_cache[key] = {"fetched_at": time.time(), "start_time": value}
    return detail


def parse_card(card, session, *, cache=None, fresh_cache=None, stats=None):
    title = card.select_one(".titre")
    date_node = card.select_one(".date")
    link = card.select_one("a.link[href]")
    image = card.select_one("img[src]")
    headliner = clean_text(title.get_text(" ", strip=True)) if title else ""
    event_date = parse_french_date(date_node.get_text(" ", strip=True) if date_node else "")
    detail_url = clean_text(link.get("href")) if link else ""
    if not headliner or not event_date or event_date < date.today() or not detail_url:
        return None

    classes = {clean_text(value).casefold() for value in card.get("class", [])}
    ticket_status = "cancelled" if "cancel" in classes else None
    sold_out = "full" in classes
    try:
        if cache is None or fresh_cache is None:
            detail = parse_detail(session, detail_url)
        else:
            key = json.dumps([detail_url, event_date.isoformat(), headliner, sorted(classes)], ensure_ascii=False)
            detail = cached_detail(session, detail_url, key, event_date, cache, fresh_cache, stats=stats)
    except requests.RequestException as exc:
        print(f"Le Trianon detail fetch failed for {detail_url}: {exc}")
        detail = {}

    image_url = clean_text(image.get("src")) if image else None
    billing = REVIEWED_BILLING.get(headliner, {})
    canonical_headliner = billing.get("headliner", headliner)
    return ConcertEvent(
        date=event_date.isoformat(),
        headliner=canonical_headliner,
        venue="Le Trianon",
        city="Paris",
        department="75",
        promoters=None,
        co_headliners=billing.get("co_headliners"),
        facebook_event_url=None,
        ticket_url=detail_url,
        sold_out=sold_out,
        ticket_status=ticket_status,
        start_time=detail.get("start_time"),
        image_url=image_url or None,
        image_source=SOURCE_NAME if image_url else None,
        event_title=headliner if canonical_headliner != headliner else None,
    )


def event_key(event):
    return event.date, event.headliner.casefold(), event.venue.casefold()


def discover_cards(session, soup):
    cards = list(soup.select('.bloc_extrait.evenement'))
    months = list(dict.fromkeys(node.get('value') for node in soup.select('input[name="date[]"]') if re.fullmatch(r'(?:0[1-9]|1[0-2])\d{2}', node.get('value', ''))))
    if not months:
        raise RuntimeError('Le Trianon month filter missing; inventory completeness unknown')
    # Submit the site's own multi-select GET form in small batches.
    for offset in range(0, len(months), 3):
        batch = months[offset:offset+3]
        response = session.get(PROGRAMME_URL, params=[('date[]', month) for month in batch], headers=HEADERS, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        filtered = BeautifulSoup(response.text, 'html.parser')
        checked = {node.get('value') for node in filtered.select('input[name="date[]"][checked]')}
        if not set(batch).issubset(checked):
            raise RuntimeError('Le Trianon month filter response not confirmed')
        cards.extend(filtered.select('.bloc_extrait.evenement'))
    seen = set()
    for card in cards:
        link = card.select_one('a.link[href]')
        date_node = card.select_one('.date')
        key = (link.get('href') if link else None, date_node.get_text(' ', strip=True) if date_node else None)
        if key not in seen:
            seen.add(key)
            yield card


def load_events():
    with requests.Session() as raw_session:
        return _load_events(ThrottledSession(raw_session), DETAIL_CACHE_PATH)


def _load_events(session, cache_path):
    cache = read_detail_cache(cache_path)
    fresh_cache = {}
    stats = dict(hits=0, deferred=0, requests=0, scheduled_refreshes=0)
    print("Downloading Le Trianon programme...")
    response = session.get(PROGRAMME_URL, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    events_by_key = {}
    cards = list(discover_cards(session, soup))
    # Oldest cached entries first prevents a fixed programme order from
    # starving later entries of their scheduled refresh.
    def refresh_order(card):
        title = card.select_one(".titre")
        date_node = card.select_one(".date")
        link = card.select_one("a.link[href]")
        day = parse_french_date(date_node.get_text(" ", strip=True) if date_node else "")
        if not title or not day or not link:
            return 0
        classes = sorted({clean_text(value).casefold() for value in card.get("class", [])})
        key = json.dumps([clean_text(link.get("href")), day.isoformat(),
                          clean_text(title.get_text(" ", strip=True)), classes], ensure_ascii=False)
        entry = cache.get(key)
        stamp = entry.get("fetched_at") if isinstance(entry, dict) else None
        return stamp if type(stamp) in (int, float) else 0
    parsed = {}
    for index in sorted(range(len(cards)), key=lambda index: refresh_order(cards[index])):
        parsed[index] = parse_card(cards[index], session, cache=cache, fresh_cache=fresh_cache, stats=stats)
    # Preserve the programme's original ordering and duplicate precedence.
    for index in range(len(cards)):
        event = parsed[index]
        if event:
            events_by_key.setdefault(event_key(event), event)
    events = list(events_by_key.values())
    if not events:
        raise RuntimeError(
            "Le Trianon returned no future events; treat as source failure "
            "and retain bounded previously published source records"
        )
    write_detail_cache(cache_path, fresh_cache)
    print(f"Le Trianon detail cache | previous={len(cache)} | saved={len(fresh_cache)} | {stats}")
    print(f"Created {len(events)} Le Trianon ConcertEvent records")
    return events
