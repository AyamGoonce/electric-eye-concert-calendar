"""Small, cached samples of original Electric Eye concert-review body photos.

Only metadata is exported: no files are downloaded or copied. A gallery failure
must never prevent the editorial index or calendar from being published.
"""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import re
from urllib.parse import unquote, urlsplit, urlunsplit

import requests

FEED = "https://www.electriceyerock.com/feeds/posts/default"
PHOTO_HOST = re.compile(r"(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)")
LEGACY = re.compile(r"^/img/a/[A-Za-z0-9_-]+(?:=(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*)?$", re.I)
SIZE = re.compile(r"/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*/(?=[^/]+$)", re.I)
DECORATION = re.compile(r"\b(?:album[ _-]?cover|artwork|logo|banner|poster|advert(?:isement)?|badge|flyer|screenshot|screen[ _-]?shot|apple[ _-]?music|spotify|youtube)\b", re.I)
SAMPLE_SIZE = 12
EXTRACTOR_VERSION = 3
BACKFILL_LIMIT = 240
HTML_BACKFILL_LIMIT = 240
EXPANSION_LIMIT = 24
TIMEOUT = (4, 8)


def photo_url(value):
    try:
        p = urlsplit(value or "")
        if p.scheme != "https" or not PHOTO_HOST.fullmatch(p.netloc) or p.query or p.fragment:
            return None
        if p.netloc == "blogger.googleusercontent.com" and LEGACY.fullmatch(p.path):
            return urlunsplit((p.scheme, p.netloc, p.path.split("=")[0] + "=s900", "", ""))
        if not re.search(r"\.(?:jpe?g|png)$", p.path, re.I) or not SIZE.search(p.path):
            return None
        return urlunsplit((p.scheme, p.netloc, SIZE.sub("/s900/", p.path), "", ""))
    except (ValueError, TypeError):
        return None


class Photos(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchor = None
        self.images = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.anchor = attrs.get("href")
        if tag != "img":
            return
        src = photo_url(attrs.get("src"))
        if not src or (self.anchor and photo_url(self.anchor) != src):
            return
        if DECORATION.search(unquote(urlsplit(src).path.rsplit("/", 1)[-1]) + " " +
                             (attrs.get("alt") or "") + " " + (attrs.get("title") or "")):
            return
        try:
            w, h = int(attrs.get("data-original-width", "")), int(attrs.get("data-original-height", ""))
        except (ValueError, TypeError):
            # Legacy Blogger posts often omit original dimensions but link to
            # their /s1600/ JPEG originals. Require a substantial inline photo.
            try:
                w, h = int(attrs.get("width", "0")), int(attrs.get("height", "0"))
                m = re.search(r"(?:/s(\d+)/|=s(\d+)$)", self.anchor or "")
                original_size = int(next((x for x in m.groups() if x is not None),"0")) if m else -1
                # s0 is Blogger's original-size link; require substantial inline
                # dimensions and a matching exact asset rather than an arbitrary
                # hyperlink. Do not recover video screenshots or logos.
                if (not self.anchor or original_size < 0 or
                    (original_size != 0 and original_size < 1000) or
                    min(w,h) < 200 or max(w,h) < 320):
                    return
            except (TypeError, ValueError):
                return
        else:
            if min(w, h) < 400 or max(w, h) < 800:
                return
        if not 0.4 <= w / h <= 3.0:
            return
        self.images.setdefault(src, w / h)

    def handle_endtag(self, tag):
        if tag == "a":
            self.anchor = None


def sample_photos(html):
    parser = Photos()
    parser.feed(html)
    return _samples(parser)


def _samples(parser):
    photos = list(parser.images)
    # Prefer landscape compositions for a 3:2 display. Distribute across the
    # whole article, rather than choosing the first several near-identical frames.
    landscape = [p for p in photos if parser.images[p] >= 1.15]
    portrait = [p for p in photos if parser.images[p] < 1.15]
    def evenly(pool, n):
        if len(pool) <= n:
            return pool
        if n == 1:
            return [pool[len(pool)//2]]
        return [pool[round(i * (len(pool)-1) / (n-1))] for i in range(n)]
    selected = evenly(landscape, SAMPLE_SIZE)
    if len(selected) < SAMPLE_SIZE:
        selected += evenly(portrait, SAMPLE_SIZE - len(selected))
    return selected



class ArticleBodyPhotos(Photos):
    """Read only the single Blogger post body, not recommendations/navigation."""
    def __init__(self):
        super().__init__()
        self.container = None
        self.depth = 0
        self.bodies = 0
        self.canonical = None
        self.closed_body = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "link" and "canonical" in (values.get("rel") or "").lower().split():
            self.canonical = values.get("href")
        if self.depth:
            if tag == self.container:
                self.depth += 1
            super().handle_starttag(tag, attrs)
        elif tag in ("div", "article", "section") and (
                "post-body" in (values.get("class") or "").split()
                or values.get("itemprop") == "articleBody"):
            self.bodies += 1
            self.container = tag
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth:
            super().handle_endtag(tag)
            if tag == self.container:
                self.depth -= 1
                if not self.depth:
                    self.closed_body = True
                    self.anchor = None

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)


def samples_from_article(html, url):
    parser = ArticleBodyPhotos()
    parser.feed(html)
    parser.close()
    if parser.bodies != 1 or not parser.closed_body or not same_article(url, parser.canonical):
        return None
    return _samples(parser)


def fetch_article_html(url):
    response = requests.get(url, timeout=TIMEOUT,
                            headers={"User-Agent": "ElectricEyeEditorialIndex/1.0"})
    response.raise_for_status()
    if not same_article(url, response.url):
        return None
    return response.text


def post_id(entry):
    match = re.search(r"post-(\d+)$", str((entry.get("id") or {}).get("$t", "")))
    return match.group(1) if match else None


def version(entry):
    return str((entry.get("updated") or {}).get("$t", ""))


def alternate_url(entry):
    return next((l.get("href") for l in entry.get("link", []) if l.get("rel") == "alternate"), None)


def same_article(a, b):
    try:
        aa, bb = urlsplit(a), urlsplit(b)
        return (aa.scheme == bb.scheme == "https" and
                aa.netloc in ("www.electriceyerock.com", "electriceyerock.com") and
                bb.netloc in ("www.electriceyerock.com", "electriceyerock.com") and
                aa.path == bb.path and not aa.query and not bb.query)
    except (TypeError, ValueError):
        return False


def fetch_payload(url, params):
    response = requests.get(url, params=params, timeout=TIMEOUT,
                            headers={"User-Agent": "ElectricEyeEditorialIndex/1.0"})
    response.raise_for_status()
    return response.json()


def enrich_live_photos(index, entries, previous=None, *, get=fetch_payload, get_html=None):
    """Reuse unchanged post samples; bulk-read full feeds for an archive backfill.

    Bulk pages are requested only when multiple eligible reviews remain in
    each page; sparse edits are retrieved by exact post ID. A failed request
    retains last-good metadata for that article only.
    No extra network work is needed once the archive is caught up.
    """
    if get_html is None and get is fetch_payload:
        get_html = fetch_article_html
    sources = {post_id(e): e for e in entries if post_id(e)}
    previous = {a.get("pi"): a for a in (previous or {}).get("articles", [])
                if a.get("pi")}
    articles = {a["pi"]: a for a in index["articles"]
                if a.get("pi") in sources and (a["y"] == "concert_review" or a.get("reviewArchive"))}
    for pid, article in articles.items():
        prior = previous.get(pid, {})
        if same_article(article["u"], prior.get("u")) and isinstance(prior.get("gp"), list):
            article["gp"] = list(dict.fromkeys(u for u in (photo_url(p) for p in prior["gp"]) if u))[:SAMPLE_SIZE]
            article["gpv"] = prior.get("gpv", "")
            article["gpa"] = prior.get("gpa", 1)
            if prior.get("gps"):
                article["gps"] = prior["gps"]

    def needs(pid):
        article = articles[pid]
        return ("gp" not in article or article.get("gpv") != version(sources[pid])
                or (not article["gp"] and article.get("gpa") != EXTRACTOR_VERSION))

    def expandable(pid):
        article = articles[pid]
        return not needs(pid) and article.get("gpa") != EXTRACTOR_VERSION and len(article.get("gp", [])) >= 6

    # A newly published retrospective may have an older performance date.
    # Prioritize both latest concert date and latest publication for every artist.
    priority = set()
    for artist in index.get("artists", {}).values():
        reviews = [index["articles"][i] for i in artist.get("ga", artist.get("da", []))
                   if isinstance(i,int) and 0 <= i < len(index["articles"])
                   and index["articles"][i].get("pi") in articles]
        if reviews:
            priority.add(max(reviews,key=lambda a:(a.get("d",""),a.get("pd","")))["pi"])
            priority.add(max(reviews,key=lambda a:(a.get("pd") or a.get("d",""),a.get("d","")))["pi"])

    fresh_empty = set()

    def accept(entry, expand=False):
        pid = post_id(entry)
        if pid not in articles or not (needs(pid) or (expand and expandable(pid))):
            return
        if not same_article(articles[pid]["u"], alternate_url(entry)):
            return
        rev = version(sources[pid])
        html = (entry.get("content") or {}).get("$t")
        if not rev or version(entry) != rev or not isinstance(html, str):
            return
        samples = sample_photos(html)
        # Re-extracting the same unchanged version may safely retain previous
        # validated photos. Edits replace the old sample, not resurrect images.
        if articles[pid].get("gpv") == rev:
            samples = list(dict.fromkeys(samples + articles[pid].get("gp", [])))[:SAMPLE_SIZE]
        articles[pid]["gp"] = samples
        articles[pid]["gpv"] = rev
        articles[pid]["gpa"] = EXTRACTOR_VERSION
        articles[pid]["gps"] = "feed" if samples else "no_eligible_photos"
        if not samples:
            fresh_empty.add(pid)

    # Accept a full entry already present without an additional request.
    for source in sources.values():
        accept(source)

    # Summary and full feeds share the same ordered post collection. Use the
    # summary offsets to fetch only blocks containing multiple pending reviews.
    # Validate each returned post ID, URL and revision independently, so a
    # feed reorder cannot misattribute a photo. At most 36 pages per build.
    # No image bytes are fetched. A sparse future update skips bulk requests.
    page_size = 50
    blocks = []
    for offset in range(0, len(entries), page_size):
        count = sum(1 for e in entries[offset:offset+page_size]
                    if post_id(e) in articles and needs(post_id(e)))
        if count >= 4:
            blocks.append((count, offset+1))
    blocks.sort(key=lambda pair: (-pair[0], pair[1]))

    def fetch_block(pair):
        try:
            return get(FEED, {"alt": "json", "max-results": page_size,
                              "start-index": pair[1]})["feed"].get("entry") or []
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            return []

    with ThreadPoolExecutor(max_workers=4) as pool:
        for page in pool.map(fetch_block, blocks[:36]):
            for e in page:
                if isinstance(e, dict):
                    try:
                        accept(e)
                    except (ValueError, TypeError, KeyError, AttributeError):
                        pass

    # New/edited reviews and each artist's latest concert/publication come
    # first. Rotate a reserve of older pending work to avoid starvation if
    # individual Blogger posts keep failing. Expansion never displaces fixes.
    from datetime import date
    pending = sorted((p for p in articles if needs(p)),
                     key=lambda p: (p in priority,version(sources[p]),articles[p].get("d",""),p),
                     reverse=True)
    if len(pending) > BACKFILL_LIMIT:
        keep = BACKFILL_LIMIT * 3 // 4
        tail = pending[keep:]
        shift = (date.today().toordinal() * (BACKFILL_LIMIT-keep)) % len(tail)
        pending = pending[:keep] + (tail[shift:] + tail[:shift])[:BACKFILL_LIMIT-keep]
    fixes = pending[:BACKFILL_LIMIT]
    expansion = sorted((p for p in articles if expandable(p)),
                       key=lambda p: (p in priority,version(sources[p]),p), reverse=True)
    if expansion and len(fixes) < BACKFILL_LIMIT:
        # Keep the latest reviews up front, and progress the older pool on
        # subsequent runs. Never fetch unchanged expanded samples again.
        expansion = expansion[:min(EXPANSION_LIMIT,BACKFILL_LIMIT-len(fixes))]
    else:
        expansion = []
    def fetch_one(pid):
        if not re.fullmatch(r"[0-9]+", pid):
            return None
        try:
            return get(FEED + "/" + pid, {"alt": "json"}).get("entry")
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            return None
    with ThreadPoolExecutor(max_workers=6) as pool:
        for pid,entry in zip(fixes+expansion,pool.map(fetch_one,fixes+expansion)):
            if isinstance(entry, dict):
                try:
                    # An exact-post response must match the requested ID.
                    if post_id(entry) == pid:
                        accept(entry, expand=pid in expansion)
                except (ValueError, TypeError, KeyError, AttributeError):
                    pass
    # Full-feed APIs sometimes omit or truncate newer/older bodies. Recover
    # directly from the canonical article HTML, bounded and only for unresolved
    # posts. A verified empty body is cached, a failed response is retried next
    # refresh. Never read images outside the article itself.
    if get_html:
        fallback = sorted(
            {pid for pid in fixes if needs(pid)} | fresh_empty,
            key=lambda p: (p in priority, version(sources[p]), p), reverse=True,
        )[:HTML_BACKFILL_LIMIT]
        for pid in fresh_empty - set(fallback):
            articles[pid]["gpa"] = EXTRACTOR_VERSION - 1
            articles[pid]["gps"] = "pending_article_body"
        def fetch_body(pid):
            try:
                html = get_html(articles[pid]["u"])
                return samples_from_article(html, articles[pid]["u"]) if isinstance(html, str) else None
            except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            for pid, samples in zip(fallback, pool.map(fetch_body, fallback)):
                if samples is None or not version(sources[pid]):
                    if pid in fresh_empty:
                        articles[pid]["gpa"] = EXTRACTOR_VERSION - 1
                        articles[pid]["gps"] = "pending_article_body"
                    continue
                article = articles[pid]
                if article.get("gpv") == version(sources[pid]):
                    samples = list(dict.fromkeys(samples + article.get("gp", [])))[:SAMPLE_SIZE]
                article.update(gp=samples, gpv=version(sources[pid]), gpa=EXTRACTOR_VERSION,
                               gps="article_body" if samples else "no_eligible_photos")
    stats = {
        "eligibleReviews": len(articles),
        "sampledReviews": sum(bool(a.get("gp")) for a in articles.values()),
        "pendingReviews": sum(needs(p) for p in articles),
        "confirmedEmptyReviews": sum(not needs(p) and not a.get("gp") for p, a in articles.items()),
        "articleBodyRecovery": sum(a.get("gps") == "article_body" for a in articles.values()),
        "latestReviews": len(priority),
        "latestReviewsWithPhotos": sum(bool(articles[p].get("gp")) for p in priority),
    }
    index.setdefault("diagnostics", {})["livePhotography"] = stats
    print(f"Live photography: {sum(bool(a.get('gp')) for a in articles.values())} reviews sampled; "
          f"{sum(needs(p) for p in articles)} pending; "
          f"{sum(bool(articles[p].get('gp')) for p in priority)}/{len(priority)} latest review records have photos", flush=True)

