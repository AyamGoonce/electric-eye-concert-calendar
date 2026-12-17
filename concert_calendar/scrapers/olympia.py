from collections import Counter
import re
import unicodedata
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor

from concert_calendar.event_images import official_image_url, discard_repeated_generic_images
from concert_calendar.models import ConcertEvent
from concert_calendar.support_billing import support_from_soup


SOURCE_NAME = "L’Olympia Bruno Coquatrix"

EVENTS_API_URL = (
    "https://www.olympiahall.com/wp-json/"
    "df-elastic-search/v1/search-evenements/"
)
REQUEST_TIMEOUT = 30
PAGE_SIZE = 200
MAX_DIAGNOSTICS = 200
_DIAGNOSTICS = []
_LAST_LOAD_METADATA = {}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 Safari/537.36"
    ),
}

MUSIC_GENRES = {
    "Blues",
    "Classique",
    "Dancehall",
    "Electro",
    "Folk",
    "Funk",
    "Indie / Folk",
    "Jazz",
    "Metal / Hard Rock",
    "Pop",
    "Rap / Hip-Hop français",
    "Rap / Hip-Hop international",
    "Reggae",
    "RnB",
    "Rock",
    "Soul",
    "Spectacle Musical",
    "Variété française",
    "Variété Internationale",
    "Zouk",
}


def clean_text(value):
    if not value:
        return ""

    return re.sub(r"\s+", " ", value).strip()


def parse_date(value):
    try:
        return datetime.strptime(
            clean_text(value),
            "%Y-%m-%d",
        ).date()
    except ValueError:
        return None


def split_support(value):
    artists = [
        clean_text(part)
        for part in re.split(r"\s+\+\s+", clean_text(value))
    ]
    return [artist for artist in artists if artist] or None


def parse_explicit_support_title(value):
    title = clean_text(value)
    match = re.match(
        r"^(.+?)\s*\|\s*(?:1(?:ère|ere|re|er|e)|première)\s+partie\s*:\s*(.+)$",
        title, re.IGNORECASE,
    )
    return (clean_text(match[1]), split_support(match[2])) if match else (title, None)


ANNIVERSARY_TOUR_SUFFIX_RE = re.compile(
    r"^(?P<artist>.+?)\s+(?P<context>\d{1,3}(?:st|nd|rd|th|e|ème|eme)\s+"
    r"(?:Anniversary|Anniversaire)\s+Tour\s+20\d{2})$",
    flags=re.IGNORECASE,
)


def _artist_slug(value):
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "-", normalized.casefold()).strip("-")


def separate_official_tour_suffix(title, permalink):
    """Separate a labelled tour when the venue independently names the artist.

    Require the official page's terminal slug to identify precisely the
    apparent artist; without that evidence an opaque band name is preserved.
    """
    match = ANNIVERSARY_TOUR_SUFFIX_RE.fullmatch(clean_text(title))
    if not match:
        return title, None
    artist = clean_text(match.group("artist"))
    path_parts = [part for part in urlparse(permalink or "").path.split("/") if part]
    if (
        not artist or not path_parts or
        _artist_slug(path_parts[-1]) != _artist_slug(artist)
    ):
        return title, None
    return artist, clean_text(match.group("context"))


TRIBUTE_STARRING_RE = re.compile(
    r"^(?P<show>(?:a|the)\s+.+?\s+celebration)\s+"
    r"starring\s+(?P<performer>.+)$", re.IGNORECASE,
)


def separate_tribute_starring(title):
    """Treat an explicitly billed 'starring' performer as the artist.

    This narrowly recognizes named tribute-show formats; it does not
    reinterpret arbitrary multi-artist punctuation or generic show titles.
    """
    match = TRIBUTE_STARRING_RE.fullmatch(clean_text(title))
    if not match:
        return title, None
    return clean_text(match.group("performer")), clean_text(match.group("show"))


def item_genres(item):
    return {
        clean_text(term.get("name"))
        for term in (item.get("terms") or {}).get("genre", [])
        if clean_text(term.get("name"))
    }



def official_page_genres(html):
    """Use official page title categories, never description keywords."""
    soup = BeautifulSoup(html, "html.parser")
    titles = [soup.title.get_text(" ", strip=True)] if soup.title else []
    for tag in soup.select('meta[property="og:title"]'):
        titles.append(tag.get("content", ""))
    for title in titles:
        match = re.search(r"\b(?:Concert|Spectacle)\s+(.+?)(?:\s+à\s+L[’']Olympia|\s+Paris\s*[｜|])", title, re.I)
        if match:
            category = re.sub(r"^de\s+", "", clean_text(match.group(1)), flags=re.I)
            aliases = {"metal": "Metal / Hard Rock", "hard rock": "Metal / Hard Rock", "r&b": "RnB"}
            category = aliases.get(category.casefold(), category)
            categories = [clean_text(c) for c in category.split(",")]
            matches = set()
            for genre in MUSIC_GENRES | {"Humour", "Magie", "Danse", "Podcast", "Enfants", "Autres genres"}:
                if genre.casefold() in {c.casefold() for c in categories}:
                    matches.add(genre)
            if matches:
                return matches
    # The event header itself lists taxonomy independently of the SEO title.
    heading = soup.find("h1")
    if heading:
        for node in heading.find_all_next(["li", "h2"], limit=15):
            if node.name == "h2":
                break
            category = clean_text(node.get_text(" ", strip=True))
            for genre in MUSIC_GENRES | {"Humour", "Danse", "Podcast", "Enfants", "Autres genres", "Magie"}:
                if category.casefold() == genre.casefold():
                    return {genre}
    return set()


def recover_item_taxonomy(item):
    if item_genres(item) and (not item_genres(item).intersection(MUSIC_GENRES) or performance_dates(item.get("meta") or {})):
        return item
    url = clean_text(item.get("permalink"))
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"www.olympiahall.com", "olympiahall.com"} or not parsed.path.startswith("/agenda/"):
        return item
    try:
        response = requests.get(url, headers=HEADERS, timeout=12)
        response.raise_for_status()
        genres = item_genres(item) or official_page_genres(response.text)
        meta = dict(item.get("meta") or {})
        detail_soup = BeautifulSoup(response.text, "html.parser")
        meta["_verified_detail_support"] = support_from_soup(detail_soup.select_one("main, article") or detail_soup, clean_text(item.get("post_title")))
        meta["_support_detail_checked"] = True
        if not performance_dates(meta):
            dates = official_page_dates(response.text, meta)
            if dates:
                meta["_verified_dates"] = [d.isoformat() for d in dates]
    except requests.RequestException:
        return item
    if not genres:
        return item
    return {**item, "meta": meta, "terms": {**(item.get("terms") or {}), "genre": [
        {"name": genre} for genre in sorted(genres)
    ]}}


def rejection_reason(item):
    """Diagnose upstream exclusions without relaxing concert eligibility."""
    genres = item_genres(item)
    if not genres:
        return "missing_genre_terms"
    if not genres.intersection(MUSIC_GENRES):
        return "nonmusic_or_unrecognized_genre"
    meta = item.get("meta") or {}
    if "annul" in clean_text(meta.get("infos_text_status")).casefold():
        return "cancelled"
    if not clean_text(item.get("post_title")).strip(" -"):
        return "missing_title"
    if not performance_dates(meta):
        return "unverified_performance_dates"
    return None


def official_page_dates(html, meta):
    """Read explicit weekday/date/time rows within the official event range."""
    begin = parse_date(meta.get("begin_date_ymd"))
    end = parse_date(meta.get("end_date_ymd"))
    if not begin or not end:
        return []
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading is None:
        return []
    months = ("jan", "fev", "mar", "avr", "mai", "juin", "juil",
              "aou", "sep", "oct", "nov", "dec")
    text = " ".join(heading.find_all_next(string=True))
    text = re.split(r"L.agenda|Être alerté", text, maxsplit=1, flags=re.I)[0][:5000]
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    dates = set()
    for match in re.finditer(r"\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\s+(\d{1,2})\s+([a-z]+)\.?\s+(20\d{2})\s+a\s+\d{1,2}h\d{2}", text, re.I):
        month = next((i for i, prefix in enumerate(months, 1)
                      if match[2].casefold().startswith(prefix)), None)
        if month is None:
            continue
        try:
            day = date(int(match[3]), month, int(match[1]))
        except ValueError:
            continue
        if begin <= day <= end:
            dates.add(day)
    return sorted(dates) if begin in dates and end in dates else []


def performance_dates(meta):
    if meta.get("_verified_dates"):
        return [d for value in meta["_verified_dates"] if (d := parse_date(value))]

    begin_date = parse_date(meta.get("begin_date_ymd"))
    end_date = parse_date(meta.get("end_date_ymd"))

    if begin_date is None or end_date is None:
        return []

    if begin_date == end_date:
        return [begin_date]

    excluded = {
        parsed
        for value in clean_text(meta.get("exclude_dates")).split()
        if (parsed := parse_date(value)) is not None
    }
    dates = []
    current = begin_date

    while current <= end_date and len(dates) <= 31:
        if current not in excluded:
            dates.append(current)
        current += timedelta(days=1)

    show_statuses = meta.get("show_statuses") or []

    if len(show_statuses) != len(dates):
        return []

    return dates


def parse_item(item):
    meta = item.get("meta") or {}
    genres = item_genres(item)
    status = clean_text(meta.get("infos_text_status")).casefold()
    raw_title = clean_text(item.get("post_title"))
    headliner, title_openers = parse_explicit_support_title(raw_title)
    headliner = headliner.strip(" -")
    headliner, tour_title = separate_official_tour_suffix(
        headliner, clean_text(item.get("permalink")),
    )
    headliner, tribute_title = separate_tribute_starring(headliner)
    programme_title = tour_title or tribute_title

    if not genres.intersection(MUSIC_GENRES):
        return []

    if "annul" in status or not headliner:
        return []

    dates = performance_dates(meta)

    if not dates:
        return []

    openers = split_support(meta.get("artistes_premiere_partie"))
    openers = list(dict.fromkeys([*(openers or []), *(title_openers or [])])) or None
    if not openers and len(dates) == 1:
        openers = meta.get("_verified_detail_support") or None
        content = item.get("post_content")
        if isinstance(content, dict):
            content = content.get("rendered")
        if not openers and isinstance(content, str) and content.strip():
            openers = support_from_soup(BeautifulSoup(content, "html.parser"), headliner) or None
    genre = ", ".join(sorted(genres.intersection(MUSIC_GENRES))) or None
    ticket_url = clean_text(item.get("permalink")) or None
    image = meta.get("image") or {}
    sizes = image.get("sizes") or {}
    image_url = official_image_url(
        sizes.get("page-programmation-desktop") or image.get("url"),
        width=sizes.get("page-programmation-desktop-width") or image.get("width"),
        height=sizes.get("page-programmation-desktop-height") or image.get("height"),
    )

    return [
        ConcertEvent(
            date=event_date.isoformat(),
            headliner=headliner,
            venue="L’Olympia Bruno Coquatrix",
            city="Paris",
            department="75",
            openers=openers,
            raw_title=raw_title if programme_title else None,
            event_title=programme_title,
            identity_aliases=[raw_title] if programme_title else None,
            promoters=None,
            genre=genre,
            facebook_event_url=None,
            ticket_url=ticket_url,
            sold_out="complet" in status,
            image_url=image_url,
            image_source=SOURCE_NAME if image_url else None,
        )
        for event_date in dates
    ]


def recover_item_support(item):
    """Use the exact official event page if structured billing was absent."""
    meta = item.get("meta") or {}
    if meta.get("_support_detail_checked"):
        return item
    events = parse_item(item)
    if len(events) != 1 or events[0].openers:
        return item
    url = clean_text(item.get("permalink"))
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"www.olympiahall.com", "olympiahall.com"} or not parsed.path.startswith("/agenda/"):
        return item
    try:
        response = requests.get(url, headers=HEADERS, timeout=(3, 6))
        response.raise_for_status()
    except requests.RequestException:
        return item
    if not isinstance(response.text, str):
        return item
    soup = BeautifulSoup(response.text, "html.parser")
    support = support_from_soup(soup.select_one("main, article") or soup, events[0].headliner)
    return {**item, "meta": {**meta, "_verified_detail_support": support, "_support_detail_checked": True}}


def event_key(event):
    return (
        event.date,
        event.headliner.casefold(),
        event.venue.casefold(),
    )


def load_events():
    global _DIAGNOSTICS
    _DIAGNOSTICS = []
    _LAST_LOAD_METADATA.clear()
    _LAST_LOAD_METADATA.update({'path': 'primary', 'fallback_source': None})
    incomplete = False
    session = requests.Session()
    events_by_key = {}

    for page_number in range(1, 21):
        print(f"Downloading L’Olympia page {page_number}...")

        response = session.get(
            EVENTS_API_URL,
            params={
                "lang": "fr",
                "filter_periods[0][begin_date]": date.today().isoformat(),
                "page": page_number,
                "posts_per_page": PAGE_SIZE,
                "keyword": "",
            },
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        items = payload.get("items", [])
        if not isinstance(items, list):
            raise ValueError("Olympia API items must be a list")
        # A successful HTTP response can still contain no usable inventory.
        # Log its shape before the source retry/retention guard takes over.
        if not items:
            print(
                f"OLYMPIA PAGE | page={page_number} | items=0 | "
                f"nb_pages={payload.get('nb_pages')!r} | "
                f"response_keys={sorted(payload)[:12]!r}",
                flush=True,
            )
            break

        new_events = 0
        parsed_count = 0
        rejection_counts = Counter()

        # Missing taxonomy is a source defect, not evidence of nonmusic.
        if any(not item_genres(item) or (item_genres(item).intersection(MUSIC_GENRES) and not performance_dates(item.get("meta") or {})) for item in items):
            with ThreadPoolExecutor(max_workers=8) as executor:
                items = list(executor.map(recover_item_taxonomy, items))
        # Bounded concurrent fallback, only for eligible single-performance
        # events lacking known support. Preserve inventory on detail failure.
        with ThreadPoolExecutor(max_workers=8) as executor:
            items = list(executor.map(recover_item_support, items))
        for item in items:
            meta = item.get("meta") or {}
            if len(_DIAGNOSTICS) < MAX_DIAGNOSTICS:
                _DIAGNOSTICS.append({
                    "source_name": SOURCE_NAME,
                    "raw_event_title": clean_text(item.get("post_title")),
                    "source_url": clean_text(item.get("permalink")),
                    "source_event_id": str(item.get("ID") or item.get("id") or ""),
                    "raw_begin_date": meta.get("begin_date_ymd"),
                    "raw_end_date": meta.get("end_date_ymd"),
                    "exclude_dates": meta.get("exclude_dates"),
                    "show_statuses": meta.get("show_statuses") or [],
                    "raw_venue": meta.get("venue") or meta.get("venue_name") or "",
                    "relocation_text": meta.get("infos_text_status") or "",
                    "parsed_dates": [d.isoformat() for d in performance_dates(meta)],
                    "raw_genres": sorted(item_genres(item))[:20],
                    "taxonomy_keys": sorted((item.get("terms") or {}).keys())[:20],
                    "rejection_reason": rejection_reason(item),
                })
            parsed_events = parse_item(item)
            parsed_count += len(parsed_events)
            if not parsed_events:
                rejection_counts[rejection_reason(item) or "other_parser_rejection"] += 1
            if _DIAGNOSTICS and _DIAGNOSTICS[-1].get("source_url") == clean_text(item.get("permalink")):
                _DIAGNOSTICS[-1]["parsed_events"] = [
                    {"date": event.date, "headliner": event.headliner, "venue": event.venue}
                    for event in parsed_events
                ]
            for event in parsed_events:
                key = event_key(event)

                if key not in events_by_key:
                    events_by_key[key] = event
                    new_events += 1

        incomplete = incomplete or any(rejection_counts[reason] for reason in ('missing_genre_terms', 'unverified_performance_dates'))
        print(
            f"OLYMPIA PAGE | page={page_number} | items={len(items)} | "
            f"parsed_events={parsed_count} | new_events={new_events} | "
            f"nb_pages={payload.get('nb_pages')!r} | "
            f"rejection_reasons={dict(sorted(rejection_counts.items()))}",
            flush=True,
        )
        # A nonempty page may contain only excluded non-music shows or
        # duplicates. Do not lose later pages with legitimate concerts.
        if page_number >= payload.get("nb_pages", page_number):
            break

    if incomplete:
        _LAST_LOAD_METADATA.update({'path': 'fallback', 'fallback_source': 'Olympia API with official event page taxonomy recovery', 'incomplete': True})

    events = list(events_by_key.values())

    print(f"Created {len(events)} L’Olympia ConcertEvent records")

    return discard_repeated_generic_images(events)


def get_diagnostics():
    """Return bounded, non-public source diagnostics from the last load."""

    return list(_DIAGNOSTICS)


def get_load_metadata():
    return dict(_LAST_LOAD_METADATA)
