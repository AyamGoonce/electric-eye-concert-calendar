"""Read-only publication quality diagnostics. Never changes event eligibility."""
from collections import Counter, defaultdict
from html import unescape
from itertools import combinations
import re
import unicodedata


FLAT_BILL_SEPARATOR = re.compile(r"\s+(?:\+|/|•)\s+")
PROGRAMME_WORDS = re.compile(
    r"\b(?:release party|concert dessine|spectacle|festival|hommage|"
    r"conf[eé]rence|premi[eè]re partie)\b", re.I,
)



def _programme_signature(value):
    """Comparison only: preserve numbers and never infer artist identities."""
    normalized = unicodedata.normalize("NFKD", unescape(value or "")).casefold()
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    tokens = re.findall(r"[^\W_]+", normalized)
    if tokens and tokens[0] in {"the", "le", "la", "les"}:
        tokens = tokens[1:]
    return tuple(tokens)


def _programme_titles(event):
    """Prefer explicit programme metadata; raw titles are fallback evidence."""
    values = []
    for field in ("event_title", "raw_title", "headliner"):
        value = getattr(event, field, None)
        if not value:
            continue
        if field != "event_title" and not PROGRAMME_CUE.search(value):
            continue
        signature = _programme_signature(value)
        if len(signature) >= 2:
            values.append((field, value, signature))
    return values


PROGRAMME_CUE = re.compile(
    r"\b(?:tour|tourn[ée]e|tribute|hommage|spectacle|programme|"
    r"festival|anniversary|anniversaire|symphonie|symphony|release party|"
    r"sessions?|[ée]dition)\b", re.I,
)
_PROGRAMME_TRANSLATIONS = {
    "hommage": "tribute", "tournee": "tour",
    "anniversaire": "anniversary", "symphonie": "symphony",
}
_PROGRAMME_STOP = {"a", "au", "aux", "de", "des", "du", "of", "to", "the", "le", "la", "les"}
_PROGRAMME_GENERIC = {"tour", "tribute", "festival", "show", "concert", "programme",
                      "session", "sessions", "edition", "anniversary", "live", "spectacle"}


def _programme_relation(left, right):
    """Return a review signal, not permission to merge."""
    def comparable(tokens):
        return tuple(_PROGRAMME_TRANSLATIONS.get(t, t) for t in tokens
                     if t not in _PROGRAMME_STOP)

    a, b = comparable(left), comparable(right)
    if not a or not b:
        return None
    aa, bb = set(a), set(b)
    shared = (aa & bb) - _PROGRAMME_GENERIC
    if not shared or not any(len(t) >= 3 and not t.isdigit() for t in shared):
        return None
    an, bn = {t for t in a if any(ch.isdigit() for ch in t)}, {
        t for t in b if any(ch.isdigit() for ch in t)}
    if an and bn and an != bn:
        if len(aa & bb) / len(aa | bb) >= 0.4:
            return "PROGRAMME_TITLE_CONFLICT"
        return None
    if left == right or a == b:
        return "PROGRAMME_TITLE_EQUIVALENT"
    # Missing years/editions are uncertainty, not equivalence.
    if aa == bb or (aa <= bb or bb <= aa) and len(aa & bb) >= 2:
        return "PROGRAMME_TITLE_VARIANT"
    if len(shared) >= 2 and len(aa & bb) / len(aa | bb) >= 0.6:
        return "PROGRAMME_TITLE_VARIANT"
    return None


def programme_variant_report(events, *, example_limit=50):
    """Report surviving same-date/venue candidates; never mutate events."""
    from concert_calendar.deduplication import _distinct_performance_evidence
    from concert_calendar.venues import normalize_venue_key

    groups = defaultdict(list)
    for event in events:
        titles = _programme_titles(event)
        if titles:
            groups[(event.date[:10], normalize_venue_key(event.venue))].append((event, titles))
    counts = Counter()
    examples = []
    for (date, _), group in groups.items():
        for (left, lt), (right, rt) in combinations(group, 2):
            # A recurring series alone is not evidence of the same programme.
            # Compare explicit programme titles first, then fallback titles.
            if left.event_title and right.event_title:
                lt = [item for item in lt if item[0] == "event_title"]
                rt = [item for item in rt if item[0] == "event_title"]
            matches = [
                (relation, lf, lv, rf, rv)
                for lf, lv, ls in lt for rf, rv, rs in rt
                if (relation := _programme_relation(ls, rs))
            ]
            if not matches:
                continue
            relation, lf, lv, rf, rv = min(
                matches, key=lambda match: (
                    {"PROGRAMME_TITLE_CONFLICT": 0, "PROGRAMME_TITLE_EQUIVALENT": 1,
                     "PROGRAMME_TITLE_VARIANT": 2}[match[0]],
                    match[1] != "event_title", match[3] != "event_title",
                ))
            distinct = (
                _distinct_performance_evidence(left, right)
                or bool(left.performance_marker and right.performance_marker
                        and left.performance_marker != right.performance_marker)
            )
            if distinct and relation != "PROGRAMME_TITLE_CONFLICT":
                relation = "PROGRAMME_PERFORMANCE_CONFLICT"
            counts[relation] += 1
            if len(examples) < example_limit:
                examples.append({
                    "classification": relation, "date": date, "venue": left.venue,
                    "titles": [lv, rv], "title_fields": [lf, rf],
                    "headliners": [left.headliner, right.headliner],
                    "series_names": [left.series_name, right.series_name],
                    "times": [left.start_time, right.start_time],
                    "performance_markers": [left.performance_marker, right.performance_marker],
                    "sources": [list(left.source_names or []), list(right.source_names or [])],
                    "ticket_urls": [left.ticket_url, right.ticket_url],
                    "distinct_performance": distinct,
                })
    return {
        "count": sum(counts.values()), "by_classification": dict(sorted(counts.items())),
        "examples": examples,
        "note": "Review only; no programme-title similarity authorizes an event merge.",
    }


def reconciliation_quality_report(events, *, example_limit=50):
    """Summarize actionable uncertainties without guessing performer roles."""
    missing_genre = []
    possible_flat_bills = []
    programme_title_candidates = []
    blank_by_source = Counter()
    for event in events:
        record = {
            "date": event.date[:10],
            "headliner": event.headliner,
            "venue": event.venue,
            "ticket_url": event.ticket_url,
        }
        if not event.genre_public:
            missing_genre.append(record)
            for source in event.source_names or ["unknown"]:
                blank_by_source[source] += 1
        if (
            FLAT_BILL_SEPARATOR.search(event.headliner or "")
            and not event.co_headliners and not event.openers
        ):
            possible_flat_bills.append(record)
        if (
            PROGRAMME_WORDS.search(event.headliner or "")
            or len((event.headliner or "").split()) >= 10
        ) and event.headliner != (event.event_title or ""):
            programme_title_candidates.append(record)
    return {
        "total_events": len(events),
        "programme_variants": programme_variant_report(events, example_limit=example_limit),
        "missing_genre": {
            "count": len(missing_genre),
            "by_source": dict(sorted(blank_by_source.items())),
            "examples": missing_genre[:example_limit],
        },
        "possible_flat_bill": {
            "count": len(possible_flat_bills),
            "examples": possible_flat_bills[:example_limit],
            "note": "Separator heuristics identify review candidates, not proven bad bills.",
        },
        "possible_programme_as_artist": {
            "count": len(programme_title_candidates),
            "examples": programme_title_candidates[:example_limit],
            "note": "Conservative title heuristics; legitimate band names may be included.",
        },
    }
