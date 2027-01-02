from __future__ import annotations

from collections import Counter, defaultdict
import json
from functools import lru_cache
from pathlib import Path
import re
import unicodedata

from concert_calendar.deduplication import normalize_artist_component
from concert_calendar.models import ConcertEvent


GENRE_TAXONOMY_PATH = Path(__file__).with_name("genre_taxonomy.json")


def load_genre_taxonomy(path: Path | None = None) -> dict:
    path = path or GENRE_TAXONOMY_PATH
    data = json.loads(path.read_text(encoding="utf-8"))

    if data.get("version") != 1:
        raise ValueError("Unsupported genre taxonomy version")

    genres = data.get("genres")
    if not isinstance(genres, list):
        raise ValueError("Genre taxonomy must contain a genres list")

    return data


def build_genre_taxonomy_lookup(taxonomy: dict | None = None) -> dict[str, str]:
    taxonomy = taxonomy or load_genre_taxonomy()
    lookup: dict[str, str] = {}

    for record in taxonomy.get("genres", []):
        name = record.get("name")
        if not name:
            continue

        lookup[normalize_raw(name)] = name

        for alias in record.get("aliases") or []:
            lookup[normalize_raw(alias)] = name

    return lookup


def canonicalize_genre_term(
    value: str | None,
    taxonomy: dict | None = None,
) -> str | None:
    if not value:
        return None

    taxonomy = taxonomy or load_genre_taxonomy()
    normalized = normalize_raw(value)

    ignored = {
        normalize_raw(term)
        for term in taxonomy.get("ignored_terms", [])
    }
    if normalized in ignored:
        return None

    review = {
        normalize_raw(term)
        for term in taxonomy.get("review_terms", [])
    }
    if normalized in review:
        return None

    lookup = build_genre_taxonomy_lookup(taxonomy)
    return lookup.get(normalized)


def genre_parent_chain(
    genre: str,
    taxonomy: dict | None = None,
) -> list[str]:
    taxonomy = taxonomy or load_genre_taxonomy()

    by_name = {
        record["name"]: record
        for record in taxonomy.get("genres", [])
        if record.get("name")
    }

    if genre not in by_name:
        return []

    chain = [genre]
    seen = {genre}
    current = genre

    while True:
        parent = by_name[current].get("parent")
        if not parent:
            break
        if parent in seen:
            raise ValueError(f"Genre taxonomy cycle detected at {parent}")
        if parent not in by_name:
            raise ValueError(
                f"Unknown parent genre {parent!r} for {current!r}"
            )

        chain.append(parent)
        seen.add(parent)
        current = parent

    return chain


def build_browse_genre_groups(taxonomy: dict | None = None) -> dict[str, list[str]]:
    """Editorial browse families, separate from canonical inference and URLs.

    All descendants of a root or secondary association are included. A hybrid
    can therefore appear in more than one family without changing its evidence,
    direct genre or canonical parent.
    """
    taxonomy = taxonomy or load_genre_taxonomy()
    names = {row["name"] for row in taxonomy["genres"]}
    groups = taxonomy.get("browse_groups") or {
        root: [root] for root in taxonomy.get("roots", [])
    }
    overlaps = taxonomy.get("browse_overlaps", {})
    if set(overlaps) - set(groups):
        raise ValueError("Unknown genre browse group")
    chains = {name: set(genre_parent_chain(name, taxonomy)) for name in names}
    result = {}
    for group, roots in groups.items():
        seeds = set(roots) | set(overlaps.get(group, []))
        if seeds - names:
            raise ValueError(f"Unknown genre browse member: {seeds - names}")
        result[group] = sorted(
            (name for name, chain in chains.items() if chain & seeds),
            key=str.casefold,
        )
    missing = names - {name for members in result.values() for name in members}
    if missing:
        raise ValueError(f"Genres missing from browse groups: {missing}")
    return result


PUBLIC_GENRES = (
    "Comedy / Spoken Word", "Electronic", "Folk / Country", "Chanson Française / Variétés",
    "Hip-hop / Rap", "Jazz / Blues", "Metal / Hard Rock", "Pop",
    "R&B / Soul / Funk", "Reggae / Dub / Ska", "Rock / Indie / Punk",
    "World / Latin",
    "Classical / Orchestral", "Soundtracks / Film & Gaming", "Musicals / Musical Theatre", "Experimental / Avant-Garde",
)

EXACT_RAW_MAPPINGS = {
    "classique": "Classical / Orchestral",
    "musique classique": "Classical / Orchestral",
    "classical": "Classical / Orchestral",
    "classical music": "Classical / Orchestral",
    "musique symphonique": "Classical / Orchestral",
    "opera": "Classical / Orchestral",
    "musique de films": "Soundtracks / Film & Gaming",
    "musique de film": "Soundtracks / Film & Gaming",
    "film music": "Soundtracks / Film & Gaming",
    "soundtrack": "Soundtracks / Film & Gaming",
    "soundtracks": "Soundtracks / Film & Gaming",
    "video game music": "Soundtracks / Film & Gaming",
    "musique de jeux video": "Soundtracks / Film & Gaming",
    "musical theatre": "Musicals / Musical Theatre",
    "musical theater": "Musicals / Musical Theatre",
    "comedie musicale": "Musicals / Musical Theatre",
    "musical": "Musicals / Musical Theatre",
    "experimental": "Experimental / Avant-Garde",
    "musique experimentale": "Experimental / Avant-Garde",
    "avant-garde": "Experimental / Avant-Garde",
    "avant garde": "Experimental / Avant-Garde",
    # Only exact taxonomy labels: never search arbitrary biography prose.
    "drum and bass": "Electronic",
    "drum & bass": "Electronic",
    "dnb": "Electronic",
    "breakbeat": "Electronic",
    "darkwave": "Electronic",
    "ebm": "Electronic",
    "deep house": "Electronic",
    "techno": "Electronic",
    "ambient": "Electronic",
    "dubstep": "Electronic",
    "synthwave": "Electronic",
    "shoegaze": "Rock / Indie / Punk",
    "garage rock": "Rock / Indie / Punk",
    "psychedelic rock": "Rock / Indie / Punk",
    "noise rock": "Rock / Indie / Punk",
    "gothic rock": "Rock / Indie / Punk",
    "dream pop": "Pop",
    "alternative pop": "Pop",
    "art pop": "Pop",
    "neo-soul": "R&B / Soul / Funk",
    "disco": "R&B / Soul / Funk",
    "funk rock": "R&B / Soul / Funk",
    "afrobeat": "World / Latin",
    "salsa": "World / Latin",
    "flamenco": "World / Latin",
    "bluegrass": "Folk / Country",
    "americana": "Folk / Country",
    "doom metal": "Metal / Hard Rock",
    "death metal": "Metal / Hard Rock",
    "power metal": "Metal / Hard Rock",
    "industrial rock": "Rock / Indie / Punk",
    "dancehall": "Reggae / Dub / Ska",
    "ska": "Reggae / Dub / Ska",
    "dub": "Reggae / Dub / Ska",
    # Structured source taxonomy observed 2026-09-07 (GDP, Alhambra,
    # Café de la Danse, Backstage). Exact labels only, not title substrings.
    "blues": "Jazz / Blues",
    "metal": "Metal / Hard Rock",
    "black metal": "Metal / Hard Rock",
    "progressive metal": "Metal / Hard Rock",
    "symphonic metal": "Metal / Hard Rock",
    "post hardcore": "Rock / Indie / Punk",
    "alt/indie": "Rock / Indie / Punk",
    "alt rock": "Rock / Indie / Punk",
    "stoner rock": "Rock / Indie / Punk",
    "grunge": "Rock / Indie / Punk",
    "musique alternative / inde": "Rock / Indie / Punk",
    "rap / hip hop": "Hip-hop / Rap",
    "r&b / soul": "R&B / Soul / Funk",
    "chanson": "Chanson Française / Variétés",
    "world": "World / Latin",
    "musique du monde": "World / Latin",
    "soul funk": "R&B / Soul / Funk",
    "rythm'n'blues": "R&B / Soul / Funk",
    "jazz and blues": "Jazz / Blues",
    "rnb": "R&B / Soul / Funk",
    "r'n'b/soul": "R&B / Soul / Funk",
    "funk": "R&B / Soul / Funk",
    "indie-pop": "Pop",
    "indie pop": "Pop",
    "hyperpop": "Pop",
    "punk-rock": "Rock / Indie / Punk",
    "punk rock": "Rock / Indie / Punk",
    "pop-punk": "Rock / Indie / Punk",
    "pop punk": "Rock / Indie / Punk",
    "post punk": "Rock / Indie / Punk",
    "alternative-rock": "Rock / Indie / Punk",
    "indie-rock": "Rock / Indie / Punk",
    "heavy-metal": "Metal / Hard Rock",
    "hard rock": "Metal / Hard Rock",
    "metal symphonique": "Metal / Hard Rock",
    "musiques du monde": "World / Latin",
    "latino": "World / Latin",
    "indie folk": "Folk / Country",
    "french chanson": "Chanson Française / Variétés",
    "french variety": "Chanson Française / Variétés",
    "varietes": "Chanson Française / Variétés",
    "spoken word": "Comedy / Spoken Word",
    "stand-up": "Comedy / Spoken Word",
    "humour": "Comedy / Spoken Word",
    "afrobeats": "World / Latin",
    "afropop": "World / Latin",
    "afropop, afrobeats, zouk": "World / Latin",
    "alternative and indie": "Rock / Indie / Punk",
    "alternative and indie, other": "Rock / Indie / Punk",
    "alternative and indie, rock": "Rock / Indie / Punk",
    "bossa nova": "World / Latin",
    "chanson francaise": "Chanson Française / Variétés",
    "comedy": "Comedy / Spoken Word",
    "country": "Folk / Country",
    "cumbia": "World / Latin",
    "dark / metal": "Metal / Hard Rock",
    "elec, electro / dance / club": "Electronic",
    "electronic": "Electronic",
    "#electronica": "Electronic",
    "electro": "Electronic",
    "folk": "Folk / Country",
    "#folk": "Folk / Country",
    "hard / metal": "Metal / Hard Rock",
    "hard metal": "Metal / Hard Rock",
    "hard rock / metal, rock": "Metal / Hard Rock",
    "hard rock et assimiles": "Metal / Hard Rock",
    "hard rock / metal": "Metal / Hard Rock",
    "hip hop / rap": "Hip-hop / Rap",
    "hip hop / rap, rnb / soul": None,
    "hip-hop": "Hip-hop / Rap",
    "#rap": "Hip-hop / Rap",
    "jazz": "Jazz / Blues",
    "gospel": "R&B / Soul / Funk",
    "k-pop": "Pop",
    "#dreampop": "Pop",
    "#hyperpop": "Pop",
    "#indiepop": "Pop",
    "latin": "World / Latin",
    "latine": "World / Latin",
    "metal / hard rock": "Metal / Hard Rock",
    "musiques electroniques": "Electronic",
    "musique electronique": "Electronic",
    "musiques traditionnelles": "World / Latin",
    "one man show": "Comedy / Spoken Word",
    "other, pop": "Pop",
    "pop": "Pop",
    "pop rock": "Rock / Indie / Punk",
    "pop-rock": "Rock / Indie / Punk",
    "pop, variete internationale": "Pop",
    "punk": "Rock / Indie / Punk",
    "#indie #rock": "Rock / Indie / Punk",
    "#postpunk #rock #newwave": "Rock / Indie / Punk",
    "#rock": "Rock / Indie / Punk",
    "#rock #punk": "Rock / Indie / Punk",
    "r'n'b": "R&B / Soul / Funk",
    "ragga, reggae, dub et assimiles": "Reggae / Dub / Ska",
    "rap": "Hip-hop / Rap",
    "rap / hip-hop francais": "Hip-hop / Rap",
    "rap / hip-hop international": "Hip-hop / Rap",
    "rap, hip-hop": "Hip-hop / Rap",
    "reggae": "Reggae / Dub / Ska",
    "rnb / soul": "R&B / Soul / Funk",
    "rnb soul funk disco": "R&B / Soul / Funk",
    "rock": "Rock / Indie / Punk",
    "rock / indie / punk": "Rock / Indie / Punk",
    "rock alternatif": "Rock / Indie / Punk",
    "rock et assimiles": "Rock / Indie / Punk",
    "rock international": "Rock / Indie / Punk",
    "rock progressif": "Rock / Indie / Punk",
    "indie": "Rock / Indie / Punk",
    "indie rock": "Rock / Indie / Punk",
    "epic indie music": "Rock / Indie / Punk",
    "concert - indie punk": "Rock / Indie / Punk",
    "concert - indie rock": "Rock / Indie / Punk",
    "concert - math rock": "Rock / Indie / Punk",
    "concert - rock garage fuzz psyche": "Rock / Indie / Punk",
    "concert - rock indie": "Rock / Indie / Punk",
    "concert / grunge, indie rock": "Rock / Indie / Punk",
    "concert / the voice, century pop": "Pop",
    "concert / indie rock, garage, shoegaze": "Rock / Indie / Punk",
    "concert post-punk delure": "Rock / Indie / Punk",
    "concert grunge / post-punk / indie rock": "Rock / Indie / Punk",
    "concert indie rock / shoegaze": "Rock / Indie / Punk",
    "concert psych rock": "Rock / Indie / Punk",
    "concert punk oi! / streetpunk": "Rock / Indie / Punk",
    "soul": "R&B / Soul / Funk",
    "concert - soul": "R&B / Soul / Funk",
    "concert - pop contemporaine": "Pop",
    "concert - indie pop": "Pop",
    "concert - synth pop": "Pop",
    "concert - minimal experimental pop": "Pop",
    "concert - grime, hip-hop, spoken word": "Hip-hop / Rap",
    "musique du monde, latino": "World / Latin",
    "variete / chanson / pop francaise": "Chanson Française / Variétés",
    "variete francaise": "Chanson Française / Variétés",
    "variete et chanson francaise": "Chanson Française / Variétés",
    "variete internationale": "Pop",
    "#altpop #electropop #pop": "Pop",
    "rap hip hop": "Hip-hop / Rap",
    "bedroom punk / emo pop": "Rock / Indie / Punk",
    "electro, techno": "Electronic",
    "other, rnb / soul": "R&B / Soul / Funk",
    "psych-rock": "Rock / Indie / Punk",
    "afrobeats, afropop, rumba": "World / Latin",
    "rap, trap, hip hop": "Hip-hop / Rap",
    "concert / hip hop": "Hip-hop / Rap",
    "french pop - indie pop": "Pop",
    "musique orientale": "World / Latin",
    "musique celtique": "World / Latin",
    "jewish music": "World / Latin",
    "guitare espagnole": "World / Latin",
    "rap, hip hop": "Hip-hop / Rap",
    "concert rock": "Rock / Indie / Punk",
    # Phase 3: exact, directly observed source taxonomy tokens from the
    # November 16 production gap inventory. Never interpret a generic
    # activity (tribute, dance, cinema, conference) as a musical genre.
    "deathcore": "Metal / Hard Rock",
    "groove metal": "Metal / Hard Rock",
    "industrial metal": "Metal / Hard Rock",
    "melodic death metal": "Metal / Hard Rock",
    "thrash metal": "Metal / Hard Rock",
    "post-hardcore": "Rock / Indie / Punk",
    "punk-hardcore": "Rock / Indie / Punk",
    "prog rock": "Rock / Indie / Punk",
    "house": "Electronic",
    "drum-and-bass": "Electronic",
    "synth-pop": "Pop",
    "pop inde": "Pop",
    "concert indie folk": "Folk / Country",
    "##rap": "Hip-hop / Rap",
    "#rnb": "R&B / Soul / Funk",
    "#alt #rock #indie": "Rock / Indie / Punk",
    "#noise #rock": "Rock / Indie / Punk",
    "#psychrock #rock": "Rock / Indie / Punk",
    "zouk": "World / Latin",
}

WEAK_RAW_GENRES = {
    "rock",
}

SAFE_TOKEN_RULES = (
    ("Rock / Indie / Punk", ("indie rock", "post-punk", "shoegaze", "streetpunk", "math rock", "psych rock")),
    ("Metal / Hard Rock", ("metalcore", "heavy metal")),
    ("Hip-hop / Rap", ("hip-hop", "hiphop", "grime")),
    ("Electronic", ("electronica",)),
    ("R&B / Soul / Funk", ("neo soul", "neosoul")),
    ("World / Latin", ("cumbia",)),
)


def normalize_raw(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", normalized.casefold()).strip()


@lru_cache(maxsize=4096)
def map_raw_genre(value: str | None) -> str | None:
    normalized = normalize_raw(value or "")
    public = {normalize_raw(label): label for label in PUBLIC_GENRES}
    if normalized in public:
        return public[normalized]
    if normalized in EXACT_RAW_MAPPINGS:
        return EXACT_RAW_MAPPINGS[normalized]
    # Official venue taxonomies frequently qualify jazz by style or region
    # (for example "Jazz actuel" or "Jazz brésil"). The explicit jazz label
    # is sufficient for the broad public Jazz / Blues presentation bucket.
    if not any(separator in normalized for separator in ("/", ",")) and re.search(r"\bjazz\b", normalized):
        return "Jazz / Blues"
    matches = {
        genre for genre, tokens in SAFE_TOKEN_RULES
        if any(re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", normalized) for token in tokens)
    }
    if len(matches) == 1:
        return next(iter(matches))
    if matches:
        return None
    # Reuse the canonical taxonomy for exact reviewed subgenre names.
    # Do not interpret ignored/review-only labels or arbitrary prose.
    canonical = canonicalize_genre_term(normalized)
    if not canonical:
        return None
    chain = genre_parent_chain(canonical)
    roots = {
        "Rock": "Rock / Indie / Punk", "Punk": "Rock / Indie / Punk",
        "Metal": "Metal / Hard Rock", "Pop": "Pop", "Electronic": "Electronic",
        "Hip-Hop": "Hip-hop / Rap", "Rap": "Hip-hop / Rap", "R&B / Soul / Funk": "R&B / Soul / Funk",
        "Jazz": "Jazz / Blues", "Blues": "Jazz / Blues",
        "Folk": "Folk / Country", "Country": "Folk / Country",
        "World": "World / Latin", "Chanson Française": "Chanson Française / Variétés",
        "Reggae / Dub / Ska": "Reggae / Dub / Ska",
        "Comedy / Spoken Word": "Comedy / Spoken Word",
        "Classical": "Classical / Orchestral", "Soundtrack": "Soundtracks / Film & Gaming",
        "Musical Theatre": "Musicals / Musical Theatre",
        "Experimental": "Experimental / Avant-Garde", "Avant-Garde": "Experimental / Avant-Garde",
    }
    return roots.get(chain[-1]) if chain else None


@lru_cache(maxsize=1)
def _detail_taxonomy() -> dict:
    return load_genre_taxonomy()


def event_detail_genres(event: ConcertEvent) -> list[str]:
    """Publish only exact source taxonomy consistent with the accepted buckets.

    An unresolved/mixed festival, artist inference or continuity-only result
    cannot establish an event's more specific genre.
    """
    categories = set(event.genres_public or ([event.genre_public] if event.genre_public else []))
    if (not categories or event.festival_name or
            event.genre_method not in {"source_explicit", "source_mapping"}):
        return []
    taxonomy = _detail_taxonomy()
    result = set()
    for evidence in event.genre_evidence or []:
        raw = evidence.get("raw")
        if not raw or evidence.get("classification") == "official_multi_select_taxonomy" or evidence.get("source") == "La Seine Musicale":
            continue
        canonical = canonicalize_genre_term(raw, taxonomy)
        buckets = set(map_raw_genres(raw))
        if canonical and buckets and buckets <= categories:
            result.update(genre_parent_chain(canonical, taxonomy))
    return sorted(result, key=str.casefold)


def map_raw_genres(value: str | None) -> list[str]:
    """Preserve reviewed explicit compound taxonomies, not cross-source guesses."""
    compounds = {
        "rock / metal": ("Rock / Indie / Punk", "Metal / Hard Rock"),
        "metal, rock": ("Rock / Indie / Punk", "Metal / Hard Rock"),
        "hard rock / metal / punk": ("Rock / Indie / Punk", "Metal / Hard Rock"),
        "pop/rock": ("Pop", "Rock / Indie / Punk"),
        "pop / indie": ("Pop", "Rock / Indie / Punk"),
        "chanson, pop": ("Chanson Française / Variétés", "Pop"),
        "pop electro": ("Pop", "Electronic"),
        "pop/electro": ("Pop", "Electronic"),
        "rnb / pop": ("R&B / Soul / Funk", "Pop"),
        "blues rock": ("Jazz / Blues", "Rock / Indie / Punk"),
        "blues country": ("Jazz / Blues", "Folk / Country"),
        "jazz / funk": ("Jazz / Blues", "R&B / Soul / Funk"),
        "jazz funk": ("Jazz / Blues", "R&B / Soul / Funk"),
        "jazz soul": ("Jazz / Blues", "R&B / Soul / Funk"),
        "jazz rock": ("Jazz / Blues", "Rock / Indie / Punk"),
        "jazz chanson": ("Jazz / Blues", "Chanson Française / Variétés"),
        "jazz & chanson": ("Jazz / Blues", "Chanson Française / Variétés"),
        "jazz folk": ("Jazz / Blues", "Folk / Country"),
        "jazz pop": ("Jazz / Blues", "Pop"),
        "world pop": ("World / Latin", "Pop"),
        "world electronique": ("World / Latin", "Electronic"),
        "hip hop / rap, rnb / soul": ("Hip-hop / Rap", "R&B / Soul / Funk"),
        "electro pop": ("Pop", "Electronic"),
        "afropop, rumba, reggae": ("World / Latin", "Reggae / Dub / Ska"),
        "jazz, blues, groove, funk & musiques improvisees": ("Jazz / Blues", "R&B / Soul / Funk"),
        "#rock #postpunk #heavymetal": ("Rock / Indie / Punk", "Metal / Hard Rock"),
        "##indiepop #pop #electro #house": ("Pop", "Electronic"),
    }
    if normalize_raw(value or "") in compounds:
        return list(compounds[normalize_raw(value or "")])
    # Explicit comma-separated source categories, only when EVERY component is
    # itself an exact reviewed/public label. Never mine prose or unknown tags.
    parts = [part.strip() for part in normalize_raw(value or "").split(",")]
    exact = {normalize_raw(label): label for label in PUBLIC_GENRES}
    exact.update(EXACT_RAW_MAPPINGS)
    if len(parts) > 1 and all(exact.get(part) for part in parts):
        labels = {exact[part] for part in parts}
        return [label for label in PUBLIC_GENRES if label in labels]
    mapped = map_raw_genre(value)
    return [mapped] if mapped else []


CONTEXT_GENRE_RULES = (
    ("Jazz / Blues", (
        r"\bmardi jazz\b",
        r"\bjazz a la villette\b",
        r"\bjazzcore\b",
        r"\bjazz\b",
        r"\bblues\b",
        r"\bbebop\b",
    )),
    ("Metal / Hard Rock", (
        r"\bheavy metal\b",
        r"\bmetalcore\b",
        r"\bdeath metal\b",
        r"\bblack metal\b",
        r"\bdoom metal\b",
        r"\bmetal\b",
        r"\bhard rock\b",
    )),
    ("Hip-hop / Rap", (
        r"\bhip[- ]?hop\b",
        r"\brap\b",
        r"\bgrime\b",
        r"\btrap\b",
    )),
    ("Reggae / Dub / Ska", (
        r"\breggae\b",
        r"\bdub\b",
        r"\bska\b",
        r"\bdancehall\b",
    )),
    ("Electronic", (
        r"\belectro\b",
        r"\belectronic\b",
        r"\btechno\b",
        r"\bhouse\b",
        r"\bambient\b",
    )),
    ("R&B / Soul / Funk", (
        r"\br&b\b",
        r"\brnb\b",
        r"\bsoul\b",
        r"\bfunk\b",
        r"\bgospel\b",
    )),
    ("Folk / Country", (
        r"\bfolk\b",
        r"\bcountry\b",
        r"\bamericana\b",
        r"\bbluegrass\b",
    )),
    ("World / Latin", (
        r"\blatin\b",
        r"\bcumbia\b",
        r"\bsalsa\b",
        r"\bmerengue\b",
        r"\bafrobeat\b",
        r"\bafrobeats\b",
        r"\bbossa nova\b",
    )),
    ("Chanson Française / Variétés", (
        r"\bchanson\b",
        r"\bvariete francaise\b",
    )),
    ("Rock / Indie / Punk", (
        r"\bpost[- ]?punk\b",
        r"\bshoegaze\b",
        r"\bgarage rock\b",
        r"\bindie rock\b",
        r"\bpunk\b",
        r"\brock\b",
    )),
    ("Pop", (
        r"\bdream pop\b",
        r"\bindie pop\b",
        r"\bhyperpop\b",
        r"\bpop\b",
    )),
)


# Reviewed source-title variants that contain harmless tour, set, or event
# presentation text.  This is an exact allow-list, not a suffix-stripping rule.
REVIEWED_MAPPING_ALIASES = {
    normalize_artist_component("ALELA DIANE (USA)"): "alela diane",
    normalize_artist_component("An Evening with Kristin Hersh"): "kristin hersh",
    normalize_artist_component("Bilal - Celebrating 25 Years of 1st Born Second"): "bilal",
    normalize_artist_component("Bleech 9:3 en concert (côté Records)"): "bleech 9:3",
    normalize_artist_component("BLEOOD : Kill Your Idols Europe Tour"): "bleood",
    normalize_artist_component("CARPENTER BRUT - THE END COMPLETE"): "carpenter brut",
    normalize_artist_component("DIIV — Pitchfork Music Festival Paris 2026"): "diiv",
    normalize_artist_component("DJ KRUSH + GUEST"): "dj krush",
    normalize_artist_component("Elmiene | Sounds For Someone Tour"): "elmiene",
    normalize_artist_component("EsDeeKid : Paris Headline"): "esdeekid",
    normalize_artist_component("Festival de Marne : Alela Diane"): "alela diane",
    normalize_artist_component("Festival de Marne : Charlie Winston"): "charlie winston",
    normalize_artist_component("Festival de Marne : Sinclair"): "sinclair",
    normalize_artist_component("Festival de Marne : Yael Naim"): "yael naim",
    normalize_artist_component("Good Kid - Can We Hang Out? Tour"): "good kid",
    normalize_artist_component('GUADAL TEJAZ Release Party "Megalostrata"'): "guadal tejaz",
    normalize_artist_component("Iceage (Double show) — Pitchfork Music Festival Paris 2026"): "iceage",
    normalize_artist_component("John Craigie en concert (côté Records)"): "john craigie",
    normalize_artist_component("Mark Guiliana - 1er set"): "mark guiliana",
    normalize_artist_component("Mark Guiliana - 2e set"): "mark guiliana",
    normalize_artist_component("Moon Walker | Moon Walker's Wasteland Country Tour"): "moon walker",
    normalize_artist_component("Moon Walker en concert (côté Records)"): "moon walker",
    normalize_artist_component("KYTES en concert (côté Records)"): "kytes",
    normalize_artist_component("Keziah Jones Symphonique"): "keziah jones",
    normalize_artist_component("THE BROOKS au Café de la Danse"): "the brooks",
    normalize_artist_component("TIANA MAJOR9 - November Scorpio Tour"): "tiana major9",
    normalize_artist_component("TIGERCUB – 16H"): "tigercub",
    normalize_artist_component("TIGERCUB – 20H"): "tigercub",
    normalize_artist_component("WOLFGANG VOIGT presents GAS live"): "wolfgang voigt",
    normalize_artist_component("Gracie Abrams: The Look at My Life Tour"): "gracie abrams",
    normalize_artist_component("Kelela - new avatar live"): "kelela",
    normalize_artist_component("Niall Horan - Dinner Party Live On Tour"): "niall horan",
    normalize_artist_component("SHEER MAG (US)"): "sheer mag",
    normalize_artist_component("THE SURFRAJETTES + GUEST"): "the surfrajettes",
    normalize_artist_component("2026 LE SSERAFIM TOUR ‘PUREFLOW’ IN PARIS"): "le sserafim",
    normalize_artist_component("DEXYS MIDNIGHT RUNNERS"): "dexys",
    normalize_artist_component("Renan Luce - Joue Repenti"): "renan luce",
    normalize_artist_component("Baptiste Ventadour - Le Petit Bain, Paris"): normalize_artist_component("Baptiste Ventadour"),
    normalize_artist_component("Hugo Barriol - Le Trabendo, Paris"): normalize_artist_component("Hugo Barriol"),
    normalize_artist_component("Camel Power Club in Paris"): normalize_artist_component("Camel Power Club"),
    normalize_artist_component("sophia stel: the greatest tour of all time"): normalize_artist_component("Sophia Stel"),
    normalize_artist_component("Whethan | WAREHOUSE.WAVS tour"): normalize_artist_component("Whethan"),
    normalize_artist_component("Girls in Hawaii + 1ère partie"): normalize_artist_component("Girls in Hawaii"),
    normalize_artist_component("Elliott Murphy & Band"): normalize_artist_component("Elliott Murphy"),
    normalize_artist_component("U.D.O"): normalize_artist_component("U.D.O."),
    normalize_artist_component("Xena & Oaklander"): normalize_artist_component("Xeno & Oaklander"),
    normalize_artist_component("Bibi Club (Can)"): normalize_artist_component("Bibi Club"),
    normalize_artist_component("Jonathan Personne (Can)"): normalize_artist_component("Jonathan Personne"),
}


def infer_venue_genre(event: ConcertEvent, evidence: list[dict] | None = None) -> str | None:
    """Apply only high-confidence venue-level genre fallbacks."""
    venue = normalize_raw(event.venue or "")
    if not (
        venue == "sunset/sunside"
        or venue.startswith("sunset/sunside — ")
    ):
        return None

    raw_genres = {
        normalize_raw(item.get("raw", ""))
        for item in (evidence or [])
        if item.get("raw")
    }

    # Sunset/Sunside is a jazz venue, but preserve meaningful unresolved
    # source taxonomy instead of overwriting it solely from the venue.
    if not raw_genres or raw_genres == {normalize_raw("Entrée libre⎥jam session")}:
        return "Jazz / Blues"

    return None


# Exact programme titles observed in the published inventory. These describe
# repertoire rather than artist identities. Venue scoping avoids homonyms.
REVIEWED_PROGRAMME_GENRES = {
    ("le zenith paris – la villette", "disney en concert"): "Soundtracks / Film & Gaming",
    ("adidas arena", "interstellar live"): "Soundtracks / Film & Gaming",
    ("salle pleyel", "intouchables en cine-concert"): "Soundtracks / Film & Gaming",
    ("salle pleyel", "louis de funes en cine-concert"): "Soundtracks / Film & Gaming",
    ("le pop-up du label", "mardi jazz!"): "Jazz / Blues",
    ("maison de l'ocean", "candlelight : hommage a hans zimmer"): "Soundtracks / Film & Gaming",
    ("institut national des jeunes aveugles", "candlelight : mozart & chopin"): "Classical / Orchestral",
}


def infer_reviewed_programme_genre(event: ConcertEvent) -> str | None:
    venue = normalize_raw(event.venue or "")
    titles = {normalize_raw(value) for value in (event.event_title, event.headliner) if value}
    matches = {
        REVIEWED_PROGRAMME_GENRES[(venue, title)]
        for title in titles if (venue, title) in REVIEWED_PROGRAMME_GENRES
    }
    return next(iter(matches)) if len(matches) == 1 else None


def infer_context_genre(event: ConcertEvent) -> str | None:
    parts = [
        event.event_title or "",
        event.series_name or "",
        event.festival_name or "",
    ]
    normalized = normalize_raw(" ".join(parts))
    if not normalized:
        return None
    matches = {
        genre
        for genre, patterns in CONTEXT_GENRE_RULES
        if any(re.search(pattern, normalized) for pattern in patterns)
    }
    return next(iter(matches)) if len(matches) == 1 else None


def load_reviewed_mappings(path: Path | None = None) -> dict:
    path = path or Path(__file__).with_name("genre_mappings.json")
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("version") != 1:
        raise ValueError("Unsupported artist genre mapping version")
    result = {"artists": {}, "overrides": {}}
    for section in result:
        for record in value.get(section, []):
            genre = record.get("genre")
            artist = record.get("artist")
            required_provenance = (
                record.get("evidence_source"), record.get("evidence_type"),
                record.get("review_date"),
            )
            if genre not in PUBLIC_GENRES or not artist or not all(required_provenance):
                raise ValueError("Malformed reviewed genre mapping")
            secondary = record.get("secondary_genres", [])
            if (not isinstance(secondary, list)
                or any(not isinstance(value, str) or value not in PUBLIC_GENRES for value in secondary)
                or genre in secondary or len(set(secondary)) != len(secondary)):
                raise ValueError("Malformed reviewed secondary genres")
            identity = normalize_artist_component(artist)
            if identity in result[section]:
                raise ValueError(f"Duplicate reviewed genre identity: {artist}")
            result[section][identity] = record
    return result



GENRE_LOOKUP_TIME_SUFFIX_RE = re.compile(
    r"\s+[–—-]\s*\d{1,2}\s*h(?:\s*\d{2})?\s*$",
    re.IGNORECASE,
)

GENRE_LOOKUP_JAM_SUFFIX_RE = re.compile(
    r"\s+\+\s+jam(?:\s+[A-Za-zÀ-ÖØ-öø-ÿ0-9'’.-]+){0,4}\s*$",
    re.IGNORECASE,
)


def genre_lookup_artist_identity(value: str) -> str:
    """
    Return a conservative artist identity used only for genre lookup.

    Explicit performance-time and jam-session suffixes are removed.
    Arbitrary '+' and '&' billing is deliberately left intact.
    """
    artist = (value or "").strip()
    if not artist:
        return ""

    artist = GENRE_LOOKUP_TIME_SUFFIX_RE.sub("", artist).strip()
    artist = GENRE_LOOKUP_JAM_SUFFIX_RE.sub("", artist).strip()

    return artist


def mapping_for_artist(name: str, mappings: dict) -> dict | None:
    identity = normalize_artist_component(
        genre_lookup_artist_identity(name)
    )
    direct = mappings["overrides"].get(identity) or mappings["artists"].get(identity)
    if direct:
        return direct
    identity = REVIEWED_MAPPING_ALIASES.get(identity, identity)
    return mappings["overrides"].get(identity) or mappings["artists"].get(identity)


# Exact repertoire identities for the venue's explicitly live tribute series.
# These describe the music performed, not the identity of the tribute band.
TRIBUTE_REPERTOIRE = {
    "queen": "Rock / Indie / Punk",
    "david bowie": "Rock / Indie / Punk",
    "led zeppelin": "Metal / Hard Rock",
    "system of a down": "Metal / Hard Rock",
    "red hot chili peppers": "Rock / Indie / Punk",
    "arctic monkeys": "Rock / Indie / Punk",
    "the beatles": "Rock / Indie / Punk",
    "the strokes": "Rock / Indie / Punk",
    "dire straits": "Rock / Indie / Punk",
    "linkin park": "Metal / Hard Rock",
    "lana del rey": "Pop",
    "tame impala": "Rock / Indie / Punk",
    "rock love breakup songs": "Rock / Indie / Punk",
    "anniversaire du supersonic best of rock": "Rock / Indie / Punk",
    "classic hard rock black sabbath motorhead iron maiden alice cooper": "Metal / Hard Rock",
}

def infer_tribute_genre(event: ConcertEvent, mappings: dict) -> str | None:
    if normalize_raw(event.venue) not in {"supersonic", "supersonic records"}:
        return None
    match = re.fullmatch(r"(?:sunday|monday) tribute\s*[-–—:]\s*(.+)", event.headliner or "", re.I)
    if not match:
        return None
    key = " ".join(re.findall(r"[a-z0-9]+", normalize_raw(match.group(1))))
    reviewed = TRIBUTE_REPERTOIRE.get(key)
    if reviewed:
        return reviewed
    record = mapping_for_artist(match.group(1), mappings)
    return record["genre"] if record else None


def infer_bill_genre(event: ConcertEvent, mappings: dict) -> str | None:
    if not event.co_headliners:
        return None
    headliner = mapping_for_artist(event.headliner, mappings)
    if not headliner:
        return None
    co_headliner_genres = {
        record["genre"]
        for name in event.co_headliners
        if (record := mapping_for_artist(name, mappings))
    }
    if co_headliner_genres - {headliner["genre"]}:
        return None
    return headliner["genre"]


def genre_coverage_breakdowns(events):
    # Diagnostic breakdowns are additive and do not affect publication.
    by_venue = defaultdict(lambda: Counter(total=0, populated=0))
    by_promoter = defaultdict(lambda: Counter(total=0, populated=0))
    by_identity = defaultdict(lambda: Counter(total=0, populated=0))
    by_method = Counter()
    for event in events:
        populated_event = int(bool(event.genre_public))
        identity = normalize_artist_component(genre_lookup_artist_identity(event.headliner))
        for bucket in [by_venue[event.venue or "Unknown"], by_identity[identity or "Unknown"]]:
            bucket["total"] += 1
            bucket["populated"] += populated_event
        for promoter in set(event.promoters or ["Unknown"]):
            by_promoter[promoter]["total"] += 1
            by_promoter[promoter]["populated"] += populated_event
        by_method[event.genre_method or "unclassified"] += 1

    def coverage_rows(buckets):
        return [
            {"name": name, "total": counts["total"], "populated": counts["populated"],
             "blank": counts["total"] - counts["populated"],
             "coverage_percentage": round(100 * counts["populated"] / counts["total"], 2)}
            for name, counts in sorted(buckets.items(),
                key=lambda pair: (-(pair[1]["total"] - pair[1]["populated"]), pair[0]))
        ]

    return {
        "coverage_by_venue": coverage_rows(by_venue),
        "coverage_by_promoter": coverage_rows(by_promoter),
        "coverage_by_artist_identity": coverage_rows(by_identity),
        "coverage_by_method": dict(by_method),
    }


def enrich_event_genres(events: list[ConcertEvent], mapping_path: Path | None = None) -> dict:
    mappings = load_reviewed_mappings(mapping_path)
    stats = Counter()
    raw_inventory = Counter()
    raw_sources = defaultdict(set)
    unresolved_raw = Counter()
    conflicts = []
    unresolved_artists = {}

    for event in events:
        event.genre_public = None
        event.genres_public = None
        evidence = event.genre_evidence or []
        if event.genre and not evidence:
            evidence = [{"raw": event.genre, "source": event.genre_source or "unknown"}]
        event.genre_evidence = evidence
        for item in evidence:
            if item.get("raw"):
                raw_inventory[item["raw"]] += 1
                raw_sources[item["raw"]].add(item.get("source") or "unknown")

        source_sets = []
        unresolved_taxonomy = False
        for item in evidence:
            mapped_source = set(map_raw_genres(item.get("raw")))
            unordered = item.get("classification") == "official_multi_select_taxonomy"
            # Existing loader evidence retains the source name even when it
            # rebuilds the evidence record from the raw genre string.
            unordered = unordered or item.get("source") == "La Seine Musicale"
            unresolved_taxonomy = unresolved_taxonomy or (unordered and len(mapped_source) >= 3)
            source_sets.append(set() if unordered and len(mapped_source) >= 3 else mapped_source)
        mapped = set().union(*source_sets) if source_sets else set()
        # A single explicit source must support the entire compound. Merely
        # combining incompatible labels from independent sources is not evidence.
        explicit_compound = len(mapped) > 1 and mapped in source_sets
        artist_id = normalize_artist_component(
            genre_lookup_artist_identity(event.headliner)
        )
        mapped_artist_id = (artist_id if artist_id in mappings["artists"] or artist_id in mappings["overrides"]
                            else REVIEWED_MAPPING_ALIASES.get(artist_id, artist_id))
        override = mappings["overrides"].get(mapped_artist_id)
        artist = mappings["artists"].get(mapped_artist_id)

        weak_source_evidence = bool(evidence) and all(
            normalize_raw(item.get("raw", "")) in WEAK_RAW_GENRES
            for item in evidence
            if item.get("raw")
        )

        if event.festival_name and len(mapped) == 1 and event.co_headliners and not unresolved_taxonomy and all(source_sets) and all(source == mapped for source in source_sets):
            # A branded multi-act concert with unanimous explicit programme
            # taxonomy is not necessarily a mixed-genre festival.
            event.genre_public = next(iter(mapped))
            event.genre_method = "source_mapping"
            stats["source_mapping"] += 1
        elif event.festival_name:
            event.genre_method = None
            event.genre_source = None
            stats["blank_festival"] += 1
        elif unresolved_taxonomy and not mapped:
            event.genre_method = None
            event.genre_source = None
            stats["blank_unresolved_taxonomy"] += 1
        elif artist and len(mapped) == 1 and weak_source_evidence:
            event.genre_public = artist["genre"]
            event.genre_method = "artist_mapping"
            event.genre_source = artist["evidence_source"]
            stats["artist_mapping"] += 1
        elif len(mapped) == 1:
            event.genre_public = next(iter(mapped))
            exact_public = any(normalize_raw(item.get("raw", "")) == normalize_raw(event.genre_public) for item in evidence)
            event.genre_method = "source_explicit" if exact_public else "source_mapping"
            stats[event.genre_method] += 1
        elif explicit_compound:
            event.genres_public = [g for g in PUBLIC_GENRES if g in mapped]
            event.genre_public = event.genres_public[0]
            event.genre_method = "source_mapping"
            stats["source_mapping"] += 1
        elif override and not event.co_headliners:
            event.genre_public = override["genre"]
            event.genre_method = "manual_override"
            event.genre_source = override["evidence_source"]
            stats["override"] += 1
        elif len(mapped) > 1 and artist and not event.co_headliners and artist["genre"] in mapped:
            # A reviewed exact artist profile can arbitrate overlapping
            # source categories, but cannot override wholly contrary evidence.
            event.genre_public = artist["genre"]
            event.genre_method = "artist_mapping"
            event.genre_source = artist["evidence_source"]
            stats["artist_mapping"] += 1
        elif len(mapped) > 1:
            conflicts.append({"event": event.headliner, "date": event.date, "genres": sorted(mapped)})
            stats["conflict"] += 1
        elif artist and not event.co_headliners:
            event.genre_public = artist["genre"]
            event.genre_method = "artist_mapping"
            event.genre_source = artist["evidence_source"]
            stats["artist_mapping"] += 1
        elif not mapped and (tribute_genre := infer_tribute_genre(event, mappings)):
            event.genre_public = tribute_genre
            event.genre_method = "event_context"
            event.genre_source = "official live tribute repertoire"
            stats["event_context"] += 1
        elif programme_genre := infer_reviewed_programme_genre(event):
            event.genre_public = programme_genre
            event.genre_method = "event_context"
            event.genre_source = "reviewed venue-scoped programme repertoire"
            stats["event_context"] += 1
        elif venue_genre := infer_venue_genre(event, evidence):
            event.genre_public = venue_genre
            event.genre_method = "event_context"
            event.genre_source = "venue"
            stats["event_context"] += 1
        elif context_genre := infer_context_genre(event):
            event.genre_public = context_genre
            event.genre_method = "event_context"
            event.genre_source = "event_title_or_series"
            stats["event_context"] += 1
        elif bill_genre := infer_bill_genre(event, mappings):
            event.genre_public = bill_genre
            event.genre_method = "bill_consensus"
            event.genre_source = "mapped_bill_artists"
            stats["bill_consensus"] += 1
        else:
            stats["blank_no_raw" if not evidence else "blank_unresolved_raw"] += 1
            for item in evidence:
                if item.get("raw"):
                    unresolved_raw[item["raw"]] += 1

        # Secondary reviewed genres describe the artist, not every event.
        # Apply only when an exact artist mapping supplied the primary genre
        # and no explicit event taxonomy competes with it.
        if (event.genre_method == "artist_mapping" and artist
            and not mapped and not evidence and not event.co_headliners
            and event.genre_public == artist["genre"]
            and artist.get("secondary_genres")):
            event.genres_public = [event.genre_public, *artist["secondary_genres"]]

        if not event.genre_public:
            identity = normalize_artist_component(
                genre_lookup_artist_identity(event.headliner)
            )
            item = unresolved_artists.setdefault(identity, {
                "artist": event.headliner, "affected_events": 0,
                "raw_genres": set(), "sources": set(),
                "reason": "festival" if event.festival_name else (
                    "conflicting_evidence" if len(mapped) > 1 else
                    ("unresolved_raw" if evidence else "no_raw_evidence")
                ),
            })
            item["affected_events"] += 1
            item["raw_genres"].update(x.get("raw") for x in evidence if x.get("raw"))
            item["sources"].update(x.get("source") for x in evidence if x.get("source"))

    # A genre explicitly supplied by a programme is event-level evidence,
    # not a universal artist fact. Reuse it for an otherwise unclassified
    # appearance only when at least two distinct dated performances agree.
    # No missing genres are invented from a venue or an opaque multi-act bill.
    from concert_calendar.genre_editorial import _safe_standalone_name
    same_run_artist_genres = defaultdict(lambda: defaultdict(set))
    for event in events:
        if (
            event.genre_public
            and event.genre_method in {"source_explicit", "source_mapping"}
            and not event.festival_name
            and not event.co_headliners
            and not event.openers
            and _safe_standalone_name(event.headliner)
        ):
            artist_key = normalize_artist_component(event.headliner)
            if artist_key:
                same_run_artist_genres[artist_key][event.genre_public].add(
                    (event.date[:10], event.venue)
                )
    for event in events:
        if (
            event.genre_public or event.genre_evidence or event.festival_name
            or event.co_headliners or event.openers
            or not _safe_standalone_name(event.headliner)
        ):
            continue
        artist_key = normalize_artist_component(event.headliner)
        consensus = same_run_artist_genres.get(artist_key, {})
        if len(consensus) != 1:
            continue
        genre, performances = next(iter(consensus.items()))
        if len(performances) < 2:
            continue
        event.genre_public = genre
        event.genre_method = "artist_source_consensus"
        event.genre_source = "independent_same_run_source_genre"
        stats["artist_source_consensus"] += 1
        stats["blank_no_raw"] -= 1
        unresolved = unresolved_artists.get(artist_key)
        if unresolved is not None:
            unresolved["affected_events"] -= 1
            if unresolved["affected_events"] <= 0:
                del unresolved_artists[artist_key]

    populated = sum(bool(event.genre_public) for event in events)
    return {
        "total": len(events), "populated": populated, "blank": len(events) - populated,
        **genre_coverage_breakdowns(events),
        "coverage_percentage": round(populated * 100 / len(events), 2) if events else 0,
        "source_explicit": stats["source_explicit"], "source_mapping": stats["source_mapping"],
        "artist_mapping": stats["artist_mapping"], "override": stats["override"],
        "event_context": stats["event_context"], "bill_consensus": stats["bill_consensus"], "artist_source_consensus": stats["artist_source_consensus"],
        "blank_no_raw": stats["blank_no_raw"], "blank_unresolved_raw": stats["blank_unresolved_raw"],
        "blank_festival": stats["blank_festival"],
        "blank_unresolved_taxonomy": stats["blank_unresolved_taxonomy"],
        "conflict_count": stats["conflict"],
        "conflicts": conflicts, "raw_inventory": dict(raw_inventory.most_common()),
        "raw_sources": {raw: sorted(sources) for raw, sources in sorted(raw_sources.items())},
        "raw_genres": [
            {"raw": raw, "frequency": frequency, "mapped_target": map_raw_genre(raw),
             "mapped_targets": map_raw_genres(raw),
             "sources": sorted(raw_sources[raw])}
            for raw, frequency in raw_inventory.most_common()
        ],
        "artist_mappings": [
            {**record, "method": "manual_override" if section == "overrides" else "artist_mapping"}
            for section, records in mappings.items() for record in records.values()
        ],
        "unresolved_artists": sorted((
            {**item, "raw_genres": sorted(item["raw_genres"]), "sources": sorted(item["sources"])}
            for item in unresolved_artists.values()
        ), key=lambda item: (-item["affected_events"], normalize_raw(item["artist"]))),
        "unresolved_raw": dict(unresolved_raw.most_common()), "vocabulary_violations": 0,
    }
