"""Bounded Apple Books discovery with a reviewed exact-product recovery path.

The URL format mirrors the official Toolbox's observed long content link for
both an ebook and an audiobook. Attribution is experimental until confirmed
in Partnerize. Retain the observed link format across every storefront.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path

try:
    from .apple_index_recovery import AFFILIATE_TOKEN, ITUNES_URL, get_text, normalize, verified_artist_ids, article_excluded_names, distinctive_short_artist, _genre_taxonomy, playlist_focus_ids, _AppleArtwork
except ImportError:
    from apple_index_recovery import AFFILIATE_TOKEN, ITUNES_URL, get_text, normalize, verified_artist_ids, article_excluded_names, distinctive_short_artist, _genre_taxonomy, playlist_focus_ids, _AppleArtwork

PILOT_CAMPAIGN = "ee-read-pilot"
# Legacy pilot editorial subjects remain supported. All other article subjects
# come from verified identities and editorial genres.
PILOT_SUBJECTS = {
    "4762478676979091786": (("Keith Richards", "artist"), ("The Rolling Stones", "artist")),
    "5790701607339442535": (("Madonna", "artist"),),
    "4868829360120189881": (("Eric Clapton", "artist"),),
    "2073130613575012966": (("jazz", "genre"), ("funk", "genre")),
}
PILOT_QUERY_PREFIX = "readpilot-v3|"
READ_PILOT_VERSION = 2
READ_LANGUAGE_VERSION = 2
PRODUCT_PATH = re.compile(r"^/([a-z]{2})/(book|audiobook)/(?:[^/?#]+/)?id([0-9]+)$")
# Catalogue descriptions can be in languages other than the storefront's language.
MUSIC_CONTEXT = re.compile(r"\b(?:music|musique|musical|musician|musicien|musicienne|rock|jazz|funk|singer|chanteur|chanteuse|guitarist|guitariste|composer|compositeur|songwriter|song|songs|album|concert|band|groupe|discography|discographie|bassist|bassiste|drummer|batteur|musicali|musica|musicale|gruppo|chitarrista|discografia|dischi|musiker|musik|musico|musicos|cantante|banda|concierto|guitarrista|musicais)\b")


# A store is a territory, not a document language. Prefer local-language
# editions and allow English for an English-language editorial site.
READ_LANGUAGES={"fr":("fr","en"),"de":("de","en"),"ca":("en","fr")}
LANGUAGE_CODES={"english":"en","anglais":"en","french":"fr","francais":"fr","german":"de","deutsch":"de","allemand":"de",
                "italian":"it","italiano":"it","italien":"it","portuguese":"pt","portugues":"pt","portugais":"pt",
                "spanish":"es","espanol":"es","espagnol":"es","dutch":"nl","nederlands":"nl","russian":"ru","polish":"pl",
                "hungarian":"hu","hongrois":"hu","magyar":"hu","hun":"hu","eng":"en","fra":"fr","fre":"fr","deu":"de","ger":"de"}
# Explicitly reviewed catalogue editions; do not infer language from URL locale.
BOOK_LANGUAGE_IDS={"1210908047":"en","586663113":"en","889911488":"fr","1566840457":"de","6755724825":"pt","401058782":"en",
                   # Apple Books product pages explicitly identify these editions as Hungarian.
                   "1578759881":"hu","6807838929":"hu","6739769205":"hu"}
PRIORITY_READ_ARTISTS={"tony iommi","ozzy osbourne","black sabbath"}
# Distinctive function words in publishing descriptions. Avoid common words
# shared across Romance languages; require corroborating evidence.
LANGUAGE_WORDS={
 "en":set("the and of with from his her their this that was were about into through by is are an a memoir autobiography biography music history story journey".split()),
 "fr":set("le la les des du une un dans pour avec sur son ses cette qui est sont ete aux au par vous nous et biographie autobiographie musique histoire voyage".split()),
 "de":set("der die das den dem ein eine einer eines und mit von zum zur fur uber sich ist sind war nicht auf auch aus werden seinem seine biografie geschichte".split()),
 "it":set("il gli della delle degli dello nella nelle nel sul sulla con che per sono stata questo questa suoi suo suo unzione chiedilo biografia musica storia".split()),
 "pt":set("uma dos das pelo pela nao sua suas seus foi sao este esta mais muito como em sou voce sobre essa portugues".split()),
 "es":set("los las una del sus por para como que esta este fue son tambien mas historia biografia espanol".split()),
 "nl":set("het een van voor met zijn haar deze dit ook door over naar werd niet op".split()),
 "pl":set("jest oraz przez jako jego jej tej tego tych ktory ktora ksiazka".split()),
 "hu":set("az egy hogy nem meg volt vannak lesz lehet amikor ahol amely aki akik azt ezt minden kozben mikozben miert mar most majd csak vagy hogyan hanem utan elott tobb mint kozott szerint eve evben evek soran eletet zenekar konyv magyar hangos konyve szerzo fejezet kenet utolso bennem nevem".split()),
}
def book_language_evidence(row):
    ident=str(row.get("stableId") or row.get("trackId") or row.get("collectionId") or "")
    if ident in BOOK_LANGUAGE_IDS: return BOOK_LANGUAGE_IDS[ident], "reviewed_product"
    # Cached cards used to store inferred language under the same key as
    # authoritative metadata. Re-check distinctive title evidence before
    # trusting a legacy/inferred label, but never override explicit metadata.
    cached = bool(row.get("readPilotVersion"))
    trusted = row.get("languageSource") in {"catalogue", "reviewed_product"}
    title_raw=str(row.get("title") or row.get("trackName") or row.get("collectionName") or "")
    title=normalize(title_raw)
    desc_raw=_text(row.get("description") or row.get("longDescription"))
    desc=normalize(desc_raw)
    def title_evidence():
        if re.search(r"[\u0400-\u04ff]",title_raw): return "ru"
        if re.search(r"\bbizz bennem\b|\butolso kenet\b",title) or (re.search(r"[őűŐŰ]",title_raw) and len(set(title.split()) & LANGUAGE_WORDS["hu"])>=2): return "hu"
        if re.search(r"\beu sou\b",title): return "pt"
        if re.search(r"\bchiedilo\b|\bestrema unzione\b",title): return "it"
        return None
    if cached and not trusted and (lang:=title_evidence()):
        return lang, "heuristic"
    for field in ("bookLanguage","languageCode","language"):
        raw=row.get(field)
        if isinstance(raw,str):
            key=normalize(raw)
            code=LANGUAGE_CODES.get(key) or raw.lower().replace("_","-").split("-")[0]
            if re.fullmatch(r"[a-z]{2}",code):
                return code, row.get("languageSource") or ("legacy" if cached else "catalogue")
    if lang:=title_evidence(): return lang, "heuristic"
    if re.search(r"[\u0400-\u04ff]",desc_raw): return "ru", "heuristic"
    if re.search(r"[őűŐŰ]",desc_raw) and len(set(desc.split()) & LANGUAGE_WORDS["hu"])>=2:
        return "hu", "heuristic"
    # Count distinct function words, not repeated words or artist names.
    # An unrepresented language must not become English just because of
    # incidental English song titles, band names or the article "a".
    words=set((desc or title).split())-{"a","rock","music","album","band"}
    scores=sorted(((len(words & vocab),lang) for lang,vocab in LANGUAGE_WORDS.items()),reverse=True)
    if scores[0][0]>=3 and scores[0][0]>=scores[1][0]+2:
        return scores[0][1], "heuristic"
    return None, None


def book_language(row):
    return book_language_evidence(row)[0]


def read_language_priority(item,country="fr"):
    lang=book_language(item)
    allowed=READ_LANGUAGES.get(country,("en",))
    return allowed.index(lang) if lang in allowed else len(allowed) if not lang else 99

def read_language_allowed(item,country="fr"):
    return read_language_priority(item,country)<99


def product_identity(url, country="fr"):
    try:
        p = urllib.parse.urlsplit(str(url or ""))
        if p.scheme != "https" or p.netloc != "books.apple.com":
            return None
        match = PRODUCT_PATH.fullmatch(p.path)
        return (p, *match.groups()[1:]) if match and match.group(1) == country else None
    except ValueError:
        return None


def toolbox_book_link(url, product_id, country="fr"):
    """Replicate the two observed Apple Toolbox long-link examples exactly."""
    found = product_identity(url, country)
    if not found or found[2] != str(product_id):
        return None
    p, _, identifier = found
    params = [("itscg", "30200"), ("itsct", "books_box_link"),
              ("mttnsubad", identifier), ("campaign_id", "books_box"),
              ("at", AFFILIATE_TOKEN), ("ct", PILOT_CAMPAIGN)]
    return urllib.parse.urlunsplit(("https", p.netloc, p.path, urllib.parse.urlencode(params), ""))


def is_pilot_link(url, country="fr"):
    found = product_identity(url, country)
    return bool(found and url == toolbox_book_link(url, found[2], country))


def _contains(value, name):
    key = normalize(name)
    return bool(key and re.search(r"(?:^| )" + re.escape(key) + r"(?: |$)", normalize(value)))


def _artist_mentions(value, name):
    return _contains(value, name) or (normalize(name).startswith("the ") and _contains(value, normalize(name)[4:]))


def _text(value):
    return html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))


def _metadata(row):
    title = _text(row.get("trackName") or row.get("collectionName"))
    creator = _text(row.get("artistName"))
    desc = _text(row.get("description") or row.get("longDescription"))
    genres = " ".join(str(x) for x in (row.get("genres") or []))
    genres += " " + str(row.get("primaryGenreName") or "")
    return title, creator, desc, genres


def _exact_credit(creator, name):
    key = normalize(name)
    aliases = {key, key.removeprefix("the ")}
    # Match the entire individual credited contributor, never a substring.
    return any(normalize(part) in aliases for part in re.split(r"\s*(?:&|,|;|\band\b|\bet\b)\s*", creator, flags=re.I))


INSTRUCTION = re.compile(r"\b(?:songbook|sheet music|guitar tab|tablature|play along|licks|etudes|exercises|method|methode|music instruction|piano solos|guitar solos|keyboard harmony|harmony exercises|chord progressions|learn to play|improvisation techniques)\b")
BIOGRAPHY = re.compile(r"\b(?:memoir|memoirs|autobiography|autobiographie|biography|biographie|memoires|life story|histoire de|history of|the story of|portrait)\b")
FICTION = re.compile(r"\b(?:fiction|romance|thriller|fantasy|roman)\b")
MUSIC_SUBJECT = re.compile(r"\b(?:music|musique|musical|musician|musicien|musicienne|rock|singer|chanteur|chanteuse|pop star|pop icon|pop singer|guitarist|guitariste|composer|compositeur|songwriter|song|songs|album|concert|band|groupe|discography|discographie|recordings|enregistrements|saxophone|piano|improvisation|guitar|guitare|bassist|bassiste|drummer|batteur|musicali|musica|musicale|gruppo|chitarrista|discografia|dischi|musiker|musik|musico|musicos|cantante|banda|concierto|guitarrista|musicais)\b")


def _book_evidence(row, name, mode):
    title, creator, desc, genres = _metadata(row)
    if not title or not creator:
        return None
    t, d, g = map(normalize, (title, desc, genres))
    music = bool(MUSIC_CONTEXT.search(" ".join((t, d, g))))
    instructional = bool(INSTRUCTION.search(t))
    bio = bool(BIOGRAPHY.search(t + " " + g) or BIOGRAPHY.search(d[:800]))
    fiction = bool(FICTION.search(g) and "nonfiction" not in g and "non fiction" not in g)
    if mode == "genre":
        # The genre word alone is not evidence that a work concerns music.
        # Histories/criticism outrank pedagogical scores or exercises.
        if not (_genre_title_match(title, name) and MUSIC_SUBJECT.search(d + " " + g) and not fiction):
            return None
        score = 45 if instructional else 78 if bio else 65
        return score, "CONTEXTUAL", ("Music instruction for " if instructional else "Book about ") + name + " music"
    if music and _exact_credit(creator, name) and (len(normalize(name)) >= 5 or distinctive_short_artist(name)):
        score = 85 if instructional else 130 if bio else 118
        return score, "DIRECT", ("Sheet music or instruction by " if instructional else "Book by ") + name
    # Fiction which merely mentions a musician isn't a book about that artist.
    if fiction:
        return None
    key = normalize(name).removeprefix("the ")
    subject = re.escape(key)
    # A short ordinary word is not a resolved book subject simply because a
    # music book contains it (e.g. "beat", "air", "yes").
    if len(key) < 5 and not distinctive_short_artist(name):
        if not re.search(r"\b(?:band|group|groupe|formation|gruppo) (?:called |named |nomme |named after )?" + subject + r"\b", d):
            return None
    subject_phrase = re.search(r"\b(?:biography|biographie|memoir|memoirs|memoires|life|vie|career|carriere|story|histoire|portrait) (?:of |about |de |d |du |des )?(?:the )?" + subject + r"\b", d)
    # Single-name subjects (e.g. Madonna) need specific music context close
    # to the name, not unrelated occurrences of 'music' in a long synopsis.
    close_music = re.search(r"\b" + subject + r"\b(?: \w+){0,8} (?:pop|singer|chanteuse|musician|musicienne|music|musique|songs|chansons|rock|artist|artiste|album|concert)\b", d) or re.search(r"\b(?:pop|singer|chanteuse|musician|musicienne|music|musique|songs|chansons|rock|artist|artiste|album|concert)\b(?: \w+){0,8} " + subject + r"\b", d)
    title_match = _artist_mentions(title, name) and _artist_mentions(desc, name)
    if music and title_match and (len(key.split()) > 1 or close_music or subject_phrase):
        return (80 if instructional else 117 if bio else 110), "DIRECT", "Book about " + name
    if music and subject_phrase and (len(key.split()) > 1 or close_music):
        return 110, "DIRECT", "Biography or study of " + name
    # A memoir of a documented member/founder may have no band name in its
    # title. A mere mention of the band is not sufficient.
    member = re.search(r"\b(?:formed|founded|co founded|joined|member of|drummer of|guitarist of|bassist of|singer of|fonde|membre de|guitariste de|batteur de) (?:the |le |la |du |de l )?(?:band |group |groupe )?" + subject + r"\b", d)
    if music and bio and member and len(key.split()) > 1:
        return 95, "CLOSELY_RELATED", "Memoir connected to " + name
    return None


def book_card(row, name, mode, entity, country="fr"):
    evidence = _book_evidence(row, name, mode)
    language,language_source=book_language_evidence(row)
    if language and not read_language_allowed({"language":language},country):
        return None
    if evidence is None:
        return None
    kind = row.get("kind") or row.get("wrapperType") or ""
    if kind != entity:
        return None
    title, creator, _, _ = _metadata(row)
    canonical = row.get("trackViewUrl") or row.get("collectionViewUrl") or ""
    match = product_identity(canonical, country)
    identifier = str(row.get("trackId") or row.get("collectionId") or "")
    expected = "book" if entity == "ebook" else "audiobook"
    if not match or match[1] != expected or match[2] != identifier:
        return None
    url = toolbox_book_link(canonical, identifier, country)
    art = str(row.get("artworkUrl100") or row.get("artworkUrl60") or "")
    try:
        artwork = urllib.parse.urlsplit(art)
        if artwork.scheme != "https" or not artwork.hostname or not artwork.hostname.endswith(".mzstatic.com") or artwork.username or artwork.password:
            return None
    except ValueError:
        return None
    if not url:
        return None
    score, tier, reason = evidence
    return {"stableId": identifier, "title": title, "creator": creator,
            "category": "READ", "mediaType": "Book" if entity == "ebook" else "Audiobook",
            "canonicalAppleUrl": urllib.parse.urlunsplit(("https", match[0].netloc, match[0].path, "", "")),
            "url": url, "artworkUrl": art, "storefront": country.upper(),
            "relevanceScore": score, "relevanceTier": tier, "relevanceReason": reason,
            "relationshipContext": reason, "discoverySource": "APPLE_BOOKS_READ_PILOT",
            "affiliateStatus": "PILOT_TOOLBOX_FORMAT", "readPilotVersion": READ_PILOT_VERSION,
            **({"language":language,"languageSource":language_source} if language else {})}


# Use only the established taxonomy, not arbitrary title/body words.
_taxonomy = json.loads((Path(__file__).resolve().parents[1] / "concert_calendar" / "genre_taxonomy.json").read_text(encoding="utf-8"))
_genre_aliases, _genre_parents, _genre_roots = _genre_taxonomy(_taxonomy)
_genre_display = {normalize(g["name"]): g["name"] for g in _taxonomy["genres"]}


def _genre_title_match(title, name):
    key = _genre_aliases.get(normalize(name), normalize(name))
    aliases = [term for term, canonical in _genre_aliases.items() if canonical == key]
    # Translation aliases are genre vocabulary, never product exceptions.
    aliases += {"progressive rock": ["rock progressif", "rock progressivo"],
                "heavy metal": ["metal lourd"], "progressive metal": ["metal progressif"]}.get(key, [])
    return any(_contains(title, term) for term in [name, *aliases] if len(term) >= 3)


def editorial_read_genres(labels):
    values = {_genre_aliases[normalize(g)] for g in labels if normalize(g) in _genre_aliases}
    ancestors = set()
    for genre in values:
        parent = _genre_parents.get(genre)
        visited = set()
        while parent and parent not in visited:
            visited.add(parent)
            ancestors.add(parent)
            parent = _genre_parents.get(parent)
    return [_genre_display.get(g, g) for g in sorted(values - ancestors)
            if g in _genre_display and "/" not in _genre_display[g]]


def read_subjects(payload, pid=None):
    """Primary and playlist identities first, documented repertoire second,
    then actual article genres. Never infer a subject from recommendation cards."""
    pid = str(pid or payload.get("postId") or "")
    exclusions = article_excluded_names(pid)
    chosen = {}
    def add(name, mode, priority):
        key = (normalize(name), mode)
        if key[0] and key[0] not in exclusions:
            if key not in chosen or priority < chosen[key][2]:
                chosen[key] = (name, mode, priority)
    focus = playlist_focus_ids(payload)
    for name in verified_artist_ids(payload):
        add(name, "artist", -1 if name in focus else 0)
    for name, aid in (payload.get("identity") or {}).get("repertoireArtistIds", {}).items():
        if str(aid).isdigit():
            add(name, "artist", 1)
    for name in editorial_read_genres((payload.get("subject") or {}).get("readGenres") or (payload.get("subject") or {}).get("genres", [])):
        add(name, "genre", 2)
    for name, mode in PILOT_SUBJECTS.get(pid, ()):
        add(name, mode, 0 if mode == "artist" else 2)
    return list(chosen.values())


def read_query(name, mode, entity):
    term = name.removeprefix("The ") if mode == "artist" else name + " music"
    return {"term": term, "media": entity, "entity": entity, "limit": 200}


def read_key(name, mode, entity):
    return PILOT_QUERY_PREFIX + "|".join((mode, normalize(name), entity))


def rank_read_cards(pairs, country="fr"):
    rows, seen, editions = [], set(), set()
    for priority, item in sorted(pairs, key=lambda pair: (pair[0], read_language_priority(pair[1],country), -pair[1]["relevanceScore"], normalize(pair[1]["title"]))):
        if item.get("readPilotVersion") != READ_PILOT_VERSION or not is_pilot_link(item.get("url"), country) or not read_language_allowed(item,country):
            continue
        edition = (normalize(item["title"]), normalize(item["creator"]), item["mediaType"])
        if item["stableId"] in seen or edition in editions:
            continue
        seen.add(item["stableId"])
        editions.add(edition)
        if priority == 1:
            item = dict(item, relevanceTier="CLOSELY_RELATED", discoverySource="REPERTOIRE_ARTIST",
                        recommendationProvenance="REPERTOIRE_ARTIST",
                        relationshipContext="Verified repertoire association: " + item["relationshipContext"])
        rows.append(item)
    return rows


def reviewed_iommi_book(entity,fetch=get_text):
    """Recover a specifically reviewed edition only from a live French product page."""
    ident,slug,title,path = (
        ("1210908047","iron-man","Iron Man","book") if entity=="ebook" else
        ("586663113","iron-man-my-journey-through-heaven-and-hell-with","Iron Man: My Journey through Heaven and Hell with Black Sabbath","audiobook"))
    url=f"https://books.apple.com/fr/{path}/{slug}/id{ident}"
    try:
        if fetch is get_text:
            request=urllib.request.Request(url,headers={"Accept":"text/html","User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(request,timeout=12) as response:
                found=product_identity(response.geturl(),"fr")
                if not found or found[1:]!=(path,ident): return None
                document=response.read().decode("utf-8",errors="replace")
        else:
            document=fetch(url)
        parser=_AppleArtwork()
        parser.feed(document)
        if not parser.image or not re.search(r"Tony\s+Iommi",document,re.I): return None
        return book_card({"kind":entity,"trackId":ident,"trackName":title,"artistName":"Tony Iommi",
                          "description":"Autobiography by Black Sabbath guitarist Tony Iommi.",
                          "genres":["Biographies & Memoirs"],"language":"en",
                          "trackViewUrl":url,"artworkUrl100":parser.image},"Tony Iommi","artist",entity)
    except Exception:
        return None


def enrich_read_pilot(best, state, *, fetch=get_text, now=None, max_lookups=12):
    """Share catalogue queries across all verified articles, within a bounded
    queue. Newly discovered repertoire and popular subjects unlock many posts."""
    now = int(time.time()) if now is None else now
    scoped = {pid: read_subjects(p, pid) for pid, (_, p) in best.items()}
    queries, counts, priorities = {}, Counter(), {}
    for pid, subjects in scoped.items():
        for name, mode, priority in subjects:
            for entity in ("ebook", "audiobook"):
                key = read_key(name, mode, entity)
                queries[key] = (name, mode, entity)
                counts[key] += 1
                priorities[key] = min(priorities.get(key, 3), -1 if priority == 1 or pid in PILOT_SUBJECTS else priority)
    pending = [(key, spec) for key, spec in queries.items() if now >= state.get(key, {}).get("retryAt", 0)
               or (normalize(spec[0]) in PRIORITY_READ_ARTISTS and state.get(key,{}).get("languageVersion",0)<READ_LANGUAGE_VERSION)]
    pending.sort(key=lambda pair: (not (normalize(pair[1][0]) in PRIORITY_READ_ARTISTS and state.get(pair[0],{}).get("languageVersion",0)<READ_LANGUAGE_VERSION), priorities[pair[0]] != -1, bool(state.get(pair[0])), priorities[pair[0]], -counts[pair[0]], state.get(pair[0], {}).get("retryAt", 0), pair[0]))
    pending = pending[:max_lookups]

    def lookup(pair):
        key, (name, mode, entity) = pair
        old = state.get(key, {})
        try:
            url = ITUNES_URL + "?" + urllib.parse.urlencode(dict(read_query(name, mode, entity), country="fr"))
            response = json.loads(fetch(url))
            if not isinstance(response.get("results"), list):
                raise ValueError("Invalid catalogue response")
            cards = [card for row in response["results"] if isinstance(row, dict)
                     and (card := book_card(row, name, mode, entity))]
            if normalize(name)=="tony iommi":
                ident="1210908047" if entity=="ebook" else "586663113"
                if not any(c["stableId"]==ident for c in cards):
                    try:
                        exact=json.loads(fetch("https://itunes.apple.com/lookup?"+urllib.parse.urlencode({"id":ident,"country":"fr","entity":entity}))).get("results",[])
                        cards.extend(c for row in exact if (c:=book_card(row,name,mode,entity)) and c["stableId"]==ident)
                    except Exception:
                        pass
                if not any(c["stableId"]==ident for c in cards):
                    if card:=reviewed_iommi_book(entity,fetch): cards.append(card)
            return key, {"retryAt": now + (30 if cards else 2) * 86400, "items": cards, "languageVersion":READ_LANGUAGE_VERSION}
        except Exception as exc:
            print("READ search deferred:", name, entity, repr(exc))
            return key, dict(old, retryAt=now + 3600, languageVersion=READ_LANGUAGE_VERSION)

    with ThreadPoolExecutor(max_workers=2) as pool:
        for key, entry in pool.map(lookup, pending):
            state[key] = entry
    repairs = {}
    for pid, subjects in scoped.items():
        payload = best[pid][1]
        pairs = [(priority, card) for name, mode, priority in subjects
                 for entity in ("ebook", "audiobook")
                 for card in state.get(read_key(name, mode, entity), {}).get("items", [])]
        rows = rank_read_cards(pairs)
        if rows:
            groups = [g for g in payload.get("categories", []) if g["category"] != "READ"]
            repairs[pid] = dict(payload, categories=groups + [{"category": "READ", "items": rows}])
    print(json.dumps({"readLookups": len(pending), "readPending": sum(now >= state.get(k, {}).get("retryAt", 0) for k in queries),
                      "readArticles": len(repairs), "readEligibleArticles": sum(bool(v) for v in scoped.values())}))
    return repairs


def enforce_read_tracking(payload):
    """Legacy untracked books must not be published as affiliate cards."""
    groups = []
    for group in payload.get("categories", []):
        if group.get("category") != "READ":
            groups.append(group)
            continue
        rows = [item for item in group.get("items", [])
                if item.get("readPilotVersion") == READ_PILOT_VERSION and is_pilot_link(item.get("url")) and read_language_allowed(item,"fr")]
        if rows:
            groups.append(dict(group, items=rows))
    return dict(payload, categories=groups) if groups != payload.get("categories") else payload
