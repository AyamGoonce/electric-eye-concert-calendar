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
SIZE = re.compile(r"/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*/(?=[^/]+$)", re.I)
DECORATION = re.compile(r"\b(?:album[ _-]?cover|artwork|logo|banner|poster|advert(?:isement)?|badge|flyer|apple[ _-]?music|spotify|youtube)\b", re.I)
SAMPLE_SIZE = 6
BACKFILL_LIMIT = 32
TIMEOUT = (4, 8)


def photo_url(value):
    try:
        p = urlsplit(value or "")
        if (p.scheme != "https" or not PHOTO_HOST.fullmatch(p.netloc) or p.query or p.fragment
                or not re.search(r"\.jpe?g$", p.path, re.I) or not SIZE.search(p.path)):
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
                m = re.search(r"/s(\d+)/", self.anchor or "")
                if not m or int(m.group(1)) < 1000 or min(w, h) < 200:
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
    photos = list(parser.images)
    # Prefer landscape compositions for a 3:2 display. Distribute across the
    # whole article, rather than choosing the first six near-identical frames.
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


def enrich_live_photos(index, entries, previous=None, *, get=fetch_payload):
    """Reuse unchanged post samples; bulk-read full feeds for an archive backfill.

    Bulk pages are requested only when multiple eligible reviews remain in
    each page; sparse edits are retrieved by exact post ID. A failed request
    retains last-good metadata for that article only.
    No extra network work is needed once the archive is caught up.
    """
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

    def needs(pid):
        return "gp" not in articles[pid] or articles[pid].get("gpv") != version(sources[pid])

    def accept(entry):
        pid = post_id(entry)
        if pid not in articles or not needs(pid):
            return
        if not same_article(articles[pid]["u"], alternate_url(entry)):
            return
        rev = version(sources[pid])
        html = (entry.get("content") or {}).get("$t")
        if not rev or version(entry) != rev or not isinstance(html, str):
            return
        articles[pid]["gp"] = sample_photos(html)
        articles[pid]["gpv"] = rev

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

    # Prefer recent edits/new reviews, then older not-yet-indexed reviews.
    pending = sorted((p for p in articles if needs(p)), key=lambda p: (version(sources[p]), p), reverse=True)
    # On permanent bad/missing posts, don't starve the rest: rotate the
    # pending queue by UTC day when the batch exceeds the request budget.
    if len(pending) > BACKFILL_LIMIT:
        from datetime import date
        shift = (date.today().toordinal() * BACKFILL_LIMIT) % (len(pending) - 8)
        pending = pending[:8] + (pending[8+shift:] + pending[8:8+shift])[:BACKFILL_LIMIT-8]
    def fetch_one(pid):
        if not re.fullmatch(r"[0-9]+", pid):
            return None
        try:
            return get(FEED + "/" + pid, {"alt": "json"}).get("entry")
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        for entry in pool.map(fetch_one, pending[:BACKFILL_LIMIT]):
            if isinstance(entry, dict):
                try:
                    accept(entry)
                except (ValueError, TypeError, KeyError, AttributeError):
                    pass
    print(f"Live photography: {sum(bool(a.get('gp')) for a in articles.values())} reviews sampled; "
          f"{sum(needs(p) for p in articles)} pending", flush=True)
