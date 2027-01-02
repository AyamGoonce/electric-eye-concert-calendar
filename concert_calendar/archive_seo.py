"""Static, evidence-backed metadata and an opt-in advertising policy.

Generated route HTML is a collection of original Electric Eye coverage,
not a new article or an unverified biography. All URLs remain unchanged.
"""
from pathlib import Path
import html
import json
import re
from urllib.parse import urlsplit, urlunsplit

import requests

ARCHIVE = "https://archive.electriceyerock.com"
SEARCH = "https://www.electriceyerock.com/p/search-and-explore.html"
REGISTRY = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/artist-links-public/artist-links.json"
AD_CONFIG = Path(__file__).with_name("archive_ads.json")
HEADINGS = {
    "concert_review": "Concert Reviews", "interview": "Interviews",
    "album_review": "Album Reviews", "news": "News",
    "playlist": "Playlists", "other": "More from Electric Eye",
}
BLOGGER = re.compile(r"(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)")
SIZE = re.compile(r"/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*/(?=[^/]+$)", re.I)


def esc(value):
    return html.escape(str(value or ""), quote=True)


def safe_https(value):
    if not isinstance(value, str) or not value or len(value) > 2048 or re.search(r"[\s\\]", value):
        return None
    try:
        p = urlsplit(value)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.port:
            return None
        return p
    except ValueError:
        return None


def article_url(value):
    p = safe_https(value)
    return bool(p and p.netloc in ("www.electriceyerock.com", "electriceyerock.com")
                and re.fullmatch(r"/\d{4}/\d{2}/[^/]+\.html", p.path)
                and not p.query and not p.fragment)


def article_records(index, ids):
    records, seen = [], set()
    for i in ids:
        if not isinstance(i, int) or i < 0 or i >= len(index.get("articles", [])):
            continue
        a = index["articles"][i]
        if article_url(a.get("u")) and a.get("t") and a["u"] not in seen:
            seen.add(a["u"])
            records.append(a)
    return sorted(records, key=lambda a: (a.get("d", ""), a["u"]), reverse=True)


def list_phrase(values):
    if len(values) <= 2:
        return " and ".join(values)
    return ", ".join(values[:-1]) + " and " + values[-1]


def clip(value, limit=160):
    return value if len(value) <= limit else value[:limit-1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def social_photo(records, name, aliases, slugify):
    names = [slugify(n) for n in [name, *aliases] if slugify(n)]
    def named(a):
        return any("-"+n+"-" in "-"+slugify(a["t"])+"-" for n in names)
    ordered = sorted(records, key=lambda a: (
        0 if a.get("y") == "concert_review" else 2 if a.get("y") == "news" else 1,
        not named(a)))
    for a in ordered:
        p = safe_https(a.get("im"))
        # No unverified/tiny video preview or unrelated externally hosted image.
        if p and BLOGGER.fullmatch(p.hostname):
            if p.hostname == "blogger.googleusercontent.com" and re.fullmatch(r"/img/a/[A-Za-z0-9_-]+(?:=(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*)?", p.path, re.I):
                return urlunsplit((p.scheme, p.netloc, p.path.split("=")[0] + "=s1200", "", ""))
            if SIZE.search(p.path):
                return urlunsplit((p.scheme, p.netloc, SIZE.sub("/s1200/", p.path), "", ""))
    return None


def artist_social_photo(index, artist):
    """Use exactly the published portrait candidates in their chosen order.

    Metadata cannot inspect a decoded video thumbnail. Skip video candidates,
    and omit the image altogether for a video-only or suppressed portrait.
    """
    for candidate in artist.get("hc", []):
        if not isinstance(candidate, dict) or (candidate.get("id") not in artist.get("ar", []) and candidate.get("reviewedSource") is not True):
            continue
        i = candidate.get("id")
        if type(i) is not int or not 0 <= i < len(index["articles"]):
            continue
        p = safe_https(candidate.get("im"))
        if p and BLOGGER.fullmatch(p.hostname):
            if p.hostname == "blogger.googleusercontent.com" and re.fullmatch(r"/img/a/[A-Za-z0-9_-]+(?:=(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*)?", p.path, re.I):
                return urlunsplit((p.scheme, p.netloc, p.path.split("=")[0] + "=s1200", "", ""))
            if SIZE.search(p.path):
                return urlunsplit((p.scheme, p.netloc, SIZE.sub("/s1200/", p.path), "", ""))
            return p.geturl()
    return None


def verified_registry():
    try:
        response = requests.get(REGISTRY, timeout=(3, 5))
        response.raise_for_status()
        data = response.json()
        if data.get("schemaVersion") == 1 and isinstance(data.get("artists"), dict):
            return data["artists"]
    except (requests.RequestException, ValueError, AttributeError):
        pass
    return {}


def profile_ok(platform, value):
    p = safe_https(value)
    if not p or p.query or p.fragment:
        return False
    host, path = p.hostname, p.path.rstrip("/")
    if platform == "appleMusic":
        return host == "music.apple.com" and bool(re.fullmatch(r"/(?:[a-z]{2}/)?artist/(?:[^/]+/)?[1-9][0-9]{0,19}", path))
    if platform == "youtube":
        return host in ("youtube.com", "www.youtube.com") and bool(re.fullmatch(r"/(?:@[\w.-]{1,100}|channel/UC[A-Za-z0-9_-]{22}|(?:user|c)/[\w.-]{1,100})", path, re.ASCII))
    if platform in ("facebook", "instagram"):
        return host in (platform+".com", "www."+platform+".com") and bool(re.fullmatch(r"/[\w.-]{1,100}", path, re.ASCII)) and path[1:].lower() not in {"share","sharer","search","watch","videos","reels","reel","p","explore","accounts","login","about","posts","events","groups","pages","redirect","intent","channel","user","c"}
    if platform == "website":
        return bool(re.search(r"\.[a-z]{2,63}$",host)) and not re.search(r"(?:^|\.)(facebook\.com|instagram\.com|youtube\.com|youtu\.be|apple\.com|wikidata\.org|wikipedia\.org|musicbrainz\.org|linktr\.ee|spotify\.com)$",host)
    return False


def same_as(artist, slug, registry):
    identity = artist.get("identity") or {}
    aid = str(identity.get("appleArtistId") or "") if identity.get("appleIdentityConfidence") == "HIGH" else ""
    aid = aid if re.fullmatch(r"[1-9][0-9]{0,19}", aid) else ""
    links = []
    if profile_ok("website", artist.get("os")):
        links.append(artist["os"])
    if aid:
        links.append("https://music.apple.com/artist/"+aid)
    record = (registry or {}).get(slug) or {}
    if not isinstance(record,dict):
        return links
    anchors=record.get("anchors") or {}
    if not isinstance(anchors,dict):
        return links
    if record.get("name") != artist.get("n") or (aid and anchors.get("apple") not in (None, "", aid)):
        return links
    values=record.get("links") or {}
    if not isinstance(values,dict):
        return links
    for platform, item in values.items():
        if not isinstance(item, dict):
            continue
        value = item.get("url")
        if (item.get("confidence") not in ("verified", "corroborated") or
                not isinstance(item.get("evidence"), list) or not item["evidence"] or not profile_ok(platform,value)):
            continue
        if platform == "appleMusic" and aid:
            if value.rstrip("/").rsplit("/",1)[-1] != aid:
                continue
            # prefer the exact canonical registry URL over the short URL
            links = [u for u in links if u != "https://music.apple.com/artist/"+aid]
        if value not in links:
            links.append(value)
    return links


def load_ads_config():
    try:
        config = json.loads(AD_CONFIG.read_text(encoding="utf-8"))
        return config if isinstance(config, dict) else {}
    except (OSError, ValueError):
        return {}


def ads_attributes(config, slug, artist, direct):
    """Fail closed: only manually reviewed, well-covered artist routes."""
    if (config.get("enabled") is not True or config.get("hosting_confirmed") is not True or
        config.get("consent_confirmed") is not True or config.get("manual_placements_confirmed") is not True or
        (config.get("automatic_eligibility") is not True and
         (not isinstance(config.get("reviewed_artist_slugs"), list) or slug not in config["reviewed_artist_slugs"])) or
        (artist.get("identity") or {}).get("hideFromArtistIndex") or len(direct) < 3 or
        sum(a.get("y") == "concert_review" for a in direct) < 1):
        return ""
    client, slot = config.get("publisher_id"), config.get("slot_id")
    if not isinstance(client,str) or not re.fullmatch(r"ca-pub-\d{16}", client) or not isinstance(slot,str) or not re.fullmatch(r"\d{6,16}", slot):
        return ""
    return f' data-ee-ad-client="{esc(client)}" data-ee-ad-slot="{esc(slot)}"'


def metadata(title, description, canonical, name, records=(), image=None, subject=None, entries=None):
    """Return HTML head tags; no fictional article author/date/rating."""
    desc = clip(description)
    tags = [
        f'<meta name="description" content="{esc(desc)}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Electric Eye">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(desc)}">',
    ]
    if image:
        tags += [f'<meta property="og:image" content="{esc(image)}">',
                 f'<meta name="twitter:image" content="{esc(image)}">']
    page = {"@type":"CollectionPage","@id":canonical+"#page","url":canonical,
            "name":title,"description":desc,"inLanguage":"en",
            "isPartOf":{"@type":"WebSite","@id":ARCHIVE+"/#website","name":"Electric Eye Archive","url":ARCHIVE+"/"}}
    graph = [page, {"@type":"BreadcrumbList","@id":canonical+"#breadcrumbs","itemListElement":[
        {"@type":"ListItem","position":1,"name":"Search & Explore","item":SEARCH},
        {"@type":"ListItem","position":2,"name":name,"item":canonical}
    ]}]
    page["breadcrumb"]={"@id":canonical+"#breadcrumbs"}
    if image:
        page["primaryImageOfPage"]={"@type":"ImageObject","url":image}
    if subject:
        page["about"] = {"@id":canonical+"#subject"}
        graph.append(dict(subject, **{"@id":canonical+"#subject"}))
    items = entries if entries is not None else [(a["t"],a["u"]) for a in records]
    if items:
        page["mainEntity"]={"@type":"ItemList","itemListElement":[
            {"@type":"ListItem","position":i+1,"name":label,"url":url} for i,(label,url) in enumerate(items)]}
    payload = json.dumps({"@context":"https://schema.org","@graph":graph},ensure_ascii=False,separators=(",",":"))
    payload = payload.replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    tags.append('<script type="application/ld+json">'+payload+'</script>')
    return "\n  ".join(tags)


def static_body(name, description, records=(), links=(), image=None):
    parts = ['<div id="ee-static-archive" class="ee-static-archive">',
             f'<a class="ee-page-kicker ee-home-link" href="{SEARCH}">Electric Eye · Search &amp; Explore</a>',
             f'<h1 class="ee-artist-title">{esc(name)}</h1>',
             f'<p class="ee-page-context">{esc(description)}</p>']
    if image:
        parts.append(f'<img class="ee-static-photo" src="{esc(image)}" alt="" width="900" height="600" loading="lazy">')
    if links:
        parts.append('<ul class="ee-static-links">')
        parts += [f'<li><a href="{esc(url)}">{esc(label)}</a></li>' for label,url in links]
        parts.append('</ul>')
    if records:
        parts.append('<section><h2>Electric Eye coverage</h2><ul class="ee-static-links">')
        parts += [f'<li><a href="{esc(a["u"])}">{esc(a["t"])}</a></li>' for a in records]
        parts.append('</ul></section>')
    parts.append('</div>')
    return "".join(parts)
