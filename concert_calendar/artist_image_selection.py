"""One ordered, editorially eligible artist portrait list for every consumer.

Article associations and article thumbnails are not portrait permissions.
Explicit owner decisions are keyed by permanent artist slug and article URL.
"""
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit, unquote

OVERRIDES = Path(__file__).with_name("artist_image_overrides.json")
BLOGGER = re.compile(r"(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)")
VIDEO = re.compile(r"(?:img\.youtube\.com|i[0-9]*\.ytimg\.com)")
ARTICLE = re.compile(r"/\d{4}/\d{2}/[^/]+\.html")
TRIBUTE = re.compile(r"\b(?:tribute to|in memory of|in memoriam|rip|r i p|obituary|children of|tribute band|cover band|celebration of)\b")


def normalized(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold().replace("’", "").replace("'", "")).strip()


def trusted_image(value):
    try:
        p = urlsplit(value or "")
        if p.scheme != "https" or p.username or p.password or p.port or not p.hostname:
            return False
        return bool(BLOGGER.fullmatch(p.hostname) or (
            VIDEO.fullmatch(p.hostname) and re.fullmatch(r"/(?:vi|vi_webp)/[A-Za-z0-9_-]{11}/[^/]+", p.path)))
    except ValueError:
        return False


def source_url(value):
    try:
        p = urlsplit(value or "")
        return p.scheme == "https" and p.netloc in ("www.electriceyerock.com", "electriceyerock.com") and bool(ARTICLE.fullmatch(p.path)) and not p.query and not p.fragment
    except ValueError:
        return False


def load_overrides(path=OVERRIDES):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Artist image registry must be an object")
    for slug, decision in data.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("Invalid artist slug: " + slug)
        if decision is not None and (not isinstance(decision, dict) or
                not source_url(decision.get("article_url")) or not trusted_image(decision.get("image_url")) or
                ("allow_related_source" in decision and type(decision["allow_related_source"]) is not bool) or
                ("renew_on_direct_review" in decision and type(decision["renew_on_direct_review"]) is not bool)):
            raise ValueError("Invalid artist image override: " + slug)
    return data


def matches(names, value):
    text = " " + normalized(value) + " "
    return any(" " + name + " " in text for name in names)


def filename_evidence(names, article):
    # A specific full name in the original photographic filename, not in the
    # opaque Blogger ID, URL slug, image size, or article metadata.
    p = urlsplit(article.get("im", ""))
    if not BLOGGER.fullmatch(p.hostname or ""):
        return False
    file = unquote(p.path.rsplit("/", 1)[-1])
    if not re.search(r"\.(?:jpe?g|png|webp)$", file, re.I):
        return False
    stem = re.sub(r"\.[^.]+$", "", file)
    # Camera names often omit spaces. Accept exact bounded compact full name,
    # never short names or a surname alone.
    for name in names:
        if len(name.replace(" ", "")) < 8:
            continue
        if matches([name], stem) or re.search(r"(?<![a-z])" + re.escape(name.replace(" ", "")) + r"(?![a-z])", unicodedata.normalize("NFKD", stem).casefold()):
            return True
    return False


def eligible(artist, article, i):
    if not trusted_image(article.get("im")):
        return False
    names = {normalized(n) for n in [artist["n"], *artist.get("al", [])] if normalized(n)}
    title = article.get("t", "")
    kind = article.get("y")
    subject = title.split(" @ ", 1)[0] if kind == "concert_review" else title
    # Do not let a tribute, cover band or compilation borrow its subject's
    # identity. A specifically reviewed photoperformer decision can override.
    if TRIBUTE.search(normalized(subject)) and not any(TRIBUTE.search(name) for name in names):
        memorial = re.match(r"^(?:r i p|rip|in memoriam|in memory of) ", normalized(subject))
        explicit_memorial = memorial and i in artist.get("da", []) and matches(names, subject)
        if not explicit_memorial:
            # Dedicated playlists are evaluated separately below.
            if kind != "playlist" or not re.search(r"\b(?:r i p|rip|in memoriam)\b", normalized(subject)):
                return False
    if kind == "playlist":
        # Dedicated playlists only: the named artist must lead the actual
        # playlist title, rather than be one of numerous tagged contributors.
        name_title = re.sub(r"^.*?\bplaylist\s*[:–—-]\s*", "", title, flags=re.I)
        # Repeated Electric Eye editorial series with an explicit single
        # named dedicatee, even when the tracks involve other artists.
        name_title = re.sub(r"^\s*(?:mixing desk hero\s*:\s*|r\.?i\.?p\.?\s+|in memoriam\s*[:–—-]?\s*)", "", name_title, flags=re.I)
        title_name = normalized(name_title)
        dedicated = any(title_name == name or title_name.startswith(name+" ") for name in names)
        return bool(dedicated and (i in artist.get("da", []) or len(article.get("a", [])) == 1
                    or re.search(r"\bmixing desk hero\s*:", title, re.I) or filename_evidence(names, article)))
    if i in artist.get("da", []) and matches(names, subject):
        return True
    return filename_evidence(names, article)


def direct_renewal(artist, articles, ids, selected_id):
    """Allow only an unambiguously named, newer direct performance photo."""
    from concert_calendar.gallery_eligibility import exact_date
    selected = articles[selected_id]
    baseline = exact_date(selected.get("ed") or selected.get("d"))
    if not baseline:
        return None
    name = normalized(artist["n"])
    eligible_ids = []
    for i in ids:
        article = articles[i]
        performed = exact_date(article.get("ed"))
        if (i not in artist.get("da", []) or i in artist.get("ra", [])
                or article.get("y") != "concert_review"
                or not performed or performed <= baseline
                or normalized(article.get("t", "").split(" @ ", 1)[0]) != name
                or not eligible(artist, article, i)
                or not filename_evidence({name}, article)):
            continue
        eligible_ids.append(i)
    return max(eligible_ids, key=lambda i: (articles[i]["ed"], articles[i]["u"])) if eligible_ids else None


def apply_artist_images(index, overrides=None):
    """Populate hc, including authoritative empty lists. No mutation of ar/da/im."""
    if overrides is None:
        overrides = load_overrides()
    articles = index["articles"]
    article_by_url = {article.get("u"): i for i, article in enumerate(articles)}
    diagnostics = {"selected": 0, "automatic": 0, "override": 0, "suppressed": 0, "unresolved": [], "staleOverrides": [], "renewed": []}
    for slug, artist in index["artists"].items():
        ids = [i for i in artist.get("ar", []) if isinstance(i, int) and 0 <= i < len(articles)]
        if slug in overrides:
            decision = overrides[slug]
            if decision is None:
                rows = []
                diagnostics["suppressed"] += 1
            else:
                match = next((i for i in ids if articles[i].get("u") == decision["article_url"]), None)
                related = False
                if match is None and decision.get("allow_related_source") is True:
                    # Explicitly approved in the owner's visual review. This
                    # grants portrait permission only, not article or gallery
                    # association, and never affects automatic candidates.
                    match = article_by_url.get(decision["article_url"])
                    related = match is not None
                if match is None:
                    rows = []
                    diagnostics["staleOverrides"].append(slug)
                else:
                    # Owner-selected source image remains authoritative even if
                    # the Blogger feed omits or changes its media thumbnail.
                    rows = [{"id": match, "im": decision["image_url"]}]
                    if related:
                        rows[0]["reviewedSource"] = True
                    diagnostics["override"] += 1
                    if decision.get("renew_on_direct_review") is True:
                        replacement = direct_renewal(artist, articles, ids, match)
                        if replacement is not None:
                            rows = [{"id": replacement, "im": articles[replacement]["im"]}]
                            diagnostics["renewed"].append(slug)
        else:
            candidates = [i for i in ids if i not in artist.get("ra", []) and eligible(artist, articles[i], i)]
            candidates.sort(key=lambda i: (articles[i].get("d", ""), articles[i].get("u", "")), reverse=True)
            candidates.sort(key=lambda i: 0 if articles[i].get("y") == "concert_review" else 2 if articles[i].get("y") == "news" else 1)
            rows = [{"id": i, "im": articles[i]["im"]} for i in candidates]
            if rows:
                diagnostics["automatic"] += 1
        artist["hc"] = rows
        if rows:
            diagnostics["selected"] += 1
        elif slug not in overrides and not artist.get("identity", {}).get("hideFromArtistIndex"):
            diagnostics["unresolved"].append(slug)
    index.setdefault("diagnostics", {})["artistImages"] = diagnostics
    return diagnostics
