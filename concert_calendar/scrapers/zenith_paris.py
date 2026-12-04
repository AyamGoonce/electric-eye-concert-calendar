import re
from threading import local
from concurrent.futures import ThreadPoolExecutor
import unicodedata
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from concert_calendar.event_images import discard_repeated_generic_images, element_image_url
from concert_calendar.models import ConcertEvent
from concert_calendar.venues import VENUE_ALIASES, normalize_venue_key


SOURCE_NAME = "Le Zénith Paris – La Villette"
PROGRAMME_URL = "https://le-zenith.com/"
REQUEST_TIMEOUT = 30
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36"}
MONTHS = {"janv": 1, "fevr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "aout": 8, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
_LOAD_CONTEXT = local()


def _set_load_metadata(path, fallback_source=None, incomplete=False):
    _LOAD_CONTEXT.metadata = {
        "path": path,
        "fallback_source": fallback_source,
        "incomplete": incomplete,
    }


def get_load_metadata():
    """Return machine-readable provenance for the caller's latest load."""

    return getattr(
        _LOAD_CONTEXT,
        "metadata",
        {"path": "primary", "fallback_source": None},
    ).copy()


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def folded(value):
    return "".join(c for c in unicodedata.normalize("NFKD", clean(value)) if not unicodedata.combining(c)).casefold()


def parse_date(value):
    match = re.search(r"\b(\d{1,2})\s+([a-z]+)\.?\s+(20\d{2})\b", folded(value))
    month = next((number for prefix, number in MONTHS.items() if match.group(2).startswith(prefix)), None) if match else None
    if not match or not month:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(1)))
    except ValueError:
        return None


def parse_card(card):
    title = card.select_one(".swiper-caption__name")
    date_element = card.select_one(".swiper-caption__date")
    link = card.select_one("a[href*='/shows/']")
    headliner = clean(title.get_text(" ", strip=True)) if title else ""
    event_date = parse_date(date_element.get_text(" ", strip=True) if date_element else "")
    if not event_date or event_date < date.today() or not headliner or not link:
        return None
    image_url = element_image_url(card.select_one("img"), base_url=PROGRAMME_URL)
    return ConcertEvent(date=event_date.isoformat(), headliner=headliner, venue=SOURCE_NAME, city="Paris", department="75", ticket_url=urljoin(PROGRAMME_URL, clean(link.get("href"))), image_url=image_url, image_source=SOURCE_NAME if image_url else None)


def parse_performance_dates(soup):
    """Read individually advertised performance dates, not a tour description.

    Suggestions and recommendation cards elsewhere on show pages must not
    become performances for the current artist.
    """
    text = soup.get_text(" ", strip=True)
    start = re.search(r"\binfos pratiques\b", text, re.IGNORECASE)
    if not start:
        return []
    scoped = text[start.end():]
    scoped = re.split(r"\b(?:Consignes|Vous aimeriez aussi)\b", scoped, maxsplit=1, flags=re.IGNORECASE)[0]
    dates = []
    for match in re.finditer(
        r"\b(?:En vente|Complet)\s+"
        r"(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\s+"
        r"(\d{1,2}\s+[a-zA-ZÀ-ÿ]+\.?\s+20\d{2})\b",
        scoped, flags=re.IGNORECASE,
    ):
        parsed = parse_date(match.group(1))
        if parsed and parsed >= date.today() and parsed not in dates:
            dates.append(parsed)
    return dates


def explicit_nonconcert_category(soup):
    """Exclude source-labelled non-musical performances, not title keywords.

    Read only the event heading/category before the practical-information
    section; commentary and related-event cards must not trigger exclusion.
    """
    heading = soup.select_one("h1")
    if heading is None:
        return False
    text = soup.get_text(" ", strip=True)
    start = text.find(heading.get_text(" ", strip=True))
    if start < 0:
        return False
    following = text[start + len(heading.get_text(" ", strip=True)):]
    section = re.split(r"\binfos pratiques\b", following, maxsplit=1, flags=re.I)[0]
    # Official Zénith categories identify comedy and sport explicitly.
    # Keep mixed family/orchestral productions for separate music review.
    return bool(re.search(
        r"\b(?:Humour|Sport|Sportif|Sports)\b",
        section[:240], flags=re.I,
    ))


def load_primary_events():
    response = requests.get(PROGRAMME_URL, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    events = {}
    detail_dates = {}
    for card in soup.select(".swiper-home-current-event .swiper-slide"):
        event = parse_card(card)
        if not event:
            continue
        date_element = card.select_one(".swiper-caption__date")
        date_label = folded(date_element.get_text(" ", strip=True) if date_element else "")
        dates = [date.fromisoformat(event.date)]
        # The homepage displays only the first date of multi-performance shows.
        # The official show page has a separately labeled list of performances.
        if "a partir" in date_label:
            detail_url = event.ticket_url
            if detail_url not in detail_dates:
                try:
                    detail_response = requests.get(detail_url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
                    detail_response.raise_for_status()
                    detail_soup = BeautifulSoup(detail_response.text, "html.parser")
                    detail_dates[detail_url] = (
                        None if explicit_nonconcert_category(detail_soup)
                        else parse_performance_dates(detail_soup)
                    )
                except requests.RequestException as error:
                    print(f"Zénith performance-date detail unavailable: {detail_url}: {error}")
                    detail_dates[detail_url] = []
            if detail_dates[detail_url] is None:
                continue
            dates = detail_dates[detail_url] or dates
        for performance_date in dates:
            performance = ConcertEvent(
                date=performance_date.isoformat(),
                headliner=event.headliner,
                venue=event.venue,
                city=event.city,
                department=event.department,
                ticket_url=event.ticket_url,
                image_url=event.image_url,
                image_source=event.image_source,
            )
            events.setdefault(
                (performance.date, performance.headliner.casefold(), performance.venue.casefold()),
                performance,
            )
    return discard_repeated_generic_images(list(events.values()))


def is_zenith_paris_event(event):
    return VENUE_ALIASES.get(normalize_venue_key(event.venue)) == SOURCE_NAME


def load_fallback_events():
    """Recover the independently hosted Live Nation subset for this venue."""

    from concert_calendar.scrapers import livenation

    events = {}
    for event in livenation.load_events():
        if not is_zenith_paris_event(event):
            continue
        event.venue = SOURCE_NAME
        event.city = "Paris"
        event.department = "75"
        events.setdefault(
            (event.date, event.headliner.casefold(), event.venue.casefold()),
            event,
        )
    return discard_repeated_generic_images(list(events.values()))



def load_programme_details():
    """Recover officially linked performances without relying on homepage card CSS."""
    response = requests.get(urljoin(PROGRAMME_URL, "program"), headers=HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    links = sorted({urljoin(PROGRAMME_URL, a["href"]) for a in soup.select("a[href*='/shows/']")
                    if urljoin(PROGRAMME_URL, a["href"]).startswith(PROGRAMME_URL + "shows/")})

    def read_show(url):
        try:
            response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
        except requests.RequestException:
            return []
        page = BeautifulSoup(response.text, "html.parser")
        heading = page.select_one("h1")
        if not heading or explicit_nonconcert_category(page):
            return []
        title = clean(heading.get_text(" ", strip=True))
        if not title:
            return []
        return [ConcertEvent(date=day.isoformat(), headliner=title, venue=SOURCE_NAME,
                             city="Paris", department="75", ticket_url=url)
                for day in parse_performance_dates(page)]

    with ThreadPoolExecutor(max_workers=5) as executor:
        return [event for batch in executor.map(read_show, links) for event in batch]


def load_events():
    try:
        events = load_primary_events()
        if events:
            _set_load_metadata("primary")
            return events
        primary_error = RuntimeError("primary source returned zero future events")
    except requests.RequestException as error:
        primary_error = error

    print(f"Le Zénith primary unavailable: {primary_error}; using official programme and Live Nation")
    try:
        official = load_programme_details()
    except requests.RequestException as error:
        print(f"Le Zénith programme unavailable: {error}")
        official = []
    try:
        events = load_fallback_events()
    except Exception as fallback_error:
        if official:
            _set_load_metadata("fallback", "Official programme (limited listing)", True)
            return official
        raise RuntimeError(
            "Le Zénith primary and Live Nation fallback failed: "
            f"primary={type(primary_error).__name__}: {primary_error}; "
            f"fallback={type(fallback_error).__name__}: {fallback_error}"
        ) from fallback_error

    combined = {(event.date, event.headliner.casefold(), event.venue.casefold()): event for event in events}
    for event in official:
        combined[(event.date, event.headliner.casefold(), event.venue.casefold())] = event
    events = list(combined.values())
    if not events:
        raise RuntimeError(
            "Le Zénith primary was unavailable and Live Nation fallback "
            "returned zero future Zénith Paris events"
        )
    print(f"Le Zénith fallback Live Nation recovered {len(events)} events")
    _set_load_metadata("fallback", "Official programme and Live Nation", True)
    return events
