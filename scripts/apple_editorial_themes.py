"""Opt-in editorial themes. No artist mappings, pinned products or free-text queries."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse

try:
    from .apple_index_recovery import normalize, affiliate_link, card_key, get_text, ITUNES_URL
    from .apple_read_pilot import toolbox_book_link, product_identity, READ_PILOT_VERSION
except ImportError:
    from apple_index_recovery import normalize, affiliate_link, card_key, get_text, ITUNES_URL
    from apple_read_pilot import toolbox_book_link, product_identity, READ_PILOT_VERSION

SOURCE = "EDITORIAL_THEME"
# A controlled vocabulary of concepts, not product titles. Unknown labels are
# ignored until they have an explicit, reviewed evidence and search profile.
THEMES = {
    "serial killers": {
        "aliases": {"serial killer", "serial killers", "serial murder", "serial murders",
                    "tueur en serie", "tueurs en serie", "serienmorder"},
        "pattern": r"\b(?:serial (?:killers?|murders?|murderers?|killings?)|tueurs? en serie|meurtres? en serie|serienmorder(?:in|n)?|serienmorde?)\b",
        "terms": {"default": ("serial killer", "serial killers"),
                  "fr": ("serial killer", "tueur en série"), "de": ("serial killer", "Serienmörder")},
    },
}
# Require story/subject evidence, not a passing analogy or incidental mention.
CENTRAL = re.compile(r"\b(?:investigat\w*|detectives?|police|case|cases|documentary|documentaire|true crime|crime|crimes|murders?|meurtres?|enquet\w*|inspecteur\w*|policier\w*|thriller|profil\w*|victims?|victimes?|hunt\w*|pursu\w*|chass\w*|traqu\w*|geschichte|ermittl\w*|kommissar\w*|verbrechen|mord\w*|opfer|biograph\w*|history|histoire|study|etude|accounts?)\b")
INCIDENTAL = re.compile(r"\b(?:like a|as if|compared to|unlike a|comme un|comme une|metaphor|metaphore|not a|pas un|not about|unrelated to)\s+(?:\w+\s+){0,3}(?:serial killer|tueur en serie|serienmorder)\b")
INSTRUCTION = re.compile(r"\b(?:how to (?:kill|murder|become|evade)|guide to (?:killing|murdering|getting away)|comment (?:tuer|assassiner|devenir)|anleitung zum)\b")


def theme_labels(labels):
    out = set()
    for label in labels or []:
        match = re.fullmatch(r"\s*theme\s*:\s*(.+?)\s*", str(label), re.I)
        if match:
            name = normalize(match[1])
            out.update(key for key, spec in THEMES.items() if name in spec["aliases"])
    return sorted(out)


def payload_themes(payload):
    return [t for t in (payload.get("subject") or {}).get("editorialThemes", []) if t in THEMES]


def parameters(theme, country):
    spec = THEMES[theme]
    for term in spec["terms"].get(country, spec["terms"]["default"]):
        for entity in ("movie", "ebook", "audiobook"):
            yield entity, {"term": term, "media": entity, "entity": entity, "limit": 200}


def theme_card(row, theme, entity, country):
    kind = row.get("kind") or row.get("wrapperType")
    if kind != ("feature-movie" if entity == "movie" else entity):
        return None
    title = str(row.get("trackName") or row.get("collectionName") or "")
    creator = str(row.get("artistName") or "")
    description = normalize(html.unescape(re.sub(r"<[^>]*>", " ", str(row.get("longDescription") or row.get("description") or ""))))
    t = normalize(title)
    pattern = re.compile(THEMES[theme]["pattern"])
    if not title or not creator or INSTRUCTION.search(t + " " + description) or INCIDENTAL.search(description):
        return None
    # A title match still needs relevant catalogue description. For unrelated
    # titles require thematic and narrative context in the same sentence span.
    matches = list(pattern.finditer(description))
    if not matches or not (pattern.search(t) or any(CENTRAL.search(description[max(0, m.start()-100):m.end()+100]) for m in matches)):
        return None
    ident = str(row.get("trackId") or row.get("collectionId") or "")
    url = str(row.get("trackViewUrl") or row.get("collectionViewUrl") or "")
    art = str(row.get("artworkUrl100") or row.get("artworkUrl60") or "")
    try:
        p, a = urllib.parse.urlsplit(url), urllib.parse.urlsplit(art)
        if not ident.isdigit() or p.scheme != "https" or p.username or p.password or a.scheme != "https" or not a.hostname or not a.hostname.endswith(".mzstatic.com") or a.username or a.password:
            return None
        if entity == "movie":
            if p.hostname not in {"itunes.apple.com", "tv.apple.com"} or not re.fullmatch(r"/"+country+r"/movie/(?:[^/]+/)?(?:id)?"+ident,p.path):
                return None
            link = affiliate_link(url, "WATCH")
        else:
            found = product_identity(url, country)
            if not found or found[1] != ("book" if entity == "ebook" else "audiobook"):
                return None
            link = toolbox_book_link(url, ident, country)
    except ValueError:
        return None
    if not link:
        return None
    reason = "Explicit article theme: " + theme
    return {"stableId": ident, "title": title, "creator": creator,
            "category": "WATCH" if entity == "movie" else "READ",
            "mediaType": {"movie":"Film", "ebook":"Book", "audiobook":"Audiobook"}[entity],
            "url": link, "canonicalAppleUrl": urllib.parse.urlunsplit(("https",p.netloc,p.path,"","")),
            "artworkUrl": art, "storefront": country.upper(),
            "relevanceTier": "CONTEXTUAL", "relevanceScore": 60 if pattern.search(t) else 50,
            "relevanceReason": reason, "relationshipContext": reason,
            "discoverySource": SOURCE, "recommendationProvenance": SOURCE, "editorialTheme": theme,
            **({"readPilotVersion":READ_PILOT_VERSION,"affiliateStatus":"PILOT_TOOLBOX_FORMAT"} if entity != "movie" else {})}


def cache_key(theme, entity, params, country):
    return "editorial-theme-v1|" + "|".join((country, theme, entity, params["term"]))


def collect(payload, country, lookup):
    cards = []
    for theme in payload_themes(payload):
        for entity, params in parameters(theme, country):
            cards.extend(lookup(theme, entity, params, country) or [])
    return cards


def apply_cards(payload, cards, themes=None):
    """Preserve existing non-theme order. Add only opted-in, deduplicated cards.
    Removing a label removes its cards, not the underlying artist results."""
    active = set(payload_themes(payload) if themes is None else themes)
    subject = dict(payload.get("subject") or {})
    if active:
        subject["editorialThemes"] = sorted(active)
    else:
        subject.pop("editorialThemes", None)
    if not active and not payload_themes(payload) and not any(
        c.get("discoverySource")==SOURCE for g in payload.get("categories",[]) for c in g.get("items",[])
    ):
        return payload
    groups = []
    for cat in ("LISTEN", "WATCH", "READ"):
        prior = next((g for g in payload.get("categories",[]) if g.get("category")==cat), {})
        items = [c for c in prior.get("items",[]) if c.get("discoverySource")!=SOURCE]
        seen = {card_key(c) for c in items}
        editions = {(normalize(c.get("title")),normalize(c.get("creator")),c.get("mediaType")) for c in items}
        added = []
        for c in sorted(cards, key=lambda x:(-x.get("relevanceScore",0),normalize(x.get("title")),x.get("stableId",""))):
            if c.get("category")!=cat or c.get("editorialTheme") not in active or cat=="LISTEN":
                continue
            key, edition = card_key(c), (normalize(c.get("title")),normalize(c.get("creator")),c.get("mediaType"))
            if key not in seen and edition not in editions:
                added.append(c)
                seen.add(key); editions.add(edition)
        # Keep the artist-based sequence intact. A labelled theme comes before
        # trailing generic genre filler, never ahead of direct artist content.
        position = len(items)
        while position and (
            items[position-1].get("discoverySource") in {"GENRE_ARTIST_FILM","REVIEWED_GENRE"}
            or (cat=="READ" and items[position-1].get("relevanceTier")=="CONTEXTUAL" and items[position-1].get("discoverySource")=="APPLE_BOOKS_READ_PILOT")
        ):
            position -= 1
        items[position:position] = added
        if items:
            groups.append(dict(prior,category=cat,items=items))
    return dict(payload,subject=subject,categories=groups)


def enrich_editorial_themes(best, index, state, *, fetch=get_text, now=None, max_lookups=6):
    now = int(time.time()) if now is None else now
    labels = {str(a.get("pi")):theme_labels(a["l"]) for a in index.get("articles",[]) if isinstance(a.get("l"),list)}
    remaining = max_lookups
    def lookup(theme, entity, params, country):
        nonlocal remaining
        key = cache_key(theme,entity,params,country)
        old = state.get(key,{})
        if remaining and now >= old.get("retryAt",0):
            remaining -= 1
            try:
                data = json.loads(fetch(ITUNES_URL+"?"+urllib.parse.urlencode(dict(params,country=country))))
                if not isinstance(data.get("results"),list):
                    raise ValueError("Invalid catalogue response")
                cards = [c for row in data["results"] if isinstance(row,dict) and (c:=theme_card(row,theme,entity,country))]
                state[key] = {"items":cards,"retryAt":now+(14 if cards else 2)*86400}
            except Exception:
                state[key] = dict(old,retryAt=now+3600)
        return state.get(key,{}).get("items",[])
    repairs = {}
    for pid, (_,payload) in best.items():
        active = labels.get(pid,payload_themes(payload))
        if not active and not payload_themes(payload):
            continue
        scoped = dict(payload,subject=dict(payload.get("subject") or {},editorialThemes=active))
        revised = apply_cards(payload,collect(scoped,"fr",lookup),active)
        if revised != payload:
            repairs[pid] = revised
    print(json.dumps({"editorialThemeLookups":max_lookups-remaining,"editorialThemeArticles":len(repairs)}))
    return repairs
