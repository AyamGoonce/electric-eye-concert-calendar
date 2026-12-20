"""Opt-in editorial themes. No artist mappings, pinned products or free-text queries."""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request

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
    "superheroes": {
        "aliases": {"superhero", "superheroes", "super heroes", "super hero", "super heros", "superhelden"},
        "pattern": r"\b(?:super ?hero(?:es|s)?|super heros|superheld(?:en|in)?)\b",
        "terms": {"default": ("superhero", "superhero comics"), "fr": ("superhero", "super-héros"), "de": ("superhero", "Superhelden")},
        "context": r"\b(?:comic\w*|graphic novels?|villains?|aventure|adventure|action|fight\w*|save\w*|story|histoire|film|origins?|powers?|superpowers?|helden|abenteuer|schurken)\b",
    },
    "marvel superheroes": {
        "aliases": {"marvel", "marvel superheroes", "marvel comics", "marvel studios", "marvel cinematic universe", "mcu"},
        "pattern": r"\b(?:marvel (?:studios|comics|cinematic universe|super ?hero\w*|s (?:super ?hero\w*|cinematic universe|comics))|univers marvel)\b",
        "terms": {"default": ("Marvel Studios", "Marvel Comics")},
        "context": r"\b(?:comic\w*|graphic novels?|villains?|adventure|aventure|action|story|histoire|film|heroes|heros|superpowers?|cinematic universe|helden|abenteuer)\b",
    },
    "strip clubs and burlesque": {
        "aliases": {"strip club", "strip clubs", "stripper", "strippers", "stripping", "striptease", "strip tease",
                    "strip club culture", "stripping pole", "burlesque", "exotic dancing", "strip clubs and burlesque"},
        "pattern": r"\b(?:strip clubs?|strippers?|striptease|strip tease|burlesque (?:show|performance|dance|dancer|theatre|theater|cabaret|revue|history)|exotic dancers?|club de strip tease|danseuses? de strip tease|stripclub\w*)\b",
        "terms": {"default": ("strip club", "burlesque history"), "fr": ("strip club", "cabaret burlesque"), "de": ("strip club", "Burlesque Geschichte")},
        "context": r"\b(?:documentar\w*|documentaire|history|histoire|biograph\w*|memoir|memoire|culture|industry|industrie|portrait|career|carriere|story|drama|comedy|comedie|thriller|perform\w*|dance\w*|danse\w*|stage|scene|club|film|gesellschaft|geschichte|karriere)\b",
        "cultural": True,
    },
    "sexuality and culture": {
        "aliases": {"sex", "sexuality", "sexualite", "sexual culture", "sexuality and culture", "sexuality education", "sex education"},
        "pattern": r"\b(?:human sexuality|sexuality|sexualite|sexual culture|sexual culture|sex education|education sexuelle|sexual revolution|revolution sexuelle|sexual health|sante sexuelle|sexuality studies|sexualitatsgeschichte|sexualitat|sexualaufklarung)\b",
        "terms": {"default": ("human sexuality", "sexual revolution"), "fr": ("sexualité histoire", "révolution sexuelle"), "de": ("Sexualität Geschichte", "Sexualaufklärung")},
        "context": r"\b(?:documentar\w*|documentaire|history|histoire|culture|society|societe|research|study|studies|science|education|social|sociology|sociologie|health|sante|psychology|psychologie|nonfiction|geschichte|gesellschaft|forschung|aufklarung)\b",
        "cultural": True, "nonfiction_books": True,
    },
    "adult film industry": {
        "aliases": {"porn", "pornography", "pornographie", "adult film industry", "adult entertainment industry", "history of pornography"},
        "pattern": r"\b(?:adult (?:film|entertainment|movie) industry|pornography (?:industry|history|culture)|porn (?:industry|film industry)|pornograph\w* (?:industry|industrie)|industrie (?:du porno|pornographique)|pornofilmindustrie)\b",
        "terms": {"default": ("adult film industry documentary", "history of pornography"), "fr": ("industrie du film adulte documentaire", "histoire de la pornographie"), "de": ("Pornofilmindustrie Dokumentation", "Geschichte der Pornografie")},
        "context": r"\b(?:documentar\w*|documentaire|history|histoire|culture|society|societe|research|study|studies|biograph\w*|memoir|memoire|career|carriere|story|drama|film|geschichte|gesellschaft|karriere)\b",
        "cultural": True, "nonfiction_books": True,
    },
    "space exploration": {
        "aliases": {"space exploration", "space travel", "space missions", "exploration spatiale", "raumfahrt"},
        "pattern": r"\b(?:space exploration|space travel|space missions?|space program\w*|spaceflight|exploration spatiale|mission spatiale|programme spatial|raumfahrt|weltraummission\w*)\b",
        "terms": {"default": ("space exploration", "space missions"), "fr": ("exploration spatiale", "missions spatiales"), "de": ("Raumfahrt", "Weltraummissionen")},
        "context": r"\b(?:documentar\w*|documentaire|history|histoire|science|astronaut\w*|cosmonaut\w*|missions?|story|film|explor\w*|geschichte|wissenschaft|abenteuer)\b",
    },
    "music industry": {
        "aliases": {"music industry", "record industry", "music business", "record business", "industrie musicale", "musikindustrie"},
        "pattern": r"\b(?:music industry|record industry|music business|record business|recording industry|industrie musicale|industrie du disque|musikindustrie|plattenindustrie)\b",
        "terms": {"default": ("music industry", "record industry"), "fr": ("industrie musicale", "industrie du disque"), "de": ("Musikindustrie", "Plattenindustrie")},
        "context": r"\b(?:documentar\w*|documentaire|history|histoire|business|label\w*|record\w*|career|carriere|biograph\w*|memoir|study|research|story|drama|film|geschichte|karriere|wirtschaft)\b",
    },
}
# Require story/subject evidence, not a passing analogy or incidental mention.
CENTRAL = re.compile(r"\b(?:investigat\w*|detectives?|police|case|cases|documentary|documentaire|true crime|crime|crimes|murders?|meurtres?|enquet\w*|inspecteur\w*|policier\w*|thriller|profil\w*|victims?|victimes?|hunt\w*|pursu\w*|chass\w*|traqu\w*|geschichte|ermittl\w*|kommissar\w*|verbrechen|mord\w*|opfer|biograph\w*|history|histoire|study|etude|accounts?)\b")
INCIDENTAL = re.compile(r"\b(?:like a|as if|compared to|unlike a|comme un|comme une|metaphor|metaphore|not a|pas un|not about|unrelated to)\s+(?:\w+\s+){0,3}(?:serial killer|tueur en serie|serienmorder)\b")
INSTRUCTION = re.compile(r"\b(?:how to (?:kill|murder|become|evade)|guide to (?:killing|murdering|getting away)|comment (?:tuer|assassiner|devenir)|anleitung zum)\b")


CULTURAL_EXCLUSION = re.compile(r"\b(?:erotic fiction|erotic romance|erotica|explicit sex scenes|hardcore porn|pornographic film|adult video|sex videos?|sex scenes|striptease instructions?|how to strip|striptease tutorial|sexy striptease|nude dance|uncensored porn|erotique|erotik|pornovideo)\b")
NONFICTION = re.compile(r"\b(?:nonfiction|non fiction|documentar\w*|documentaire|history|histoire|biograph\w*|memoir|memoire|education|research|study|studies|science|sociology|sociologie|psychology|psychologie|geschichte|sachbuch|forschung)\b")
FICTION_GENRE = re.compile(r"\b(?:fiction|romance|erotica|roman|erotik)\b")


# Search franchise families, not handpicked products. Require the store's comic
# genre, then corroborate the franchise using imprint or issue-level metadata.
COMIC_GENRE = re.compile(r"\b(?:comics?|graphic novels?|bandes? dessinees?|romans? graphiques?|manga)\b")
MARVEL_SERIES = re.compile(r"\b(?:avengers|vengeurs|spider man|x men|fantastic four|quatre fantastiques|captain america|iron man|thor|hulk|she hulk|daredevil|black panther|doctor strange|guardians of the galaxy|gardiens de la galaxie|deadpool|wolverine|thanos|black widow|veuve noire|captain marvel|ms marvel|moon knight|silver surfer|surfeur d argent|punisher|ghost rider|marvel masterworks|marvel must have|scarlet witch|sorciere rouge|civil war|secret wars|infinity gauntlet|eternals|eternels|inhumans|inhumains|new mutants|nouveaux mutants)\b")
MARVEL_IMPRINT = re.compile(r"\b(?:marvel (?:comics|entertainment|publishing|press)|disney publishing worldwide|panini(?: comics| books| france| verlag)?)\b")
MARVEL_BRAND = re.compile(r"^(?:best of marvel|marvel (?:masterworks|must have|comics|omnibus|epic collection)|marvel s (?:avengers|spider man|x men|black widow|captain america))\b")
COMIC_GUIDE = re.compile(r"\b(?:unofficial|unlicensed|fan guide|study guide|coloring book|colouring book|activity book|guide non officiel|livre de coloriage|summary of|book summary|encyclopedia|encyclopedie|character guide|visual dictionary|movie guide|companion guide|trivia|quiz)\b")
ISSUE_EVIDENCE = re.compile(r"\b(?:collects?|collecting|reprints?|reprint of|contient|regroupe|rassemble|enthalt|sammelt)\b[^.!?]{0,180}(?:#\s*\d|(?:issues?|numeros?|hefte?)\s*\d|\(\d{4}\)\s*\d)", re.I)
MARVEL_BOOK_TERMS = ("Marvel Comics", "Marvel Masterworks", "Avengers", "Spider-Man", "X-Men", "Fantastic Four",
                     "Captain America", "Iron Man", "Thor Marvel", "Hulk Marvel", "Daredevil", "Black Panther",
                     "Doctor Strange", "Guardians of the Galaxy", "Deadpool", "Wolverine", "Marvel Epic Collection",
                     "Black Widow", "Moon Knight", "Captain Marvel", "Scarlet Witch", "Silver Surfer")
SUPERHERO_THEMES = {"marvel superheroes", "superheroes"}


def comic_evidence(row, theme, title, description, genres):
    if not COMIC_GENRE.search(genres) or COMIC_GUIDE.search(title):
        return False
    if theme == "superheroes":
        return bool(re.search(THEMES[theme]["pattern"], title+" "+description))
    publisher = normalize(row.get("publisherName") or row.get("publisher") or row.get("sellerName"))
    creator = normalize(row.get("artistName"))
    if publisher and not MARVEL_IMPRINT.search(publisher):
        return False
    title_series = bool(MARVEL_SERIES.search(title) or MARVEL_BRAND.search(title))
    if re.match(r"^marvel (?:comics|entertainment|publishing)\b",publisher) or creator in {"marvel comics", "marvel entertainment"}:
        return True
    if not title_series:
        return False
    if MARVEL_IMPRINT.search(publisher):
        return True
    # iTunes Search often omits publisher. Recognize actual collections by
    # their official series title plus issue metadata, or a branded imprint
    # title; localized numbered volumes need matching series in the synopsis.
    raw = html.unescape(re.sub(r"<[^>]*>", " ", str(row.get("description") or row.get("longDescription") or "")))
    if MARVEL_BRAND.search(title):
        return True
    if ISSUE_EVIDENCE.search(raw) and MARVEL_SERIES.search(description):
        return True
    series = MARVEL_SERIES.search(title)
    return bool(series and re.search(r"\b(?:t|tome|vol|volume|band)\s*0?\d+\b",title)
                and re.search(r"\b"+re.escape(series.group())+r"\b",description)
                and re.search(r"\b(?:marvel|panini)\b",description))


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
    terms = spec["terms"].get(country, spec["terms"]["default"])
    if theme in SUPERHERO_THEMES:
        books = MARVEL_BOOK_TERMS if theme == "marvel superheroes" else terms
        if theme == "marvel superheroes" and country == "fr":
            books = ("Marvel Panini", "Spider-Man", "Les Vengeurs") + tuple(t for t in books if t!="Spider-Man") + ("Les Quatre Fantastiques",)
        # Prioritize the new comic lookup, retain identical existing movie keys.
        for i in range(max(len(terms),len(books))):
            for entity,variants in (("ebook",books),("movie",terms)):
                if i < len(variants):
                    yield entity, {"term":variants[i],"media":entity,"entity":entity,"limit":200}
        return
    for term in terms:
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
    spec = THEMES[theme]
    pattern = re.compile(spec["pattern"])
    context = re.compile(spec["context"]) if "context" in spec else CENTRAL
    genres = normalize(" ".join(str(x) for x in (row.get("genres") or []))+" "+str(row.get("primaryGenreName") or ""))
    if spec.get("cultural"):
        if CULTURAL_EXCLUSION.search(" ".join((t,description,genres))) or re.search(r"\b(?:adult only|pornography|pornographique|erotic|erotique|erotika)\b",genres):
            return None
        if spec.get("nonfiction_books") and entity != "movie":
            if FICTION_GENRE.search(re.sub(r"\bnon fiction\b","",genres)) or not NONFICTION.search(t+" "+description+" "+genres):
                return None
    if not title or not creator or INSTRUCTION.search(t + " " + description) or INCIDENTAL.search(description):
        return None
    # A title match still needs relevant catalogue description. For unrelated
    # titles require thematic and narrative context in the same sentence span.
    comic = theme in SUPERHERO_THEMES and entity != "movie"
    if comic:
        if entity != "ebook" or not comic_evidence(row,theme,t,description,genres):
            return None
    else:
        matches = list(pattern.finditer(description))
        if not matches or not (any(context.search(description[max(0, m.start()-120):m.end()+120]) for m in matches)
                               or (pattern.search(t) and not spec.get("cultural"))):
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
    reason = ("Marvel comic: catalogue genre and series evidence" if comic and theme == "marvel superheroes"
              else "Superhero comic: catalogue genre and theme evidence" if comic else "Explicit article theme: " + theme)
    return {"stableId": ident, "title": title, "creator": creator,
            "category": "WATCH" if entity == "movie" else "READ",
            "mediaType": {"movie":"Film", "ebook":"Book", "audiobook":"Audiobook"}[entity],
            "url": link, "canonicalAppleUrl": urllib.parse.urlunsplit(("https",p.netloc,p.path,"","")),
            "artworkUrl": art, "storefront": country.upper(),
            "relevanceTier": "CONTEXTUAL", "relevanceScore": 65 if comic else 60 if pattern.search(t) else 50,
            **({"themeProductClass":"MARVEL_COMIC" if theme=="marvel superheroes" else "SUPERHERO_COMIC"} if comic else {}),
            "relevanceReason": reason, "relationshipContext": reason,
            "discoverySource": SOURCE, "recommendationProvenance": SOURCE, "editorialTheme": theme,
            **({"readPilotVersion":READ_PILOT_VERSION,"affiliateStatus":"PILOT_TOOLBOX_FORMAT"} if entity != "movie" else {})}


def cache_key(theme, entity, params, country):
    return ("editorial-theme-comics-v3|" if theme in SUPERHERO_THEMES and entity!="movie" else "editorial-theme-v1|" if theme=="serial killers" else "editorial-theme-v2|") + "|".join((country, theme, entity, params["term"]))


def collect(payload, country, lookup):
    cards = []
    active = payload_themes(payload)
    for theme in active:
        for entity, params in parameters(theme, country):
            if theme=="superheroes" and "marvel superheroes" in active and entity!="movie":
                continue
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
            if cat=="READ" and c.get("editorialTheme") in SUPERHERO_THEMES:
                if c.get("themeProductClass") != ("MARVEL_COMIC" if c["editorialTheme"]=="marvel superheroes" else "SUPERHERO_COMIC"):
                    continue
                if "marvel superheroes" in active and c["editorialTheme"]=="superheroes":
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


# Public summary feed: independently poll edits, including historical or
# backdated articles. The archive index remains a fallback, not an authority
# over newer live label observations. Store only public theme labels and IDs.
LABEL_STATE = "editorial-theme-label-observations-v1"
FEED = "https://www.electriceyerock.com/feeds/posts/summary"


def _public_post(entry):
    pid = str((entry.get("id") or {}).get("$t","")).rsplit("post-",1)[-1]
    url = next((str(x.get("href","")) for x in entry.get("link",[]) if x.get("rel")=="alternate"),"")
    title = str((entry.get("title") or {}).get("$t",""))
    if not pid.isdigit() or not _public_article(url,title):
        return None
    labels = [str(x.get("term","")) for x in entry.get("category",[]) if isinstance(x,dict)]
    return pid, {"labels":_raw_theme_labels(labels),"url":url,"title":title,
                 "updated":str((entry.get("updated") or {}).get("$t",""))}


def _public_article(url,title):
    try:
        p=urllib.parse.urlsplit(str(url))
        return bool(title and p.scheme=="https" and p.netloc in {"www.electriceyerock.com","electriceyerock.com"}
                    and re.fullmatch(r"/[0-9]{4}/[0-9]{2}/[^/]+\.html",p.path))
    except ValueError:
        return False


def _raw_theme_labels(labels):
    return sorted({str(label).strip() for label in labels or []
                   if len(str(label))<=120 and re.fullmatch(r"\s*theme\s*:\s*.+?",str(label),re.I)})


def _feed_text(url):
    request=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"ElectricEyeEditorialLabelRefresh/1.0"})
    with urllib.request.urlopen(request,timeout=15) as response:
        return response.read().decode("utf-8-sig")


def refresh_theme_labels(index,state,*,fetch=_feed_text,now=None,max_pages=2,max_checks=4,max_label_scans=2):
    """Poll recently *updated* Blogger entries, independent of calendar builds.
    Recheck known themed articles by ID to catch removals even when a label
    edit doesn't move a post to the top of the feed. A failed fetch never
    erases a previous observation or treats it as an unlabelled article.
    """
    now=int(time.time()) if now is None else now
    old=state.get(LABEL_STATE,{})
    observations=dict(old.get("posts",{}))
    indexed={str(a.get("pi")) for a in index.get("articles",[]) if _raw_theme_labels(a.get("l",[]))}
    seen=set()
    # Discover exact label spellings from the public feed's global category
    # list, prior observations and the archive index. Avoid guessed labels.
    known_labels={l for a in index.get("articles",[]) for l in _raw_theme_labels(a.get("l",[]))}
    known_labels.update(l for p in observations.values() for l in p.get("labels",[]))
    scans=dict(old.get("labelScans",{}))
    pages=checks=label_scans=0
    def observe(entry):
        parsed=_public_post(entry)
        if not parsed:
            return False
        pid,record=parsed
        seen.add(pid)
        prior=observations.get(pid,{})
        if record["labels"] or pid in observations or pid in indexed:
            # Never roll back from older feed snapshots. A same-timestamp
            # change is valid because Blogger can edit labels separately.
            if not prior.get("updated") or not record["updated"] or record["updated"]>=prior["updated"]:
                observations[pid]=dict(record,checkedAt=now)
        return True

    for page in range(max_pages):
        try:
            url=FEED+"?"+urllib.parse.urlencode({"alt":"json","orderby":"updated","max-results":100,"start-index":1+page*100})
            data=json.loads(fetch(url))
            feed=data.get("feed")
            if not isinstance(feed,dict) or not isinstance(feed.get("entry",[]),list):
                raise ValueError("Invalid Blogger feed")
            known_labels.update(_raw_theme_labels([x.get("term","") for x in feed.get("category",[]) if isinstance(x,dict)]))
            entries=feed.get("entry",[])
            if not entries:
                break
            for entry in entries:
                if isinstance(entry,dict):
                    observe(entry)
            pages+=1
            if len(entries)<100:
                break
        except Exception as exc:
            print("Editorial label feed unavailable:",type(exc).__name__)
            break

    # Label-specific feed pagination is an independent safety net for historic
    # label edits not surfaced by orderby=updated, and bootstraps old tags
    # without waiting for the calendar content index.
    known_labels.update(l for p in observations.values() for l in p.get("labels",[]))
    due=sorted((l for l in known_labels if theme_labels([l]) and scans.get(l,{}).get("nextAt",0)<=now),
               key=lambda l:(scans.get(l,{}).get("nextAt",0),l))
    for label in due[:max_label_scans]:
        start=scans.get(label,{}).get("start",1)
        try:
            url=FEED+"/-/"+urllib.parse.quote(label,safe="")+"?"+urllib.parse.urlencode({"alt":"json","orderby":"updated","max-results":100,"start-index":start})
            feed=json.loads(fetch(url)).get("feed")
            if not isinstance(feed,dict) or not isinstance(feed.get("entry",[]),list):
                raise ValueError("Invalid Blogger label feed")
            entries=feed.get("entry",[])
            for entry in entries:
                parsed=_public_post(entry) if isinstance(entry,dict) else None
                if parsed and parsed[0] not in seen and label in parsed[1]["labels"]:
                    observe(entry)
            label_scans+=1
            scans[label]={"start":start+100 if len(entries)>=100 else 1,"nextAt":now+900 if len(entries)>=100 else now+21600}
        except Exception as exc:
            print("Editorial label inventory deferred:",type(exc).__name__)
            scans[label]={"start":start,"nextAt":now+3600}

    # Check only known candidates, rotating the least recently confirmed IDs.
    pending=sorted((pid for pid in set(observations)|indexed if pid.isdigit() and pid not in seen),
                   key=lambda pid:(observations.get(pid,{}).get("checkedAt",0),pid))
    for pid in pending[:max_checks]:
        try:
            data=json.loads(fetch(FEED+"/"+pid+"?alt=json"))
            entry=data.get("entry")
            parsed=_public_post(entry) if isinstance(entry,dict) else None
            if not parsed or parsed[0]!=pid:
                raise ValueError("Blogger post identity not verified")
            observe(entry)
            checks+=1
        except Exception as exc:
            print("Editorial label recheck deferred:",pid,type(exc).__name__)
            # Rotate failures as well, retaining all prior label evidence.
            if pid in observations:
                observations[pid]=dict(observations[pid],checkedAt=now)
    state[LABEL_STATE]={"posts":observations,"labelScans":scans,"retryAt":now+900}
    print(json.dumps({"editorialLabelPages":pages,"editorialLabelScans":label_scans,"editorialLabelRechecks":checks,"editorialLabelTracked":len(observations),
                      "editorialLabelActive":sum(bool(theme_labels(v.get("labels"))) for v in observations.values()),
                      "editorialLabelUnrecognized":sorted({l for v in observations.values() for l in v.get("labels",[]) if not theme_labels([l])})}))
    return observations


def enrich_editorial_themes(best,index,state,*,fetch=get_text,now=None,max_lookups=6):
    now=int(time.time()) if now is None else now
    records={str(a.get("pi")):{"labels":a["l"],"url":a.get("u",""),"title":a.get("t","")}
             for a in index.get("articles",[]) if isinstance(a.get("l"),list) and str(a.get("pi","")).isdigit()}
    # A live removal (empty list) is intentional, including after a later
    # export from a stale calendar index.
    records.update(state.get(LABEL_STATE,{}).get("posts",{}))
    candidates=dict(best)
    for pid,record in records.items():
        if pid not in candidates and pid.isdigit() and theme_labels(record.get("labels")) and _public_article(record.get("url"),record.get("title")):
            # Allow labelled, backdated articles with no existing READY
            # payload to use regional discovery. Do not invent an artist.
            candidates[pid]=(("editorial-theme",0),{
                "schemaVersion":1,"postId":pid,"url":record["url"],"storefront":"FR",
                "subject":{"title":record["title"],"primaryArtists":[]},"identity":{},"categories":[]})
    scoped={pid: theme_labels(records[pid]["labels"]) if pid in records else payload_themes(payload)
            for pid,(_,payload) in candidates.items()}

    # Share a bounded queue across all active themes. A single topic cannot
    # consume the whole allowance: first local film searches across topics,
    # then books/audiobooks, then secondary query variants.
    themes=sorted({t for active in scoped.values() for t in active})
    requests=[]
    for theme in themes:
        for i,(entity,params) in enumerate(parameters(theme,"fr")):
            key=cache_key(theme,entity,params,"fr")
            if now>=state.get(key,{}).get("retryAt",0):
                requests.append((i, bool(state.get(key,{})),theme,entity,params,key))
    requests.sort(key=lambda x:(x[1],x[0],x[2]))
    attempted=0
    for _,_,theme,entity,params,key in requests[:max_lookups]:
        attempted+=1
        old=state.get(key,{})
        try:
            data=json.loads(fetch(ITUNES_URL+"?"+urllib.parse.urlencode(dict(params,country="fr"))))
            if not isinstance(data.get("results"),list):
                raise ValueError("Invalid catalogue response")
            cards=[c for row in data["results"] if isinstance(row,dict) and (c:=theme_card(row,theme,entity,"fr"))]
            state[key]={"items":cards,"retryAt":now+(14 if cards else 2)*86400}
        except Exception:
            state[key]=dict(old,retryAt=now+3600)
    def lookup(theme,entity,params,country):
        return state.get(cache_key(theme,entity,params,country),{}).get("items",[])
    repairs={}
    for pid,(_,payload) in candidates.items():
        active=scoped[pid]
        if not active and not payload_themes(payload):
            continue
        labeled=dict(payload,subject=dict(payload.get("subject") or {},editorialThemes=active))
        revised=apply_cards(payload,collect(labeled,"fr",lookup),active)
        if revised!=payload:
            repairs[pid]=revised
    print(json.dumps({"editorialThemeLookups":attempted,"editorialThemeArticles":len(repairs),
                      "editorialThemePending":max(0,len(requests)-attempted),"editorialThemeActive":sum(bool(t) for t in scoped.values())}))
    return repairs
