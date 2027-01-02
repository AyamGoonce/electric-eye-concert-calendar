"""Concert-specific, date-aware gallery eligibility, independent of portraits.

Only existing editorial artists are eligible. No network lookups during a
build; dated, sourced membership facts are reusable across all concert dates.
An open end denotes an ongoing membership until reviewed evidence changes it.
"""
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

MEMBERSHIP_PATH = Path(__file__).with_name("artist_membership_periods.json")


def exact_date(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
        return parsed if parsed.isoformat() == value else None
    except ValueError:
        return None


def load_membership_periods(path=MEMBERSHIP_PATH):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1 or not isinstance(data.get("periods"), list):
        raise ValueError("Invalid artist membership registry")
    return data["periods"]


def is_review(article):
    return article.get("y") == "concert_review" or article.get("reviewArchive") is True


def apply_gallery_eligibility(index, article_overrides=None, *, periods=None):
    """Emit authoritative ga lists without altering ar, da, hc, or identities.

    Period inference uses only a band's direct coverage and explicit ed, never
    publication date, inherited article associations or undated relationships.
    Optional galleryPerformers and galleryExcludedPerformers on a reviewed
    article override encode show-specific performer evidence. Any explicit
    exclusion beats both direct and period-based eligibility.
    """
    from concert_calendar.content_index import normalize_artist

    periods = load_membership_periods() if periods is None else periods
    article_overrides = article_overrides or {}
    artists = index["artists"]
    articles = index["articles"]
    by_name = {artist["n"]: slug for slug, artist in artists.items()}
    # A name collision is not a license to transfer photographs.
    if len(by_name) != len(artists):
        raise ValueError("Duplicate canonical gallery artist name")
    eligible = {slug: set() for slug in artists}
    excluded = {}
    specific = {}
    for i, article in enumerate(articles):
        if not is_review(article):
            continue
        override = article_overrides.get(article.get("pi"), {})
        excluded[i] = {normalize_artist(n) for n in
                       [*override.get("excludedArtists", []),
                        *override.get("galleryExcludedPerformers", [])]}
        specific[i] = override.get("galleryPerformers", [])

    def allow(slug, i):
        if i in excluded and normalize_artist(artists[slug]["n"]) not in excluded[i]:
            eligible[slug].add(i)

    for slug, artist in artists.items():
        for i in artist.get("da", []):
            if type(i) is int:
                allow(slug, i)
    for i, names in specific.items():
        for name in names:
            slug = by_name.get(name)
            if slug is not None:
                allow(slug, i)

    for row in periods:
        start = exact_date(row.get("from"))
        end = exact_date(row.get("through"))
        sources = row.get("sourceUrls")
        if (not start or "through" not in row
                or (row["through"] is not None and (not end or end < start))
                or not isinstance(row.get("band"), str)
                or not isinstance(row.get("member"), str)
                or row["band"] == row["member"]
                or not isinstance(sources, list) or not sources
                or any(not isinstance(url, str) or urlsplit(url).scheme != "https"
                       or not urlsplit(url).netloc for url in sources)):
            raise ValueError(f"Invalid sourced gallery membership period: {row!r}")
        band, member = by_name.get(row["band"]), by_name.get(row["member"])
        if band is None or member is None:
            continue
        for i in artists[band].get("da", []):
            if type(i) is not int or i not in excluded:
                continue
            if normalize_artist(artists[band]["n"]) in excluded[i]:
                continue
            # Explicit performance date is required, even if d/pd happens to
            # be plausible. No inference across ambiguous title date ranges.
            performed = exact_date(articles[i].get("ed"))
            if performed and start <= performed and (end is None or performed <= end):
                allow(member, i)

    for slug, artist in artists.items():
        artist["ga"] = sorted(eligible[slug])
    index.setdefault("diagnostics", {})["galleryEligibility"] = {
        "artistsWithEligibleReviews": sum(bool(ids) for ids in eligible.values()),
        "eligibleArtistReviewPairs": sum(map(len, eligible.values())),
        "additionalArtistReviewPairs": sum(
            len(ids - set(artists[slug].get("da", []))) for slug, ids in eligible.items()
        ),
    }


def apply_performance_coverage(index):
    """Expose verified concert participation without conferring editorial credit.

    ar remains the public browsing union (including counts and search).
    ra identifies the added performance-only records. da and article.a remain
    original editorial evidence; no new artist is created here. Repeated calls
    replace only previously derived links, never remove original associations.
    """
    articles = index["articles"]
    added = 0
    affected = 0
    for artist in index["artists"].values():
        original = set(artist.get("ar", [])) - set(artist.get("ra", []))
        related = set(artist.get("ga", [])) - original
        if related:
            artist["ra"] = sorted(related)
            affected += 1
            added += len(related)
        else:
            artist.pop("ra", None)
        artist["ar"] = sorted(original | related)
        identity = artist.get("identity")
        if identity is not None:
            identity["articleCount"] = len(artist["ar"])
            identity["editorialArticleCount"] = len(original)
            # Retain original articleIds/URLs as attribution evidence. The
            # derived performance IDs are a separate searchable provenance.
            if related:
                identity["relatedPerformanceArticleIds"] = [
                    articles[i]["pi"] for i in sorted(related) if articles[i].get("pi")
                ]
            else:
                identity.pop("relatedPerformanceArticleIds", None)
    stats = {"addedArtistReviewPairs": added, "artistsWithAddedReviews": affected}
    index.setdefault("diagnostics", {})["performanceCoverage"] = stats
    return stats
