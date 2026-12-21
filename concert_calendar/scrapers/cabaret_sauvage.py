from datetime import date, datetime
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from concert_calendar.billing_semantics import strip_matching_listing_date
from concert_calendar.event_images import discard_repeated_generic_images, element_image_url
from concert_calendar.models import ConcertEvent


SOURCE_NAME = "Cabaret Sauvage"
PROGRAMME_URL = "https://www.cabaretsauvage.com/agenda"
REQUEST_TIMEOUT = 30
HEADERS = {"User-Agent": "Mozilla/5.0 AppleWebKit/537.36 Safari/537.36"}


def _clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def candidate_artists(title):
    """The venue uses spaced I / pipe as a possible co-bill separator."""
    parts = [_clean(part) for part in re.split(r"\s+(?:I|\|)\s+", title)]
    return parts if 2 <= len(parts) <= 8 and all(parts) else []


def detail_performers(soup, candidates):
    """Require every title constituent to occur in an independent bullet credit.

    Do not infer artist boundaries from the venue's ambiguous uppercase I.
    Match the complete names, not arbitrary mentions in biographical prose.
    """
    headings = set()
    for element in soup.select("p, li, h2, h3, h4, h5, h6"):
        # Webflow rich text can place the bullet and name in one text
        # node, separate inline nodes, or a standalone paragraph.
        pieces = list(element.stripped_strings)
        if not pieces:
            continue
        lead = _clean(pieces[0])
        if lead == "•" and len(pieces) > 1:
            lead += " " + _clean(pieces[1])
        for line in (element.get_text(" ", strip=True), lead):
            match = re.fullmatch(r"\s*•\s*(.+?)\s*", line)
            if match:
                headings.add(_clean(match.group(1)).casefold())
    if candidates and all(name.casefold() in headings for name in candidates):
        return candidates
    return []


def parse_events(soup, *, today=None, detail_loader=None):
    cutoff = today or date.today()
    pane = soup.select_one('div[data-w-tab="Tab 1 (ALL)"]')
    if not pane:
        return []
    events = []
    for card in pane.select(".post-item-3.w-dyn-item"):
        category_node = card.select_one(".category-link")
        if _clean(category_node.get_text(" ", strip=True) if category_node else "").casefold() != "concert":
            continue
        date_node = card.select_one(".post-date")
        title_node = card.select_one(".work-title")
        detail_link = card.select_one('a[href^="/work/"]')
        if not date_node or not title_node or not detail_link:
            continue
        match = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2})", _clean(date_node.get_text()))
        if not match:
            continue
        try:
            event_date = datetime.strptime(".".join(match.groups()), "%d.%m.%y").date()
        except ValueError:
            continue
        if event_date < cutoff:
            continue
        title = _clean(title_node.get_text(" ", strip=True))
        sold_out = bool(re.search(r"\s*-\s*COMPLET\s*$", title, re.I))
        headliner = _clean(re.sub(r"\s*-\s*COMPLET\s*$", "", title, flags=re.I))
        headliner = strip_matching_listing_date(headliner, event_date.isoformat())
        if not headliner:
            continue
        image = element_image_url(card.select_one("img.image-hover"), base_url=PROGRAMME_URL)
        detail_url = urljoin(PROGRAMME_URL, detail_link["href"])
        candidates = candidate_artists(headliner)
        performers = []
        if candidates and detail_loader:
            try:
                performers = detail_performers(detail_loader(detail_url), candidates)
            except requests.RequestException as exc:
                print(f"Cabaret Sauvage detail unavailable: {detail_url}: {exc}")
        events.append(
            ConcertEvent(
                date=event_date.isoformat(),
                headliner=performers[0] if performers else headliner,
                performers=performers or None,
                co_headliners=performers[1:] or None,
                raw_title=title if title != headliner or performers else None,
                identity_aliases=[title, headliner] if title != headliner or performers else None,
                venue=SOURCE_NAME,
                city="Paris",
                department="75",
                category="concert",
                ticket_url=detail_url,
                ticket_status="sold_out" if sold_out else None,
                sold_out=sold_out,
                image_url=image,
                image_source=SOURCE_NAME if image else None,
            )
        )
    return events


def load_events():
    session = requests.Session()
    print(f"Downloading Cabaret Sauvage agenda: {PROGRAMME_URL}")
    response = session.get(PROGRAMME_URL, headers=HEADERS, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    unique = {}
    def detail_loader(url):
        detail = session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        detail.raise_for_status()
        return BeautifulSoup(detail.text, "html.parser")

    for event in parse_events(BeautifulSoup(response.text, "html.parser"), detail_loader=detail_loader):
        unique.setdefault((event.date, event.headliner.casefold()), event)
    result = discard_repeated_generic_images(list(unique.values()))
    print(f"Created {len(result)} Cabaret Sauvage ConcertEvent records")
    return result
