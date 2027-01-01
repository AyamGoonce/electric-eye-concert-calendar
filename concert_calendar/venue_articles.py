from __future__ import annotations

from collections import defaultdict
import re
from typing import Any, Iterable

from concert_calendar.article_dates import concert_date_from_title
from concert_calendar.content_index import (
    alternate_url,
    classify_article,
    resized_blogger_image,
)
from concert_calendar.venue_metadata import reviewed_venue_metadata
from concert_calendar.venue_index import canonicalize_venue_metadata
from concert_calendar.venues import normalize_venue_key, resolve_venue_name


VENUE_METADATA = reviewed_venue_metadata()


# Explicit reviewed exceptions only. Do not turn this into a fuzzy-title system.
MANUAL_REVIEW_VENUES = {
    "Hellfest 2026": "Hellfest",
}


# Owner-confirmed festival reviews; do not globally alias Download Paris.
MANUAL_REVIEW_URL_VENUES = {
    "https://www.electriceyerock.com/2018/06/ozzy-osbourne-download-paris-june-15th.html": "Base Aérienne 217",
    "https://www.electriceyerock.com/2018/06/opeth-download-paris-june-15the-2018.html": "Base Aérienne 217",
    "https://www.electriceyerock.com/2018/06/guns-n-roses-download-paris-june-18th.html": "Base Aérienne 217",
}


def _review_location(title: str) -> tuple[str, str] | None:
    """
    Extract venue and optional city from Electric Eye's structured review title.

    Expected house form:
        Artist @ Venue, City – Month Day, Year

    Deliberately returns None when that structure is absent.
    """

    if " @ " not in title:
        return None

    tail = title.split(" @ ", 1)[1].strip()

    # Remove the review date suffix but leave hyphens inside venue names alone.
    location = re.split(
        r"\s+[–—-]\s+",
        tail,
        maxsplit=1,
    )[0].strip()

    if not location:
        return None

    parts = [
        part.strip()
        for part in location.split(",")
        if part.strip()
    ]

    if not parts:
        return None

    venue = parts[0]
    city = parts[1] if len(parts) > 1 else ""

    return venue, city



# Editorial event reports can have a venue without becoming concert reviews.
# Only these exact labels, together with a complete house-style title, qualify.
VENUE_EVENT_LABELS = {
    "exposition", "exhibit", "exhibition", "dedicaces", "signing", "convention",
}


def _is_structured_venue_event(title: str, labels: list[str]) -> bool:
    if not VENUE_EVENT_LABELS.intersection(normalize_venue_key(label) for label in labels):
        return False
    if " @ " not in title:
        return False
    subject, tail = title.split(" @ ", 1)
    if not subject.strip():
        return False
    parts = re.split(r"\s+[–—-]\s+", tail, maxsplit=1)
    if len(parts) != 2 or not concert_date_from_title(parts[1]):
        return False
    location = _review_location(title)
    # Require the venue AND city in the title, not a city or date guessed
    # from Blogger labels, publication time, or the article URL.
    return bool(location and location[0] and location[1] and concert_date_from_title(title))

def _article_record(entry: dict[str, Any]) -> dict[str, Any] | None:
    title = (entry.get("title") or {}).get("$t", "").strip()
    url = alternate_url(entry)
    published = (entry.get("published") or {}).get("$t", "")[:10]

    if not title or not url:
        return None

    # The venue archive describes performances, not publication chronology.
    # An undated/ambiguous title has no confirmed event date. Keep the
    # publication date separately; never use it to create a concert bill.
    event_date = concert_date_from_title(title)
    record = {
        "date": event_date or "",
        "publishedDate": published,
        "title": title,
        "url": url,
    }

    image = resized_blogger_image(entry)
    if image:
        record["image"] = image

    return record


def build_venue_article_associations(
    entries: Iterable[dict[str, Any]],
    known_venues: set[str] | None = None,
    *,
    include_diagnostics: bool = False,
):
    """
    Associate Electric Eye concert reviews and structured non-concert event reports
    with canonical venue identities, without changing editorial classification.

    Resolution is intentionally conservative:
    - concert reviews and strictly labeled, dated venue event reports are considered;
    - structured " @ " titles use the existing venue resolver;
    - explicitly reviewed manual exceptions are permitted;
    - unresolved titles are reported, never guessed.
    """

    known = (
        set(canonicalize_venue_metadata(VENUE_METADATA))
        if known_venues is None
        else set(known_venues)
    )

    associations = defaultdict(list)

    for venue in known:
        associations[venue]

    diagnostics = {
        "concertReviews": 0,
        "associatedReviews": 0,
        "venueEventReports": 0,
        "associatedVenueEventReports": 0,
        "unresolvedReviews": [],
        "resolvedOutsideRegistry": [],
        "unresolvedConcertDates": [],
    }

    for entry in entries:
        title = (entry.get("title") or {}).get("$t", "").strip()

        labels = [
            item.get("term", "").strip()
            for item in entry.get("category", [])
            if item.get("term", "").strip()
        ]

        kind = classify_article(title, labels)
        is_review = kind == "concert_review"
        is_venue_event = kind in {"news", "other", "interview"} and _is_structured_venue_event(title, labels)
        if not is_review and not is_venue_event:
            continue

        diagnostics["concertReviews" if is_review else "venueEventReports"] += 1

        canonical = MANUAL_REVIEW_URL_VENUES.get(alternate_url(entry)) or MANUAL_REVIEW_VENUES.get(title)

        raw_venue = ""
        city = ""

        if canonical is None:
            location = _review_location(title)

            if location is None:
                diagnostics["unresolvedReviews"].append({
                    "title": title,
                    "venue": "",
                    "city": "",
                })
                continue

            raw_venue, city = location
            canonical = resolve_venue_name(raw_venue, city)

            # SummerStage is a citywide programme. Its unqualified short
            # name refers to Rumsey Playfield only when editorial labels
            # independently locate the review in Central Park.
            if (canonical is None
                    and normalize_venue_key(raw_venue) == "summerstage"
                    and normalize_venue_key(city) in {"new york", "new york city", "nyc"}
                    and "central park" in {normalize_venue_key(label) for label in labels}):
                canonical = resolve_venue_name("SummerStage at Central Park")

        if canonical is None:
            diagnostics["unresolvedReviews"].append({
                "title": title,
                "venue": raw_venue,
                "city": city,
            })
            continue

        if canonical not in known:
            diagnostics["resolvedOutsideRegistry"].append({
                "title": title,
                "canonicalVenue": canonical,
            })
            continue

        article = _article_record(entry)
        if article is None:
            continue

        if not article["date"]:
            diagnostics["unresolvedConcertDates"].append({
                "title": article["title"], "url": article["url"],
                "publishedDate": article["publishedDate"],
            })
        associations[canonical].append(article)
        diagnostics["associatedReviews" if is_review else "associatedVenueEventReports"] += 1

    for articles in associations.values():
        articles.sort(
            key=lambda article: (
                article.get("date") or "",
                article.get("publishedDate") or "",
                article["title"].casefold(),
                article["url"],
            ),
            reverse=True,
        )

    result = dict(associations)

    if include_diagnostics:
        return result, diagnostics

    return result
