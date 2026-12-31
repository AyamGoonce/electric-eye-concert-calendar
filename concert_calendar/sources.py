from copy import deepcopy
import re
import time
import unicodedata
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from concert_calendar.deduplication import deduplicate_events
from concert_calendar.deduplication import normalize_headliner
from concert_calendar.corroboration import corroborate_events
from concert_calendar.geography import (
    is_ile_de_france_event,
    normalize_event_geography,
)
from concert_calendar.genres import enrich_event_genres
from concert_calendar.event_titles import is_non_artist_event_title, is_non_music_quiz_title
from concert_calendar.promoters import normalize_event_promoters
from concert_calendar.scraper_loader import discover_scrapers_with_issues
from concert_calendar.source_retention import SourceStateError, hydrate_failed_sources
from concert_calendar.title_quality import is_placeholder_title
from concert_calendar.venues import normalize_event_venue
from concert_calendar.venues import normalize_venue_key, resolve_venue_name


IMAGE_ENRICHMENT_MODULES = ()
SOURCE_WORKERS = 4


def _load_metadata(scraper) -> dict:
    """Read optional same-run source-path provenance from a scraper."""

    getter = getattr(scraper, "get_load_metadata", None)
    metadata = getter() if callable(getter) else {
        "path": "primary",
        "fallback_source": None,
    }
    if not isinstance(metadata, dict):
        raise ValueError("get_load_metadata() must return a mapping")
    path = metadata.get("path")
    fallback_source = metadata.get("fallback_source")
    if path not in {"primary", "fallback"}:
        raise ValueError(f"unsupported source load path: {path!r}")
    if path == "fallback":
        if not isinstance(fallback_source, str) or not fallback_source.strip():
            raise ValueError("fallback load metadata requires fallback_source")
        fallback_source = fallback_source.strip()
    elif fallback_source is not None:
        raise ValueError("primary load metadata cannot name fallback_source")
    incomplete = metadata.get("incomplete", False)
    if type(incomplete) is not bool or (incomplete and path != "fallback"):
        raise ValueError("incomplete inventory requires an explicitly labelled fallback")
    return {"path": path, "fallback_source": fallback_source, "incomplete": incomplete}


def enrich_official_venue_images(events):
    """Fill blank images from exact official venue-listing identities only."""

    from importlib import import_module

    if not events:
        return events

    candidates = {}
    for module_name in IMAGE_ENRICHMENT_MODULES:
        module = import_module(module_name)
        for candidate in module.load_events():
            key = (
                candidate.date[:10],
                normalize_venue_key(candidate.venue),
                normalize_headliner(candidate.headliner),
            )
            if candidate.image_url:
                candidates.setdefault(key, candidate)

    enriched = 0
    for event in events:
        if event.image_url:
            continue
        key = (
            event.date[:10],
            normalize_venue_key(event.venue),
            normalize_headliner(event.headliner),
        )
        candidate = candidates.get(key)
        if candidate:
            event.image_url = candidate.image_url
            event.image_source = candidate.image_source
            enriched += 1
    print(f"Added {enriched} exact official venue-listing images")
    return events


@dataclass(frozen=True)
class PipelineReport:
    configured_sources: list[str]
    source_health: list[dict]
    source_counts: dict[str, int]
    source_failures: dict[str, str]
    registration_failures: dict[str, str]
    raw_count: int
    geography_normalized_count: int
    idf_count: int
    normalized_count: int
    final_count: int
    package_product_count: int
    festival_days_aggregated: int
    festival_artist_rows_collapsed: int
    opener_enriched_records: int
    billing_variants_merged: int
    artist_billing_resolution: dict
    artist_identity_catalog: dict
    unresolved_deduplication_candidates: list[dict]
    suspicious_near_duplicate_candidates: list[dict]
    genre_report: dict
    source_diagnostics: list[dict]
    retained_snapshots: dict[str, list[dict]]
    retention_details: list[dict]
    repeated_standalone_artist_evidence: dict = field(default_factory=dict)


def normalize_text_for_matching(text):
    """
    Return lowercase, accent-free text for reliable comparisons.
    """

    normalized = unicodedata.normalize("NFKD", text or "")
    normalized = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )

    return normalized.casefold()


def is_non_supported_event(title):
    """
    Return True for packages, club nights, parties and other listings
    outside the calendar's scope. Tribute acts and productions are eligible.
    """

    normalized_title = normalize_text_for_matching(title)

    party_is_concert_billing = bool(
        re.search(r"\brelease party\b", normalized_title)
        or re.search(r"\bparty\b.*\blive on tour\b", normalized_title)
        or re.match(
            r"^bloc party(?:\s*\+|$)",
            normalized_title,
        )
    )

    excluded_patterns = [
        # Club nights, parties and DJ events
        r"\bafterparty\b",
        r"\bafter party\b",
        r"\bclub night\b",
        r"\bdj set\b",
        r"\bdj night\b",
        r"\bkaraoke\b",
        r"\bdancefloor\b",
        r"\bdance floor\b",
        r"\bsoiree\b",
        r"\bdisco\b",

        # Recurring or branded nightlife formats
        r"\bjeudi disco\b",
        r"\bdancing with myself\b",
        r"\bwhere is my mind\b",
        r"\bone more time\b",
        r"\bcommon people\b",
        r"\bas it was\b",
        r"\bfriday i'm in love\b",
        r"\brock around the clock\b",
        r"\bamerican idiot\b",
        r"\btrilogie du samedi\b",
    ]

    if (
        re.search(r"\bparty\b", normalized_title)
        and not party_is_concert_billing
    ):
        return True

    return any(
        re.search(pattern, normalized_title)
        for pattern in excluded_patterns
    ) or is_ticket_product_title(title)


def is_ticket_product_title(title):
    """Identify explicit ticket products without matching artist-name tokens."""

    normalized = normalize_text_for_matching(title)
    product_patterns = (
        r"^(?:package|vip)\s+",
        r"\bpass\s+(?:1|2|3|4)\s+jours?\b",
        r"\bpass\s+(?:weekend|week-end|samedi|dimanche)\b",
        r"\b(?:weekend|week-end|day|multi-day|\d+-day)\s+pass\b",
        r"\b(?:vip|premium|hospitality)\s+"
        r"(?:package|upgrade|experience|ticket|pass)\b",
        r"\bmeet(?:-and-| and )greet(?:\s+package)?\b",
        r"\bearly[- ]entry(?:\s+(?:product|upgrade|pass))?\b",
        r"\bparking\s+(?:product|ticket|pass|add-on)\b",
        r"\b(?:ticket\s+)?(?:add-on|upgrade|resale|membership|adhesion)\s+product\b",
        r"\bupgrade\s*$",
        r"\bgeneric\s+bundle\b",
    )

    return any(re.search(pattern, normalized) for pattern in product_patterns)




# Reviewed performance-medium evidence, independent of the ticketing site's
# often misleading Pop/Variété category. This is an artist identity catalogue,
# not a date, event-ID, or venue exception. Entries require primary evidence.
# General prose classification below catches other explicitly described magic
# performances without indiscriminately rejecting songs named "Magic".
REVIEWED_NON_MUSIC_PERFORMERS = {
    "lucy darling": {
        "medium": "magic_comedy",
        "evidence": "https://tour.carisahendrix.com/show/20261012_7%3A30pm",
    },
}

EXPLICIT_NON_MUSIC_SHOW_RE = re.compile(
    r"\b(?:spectacle de magie|magic show|spectacle de mentalisme|"
    r"illusionist show|stand-up comedy show)\b"
)


def _reviewed_performance_medium(event):
    """Apply verified non-musical performer evidence to an exact source bill.

    A producer's 'Artist à Venue' presentation must resolve to the venue
    named in the same record; a different artist or unknown suffix is never
    changed. First-seen and ticket source IDs play no part in classification.
    """
    billing = normalize_text_for_matching(event.headliner or "")
    billing = " ".join(billing.split())
    known_identity = None
    if billing in REVIEWED_NON_MUSIC_PERFORMERS:
        known_identity = billing
    else:
        match = re.fullmatch(
            r"(?P<artist>.+?)\s+(?:a|au|aux)\s+(?P<venue>.+)",
            billing,
        )
        if match and match.group("artist") in REVIEWED_NON_MUSIC_PERFORMERS:
            actual = resolve_venue_name(event.venue, event.city)
            suffix = resolve_venue_name(match.group("venue"), event.city)
            if actual and suffix == actual:
                known_identity = match.group("artist")
    if known_identity:
        return REVIEWED_NON_MUSIC_PERFORMERS[known_identity]["medium"]

    # Explicit, source-provided show descriptions count as activity evidence
    # only when naming the performance format, not a generic magic metaphor.
    description = normalize_text_for_matching(event.description or "")
    if EXPLICIT_NON_MUSIC_SHOW_RE.search(description):
        return "non_music_show_description"
    return None


NON_CONCERT_TYPES = {
    "listening party", "listening session", "workshop", "masterclass",
    "conference", "talk", "lecture", "screening", "exhibition",
    "market", "fair", "quiz", "game", "open house", "meet and greet",
    # Equivalent programme categories found in French multi-purpose venues.
    "conference-debat", "debat", "table ronde", "discussion",
    "rencontre", "projection", "cine-debat", "atelier",
    "film screening", "panel discussion", "stand-up comedy",
    "spectacle d'humour", "book signing",
}


# The title can contain an organization, speaker or broadcaster in the
# headliner slot. Classify the advertised *activity* before attempting to
# identify an artist; a source's generic Pop/Rock genre is not an override.
NON_MUSIC_PROGRAMME_START_RE = re.compile(
    r"^(?:conference(?:-debat)?|table ronde|debat|cine-debat|"
    r"projection(?:-debat)?|atelier(?: de)?|rencontre avec|"
    r"discussion avec|stand[ -]up(?: comedy)?|spectacle d'humour)"
    r"\b(?=\s*[:–-]|\s+\S)"
)
MUSIC_PERFORMANCE_CUE_RE = re.compile(
    r"\b(?:concert|en concert|live music|musique live|"
    r"performance musicale|showcase musical|live set)\b"
)
OFF_AIR_DISCUSSION_CUE_RE = re.compile(
    r"\b(?:face a|quelle?|comment|pourquoi|debat|riposte|"
    r"conference|discussion|politique|ecolo|societe)\b"
)


def _programme_nonconcert_reason(event):
    """Recognize activity-led programme titles, including preserved raw titles.

    Require an explicit format, not isolated words such as 'politique',
    'discussion', or 'party' that could occur in a musician's name or song.
    Music-billed hybrid programmes remain eligible for subsequent review.
    """
    for title in (event.raw_title, event.event_title, event.headliner):
        value = " ".join(normalize_text_for_matching(title).split())
        if not value:
            continue
        if MUSIC_PERFORMANCE_CUE_RE.search(value):
            continue
        if NON_MUSIC_PROGRAMME_START_RE.match(value):
            return "non_music_programme_format"
        # 'Hors Antenne' is also used in an existing news-discussion series.
        # Require the discussion context; the name alone is not a veto.
        if re.match(r"^hors antenne\s*:", value) and (
            "?" in value or OFF_AIR_DISCUSSION_CUE_RE.search(value)
        ):
            return "non_music_discussion"
    return None


def _explicit_nonconcert_activity(event):
    """Recognize narrowly defined activities across preserved source titles.

    Normalization may replace a programme title with a person or band name;
    the original raw title and event title must still veto non-concert entries.
    Avoid searching descriptions: an actual concert may merely mention these
    activities in its publicity.
    """
    titles = (
        event.headliner, event.raw_title, event.event_title,
    )
    for title in titles:
        value = " ".join(normalize_text_for_matching(title).split())
        if not value:
            continue
        # Exact published non-concert programmes; do not reject musical
        # performances simply because their titles contain ice or Christmas.
        venue = normalize_venue_key(event.venue)
        if value == "holiday on ice" and venue == normalize_venue_key("Le Zénith Paris – La Villette"):
            return "non_music_ice_show"
        if value == "la braderie de noel" and venue == normalize_venue_key("La Felicità"):
            return "non_music_market"
        if re.match(r"^\s*\[\s*annule(?:e)?\s*\]\s*\S", value):
            return "explicit_cancelled_title"
        # Independently reviewed theatrical murder-mystery cabaret (not a
        # musical concert). Constrain to the actual event/date/venue: musical
        # cabarets and performers named "Bad Biches" remain eligible elsewhere.
        if (
            event.date[:10] == "2026-11-21"
            and normalize_venue_key(event.venue) == "les trois baudets"
            and re.fullmatch(
                r"(?:cabaret\s+)?bad\s+biches\s*[:\-]\s*"
                r"qui\s+a\s+tue\s+constance\s+palmer\s*\??",
                value,
            )
        ):
            return "non_music_theatrical_cabaret"
        if re.search(r"\b(?:sophro[\s-]?danse|bingo\s+et\s+gouter)\b", value):
            return "non_music_activity"
        if re.match(r"^hors\s+antenne\s*:\s*arret\s+sur\s+images\b", value):
            return "non_music_discussion"
        # The venue's 17 January entry is an explicitly described stand-up
        # comedy performance despite its generic Pop/Rock calendar category.
        if (
            event.date[:10] == "2027-01-17"
            and normalize_venue_key(event.venue) == "cafe de la danse"
            and re.search(r"\bpierluca\s+mariti\b", value)
        ):
            return "non_music_comedy"
        if re.search(r"\becoute\s+immersive\s+de\s+disque\b", value):
            return "non_music_listening_session"
        if re.search(r"\blancement\s+(?:du|de\s+la|d['’]un|d['’]une)\s+(?:roman\s+graphique|bd|bande\s+dessinee)\b", value):
            return "non_music_publication_launch"
    return None


def classify_event_eligibility(event):
    """Return ``(eligible, reason)`` using structured evidence first.

    This deliberately does not treat words such as DJ, party, vinyl, night,
    session, release, or festival as exclusions by themselves.
    """
    activity_reason = (
        _reviewed_performance_medium(event)
        or _explicit_nonconcert_activity(event)
        or _programme_nonconcert_reason(event)
    )
    if activity_reason:
        return False, activity_reason
    if is_placeholder_title(event.headliner):
        return False, "placeholder_title"
    if is_non_artist_event_title(event.headliner) and re.search(
        r"\bspeed[\s-]?dating\b",
        normalize_text_for_matching(event.headliner),
    ):
        return False, "non_music_social_event"
    if is_non_music_quiz_title(event.headliner):
        return False, "non_music_quiz_event"
    # Unbilled, numbered late-night editions from incomplete ticketing
    # inventories are not evidence of a concert. This is a contextual
    # evidence gate, not a blocked event/brand ID or a blanket EpNN rule.
    # A named performer, an established concert type, or genre evidence
    # prevents exclusion (DJ/live sets can qualify as musical performances).
    is_dice = set(event.source_names or []) == {"DICE"}
    source_title = normalize_text_for_matching(event.raw_title or event.headliner)
    generic_edition = bool(re.fullmatch(
        r"[a-z0-9][a-z0-9 ._'-]{1,48}\s+(?:ep#?\d{1,3}|(?:episode|edition|edicion)\s*#?\d{1,3})",
        source_title,
    ))
    has_billing = bool(event.performers or event.openers or event.co_headliners)
    has_music_evidence = bool(
        event.genre or event.genre_public or event.genres_public
        or normalize_text_for_matching(event.event_type or "") in {
            "concert", "live music", "live performance", "dj performance", "live set"
        }
    )
    if (
        is_dice and generic_edition
        and (event.start_time or "") >= "23:00"
        and not has_billing and not has_music_evidence
    ):
        return False, "unverified_late_night_edition"
    values = [event.category, *(event.tags or [])]
    normalized = {normalize_text_for_matching(value) for value in values if value}
    for value in normalized:
        if value in NON_CONCERT_TYPES:
            has_performer = bool(event.performers or event.openers or event.co_headliners)
            if not has_performer:
                return False, "non_concert_category"
    event_type = normalize_text_for_matching(event.event_type or "")
    if event_type in {"screening", "exhibition", "workshop", "conference", "talk", "lecture", "listening session", "listening party"}:
        if not (event.performers or event.openers or event.co_headliners):
            return False, "non_performance_event_type"
    if event_type in {"live performance", "concert", "live music", "dj performance", "live set"} and event.performers:
        return True, None
    if is_non_supported_event(event.headliner):
        return False, "legacy_title_exclusion"
    return True, None


def filter_eligible_retained_events(retained_events):
    """Apply current eligibility rules to prior-source retention snapshots.

    The first eligibility pass precedes source-state hydration, so newly
    excluded categories must not be reintroduced by older saved records.
    """
    eligible_events = []
    for retained in retained_events:
        eligible, reason = classify_event_eligibility(retained)
        if eligible:
            eligible_events.append(retained)
        else:
            print(
                f"Excluded retained unsupported event: {retained.headliner} "
                f"(reason={reason})",
                flush=True,
            )
    return eligible_events


def suppress_reconciled_retained_overlaps(
    fresh_events, retained_events, source_health,
):
    """Keep live evidence authoritative when historic billing makes a replay duplicate.

    The first retention check runs before historical billing restoration.
    That restoration can establish the same artist identity across a source
    headline and a retained listing, so recheck exact physical performances
    before final deduplication. Never merge stale metadata into a live record.
    """
    from copy import deepcopy
    from collections import defaultdict

    by_date_venue = defaultdict(list)
    for fresh in fresh_events:
        by_date_venue[(fresh.date[:10], normalize_venue_key(fresh.venue))].append(fresh)
    health = {item["source_name"]: item for item in source_health}
    result = []
    suppressed = []
    for retained in retained_events:
        source = (retained.source_names or [None])[0]
        candidates = by_date_venue.get(
            (retained.date[:10], normalize_venue_key(retained.venue)), []
        )
        matching = [
            fresh for fresh in candidates
            if len(deduplicate_events([deepcopy(fresh), deepcopy(retained)])) == 1
        ]
        if not matching:
            result.append(retained)
            continue
        # Equivalent independently sourced live evidence wins. Current rows
        # from a partial source also supersede their own stale snapshots.
        suppressed.append(retained)
        if source in health:
            health[source]["fallback_suppressed_count"] += 1
            health[source]["fallback_event_count"] = max(
                0, health[source]["fallback_event_count"] - 1
            )
        print(
            f"SOURCE RETENTION | suppressed post-reconciliation overlap | "
            f"source={source} date={retained.date[:10]} "
            f"artist={retained.headliner} venue={retained.venue}",
            flush=True,
        )
    return result, suppressed


def reconcile_late_retention_collisions(
    input_rows, merged_rows, eligible_retained, canonical_fresh,
    source_health, *, billing_identity_catalog=None,
):
    """Retry a demonstrated late merge using exclusively current evidence.

    A pairwise retained/live comparison can miss identity equivalence that
    requires a third source. Never clean the already merged event in place:
    its source names, ticket URL, artists and other fields may contain stale
    data. Instead discard the proven overlapping *input* snapshot and run
    the complete deduplication again on independent deep copies.

    Fail closed unless exactly one retained input and an independently
    canonicalized fresh event identify the same date, room and headliner.
    This deliberately does not resolve ambiguous lineups or venue moves.
    """
    from .event_state import canonical_event_identity

    failed = {
        record["source_name"] for record in source_health
        if record["status"] == "failed"
    }
    healthy = {
        record["source_name"] for record in source_health
        if record["status"] != "failed"
    }
    mixed = [
        row for row in merged_rows
        if set(row.source_names or []) & failed
        and set(row.source_names or []) & healthy
    ]
    if not mixed:
        return merged_rows, [], None

    retained_ids = {id(row) for row in eligible_retained}
    to_remove = {}
    for merged in mixed:
        key = canonical_event_identity(merged)
        # Do not require fresh-only canonicalization to prove uniqueness at
        # this point: final reconciliation can resolve a billing title using
        # combined evidence that the earlier fresh-only pass did not yet
        # normalize. The clean *rebuilt result* below is the authority.
        #
        # First use exact canonical identity. As a guarded fallback, permit
        # precisely one failed-source snapshot on the same physical date and
        # venue. Never discard an arbitrary one of several stale candidates.
        same_room = [
            row for row in input_rows
            if id(row) in retained_ids
            and set(row.source_names or []) & failed
            and (set(row.source_names or []) & set(merged.source_names or []))
            and row.date[:10] == merged.date[:10]
            and normalize_venue_key(row.venue) == normalize_venue_key(merged.venue)
        ]
        exact = [
            row for row in same_room
            if canonical_event_identity(row) == key
        ]
        if len(exact) == 1:
            possibilities = exact
        elif len(exact) == 0 and len(same_room) == 1:
            possibilities = same_room
        else:
            possibilities = []
        if len(possibilities) != 1:
            raise SourceStateError(
                "Late retained collision cannot isolate one stale snapshot: "
                f"{merged.date[:10]} {merged.headliner} — {merged.venue} "
                f"(exact={len(exact)}, same_room={len(same_room)})"
            )
        to_remove[id(possibilities[0])] = possibilities[0]

    clean_inputs = [
        deepcopy(row) for row in input_rows if id(row) not in to_remove
    ]
    diagnostics = {}
    cleaned = deduplicate_events(
        clean_inputs,
        diagnostics=diagnostics,
        billing_identity_catalog=billing_identity_catalog,
    )
    for merged in mixed:
        key = canonical_event_identity(merged)
        corroborated = [
            row for row in cleaned
            if canonical_event_identity(row) == key
            and not (set(row.source_names or []) & failed)
            and set(row.source_names or []) & healthy
        ]
        # Suppression is permitted only after deduplication independently
        # recreates exactly one *current* physical performance. This prevents
        # treating an unrelated billing title or a venue move as equivalent.
        if len(corroborated) != 1:
            raise SourceStateError(
                "Late retained collision lacks unique independent current "
                f"evidence after clean rebuild: {merged.date[:10]} "
                f"{merged.headliner} — {merged.venue} "
                f"(matching_fresh={len(corroborated)})"
            )
        surviving_sources = set(corroborated[0].source_names or [])
        original_current_sources = set(merged.source_names or []) & healthy
        if not original_current_sources.issubset(surviving_sources):
            raise SourceStateError(
                "Late retained collision lost independent source evidence: "
                f"{merged.date[:10]} {merged.headliner} — {merged.venue}"
            )
    if any(
        set(row.source_names or []) & failed
        and set(row.source_names or []) & healthy
        for row in cleaned
    ):
        raise SourceStateError(
            "Mixed failed and current provenance persists after isolated retry"
        )

    by_source = {
        entry["source_name"]: entry for entry in source_health
    }
    for old in to_remove.values():
        for source in set(old.source_names or []) & failed:
            health = by_source[source]
            health["fallback_suppressed_count"] = (
                health.get("fallback_suppressed_count", 0) + 1
            )
            health["fallback_event_count"] = max(
                0, health.get("fallback_event_count", 0) - 1
            )
            print(
                "SOURCE RETENTION | suppressed late multi-source overlap | "
                f"source={source} date={old.date[:10]} "
                f"artist={old.headliner} venue={old.venue}",
                flush=True,
            )
    return cleaned, list(to_remove.values()), diagnostics


def load_events_with_report(
    *,
    scraper_attempts: int = 3,
    retry_delay_seconds: float = 2.0,
    prior_source_state: dict | None = None,
    now: datetime | None = None,
    billing_identity_catalog: dict[str, str] | None = None,
    published_billing_rows: list[dict] | None = None,
):
    now = now or datetime.now(timezone.utc)
    raw_events = []
    source_health = []
    source_counts = {}
    source_failures = {}
    source_diagnostics = []
    source_phase_started = time.perf_counter()
    print("PHASE START | source_loading", flush=True)
    scrapers, registration_failures = discover_scrapers_with_issues()

    def fetch_source(scraper):
        # Each worker owns its records, health, and diagnostic snapshot.
        raw_events = []
        source_health = []
        source_counts = {}
        source_failures = {}
        source_diagnostics = []
        print(f"Loading {scraper.SOURCE_NAME}...")

        scraper_events = None
        load_metadata = {"path": None, "fallback_source": None}
        last_error = None
        attempts_made = 0
        source_started = time.perf_counter()

        for attempt in range(1, scraper_attempts + 1):
            attempts_made = attempt
            attempt_started = time.perf_counter()
            try:
                loaded_events = scraper.load_events()
                loaded_metadata = _load_metadata(scraper)
                scraper_events = loaded_events
                load_metadata = loaded_metadata
                # A completed retry is healthy even when it legitimately
                # returns an empty inventory. An earlier exception must not
                # turn that successful result into a failed-source fallback.
                last_error = None
                if scraper_events or attempt == scraper_attempts:
                    elapsed = max(0.0, time.perf_counter() - attempt_started)
                    print(
                        f"SOURCE ATTEMPT | {scraper.SOURCE_NAME} | attempt={attempt} | "
                        f"status={'success' if scraper_events else 'empty'} | "
                        f"records={len(scraper_events or [])} | elapsed={elapsed:.2f}s",
                        flush=True,
                    )
                    break
                elapsed = max(0.0, time.perf_counter() - attempt_started)
                print(
                    f"SOURCE ATTEMPT | {scraper.SOURCE_NAME} | attempt={attempt} | "
                    f"status=empty | records=0 | elapsed={elapsed:.2f}s | "
                    "reason=unexpected_empty",
                    flush=True,
                )
                print(
                    f"Attempt {attempt}/{scraper_attempts} returned zero events "
                    f"for {scraper.SOURCE_NAME}"
                )
                if retry_delay_seconds:
                    time.sleep(retry_delay_seconds * attempt)
            except Exception as error:  # Individual sources must not hide the run report.
                last_error = error
                elapsed = max(0.0, time.perf_counter() - attempt_started)
                print(
                    f"SOURCE ATTEMPT | {scraper.SOURCE_NAME} | attempt={attempt} | "
                    f"status=exception | elapsed={elapsed:.2f}s | "
                    f"reason={type(error).__name__}: {error}",
                    flush=True,
                )
                print(
                    f"Attempt {attempt}/{scraper_attempts} failed for "
                    f"{scraper.SOURCE_NAME}: {error}"
                )
                if attempt < scraper_attempts:
                    delay = retry_delay_seconds * attempt
                    policy = getattr(scraper, "retry_delay_for_error", None)
                    if callable(policy):
                        delay = policy(error, attempt, retry_delay_seconds)
                    # Keep any source-specific backoff bounded; no last-attempt sleep.
                    delay = max(0.0, min(float(delay), 30.0))
                    if delay:
                        print(
                            f"SOURCE BACKOFF | {scraper.SOURCE_NAME} | "
                            f"attempt={attempt} | seconds={delay:.1f}",
                            flush=True,
                        )
                        time.sleep(delay)

        if not scraper_events and last_error is not None:
            source_failures[scraper.SOURCE_NAME] = (
                f"{type(last_error).__name__}: {last_error}"
            )
        elif not scraper_events and not getattr(scraper, "ALLOW_EMPTY", False):
            # A successful HTTP response is not evidence of a genuinely empty
            # programme. Preserve last-known-good source state after retries,
            # rather than aborting publication of every healthy source.
            source_failures[scraper.SOURCE_NAME] = (
                f"Unexpected empty inventory after {attempts_made} attempts"
            )
        if scraper_events is None:
            scraper_events = []

        for event in scraper_events:
            event.source_names = [scraper.SOURCE_NAME]
            if event.genre:
                event.genre_source = scraper.SOURCE_NAME
                event.genre_evidence = [{
                    "raw": event.genre,
                    "source": scraper.SOURCE_NAME,
                }]

        get_diagnostics = getattr(scraper, "get_diagnostics", None)
        if callable(get_diagnostics):
            try:
                for diagnostic in get_diagnostics()[:200]:
                    source_diagnostics.append({
                        "source_name": scraper.SOURCE_NAME,
                        **diagnostic,
                    })
            except Exception as error:
                source_diagnostics.append({
                    "source_name": scraper.SOURCE_NAME,
                    "diagnostic_error": f"{type(error).__name__}: {error}",
                })

        print(f"→ {len(scraper_events)} events loaded")
        print()

        source_status = (
            "failed" if scraper.SOURCE_NAME in source_failures
            else "ok" if scraper_events else "empty"
        )
        print(
            f"SOURCE COMPLETE | {scraper.SOURCE_NAME} | status={source_status} | "
            f"attempts={attempts_made} | records={len(scraper_events)} | "
            f"elapsed={max(0.0, time.perf_counter() - source_started):.2f}s | "
            f"load_path={load_metadata['path'] or 'unavailable'}",
            flush=True,
        )

        source_counts[scraper.SOURCE_NAME] = len(scraper_events)
        source_health.append({
            "source_name": scraper.SOURCE_NAME,
            "module": scraper.__name__,
            "status": (
                "failed" if scraper.SOURCE_NAME in source_failures
                else "ok" if scraper_events else "empty"
            ),
            "future_event_count": len(scraper_events),
            "error": source_failures.get(scraper.SOURCE_NAME),
            "allow_empty": bool(getattr(scraper, "ALLOW_EMPTY", False)),
            "attempt_count": attempts_made,
            "retry_count": max(0, attempts_made - 1),
            "fresh_event_count": len(scraper_events),
            "load_path": load_metadata["path"],
            "fallback_source": load_metadata["fallback_source"],
            "incomplete_fallback": load_metadata.get("incomplete", False),
            "fallback_event_count": 0,
            "last_successful_at": None,
        })
        raw_events.extend(scraper_events)

        return raw_events, source_health, source_counts, source_failures, source_diagnostics

    # map yields in configured order, regardless of completion order.
    with ThreadPoolExecutor(max_workers=SOURCE_WORKERS) as executor:
        for records, health, counts, failures, diagnostics in executor.map(fetch_source, scrapers):
            raw_events.extend(records)
            source_health.extend(health)
            source_counts.update(counts)
            source_failures.update(failures)
            source_diagnostics.extend(diagnostics)
    for diagnostic in corroborate_events(raw_events):
        source_diagnostics.append({
            "source_name": diagnostic.pop("source", "corroboration"),
            **diagnostic,
        })
    print(
        f"PHASE COMPLETE | source_loading | elapsed={max(0.0, time.perf_counter() - source_phase_started):.2f}s",
        flush=True,
    )

    phase_started = time.perf_counter()
    print("PHASE START | normalization_geography", flush=True)
    geography_normalized_events = []

    for event in raw_events:
        normalize_event_geography(event)
        geography_normalized_events.append(event)

    ile_de_france_events = []
    package_product_count = 0

    for event in geography_normalized_events:
        if is_ticket_product_title(event.headliner):
            package_product_count += 1

        eligible, eligibility_reason = classify_event_eligibility(event)
        if not eligible:
            print(
                "Excluded unsupported event: "
                f"{event.headliner} (reason={eligibility_reason})"
            )
            continue

        if not is_ile_de_france_event(event):
            print(
                "Excluded outside Île-de-France: "
                f"{event.headliner} — {event.city}"
            )
            continue

        ile_de_france_events.append(event)

    print(
        f"PHASE COMPLETE | normalization_geography | elapsed={max(0.0, time.perf_counter() - phase_started):.2f}s",
        flush=True,
    )
    phase_started = time.perf_counter()
    print("PHASE START | deduplication", flush=True)

    normalized_events = []

    for event in ile_de_france_events:
        normalize_event_venue(event)
        normalize_event_promoters(event)
        normalized_events.append(event)

    # An Alias outage does not erase independent venue listings. Record exact
    # first-party overlap before replaying failed-source snapshots, without
    # changing event ownership or promoter provenance.
    from concert_calendar.alias_coverage import alias_official_overlap
    coverage_diagnostics = alias_official_overlap(
        prior_source_state, source_health, normalized_events, now=now,
    )
    source_diagnostics.extend(coverage_diagnostics)
    for item in coverage_diagnostics:
        if item["kind"] == "official_venue_coverage_summary":
            print(
                "ALIAS OFFICIAL COVERAGE | "
                f"prior={item['prior_future_events']} "
                f"venue_verified={item['independently_covered']} "
                f"unverified={item['not_independently_verified']}",
                flush=True,
            )

    retained_events, retained_snapshots, retention_details = hydrate_failed_sources(
        prior_source_state, source_health, normalized_events, now=now,
    )
    for health in source_health:
        if health["status"] == "partial":
            ratio = health["fallback_inventory_ratio"]
            ratio_text = f"{ratio:.0%}" if ratio is not None else "n/a (no prior inventory)"
            print(
                f"SOURCE RETENTION | {health['source_name']} | status=partial | "
                f"load_path={health['load_path']} | "
                f"fresh={health['fallback_current_event_count']} | "
                f"prior={health['fallback_prior_event_count']} | "
                f"retained={health['fallback_event_count']} | "
                f"ratio={ratio_text}",
                flush=True,
            )
    eligible_retained = filter_eligible_retained_events(retained_events)
    retained_original_titles = {
        id(row): normalize_headliner(row.headliner)
        for row in eligible_retained
    }
    normalized_events.extend(eligible_retained)

    enrich_official_venue_images(normalized_events)

    from concert_calendar.historical_billing import restore_published_billing
    historical_audit = restore_published_billing(
        normalized_events, published_billing_rows,
    )
    print("HISTORICAL BILLING | restored={0} conflicts={1} ambiguous={2}".format(
        len(historical_audit["restored"]),
        len(historical_audit["conflicts"]),
        len(historical_audit["ambiguous"]),
    ), flush=True)
    # Persist detailed records in the existing production report pipeline,
    # without adding another state file, service or deployment component.
    # This makes every conflict and ambiguous match inspectable in the
    # published workflow report rather than logging only aggregate counts.
    for kind in ("restored", "conflicts", "ambiguous"):
        for item in historical_audit[kind]:
            source_diagnostics.append({
                "source_name": "Historical billing reconciliation",
                "kind": kind,
                **item,
            })

    # The historical billing pass can expose identity equivalence that did
    # not exist during initial source-state hydration. Suppress those stale
    # copies before deduplication, while retaining source-state snapshots.
    retained_ids = {id(row) for row in eligible_retained}
    fresh_rows = [row for row in normalized_events if id(row) not in retained_ids]
    # Run the *same* canonical billing passes on live records before deciding
    # whether an old failed-source snapshot is independently covered. A
    # cross-source live bill may only acquire its canonical artist identity
    # after a multi-record reconciliation; comparing individual raw fresh
    # cards to the retained row would miss that relationship and later allow
    # final deduplication to mix failed and healthy provenance.
    #
    # This is a read-only evidence pass over copies. Stale records cannot
    # contribute billing, time, ticket or genre evidence to fresh records.
    canonical_fresh = deduplicate_events(
        [deepcopy(row) for row in fresh_rows],
        billing_identity_catalog=billing_identity_catalog,
    )
    reconciled_retained, suppressed_rows = suppress_reconciled_retained_overlaps(
        [*fresh_rows, *canonical_fresh], eligible_retained, source_health,
    )
    if suppressed_rows:
        retained_ids_to_remove = {id(row) for row in suppressed_rows}
        normalized_events = [
            row for row in normalized_events
            if id(row) not in retained_ids_to_remove
        ]
        # The record remains a dormant last-known-good snapshot; only its
        # public copy is suppressed. This maintains bounded fallback coverage.
        suppressed_keys = {
            (
                row.source_names[0], row.date[:10],
                normalize_venue_key(row.venue),
                retained_original_titles[id(row)],
            )
            for row in suppressed_rows if row.source_names
        }
        retention_details = [
            detail for detail in retention_details
            if (
                detail["source"], detail["date"],
                normalize_venue_key(detail["venue"]),
                normalize_headliner(detail["headliner"]),
            ) not in suppressed_keys
        ]

    deduplication_diagnostics = {}
    # Reconciliation mutates its input rows. Keep original fresh/retained
    # provenance separate so a late retry cannot inherit stale merged fields.
    deduplicated_events = deduplicate_events(
        [deepcopy(row) for row in normalized_events],
        diagnostics=deduplication_diagnostics,
        billing_identity_catalog=billing_identity_catalog,
    )
    deduplicated_events, late_suppressed, clean_diagnostics = (
        reconcile_late_retention_collisions(
            normalized_events, deduplicated_events, eligible_retained,
            canonical_fresh, source_health,
            billing_identity_catalog=billing_identity_catalog,
        )
    )
    if late_suppressed:
        suppressed_keys = {
            (row.source_names[0], row.date[:10],
             normalize_venue_key(row.venue),
             retained_original_titles[id(row)])
            for row in late_suppressed if row.source_names
        }
        retention_details = [
            item for item in retention_details
            if (
                item["source"], item["date"],
                normalize_venue_key(item["venue"]),
                normalize_headliner(item["headliner"]),
            ) not in suppressed_keys
        ]
        deduplication_diagnostics = clean_diagnostics

    # The official venue programme can identify the performing artist behind
    # a ticketing page that names only a work. Apply this after all dedup merges
    # so no later identity reconciliation can restore the work as the artist.
    # Records are independent source-attributed evidence, not scraper patches.
    from concert_calendar.official_programmes import apply_official_programme_credits
    programme_report = apply_official_programme_credits(deduplicated_events)
    for kind, items in programme_report.items():
        for record in items:
            source_diagnostics.append({
                "source_name": "Official venue programme credits",
                "kind": kind,
                **record,
            })
    print(
        "OFFICIAL PROGRAMME CREDITS | corrected={0} ambiguous={1} skipped={2}".format(
            len(programme_report["corrected"]),
            len(programme_report["ambiguous"]),
            len(programme_report["skipped"]),
        ),
        flush=True,
    )
    # A second gate is essential: billing reconciliation can turn an activity
    # title into an apparent performer and can inherit misleading source roles.
    # Keep eligibility independent of artist identification.
    publishable_events = []
    for event in deduplicated_events:
        eligible, reason = classify_event_eligibility(event)
        if eligible:
            publishable_events.append(event)
        else:
            print(
                f"Excluded post-normalization unsupported event: {event.headliner} "
                f"(reason={reason})",
                flush=True,
            )
    deduplicated_events = publishable_events

    # Cross-source schedules occasionally contradict one another even when
    # every individual scraper transcribes its upstream date correctly.
    # Quarantine only strong multi-night contradictions with independent
    # same-venue bookings; never silently rewrite a performance date.
    from concert_calendar.schedule_conflicts import quarantine_conflicting_series_dates
    deduplicated_events, schedule_conflicts = quarantine_conflicting_series_dates(
        deduplicated_events,
    )
    for item in schedule_conflicts:
        source_diagnostics.append({
            "source_name": "Cross-source schedule reconciliation",
            **item,
        })
    if schedule_conflicts:
        print(
            f"SCHEDULE DATE CONFLICTS | quarantined={len(schedule_conflicts)}",
            flush=True,
        )

    # Interpret official admission after all merges (including retained or
    # ticketing-source records) so exhausted priority passes cannot be
    # misreported as sold-out admission. No additional network requests.
    from concert_calendar.admission_policy import apply_supersonic_admission_policy
    admission_corrections = []
    for event in deduplicated_events:
        diagnostic = apply_supersonic_admission_policy(event)
        if diagnostic:
            admission_corrections.append(diagnostic)
    source_diagnostics.extend(admission_corrections)
    if admission_corrections:
        print(
            f"SUPERSONIC ADMISSION | corrected={len(admission_corrections)} | "
            f"priority_pass_exhausted={sum(item['kind'] == 'priority_pass_exhaustion_not_admission' for item in admission_corrections)}",
            flush=True,
        )

    failed_names = {item["source_name"] for item in source_health if item["status"] == "failed"}
    healthy_names = {item["source_name"] for item in source_health if item["status"] != "failed"}
    for event in deduplicated_events:
        names = set(event.source_names or [])
        if names & failed_names and names & healthy_names:
            raise SourceStateError(
                "Retained failed-source row merged with healthy current evidence: "
                f"{event.date[:10]} {event.headliner} — {event.venue}"
            )
    print(
        f"PHASE COMPLETE | deduplication | elapsed={max(0.0, time.perf_counter() - phase_started):.2f}s",
        flush=True,
    )
    # Fresh explicit support evidence arrives from the independent daily
    # research job. No network calls here and no change to physical identity.
    from concert_calendar.lineup_research import apply_configured_evidence
    lineup_additions = apply_configured_evidence(deduplicated_events)
    for record in lineup_additions:
        source_diagnostics.append({
            "source_name": "Lineup enrichment",
            "kind": "explicit_support_added",
            **record,
        })
    print(f"LINEUP ENRICHMENT | applied={len(lineup_additions)}", flush=True)
    print("PHASE START | genre_processing", flush=True)
    genre_started = time.perf_counter()
    genre_report = enrich_event_genres(deduplicated_events)
    print(
        f"PHASE COMPLETE | genre_processing | elapsed={max(0.0, time.perf_counter() - genre_started):.2f}s",
        flush=True,
    )

    print()
    print(f"Created {len(raw_events)} raw ConcertEvent records")
    print(
        f"Geography-normalized "
        f"{len(geography_normalized_events)} ConcertEvent records"
    )
    print(
        f"Created {len(ile_de_france_events)} "
        "Île-de-France ConcertEvent records before "
        "venue and promoter normalization"
    )
    print(
        f"Normalized {len(normalized_events)} "
        "Île-de-France ConcertEvent records"
    )
    print(
        f"Created {len(deduplicated_events)} "
        "Île-de-France ConcertEvent records after deduplication"
    )

    report = PipelineReport(
        configured_sources=[scraper.SOURCE_NAME for scraper in scrapers],
        source_health=source_health,
        source_counts=source_counts,
        source_failures=source_failures,
        registration_failures=registration_failures,
        raw_count=len(raw_events),
        geography_normalized_count=len(geography_normalized_events),
        idf_count=len(ile_de_france_events),
        normalized_count=len(normalized_events),
        final_count=len(deduplicated_events),
        package_product_count=package_product_count,
        festival_days_aggregated=deduplication_diagnostics.get(
            "festival_days_aggregated", 0
        ),
        festival_artist_rows_collapsed=deduplication_diagnostics.get(
            "festival_artist_rows_collapsed", 0
        ),
        opener_enriched_records=deduplication_diagnostics.get(
            "opener_enriched_records", 0
        ),
        billing_variants_merged=deduplication_diagnostics.get(
            "billing_variants_merged", 0
        ),
        artist_billing_resolution=deduplication_diagnostics.get(
            "artist_billing_resolution", {}
        ),
        artist_identity_catalog=deduplication_diagnostics.get(
            "artist_identity_catalog", {}
        ),
        repeated_standalone_artist_evidence=deduplication_diagnostics.get(
            "repeated_standalone_artist_evidence", {}
        ),
        unresolved_deduplication_candidates=deduplication_diagnostics.get(
            "unresolved_candidates", []
        ),
        suspicious_near_duplicate_candidates=deduplication_diagnostics.get(
            "suspicious_near_duplicates", []
        ),
        genre_report=genre_report,
        source_diagnostics=source_diagnostics[:1000],
        retained_snapshots=retained_snapshots,
        retention_details=retention_details,
    )

    return deduplicated_events, report


def load_events():
    events, _ = load_events_with_report()
    return events
