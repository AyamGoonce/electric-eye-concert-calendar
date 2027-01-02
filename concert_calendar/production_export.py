from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import urlparse

from concert_calendar.models import ConcertEvent
from concert_calendar import archive_seo as seo
from concert_calendar.content_index import slugify, _genre_only_identity, load_artist_identity_overrides
from concert_calendar.event_images import repeated_generic_image_urls
from concert_calendar.genres import PUBLIC_GENRES, map_raw_genre, map_raw_genres, event_detail_genres
from concert_calendar.event_state import canonical_event_identity, assign_performance_identities


DEFAULT_OUTPUT_PATH = "output/production_calendar.html"
DEFAULT_INTEGRATION_DIR = "output/blogger_prototype"
STATIC_DIR = Path(__file__).with_name("static")
RENDERER_PATH = STATIC_DIR / "calendar-renderer.js"
STYLES_PATH = STATIC_DIR / "calendar.css"
SUPPORTING_STATIC_ASSETS = (
    "artist-page.js", "artist-page.css", "artist-autolinker.js", "artist.html",
    "genre-page.js",
    "coverage-page.js", "coverage.html",
    "archive-index.js", "archive-index.css",
)

ARTIST_SORT_OVERRIDES = {
    "a perfect circle": "Perfect Circle",
    "an pierle": "An Pierlé",
}
VENUE_SORT_OVERRIDES: dict[str, str] = {}

def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )

    return re.sub(r"\s+", " ", normalized.casefold()).strip()


def alphabetical_sort_key(
    value: str,
    overrides: dict[str, str] | None = None,
) -> str:
    """Return a conservative, article-aware key without changing display text."""

    normalized = normalize_text(value)
    override = (overrides or {}).get(normalized)

    if override is not None:
        return normalize_text(override)

    return re.sub(
        r"^(?:(?:the|a|an|le|la|les)\s+|l['’]\s*)",
        "",
        normalized,
    )


def parse_event_date(value: str) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def safe_ticket_url(value: str | None) -> str | None:
    if not value:
        return None

    parsed = urlparse(value)

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    return value


def safe_image_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value)
    lowered = (parsed.path + "?" + parsed.query).casefold()
    if parsed.scheme != "https" or not parsed.netloc:
        return None
    if any(marker in lowered for marker in (
        "tracking", "pixel", "spacer", "placeholder", "default-image",
        "default_image", "logo.", "/logo/", "favicon",
    )):
        return None
    return value


def genre_categories(value: str | None) -> list[str]:
    return map_raw_genres(value)


_PUBLIC_FORMAT_TAG_RE = re.compile(
    r"</?(?:a|div|span|p|br|strong|em)\b[^>]*>", re.IGNORECASE,
)


def _public_display_label(value: str) -> str:
    """Remove presentation-only markup without altering source identities.

    Scraped artist/venue labels sometimes retain HTML formatting or embedded
    line breaks. These characters are not part of an artist's identity. Keep
    the original values in source/event state; clean only renderer text.
    Unknown markup and embedded URLs still fail strict publication validation.
    """
    clean = html.unescape(value or "")
    clean = _PUBLIC_FORMAT_TAG_RE.sub(" ", clean)
    return re.sub(r"\s+", " ", clean).strip()


def _artist_display_case(name: str) -> str:
    """
    Return canonical public casing for a performer/bill.

    Mixed-case names are preserved. ALL-CAPS source shouting falls back to
    word-initial capitalization unless the artist has an explicitly verified
    display spelling.
    """
    letters = [
        character
        for character in name
        if character.isalpha()
    ]
    is_all_caps = bool(letters) and all(
        not character.islower()
        for character in letters
    )

    if not is_all_caps:
        return name

    # Local import avoids coupling module initialization.
    from concert_calendar.deduplication import (
        VERIFIED_ARTIST_DISPLAY_NAMES,
        normalize_artist_component,
    )

    return VERIFIED_ARTIST_DISPLAY_NAMES.get(
        normalize_artist_component(name),
        name if len(letters) <= 4 else re.sub(r"(['’])S\b", r"\1s", name.title()),
    )


def _display_title_parts(event: ConcertEvent) -> tuple[str, str | None]:
    """Format canonical semantics; never discover artists during export."""
    return event.headliner, event.event_title


def event_to_data(event: ConcertEvent, rejected_images: set[str] | None = None, public_id: str | None = None) -> dict:
    # Aggregator artwork is not an official event/venue fallback.  DICE remains
    # useful for gap-filling event data, but its images are not published.
    image = (
        None if event.image_source == "DICE" or event.image_url in (rejected_images or set())
        else safe_image_url(event.image_url)
    )
    display_headliner, display_event_title = _display_title_parts(event)
    display_headliner = _public_display_label(_artist_display_case(display_headliner))

    display_openers = [
        _public_display_label(_artist_display_case(artist))
        for artist in (event.openers or [])
    ]

    # Canonical headliner and co-headliners are separate entities. Only remove
    # an exact repeated identity, never split an artist name on punctuation.
    display_bill_components = {" ".join(display_headliner.casefold().split())}

    display_co_headliners = [
        _public_display_label(_artist_display_case(artist))
        for artist in (event.co_headliners or [])
        if " ".join(artist.casefold().split())
        not in display_bill_components
    ]

    detail_genres = event_detail_genres(event)

    return {
        "d": event.date[:10],
        "h": display_headliner,
        "o": display_openers,
        **({"ch": display_co_headliners} if display_co_headliners else {}),
        "v": _public_display_label(event.venue),
        "c": _public_display_label(event.city),
        "x": (
            event.genres_public if event.genres_public else
            [event.genre_public] if event.genre_public else
            ([] if event.genre_evidence is not None or event.festival_name else genre_categories(event.genre))
        ),
        **({"gx": detail_genres} if detail_genres else {}),
        "p": event.promoters or [],
        "t": safe_ticket_url(event.ticket_url),
        "f": bool(event.festival_name),
        **({"fn": event.festival_name} if event.festival_name else {}),
        "so": bool(event.sold_out),
        "fs": event.first_seen or "1970-01-01T00:00:00Z",
        "i": public_id or getattr(event, "_public_id", None) or canonical_event_identity(event)[:16],
        "ts": event.ticket_status or ("sold_out" if event.sold_out else ("tickets" if safe_ticket_url(event.ticket_url) else None)),
        "st": event.start_time,
        **({"an": event.announced_at} if event.announced_at else {}),
        **({"et": display_event_title} if display_event_title else {}),
        **({"sn": event.series_name} if event.series_name else {}),
        **({"im": image} if image else {}),
        **({"is": event.image_source} if image and event.image_source else {}),
        **({"ee": event.electric_eye_links} if event.electric_eye_links else {}),
    }


def _sunset_sunside_public_key(event: ConcertEvent) -> tuple | None:
    """Identify one Sunset/Sunside ticket product without merging performances."""

    venue = normalize_text(event.venue)
    ticket = safe_ticket_url(event.ticket_url)
    if not venue.startswith("sunset/sunside") or not ticket:
        return None

    parsed = urlparse(ticket)
    normalized_ticket = parsed._replace(
        path=re.sub(r"/+", "/", parsed.path).rstrip("/"),
        fragment="",
    ).geturl()
    return (
        event.date[:10],
        venue,
        normalize_text(event.headliner),
        normalized_ticket,
    )


def _collapse_sunset_sunside_public_events(
    events: list[ConcertEvent],
) -> list[ConcertEvent]:
    """Expose one public row when one Sunset ticket covers several sessions."""

    grouped: dict[tuple, list[ConcertEvent]] = {}
    for event in events:
        key = _sunset_sunside_public_key(event)
        if key is not None:
            grouped.setdefault(key, []).append(event)

    output: list[ConcertEvent] = []
    emitted = set()
    for event in events:
        key = _sunset_sunside_public_key(event)
        if key is None:
            output.append(event)
            continue
        if key in emitted:
            continue
        emitted.add(key)
        group = grouped[key]
        if len(group) == 1:
            output.append(event)
            continue

        # Work on a copy so internal performance records and IDs stay distinct.
        # The shared ticket page offers the available sessions, so session time
        # is intentionally omitted from the single public calendar entry.
        representative = deepcopy(min(group, key=lambda item: item.start_time or "99:99"))
        representative.start_time = None
        representative.sold_out = all(item.sold_out for item in group)
        if not representative.sold_out and any(
            item.ticket_status == "tickets" for item in group
        ):
            representative.ticket_status = "tickets"
        output.append(representative)

    return output


def prepare_upcoming_events(
    events: list[ConcertEvent],
    today: date | None = None,
) -> list[dict]:
    """Keep current/future events and sort them deterministically."""

    cutoff = today or date.today()
    upcoming = []

    for event in events:
        event_date = parse_event_date(event.date)

        if event_date is None or event_date < cutoff:
            continue

        upcoming.append((event_date, event))

    upcoming.sort(
        key=lambda item: (
            item[0],
            normalize_text(item[1].headliner),
            normalize_text(item[1].venue),
            normalize_text(item[1].city),
        )
    )

    upcoming_events = [event for _, event in upcoming]
    rejected_images = repeated_generic_image_urls(upcoming_events)
    # State reconciliation normally assigns these first. Standalone exports use
    # the same deterministic allocator rather than a separate collision policy.
    if any(not getattr(event, "_state_identity", None) for event in upcoming_events):
        assign_performance_identities(upcoming_events, preserve_public_ids=True)
    public_events = _collapse_sunset_sunside_public_events(upcoming_events)
    return [event_to_data(event, rejected_images) for event in public_events]


def serialize_data(value: object) -> str:
    serialized = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return (
        serialized.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def read_renderer() -> str:
    return RENDERER_PATH.read_text(encoding="utf-8")


def read_styles() -> str:
    return STYLES_PATH.read_text(encoding="utf-8")


def build_data_asset(
    events: list[dict],
    published_at: str | None = None,
) -> tuple[str, str, str]:
    """Return deterministic filename, SHA-256 digest, and executable data asset."""

    serialized = serialize_data(events)
    published_at = published_at or datetime.now(timezone.utc).replace(
        microsecond=0
    ).isoformat().replace("+00:00", "Z")
    metadata = serialize_data({"publishedAt": published_at})
    asset = (
        "(function(){\n"
        '  "use strict";\n'
        f"  window.ElectricEyeConcertMeta = Object.freeze({metadata});\n"
        f"  window.ElectricEyeConcertData = Object.freeze({serialized});\n"
        "  document.dispatchEvent(new CustomEvent(\"ee:concert-data-ready\", "
        f"{{detail:{{count:{len(events)}}}}}));\n"
        "}());\n"
    )
    digest = hashlib.sha256(asset.encode("utf-8")).hexdigest()

    return f"calendar-data.{digest[:16]}.js", digest, asset


def build_current_pointer(
    data_filename: str,
    digest: str,
    count: int,
    *,
    published_at: str | None = None,
    state_sha256: str | None = None,
    source_state_sha256: str | None = None,
) -> str:
    fields = {
            "data": data_filename,
            "sha256": digest,
            "count": count,
            "publishedAt": published_at or "",
            "state": "calendar-state.json" if state_sha256 else "",
            "stateSha256": state_sha256 or "",
    }
    if source_state_sha256:
        fields["sourceState"] = "calendar-source-state.json"
        fields["sourceStateSha256"] = source_state_sha256
    manifest = serialize_data(fields)

    return f"""(function(){{
  "use strict";
  var manifest = Object.freeze({manifest});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {{detail:manifest}}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){{
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {{detail:{{reason:"data asset unavailable"}}}}));
  }};
  document.head.appendChild(script);
}}());
"""


def build_fixture_html(load_order: str = "renderer-first") -> str:
    if load_order not in {"renderer-first", "data-first"}:
        raise ValueError(f"Unsupported fixture load order: {load_order}")

    scripts = (
        '<script src="calendar-renderer.js"></script>\n  <script src="calendar-current.js"></script>'
        if load_order == "renderer-first"
        else '<script src="calendar-current.js"></script>\n  <script src="calendar-renderer.js"></script>'
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Electric Eye Calendar Integration Fixture</title>
  <style>
    :root {{ --ee-bg:#edf1f5; --ee-surface:#fff; --ee-dark:#101010; --ee-text:#171717; --ee-text-soft:#454b53; --ee-muted:#6f7782; --ee-border:#d5dbe2; --ee-accent:#d82323; --ee-accent-hover:#b51d1d; --ee-on-dark:#faf8f4; --ee-wide:1680px; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:var(--ee-bg); color:var(--ee-text-soft); font-family:"Instrument Sans",Arial,sans-serif; }}
    .ee-fixture-masthead {{ min-height:90px; display:grid; place-items:center; background:var(--ee-dark); color:var(--ee-on-dark); font-weight:700; letter-spacing:.08em; }}
    .ee-fixture-nav {{ min-height:54px; display:grid; place-items:center; background:var(--ee-dark); color:var(--ee-on-dark); border-top:1px solid #333; }}
    #content-wrapper {{ padding:48px 0 72px; }}
    #content-wrapper > .container {{ width:min(calc(100% - 48px),var(--ee-wide)); margin:0 auto; }}
    #main-wrapper, .item-post, #post-body {{ width:100%; max-width:none; }}
    .item-post {{ background:transparent; border:0; padding:0; }}
    @media (max-width:680px) {{ #content-wrapper {{ padding:34px 0 54px; }} #content-wrapper > .container {{ width:min(calc(100% - 30px),var(--ee-wide)); }} }}
  </style>
  <link rel="stylesheet" href="calendar.css">
</head>
<body class="is-page ee-calendar-page ee-full-width-page" data-fixture-order="{load_order}">
  <header class="ee-fixture-masthead">ELECTRIC EYE</header>
  <nav class="ee-fixture-nav" aria-label="Fixture navigation">Theme-owned navigation</nav>
  <div id="content-wrapper"><div class="container"><main id="main-wrapper"><article class="item-post">
    <div class="post-body entry-content" id="post-body">
      <div id="ee-concert-calendar"><noscript>The concert calendar requires JavaScript.</noscript></div>
    </div>
  </article></main></div></div>
  {scripts}
</body>
</html>
"""


def build_production_html(events: list[dict]) -> str:
    _, _, data_asset = build_data_asset(events)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Île-de-France Concert Calendar</title>
  <style>
    :root {{ --ee-bg:#edf1f5; --ee-surface:#fff; --ee-dark:#101010; --ee-text:#171717; --ee-text-soft:#454b53; --ee-muted:#6f7782; --ee-border:#d5dbe2; --ee-accent:#d82323; --ee-accent-hover:#b51d1d; --ee-on-dark:#faf8f4; }}
    body {{ margin:0; padding:0 24px 72px; background:var(--ee-bg); }}
    #ee-concert-calendar {{ width:min(100%,1500px); margin:0 auto; }}
    @media (max-width:680px) {{ body {{ padding:0 15px 54px; }} }}
{read_styles()}
  </style>
</head>
<body class="ee-calendar-page">
  <main id="ee-concert-calendar"><noscript>The concert calendar requires JavaScript.</noscript></main>
  <script>{data_asset}</script>
  <script>{read_renderer()}</script>
</body>
</html>
"""



def _clean_route_page(
    *,
    title: str,
    canonical: str,
    mount_id: str,
    renderer: str,
    extra_scripts: tuple[str, ...] = (),
    meta: str = "",
    static: str = "",
    ad_attributes: str = "",
) -> str:
    safe_title = html.escape(title)
    safe_canonical = html.escape(canonical, quote=True)

    extra_script_html = "".join(
        f'  <script src="/proof/{html.escape(script, quote=True)}"></script>\n'
        for script in extra_scripts
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{safe_title}</title>
  <link rel="canonical" href="{safe_canonical}">
  {meta}
  <link rel="stylesheet" href="/proof/artist-page.css">
</head>
<body>
  <nav class="ee-archive-nav" aria-label="Archive navigation">
    <button class="ee-back-link" type="button" onclick="if (history.length > 1) {{ history.back(); }} else {{ location.href='https://www.electriceyerock.com/p/welcome-to-electric-eye.html'; }}">
      ← Back
    </button>
  </nav>
  <main id="{mount_id}" class="ee-artist-results" aria-live="polite"{ad_attributes}>{static}</main>
  <script src="/proof/electric-eye-content-current.js"></script>
  <script src="/proof/calendar-current.js"></script>
{extra_script_html}  <script src="/proof/{renderer}"></script>
</body>
</html>
"""


def _archive_landing_page() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Electric Eye Index | Artists, Concerts, Articles, Venues & Genres</title>
  <meta name="description" content="Search and browse Electric Eye artists, concerts, articles, venues and genres.">
  <link rel="canonical" href="https://archive.electriceyerock.com/">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Electric Eye">
  <meta property="og:title" content="Electric Eye Index | Artists, Concerts, Articles, Venues &amp; Genres">
  <meta property="og:description" content="Search and browse Electric Eye coverage, concerts, venues and genres.">
  <meta property="og:url" content="https://archive.electriceyerock.com/">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="Electric Eye Index">
  <meta name="twitter:description" content="Search and browse Electric Eye coverage, concerts, venues and genres.">
  <link rel="stylesheet" href="/proof/archive-index.css">
</head>
<body>
  <main class="ee-archive">
    <nav class="ee-archive-nav" aria-label="Archive navigation">
      <button class="ee-back-link" type="button" onclick="if (history.length > 1) { history.back(); } else { location.href='https://www.electriceyerock.com/p/welcome-to-electric-eye.html'; }">
        ← Back
      </button>
    </nav>
    <header class="ee-archive-hero">
      <a class="ee-archive-kicker ee-home-link" href="https://www.electriceyerock.com/p/welcome-to-electric-eye.html">Electric Eye</a>
      <h1>Index</h1>
      <p class="ee-archive-intro">
        Search Electric Eye coverage, concerts, venues and genres.
      </p>
    </header>

    <section class="ee-global-search" aria-labelledby="ee-global-search-label">
      <form id="ee-global-search-form" role="search">
        <label id="ee-global-search-label" for="ee-global-search-input">
          Search Electric Eye Archive
        </label>
        <div class="ee-global-search-field">
          <input
            id="ee-global-search-input"
            type="search"
            placeholder="Search artists, concerts, articles, venues and genres…"
            aria-controls="ee-global-search-results"
            aria-expanded="false"
            autocomplete="off"
          >
          <button
            id="ee-global-search-clear"
            type="button"
            aria-label="Clear archive search"
            hidden
          >
            Clear
          </button>
        </div>
      </form>
      <p id="ee-global-search-status" class="ee-global-search-status" aria-live="polite"></p>
      <div id="ee-global-search-results" class="ee-global-search-results" hidden></div>
    </section>

    <div class="ee-archive-sections">
      <section class="ee-index-section" id="ee-index-artists">
        <button
          class="ee-index-heading"
          type="button"
          aria-expanded="false"
          aria-controls="ee-index-artists-body"
        >
          <span class="ee-index-heading-title">
            <span class="ee-index-chevron" aria-hidden="true">›</span>
            <span>Artists</span>
          </span>
          <span class="ee-index-count">Loading…</span>
        </button>
        <div class="ee-index-body" id="ee-index-artists-body" hidden>
          <input
            class="ee-index-search"
            type="search"
            placeholder="Search artists…"
            aria-label="Search artists"
            autocomplete="off"
          >
          <nav class="ee-index-alphabet" aria-label="Artist alphabet"></nav>
          <div class="ee-index-results">
            <p class="ee-index-loading">Loading artists…</p>
          </div>
        </div>
      </section>

      <section class="ee-index-section" id="ee-index-venues">
        <button
          class="ee-index-heading"
          type="button"
          aria-expanded="false"
          aria-controls="ee-index-venues-body"
        >
          <span class="ee-index-heading-title">
            <span class="ee-index-chevron" aria-hidden="true">›</span>
            <span>Venues</span>
          </span>
          <span class="ee-index-count">Loading…</span>
        </button>
        <div class="ee-index-body" id="ee-index-venues-body" hidden>
          <input
            class="ee-index-search"
            type="search"
            placeholder="Search venues…"
            aria-label="Search venues"
            autocomplete="off"
          >
          <nav class="ee-index-alphabet" aria-label="Venue alphabet"></nav>
          <div class="ee-index-results">
            <p class="ee-index-loading">Loading venues…</p>
          </div>
        </div>
      </section>

      <section class="ee-index-section" id="ee-index-genres">
        <button
          class="ee-index-heading"
          type="button"
          aria-expanded="false"
          aria-controls="ee-index-genres-body"
        >
          <span class="ee-index-heading-title">
            <span class="ee-index-chevron" aria-hidden="true">›</span>
            <span>Genres</span>
          </span>
          <span class="ee-index-count">Loading…</span>
        </button>
        <div class="ee-index-body" id="ee-index-genres-body" hidden>
          <input
            class="ee-index-search"
            type="search"
            placeholder="Search genres…"
            aria-label="Search genres"
            autocomplete="off"
          >
          <div class="ee-index-results ee-genre-tree">
            <p class="ee-index-loading">Loading genres…</p>
          </div>
        </div>
      </section>
    </div>

    <nav class="ee-archive-links" aria-label="Electric Eye">
      <a href="https://www.electriceyerock.com/">Electric Eye</a>
      <a href="https://www.electriceyerock.com/p/paris-area-concert-calendar.html">Concert Calendar</a>
    </nav>
  </main>

  <script src="/proof/electric-eye-artist-lookup.js"></script>
  <script src="/proof/electric-eye-content-current.js"></script>
  <script src="/proof/calendar-current.js"></script>
  <script src="/proof/venue-current.js"></script>
  <script src="/proof/genre-current.js"></script>
  <script src="/proof/archive-index.js"></script>
</body>
</html>
"""


def write_clean_routes(
    output_dir: str | Path,
    content_index: dict,
    events: list[dict],
    genre_index: dict | None = None,
    profile_registry: dict | None = None,
    ad_config: dict | None = None,
) -> dict[str, int]:
    destination = Path(output_dir)

    for directory_name in ("artist", "genre", "concert"):
        directory = destination / directory_name
        if directory.exists():
            shutil.rmtree(directory)

    artist_routes: dict[str, str] = {}

    # Electric Eye content artists remain authoritative for existing slugs
    # and display names.
    for slug, artist in content_index["artists"].items():
        name = (artist.get("n") or "").strip()

        if (
            name
            and not _genre_only_identity(name)
            and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
        ):
            artist_routes[slug] = name

    # Add every artist retained by the persistent genre catalogue.
    for genre in (genre_index or {}).get("genres", []):
        for name in genre.get("artists", []):
            name = (name or "").strip()
            slug = slugify(name)

            if (
                name
                and not _genre_only_identity(name)
                and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
            ):
                artist_routes.setdefault(slug, name)

    retired = load_artist_identity_overrides().get("retiredArtistSlugs", {})
    for old, target in retired.items():
        if target in artist_routes:
            artist_routes.pop(old, None)

    artist_count = 0
    eligible_urls = [seo.ARCHIVE + "/"]
    all_genres = (genre_index or {}).get("genres", [])
    genre_links = {}
    for g in all_genres:
        genre_name = g.get("name", "")
        genre_slug = slugify(genre_name)
        if not genre_slug or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", genre_slug):
            continue
        for n in g.get("directArtists", []):
            genre_links.setdefault(slugify(n), []).append((genre_name, seo.ARCHIVE + "/genre/" + genre_slug + "/"))
    ads = seo.load_ads_config() if ad_config is None else ad_config

    for slug, name in sorted(artist_routes.items()):
        route = destination / "artist" / slug
        route.mkdir(parents=True, exist_ok=True)
        canonical = f"https://archive.electriceyerock.com/artist/{slug}/"

        artist = content_index["artists"].get(slug, {})
        records = seo.article_records(content_index, artist.get("ar", []))
        direct = seo.article_records(content_index, artist.get("da", []))
        kinds = [label.lower() for kind,label in seo.HEADINGS.items()
                 if kind != "other" and any(a.get("y") == kind for a in records)]
        title = seo.clip(f"{name} – {seo.list_phrase([k.title() for k in kinds[:2]])} | Electric Eye", 85) if kinds else f"{name} | Electric Eye Archive"
        description = (f"Explore Electric Eye's {name} archive: {seo.list_phrase(kinds)}. Discover "
                       f"{len(records)} original Electric Eye article{'s' if len(records) != 1 else ''} and related coverage.") if kinds else (
                           f"Explore {name} in the Electric Eye archive, with associated coverage, artist connections and concert information.")
        image = (seo.artist_social_photo(content_index, artist) if "hc" in artist
                 else seo.social_photo(records,name,artist.get("al", []),slugify))
        genre_items = list(dict.fromkeys(item for n in [name,*artist.get("al",[])]
                                         for item in genre_links.get(slugify(n), [])))
        identity = artist.get("identity") or {}
        # MusicGroup is reliable when musicians are explicitly recorded as
        # members; otherwise do not guess whether an artist is an individual.
        kind = "MusicGroup" if identity.get("members") or identity.get("formerMembers") else (
            "Person" if identity.get("entityType") == "Person" else "Thing")
        subject = {"@type":kind, "name":name}
        profiles = seo.same_as(artist, slug, profile_registry) if artist else []
        if profiles:
            subject["sameAs"] = profiles
        if image:
            subject["image"] = image
        visible = records[:12]
        if records and not identity.get("hideFromArtistIndex"):
            eligible_urls.append(canonical)
        (route / "index.html").write_text(
            _clean_route_page(
                title=title,
                canonical=canonical,
                mount_id="ee-artist-results",
                renderer="artist-page.js",
                extra_scripts=("genre-current.js",),
                meta=seo.metadata(title,description,canonical,name,visible,image,subject),
                static=seo.static_body(name,description,visible,genre_items,image),
                ad_attributes=seo.ads_attributes(ads,slug,artist,direct),
            ),
            encoding="utf-8",
        )
        artist_count += 1


    # Preserve previously published artist URLs without adding duplicate
    # profiles, ads or sitemap entries. Only explicit owner-approved aliases.
    for old, target in retired.items():
        if (target not in artist_routes or old in artist_routes
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", old)):
            continue
        canonical = seo.ARCHIVE + "/artist/" + target + "/"
        route = destination / "artist" / old
        route.mkdir(parents=True, exist_ok=True)
        (route / "index.html").write_text(
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>Moved | Electric Eye</title><link rel="canonical" href="{canonical}">'
            f'<meta http-equiv="refresh" content="0;url={canonical}">'
            f'</head><body><a href="{canonical}">Go to the artist page</a></body></html>',
            encoding="utf-8",
        )

    genre_count = 0
    for genre in (genre_index or {}).get("genres", []):
        name = (genre.get("name") or "").strip()
        slug = slugify(name)

        if not name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            continue

        route = destination / "genre" / slug
        route.mkdir(parents=True, exist_ok=True)

        canonical = f"https://archive.electriceyerock.com/genre/{slug}/"

        links = [(n, seo.ARCHIVE + "/artist/" + slugify(n) + "/")
                 for n in genre.get("artists", []) if slugify(n) in artist_routes]
        links = list(dict.fromkeys(links))
        title = f"{name} – Artists & Electric Eye Coverage"
        description = f"Explore {name} through Electric Eye’s archive of artists, concert reviews, interviews and music coverage. Browse {len(links)} linked artists."
        if links:
            eligible_urls.append(canonical)
        (route / "index.html").write_text(
            _clean_route_page(
                title=title,
                canonical=canonical,
                mount_id="ee-genre-results",
                renderer="genre-page.js",
                extra_scripts=("genre-current.js", "electric-eye-artist-lookup.js"),
                meta=seo.metadata(title, description, canonical, name, entries=links[:30]),
                static=seo.static_body(name,description,links=links[:30]),
            ),
            encoding="utf-8",
        )

        genre_count += 1

    # Keep retired taxonomy URLs useful without duplicate indexed pages.
    active_genre_slugs = {slugify(row["name"]) for row in (genre_index or {}).get("genres", [])}
    for old, target in (genre_index or {}).get("retiredGenreSlugs", {}).items():
        if old in active_genre_slugs or target not in active_genre_slugs:
            continue
        if not all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) for value in (old, target)):
            raise ValueError("Invalid retired genre route")
        canonical = seo.ARCHIVE + "/genre/" + target + "/"
        route = destination / "genre" / old
        route.mkdir(parents=True, exist_ok=True)
        (route / "index.html").write_text(
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>Moved | Electric Eye</title><link rel="canonical" href="{canonical}">'
            f'<meta http-equiv="refresh" content="0;url={canonical}">'
            f'</head><body><a href="{canonical}">Go to the genre page</a></body></html>',
            encoding="utf-8",
        )

    concert_count = 0
    for event in events:
        if not event.get("ee"):
            continue
        event_id = event.get("i", "")
        if not re.fullmatch(r"[0-9a-f]{16}", event_id):
            continue
        route = destination / "concert" / event_id
        route.mkdir(parents=True, exist_ok=True)
        canonical = f"https://archive.electriceyerock.com/concert/{event_id}/"
        title = f"{event['h']} – {event.get('v','Concert')} | Electric Eye"
        description = f"Electric Eye coverage connected to {event['h']} at {event.get('v','the concert venue')}, {event.get('c','')} on {event.get('d','')}. Explore related artist articles and concert information."
        associated = [item.get("slug") for item in event.get("ee", []) if item.get("slug") in artist_routes]
        event_articles = seo.article_records(content_index, [i for key in associated
                                     for i in content_index["artists"].get(key, {}).get("ar", [])])[:12]
        links = [(artist_routes[key],seo.ARCHIVE+"/artist/"+key+"/") for key in dict.fromkeys(associated)]
        links.append(("View in Concert Calendar","https://www.electriceyerock.com/p/paris-area-concert-calendar.html#event-"+event_id))
        if event_articles:
            eligible_urls.append(canonical)
        (route / "index.html").write_text(
            _clean_route_page(
                title=title,
                canonical=canonical,
                mount_id="ee-coverage-results",
                renderer="coverage-page.js",
                meta=seo.metadata(title, description, canonical, event["h"], event_articles),
                static=seo.static_body(event["h"],description,event_articles,links),
            ),
            encoding="utf-8",
        )
        concert_count += 1

    (destination / "index.html").write_text(
        _archive_landing_page(),
        encoding="utf-8",
    )

    from xml.etree import ElementTree as ET
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for url in sorted(set(eligible_urls)):
        ET.SubElement(ET.SubElement(sitemap,"url"),"loc").text = url
    ET.ElementTree(sitemap).write(destination / "archive-sitemap.xml", encoding="utf-8", xml_declaration=True)

    return {
        "artists": artist_count,
        "genres": genre_count,
        "concerts": concert_count,
    }


def export_integration_prototype(
    events: list[ConcertEvent],
    output_dir: str = DEFAULT_INTEGRATION_DIR,
    today: date | None = None,
    published_at: str | None = None,
    state_sha256: str | None = None,
    source_state_sha256: str | None = None,
) -> dict[str, Path | str | int]:
    upcoming = prepare_upcoming_events(events, today=today)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    filename, digest, data_asset = build_data_asset(upcoming, published_at)

    shutil.copyfile(RENDERER_PATH, destination / RENDERER_PATH.name)
    shutil.copyfile(STYLES_PATH, destination / STYLES_PATH.name)
    for asset_name in SUPPORTING_STATIC_ASSETS:
        shutil.copyfile(STATIC_DIR / asset_name, destination / asset_name)
    (destination / filename).write_text(data_asset, encoding="utf-8")
    (destination / "calendar-current.js").write_text(
        build_current_pointer(
            filename,
            digest,
            len(upcoming),
            published_at=published_at,
            state_sha256=state_sha256,
            source_state_sha256=source_state_sha256,
        ),
        encoding="utf-8",
    )
    (destination / "blogger-fixture.html").write_text(
        build_fixture_html("renderer-first"),
        encoding="utf-8",
    )
    (destination / "blogger-fixture-data-first.html").write_text(
        build_fixture_html("data-first"),
        encoding="utf-8",
    )
    (destination / "calendar-current-missing.js").write_text(
        build_current_pointer("missing-calendar-data.js", "0" * 64, 0),
        encoding="utf-8",
    )
    (destination / "blogger-fixture-missing.html").write_text(
        build_fixture_html("renderer-first").replace(
            "calendar-current.js",
            "calendar-current-missing.js",
        ),
        encoding="utf-8",
    )
    (destination / "calendar-malformed.js").write_text(
        'window.ElectricEyeConcertData = {invalid:true};\n'
        'document.dispatchEvent(new CustomEvent("ee:concert-data-ready"));\n',
        encoding="utf-8",
    )
    (destination / "blogger-fixture-malformed.html").write_text(
        build_fixture_html("data-first").replace(
            "calendar-current.js",
            "calendar-malformed.js",
        ),
        encoding="utf-8",
    )

    print(f"Created Blogger integration prototype with {len(upcoming)} upcoming concerts")

    return {
        "directory": destination,
        "renderer": destination / RENDERER_PATH.name,
        "styles": destination / STYLES_PATH.name,
        "data": destination / filename,
        "pointer": destination / "calendar-current.js",
        "fixture": destination / "blogger-fixture.html",
        "data_first_fixture": destination / "blogger-fixture-data-first.html",
        "missing_fixture": destination / "blogger-fixture-missing.html",
        "malformed_fixture": destination / "blogger-fixture-malformed.html",
        "data_filename": filename,
        "sha256": digest,
        "event_count": len(upcoming),
    }


def export_production_calendar(
    events: list[ConcertEvent],
    output_path: str = DEFAULT_OUTPUT_PATH,
    today: date | None = None,
) -> Path:
    upcoming = prepare_upcoming_events(events, today=today)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        build_production_html(upcoming),
        encoding="utf-8",
    )

    print(f"Created production calendar with {len(upcoming)} upcoming concerts")

    return destination
