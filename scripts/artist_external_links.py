"""Conservative artist-link enrichment. No MusicBrainz or social-platform API calls."""
from __future__ import annotations

import argparse
import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

PLATFORMS = ("website", "facebook", "instagram", "appleMusic", "youtube")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
DIGITS = re.compile(r"[1-9][0-9]{0,19}\Z")
QID = re.compile(r"Q[1-9][0-9]*\Z")
MBID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
HANDLE = re.compile(r"[A-Za-z0-9_.-]{1,100}\Z")
RESERVED = {"share", "sharer", "search", "watch", "videos", "reels", "reel", "p", "explore", "accounts", "login", "about", "posts", "events", "groups", "pages", "redirect", "intent", "channel", "user", "c"}
BLOCKED_SITE = {"facebook.com", "instagram.com", "youtube.com", "youtu.be", "music.apple.com", "apple.com", "wikipedia.org", "wikidata.org", "musicbrainz.org", "linktr.ee", "spotify.com"}
PROPERTIES = {"website": "P856", "facebook": "P2013", "instagram": "P2003", "appleMusic": "P2850", "youtube": "P2397"}
API = "https://www.wikidata.org/w/api.php"
UA = "ElectricEyeArtistLinks/1.0 (https://www.electriceyerock.com/p/contact-us.html)"
TODAY = datetime.now(timezone.utc).date()

# Durable review holds, not blanket artist exclusions. An explicit editor-reviewed
# override can resolve these only after new evidence. See 2027-01-01 backfill report.
PROFILE_REVIEW_HOLDS = {
    ('bones','facebook'): 'TeamSESH shared collective account',
    ('bones','youtube'): 'TeamSESH shared collective account',
    ('clint-eastwood','youtube'): 'No independently verified artist channel',
    ('fish','appleMusic'): 'Contaminated Apple catalogue',
    ('ennio-morricone','website'): 'Potentially non-official site',
    ('peter-buck','appleMusic'): 'Mixed or conflicting catalogue',
    ('nick-mason','appleMusic'): 'Mixed or conflicting catalogue',
    ('the-mentors','appleMusic'): 'Mixed or conflicting catalogue',
}


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def apple_url(artist_id):
    return "https://music.apple.com/artist/" + str(artist_id) if DIGITS.fullmatch(str(artist_id)) else None


def safe_url(platform, value):
    if not isinstance(value, str) or len(value) > 400 or any(ord(c) < 33 or ord(c) > 126 for c in value) or "\\" in value:
        return None
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        if u.scheme != "https" or u.username or u.password or u.port or u.query or u.fragment:
            return None
        if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}", host):
            return None
    except ValueError:
        return None
    path = u.path.rstrip("/")
    parts = path.split("/")[1:]
    if platform == "website":
        if any(host == x or host.endswith("." + x) for x in BLOCKED_SITE):
            return None
    elif platform in ("facebook", "instagram"):
        base = platform + ".com"
        if host not in {base, "www." + base} or len(parts) != 1 or not HANDLE.fullmatch(parts[0]) or parts[0].lower() in RESERVED:
            return None
    elif platform == "youtube":
        if host not in {"youtube.com", "www.youtube.com"}:
            return None
        if len(parts) == 1 and parts[0].startswith("@") and HANDLE.fullmatch(parts[0][1:]):
            pass
        elif len(parts) == 2 and parts[0] == "channel" and re.fullmatch(r"UC[A-Za-z0-9_-]{22}", parts[1]):
            pass
        elif len(parts) == 2 and parts[0] in {"user", "c"} and HANDLE.fullmatch(parts[1]):
            pass
        else:
            return None
    elif platform == "appleMusic":
        if host != "music.apple.com" or not re.fullmatch(r"/(?:[a-z]{2}/)?artist/(?:[^/]+/)?[1-9][0-9]{0,19}", path):
            return None
    else:
        return None
    return value


def claim_values(entity, prop):
    claims = entity.get("claims", {}).get(prop, [])
    valid = [c for c in claims if c.get("rank") != "deprecated" and not c.get("qualifiers", {}).get("P582")]
    preferred = [c for c in valid if c.get("rank") == "preferred"]
    values = []
    for c in preferred or valid:
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, str) and v not in values:
            values.append(v)
    return values


def entity_names(entity):
    return {normalized(v.get("value")) for v in entity.get("labels", {}).values()} | {
        normalized(v.get("value")) for vals in entity.get("aliases", {}).values() for v in vals
    }


def eligible_entities(artist, entities, anchors):
    names = {normalized(artist["canonicalName"]), *map(normalized, artist.get("aliases", []))}
    exact = [e for e in entities if QID.fullmatch(str(e.get("id", ""))) and names & entity_names(e)]
    matched = []
    for e in exact:
        # A name alone, even an apparently unique one, is never enough.
        apple = set(claim_values(e, "P2850"))
        mb = set(claim_values(e, "P434"))
        websites = {safe_url("website", v) for v in claim_values(e, "P856")}
        aid = anchors.get("apple")
        mbid = anchors.get("musicbrainz")
        site = anchors.get("website")
        if aid and apple and aid not in apple:
            continue
        if mbid and mb and mbid not in mb:
            continue
        if (aid and aid in apple) or (mbid and mbid in mb) or (site and site.rstrip("/") in {v.rstrip("/") for v in websites if v}):
            matched.append(e)
    return exact, matched


def wikidata_links(e):
    result = {}
    for platform, prop in PROPERTIES.items():
        values = claim_values(e, prop)
        urls = []
        for v in values:
            if platform == "website":
                url = v
            elif platform == "appleMusic":
                url = apple_url(v)
            elif platform == "youtube":
                url = "https://www.youtube.com/channel/" + v
            else:
                url = "https://www." + platform + ".com/" + v
            url = safe_url(platform, url)
            if url and url not in urls:
                urls.append(url)
        # Multiple competing active identities must be reviewed, not guessed.
        if len(urls) == 1:
            result[platform] = urls[0]
    return result


class Wikidata:
    def __init__(self):
        self.last = 0.0

    def request(self, **params):
        params.update(format="json", formatversion=2, maxlag=5)
        for attempt in range(3):
            time.sleep(max(0, 0.8 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            req = Request(API + "?" + urlencode(params), headers={"User-Agent": UA, "Accept": "application/json"})
            try:
                with urlopen(req, timeout=25) as response:
                    raw = response.read(8_000_001)
                if len(raw) > 8_000_000:
                    raise RuntimeError("Wikidata response too large")
                data = json.loads(raw)
                if "error" in data:
                    if data["error"].get("code") in {"maxlag", "ratelimited"}:
                        print("Wikidata deferred request: " + str(data["error"].get("code")), flush=True)
                        time.sleep(20 * (attempt + 1))
                        continue
                    raise RuntimeError("Wikidata error: " + str(data["error"].get("code")))
                return data
            except HTTPError as exc:
                if exc.code not in {429, 500, 502, 503, 504}:
                    raise
                print("Wikidata HTTP " + str(exc.code) + "; backing off", flush=True)
                delay = exc.headers.get("Retry-After", "")
                if delay.isdigit() and int(delay) > 60:
                    raise RuntimeError("Wikidata requested a longer backoff") from exc
                time.sleep(max(20 * (attempt + 1), int(delay) if delay.isdigit() else 0))
        raise RuntimeError("Wikidata unavailable; leaving previous publication unchanged")

    def batch_candidates(self, ids):
        """One official SPARQL query per small group of independently known IDs.

        This avoids individual search/entity requests for every anchored artist.
        Missing/unavailable results are not retried through alternative hosts.
        """
        ids = sorted({str(aid) for aid in ids if DIGITS.fullmatch(str(aid))})
        if not ids:
            return {}
        if len(ids) > 40:
            result = {}
            for start in range(0, len(ids), 40):
                result.update(self.batch_candidates(ids[start:start + 40]))
            return result
        values = " ".join(json.dumps(aid) for aid in ids)
        properties = " ".join(f'(p:{prop} ps:{prop} "{prop}")' for prop in [*PROPERTIES.values(), "P434"])
        query = """
SELECT DISTINCT ?item ?apple ?label ?prop ?value WHERE {
 VALUES ?apple { %s }
 ?item wdt:P2850 ?apple; p:P2850 ?anchor .
 ?anchor ps:P2850 ?apple .
 FILTER NOT EXISTS { ?anchor pq:P582 ?ended }
 FILTER NOT EXISTS { ?anchor wikibase:rank wikibase:DeprecatedRank }
 { ?item rdfs:label ?label . FILTER(LANG(?label) IN ("en","fr","de","es","it","nl")) }
 UNION { ?item skos:altLabel ?label . FILTER(LANG(?label) IN ("en","fr","de","es","it","nl")) }
 UNION {
  VALUES (?p ?ps ?prop) { %s }
  ?item ?p ?statement . ?statement ?ps ?value .
  FILTER NOT EXISTS { ?statement pq:P582 ?end }
  FILTER NOT EXISTS { ?statement wikibase:rank wikibase:DeprecatedRank }
 }
}
""" % (values, properties)
        req = Request("https://query.wikidata.org/sparql?" + urlencode({"query": query, "format": "json"}),
                      headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
        try:
            with urlopen(req, timeout=60) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise RuntimeError("Wikidata query response too large")
            data = json.loads(raw)["results"]["bindings"]
        except HTTPError as exc:
            raise RuntimeError(f"Wikidata batch query HTTP {exc.code}; existing registry retained") from exc
        entities = {}
        for row in data:
            aid = row.get("apple", {}).get("value", "")
            qid = row.get("item", {}).get("value", "").rsplit("/", 1)[-1]
            if aid not in ids or not QID.fullmatch(qid):
                continue
            e = entities.setdefault((aid, qid), {"id": qid, "labels": {}, "aliases": {"en": []}, "claims": {}})
            label = row.get("label", {}).get("value")
            if label and {"value": label} not in e["aliases"]["en"]:
                e["aliases"]["en"].append({"value": label})
            prop = row.get("prop", {}).get("value")
            value = row.get("value", {}).get("value")
            if prop in {*PROPERTIES.values(), "P434"} and isinstance(value, str):
                claim = {"rank": "normal", "mainsnak": {"datavalue": {"value": value}}}
                if claim not in e["claims"].setdefault(prop, []):
                    e["claims"][prop].append(claim)
        result = defaultdict(list)
        for (aid, _), e in entities.items():
            result[aid].append(e)
        return result

    def candidates(self, name):
        search = self.request(action="wbsearchentities", search=name, language="en", type="item", limit=12)
        ids = [r["id"] for r in search.get("search", []) if QID.fullmatch(r.get("id", ""))]
        if not ids:
            return []
        data = self.request(action="wbgetentities", ids="|".join(ids), props="labels|aliases|claims", languages="en|fr|de|es|it|nl", languagefallback=1)
        return list(data.get("entities", {}).values())


def owned_album_id(item, name, aid):
    """A direct catalogue album (including legacy verified-catalogue rows).
    Never treat genre, related, playlist, or unsupported provenance as ownership."""
    if (item.get("relevanceTier") != "DIRECT" or normalized(item.get("creator")) != name
            or str(item.get("appleArtistId")) != aid):
        return None
    provenance = item.get("recommendationProvenance")
    stable = str(item.get("stableId") or "")
    if provenance == "EXACT_SUBJECT" and DIGITS.fullmatch(stable):
        return stable
    if provenance not in (None, "EXACT_SUBJECT"):
        return None
    if provenance is None and (item.get("relevanceReason") != "Album by the article's verified artist."
                               or item.get("relationshipContext") != "Album by the article's verified artist."):
        return None
    if normalized(item.get("mediaType")) != "album":
        return None
    try:
        u = urlsplit(item.get("canonicalAppleUrl") or "")
        if u.scheme != "https" or u.hostname != "music.apple.com" or u.username or u.password or u.port or u.fragment:
            return None
        m = re.fullmatch(r"/(?:[a-z]{2}/)?album/(?:[^/]+/)?([1-9][0-9]{0,19})", u.path)
        if not m or (stable and stable != m.group(1)):
            return None
        return m.group(1)
    except ValueError:
        return None


def editorial_direct_articles(proof):
    """Read the content-addressed published editorial index, never payload's own claims.
    Missing index is permitted for old callers; an invalid present index fails closed."""
    manifest = proof / "electric-eye-content-current.js"
    if not manifest.is_file():
        return {}
    raw = manifest.read_text()
    prefix = "window.ElectricEyeContentManifest=Object.freeze("
    if not raw.startswith(prefix):
        raise ValueError("Invalid editorial content manifest")
    meta, _ = json.JSONDecoder().raw_decode(raw[len(prefix):])
    filename = meta["data"]
    if not re.fullmatch(r"electric-eye-content\.[0-9a-f]{16}\.js", filename):
        raise ValueError("Invalid editorial content filename")
    data = (proof / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("Editorial content digest mismatch")
    raw = data.decode("utf-8")
    prefix = "window.ElectricEyeContentIndex=Object.freeze("
    if not raw.startswith(prefix):
        raise ValueError("Invalid editorial content index")
    index, _ = json.JSONDecoder().raw_decode(raw[len(prefix):])
    result = {}
    for slug,a in index["artists"].items():
        articles = {}
        for offset in a.get("da",[]):
            post = index["articles"][offset]
            if slug in post.get("a",[]) and post.get("y") in {"news","album_review","concert_review","interview"}:
                articles[str(post["pi"])] = post
        result[slug] = (a["n"],articles)
    return result


def reviewed_album_title_matches(post, card, name):
    """Explicit authored album-review headline and exact catalogue album title."""
    if post.get("y") != "album_review" or normalized(card.get("mediaType")) != "album":
        return False
    try:
        u=urlsplit(card.get("canonicalAppleUrl") or "")
        if u.scheme != "https" or u.hostname != "music.apple.com" or u.username or u.password or u.port or u.fragment:
            return False
        m=re.fullmatch(r"/(?:[a-z]{2}/)?album/(?:[^/]+/)?([1-9][0-9]{0,19})",u.path)
        if not m or (card.get("stableId") and str(card["stableId"]) != m.group(1)):
            return False
    except ValueError:
        return False
    def words(value):
        return " ".join(re.findall(r"[^\W_]+", normalized(value), re.UNICODE))
    title = words(post.get("t"))
    album = words(card.get("title"))
    artist = words(name)
    if not album or album == artist or len(album) < 8 or (len(album.split()) < 2 and len(album) < 12):
        return False
    return f" {album} " in f" {title} " and f" {artist} " in f" {title} "


def verified_apple_payloads(artists, proof):
    """Reuse only strong exact-subject catalogue evidence, never genre fallbacks."""
    result = {}
    authored = editorial_direct_articles(proof)
    for a in artists:
        eligible = set(a.get("articleIds", []))
        direct = set(a.get("reviewedArticleIds", [])) | set(a.get("concertReviewArchiveArticleIds", []))
        editorial = defaultdict(set)
        votes = defaultdict(set)
        title_votes = defaultdict(set)
        name = normalized(a["canonicalName"])
        author_name, posts = authored.get(a["slug"], ("", {}))
        if normalized(author_name) != name:
            posts = {}
        direct |= set(posts)
        for pid in eligible:
            if not DIGITS.fullmatch(str(pid)):
                continue
            path = proof / f"apple-payload-{pid}.js"
            if not path.is_file() or path.stat().st_size > 3_000_000:
                continue
            try:
                raw = path.read_text()
                prefix = "window.__EE_APPLE_STATIC_PAYLOAD__="
                if not raw.startswith(prefix):
                    continue
                body = raw[len(prefix):].lstrip()
                payload, end = json.JSONDecoder().raw_decode(body)
                if body[end:].strip() not in (";", ";if(window.__eeAppleStaticReceive)window.__eeAppleStaticReceive(window.__EE_APPLE_STATIC_PAYLOAD__);"):
                    continue
                identity = payload.get("identity", {})
                subject = payload.get("subject", {})
                if str(payload.get("postId")) != str(pid):
                    continue
                if identity.get("source") == "EDITORIAL_APPLE_RELEASE":
                    ids = {str(v) for n, v in identity.get("artistIds", {}).items() if normalized(n) == name and DIGITS.fullmatch(str(v))}
                    if len(ids) == 1 and name in {normalized(n) for n in subject.get("primaryArtists", [])}:
                        aid = next(iter(ids))
                        linked = identity.get("linkedAlbumIds", {})
                        if any(str(i.get("stableId")) in linked and str(linked[str(i.get("stableId"))]) == aid
                               and str(i.get("appleArtistId")) == aid and normalized(i.get("creator")) == name
                               and i.get("recommendationProvenance") == "EDITORIAL_APPLE_RELEASE"
                               for cat in payload.get("categories", []) for i in cat.get("items", []) if cat.get("category") == "LISTEN"):
                            editorial[aid].add(str(pid))
                level = identity.get("level")
                verified_index = (level == "INDEX_VERIFIED" and identity.get("verificationSource") in
                                  {"EDITORIAL_INDEX_EXACT_CATALOGUE","CONTENT_INDEX_CATALOGUE"} and str(pid) in posts)
                if (level != "HIGH" and not verified_index) or str(pid) not in direct:
                    continue
                if [normalized(v) for v in subject.get("primaryArtists", [])] != [name]:
                    continue
                aid = str(identity.get("artistId", ""))
                named = {str(v) for n,v in identity.get("artistIds", {}).items() if normalized(n)==name and DIGITS.fullmatch(str(v))}
                if verified_index and len(named)==1:
                    if aid and aid not in named:
                        continue
                    aid = next(iter(named))
                if not DIGITS.fullmatch(aid):
                    continue
                cards = [i for cat in payload.get("categories", []) for i in cat.get("items", [])
                         if cat.get("category") == "LISTEN"]
                owned = {v for i in cards if (v := owned_album_id(i, name, aid))}
                # The legacy format may lack stableId, but retain at least
                # one explicitly exact-subject card per article.
                explicit = any(i.get("recommendationProvenance") == "EXACT_SUBJECT"
                               and owned_album_id(i, name, aid) for i in cards)
                if len(owned) >= 2 and explicit:
                    votes[aid].add(str(pid))
                if str(pid) in posts and explicit and any(
                        owned_album_id(i,name,aid) and reviewed_album_title_matches(posts[str(pid)],i,name)
                        for i in cards):
                    title_votes[aid].add(str(pid))
            except (ValueError, TypeError, AttributeError):
                continue
        # A reviewed album title is independent editorial release evidence;
        # competing explicit or catalogue IDs still block any automatic choice.
        for aid,pids in title_votes.items():
            editorial[aid].update(pids)
        # Otherwise two separate direct editorial articles are required.
        if len(editorial) == 1 and not (set(votes) - set(editorial)):
            aid, pids = next(iter(editorial.items()))
            result[a["slug"]] = (aid, sorted(pids))
        elif not editorial and len(votes) == 1 and a.get("ambiguityClass") not in {"ambiguous", "common_word"}:
            aid, pids = next(iter(votes.items()))
            if len(pids) >= 2:
                result[a["slug"]] = (aid, sorted(pids))
    return result


def entry_link(url, source, evidence, *, manual=False):
    return {"url": url, "source": source, "evidence": evidence, "verifiedOn": TODAY.isoformat(),
            "confidence": "verified" if manual else "corroborated"}


def validate_registry(data):
    if data.get("schemaVersion") != 1 or not isinstance(data.get("artists"), dict):
        raise ValueError("Invalid registry")
    for slug, record in data["artists"].items():
        if not SLUG.fullmatch(slug) or not record.get("name"):
            raise ValueError("Invalid artist")
        for platform, link in record.get("links", {}).items():
            if (not safe_url(platform, link.get("url")) or link.get("confidence") not in {"verified", "corroborated"}
                    or not link.get("evidence") or not link.get("source") or not link.get("verifiedOn")):
                raise ValueError("Invalid link: " + slug + "/" + platform)
    return data


def build(index, overrides, old, proof, *, client=None, limit=0):
    artists = [a for a in index["artists"] if not a.get("hideFromArtistIndex") and SLUG.fullmatch(a["slug"])]
    if not artists:
        raise ValueError("Empty artist index")
    prior = validate_registry(old)["artists"] if old else {}
    manual = overrides.get("artists", {})
    official = index.get("officialSites", {})
    apple_evidence = verified_apple_payloads(artists, proof)
    archive_authored = editorial_direct_articles(proof) if any(r.get("editorialAppleEvidence") or r.get("editorialReviewTitleEvidence") for r in prior.values()) else {}
    result = {}
    due = []
    for a in artists:
        slug, name = a["slug"], a["canonicalName"]
        m = manual.get(slug, {})
        if m and m.get("name") != name:
            raise ValueError("Manual identity name mismatch: " + slug)
        old_record = prior.get(slug, {})
        record = dict(old_record) if old_record.get("name") == name else {"name": name, "links": {}}
        record["links"] = dict(record.get("links", {}))
        anchors = {}
        archive_evidence = []
        if record.get("editorialAppleEvidence"):
            if __package__:
                from .artist_archive_apple import retained_evidence, SOURCE
            else:
                from artist_archive_apple import retained_evidence, SOURCE
            archive_evidence = retained_evidence(slug, record, archive_authored)
            if not archive_evidence:
                record.pop("editorialAppleEvidence", None)
                if record["links"].get("appleMusic", {}).get("source") == SOURCE:
                    record["links"].pop("appleMusic")
        review_evidence = []
        if record.get("editorialReviewTitleEvidence"):
            if __package__:
                from .artist_review_title_anchors import retained_review_evidence, SOURCE as REVIEW_SOURCE
            else:
                from artist_review_title_anchors import retained_review_evidence, SOURCE as REVIEW_SOURCE
            review_evidence = retained_review_evidence(slug, record, archive_authored)
            if not review_evidence:
                record.pop("editorialReviewTitleEvidence", None)
                if record["links"].get("appleMusic", {}).get("source") == REVIEW_SOURCE:
                    record["links"].pop("appleMusic")
        # The editorial identity is authoritative, not a homonymous catalogue candidate.
        if a.get("appleIdentityConfidence") == "HIGH" and DIGITS.fullmatch(str(a.get("appleArtistId", ""))):
            anchors["apple"] = str(a["appleArtistId"])
            record["links"]["appleMusic"] = entry_link(apple_url(anchors["apple"]), "Electric Eye reviewed identity",
                                                        a.get("identityEvidence") or ["Reviewed artist-index Apple identity"], manual=True)
        elif slug in apple_evidence:
            aid, pids = apple_evidence[slug]
            anchors["apple"] = aid
            record["links"]["appleMusic"] = entry_link(apple_url(aid), "Electric Eye exact Apple catalogue",
                                                               ["Verified direct catalogue in article " + pid for pid in pids])
        elif archive_evidence:
            anchors["apple"] = archive_evidence[0]["card"]["appleArtistId"]
            record["editorialAppleEvidence"] = archive_evidence
        elif review_evidence:
            anchors["apple"] = review_evidence[0]["card"]["appleArtistId"]
            record["editorialReviewTitleEvidence"] = review_evidence
        elif record["links"].get("appleMusic", {}).get("confidence") == "verified":
            # Never keep an old reviewed index ID after the identity was removed.
            if record["links"]["appleMusic"].get("source") == "Electric Eye reviewed identity":
                record["links"].pop("appleMusic")
        if MBID.fullmatch(str(a.get("musicBrainzId", ""))) and a.get("identityEvidence"):
            anchors["musicbrainz"] = a["musicBrainzId"]
        web = safe_url("website", official.get(name))
        if web:
            anchors["website"] = web
            record["links"]["website"] = entry_link(web, "Electric Eye reviewed website", [web], manual=True)
        for platform, value in m.get("links", {}).items():
            url = safe_url(platform, value["url"])
            if not url or not value.get("evidence"):
                raise ValueError("Invalid manual link: " + slug + "/" + platform)
            record["links"][platform] = entry_link(url, "Editorial review", value["evidence"], manual=True)
            if platform == "website":
                anchors["website"] = url
            if platform == "appleMusic":
                aid = url.rstrip("/").rsplit("/", 1)[-1]
                if anchors.get("apple") and anchors["apple"] != aid:
                    raise ValueError("Manual Apple identity conflicts with reviewed index: " + slug)
                anchors["apple"] = aid
        if archive_evidence and anchors.get("apple") != archive_evidence[0]["card"]["appleArtistId"]:
            raise ValueError("New Apple identity conflicts with authored archive evidence: " + slug)
        if archive_evidence and record["links"].get("appleMusic", {}).get("source") != SOURCE:
            record.pop("editorialAppleEvidence", None)
        if review_evidence and anchors.get("apple") != review_evidence[0]["card"]["appleArtistId"]:
            raise ValueError("New Apple identity conflicts with authored review evidence: " + slug)
        if review_evidence and record["links"].get("appleMusic", {}).get("source") != REVIEW_SOURCE:
            record.pop("editorialReviewTitleEvidence", None)
        previous_anchors = record.get("anchors", {})
        if previous_anchors and any(previous_anchors.get(k) != anchors.get(k) for k in previous_anchors):
            record["links"] = {p: v for p, v in record["links"].items() if v["source"] not in {"Wikidata", "MusicBrainz CC0 core snapshot"}}
            record.pop("checkedOn", None)
            record.pop("wikidata", None)
            record.pop("musicbrainz", None)
        record["anchors"] = anchors
        result[slug] = record
        if record.get("checkedOn", "") <= (TODAY - timedelta(days=120)).isoformat() or previous_anchors != anchors:
            due.append((not bool(anchors), record.get("checkedOn", ""), slug, a))
    selected = sorted(due)[:limit]
    batch = client.batch_candidates([result[slug]["anchors"].get("apple") for _, _, slug, _ in selected]) if selected and hasattr(client, "batch_candidates") else None
    for _, _, slug, artist in selected:
        if client is None:
            break
        record = result[slug]
        if batch is not None and not record["anchors"]:
            record["checkedOn"] = TODAY.isoformat()
            record["resolution"] = "needs_anchor"
            continue
        aid = record["anchors"].get("apple")
        candidates = batch.get(aid, []) if batch is not None and aid else client.candidates(artist["canonicalName"])
        exact, matches = eligible_entities(artist, candidates, record["anchors"])
        record["checkedOn"] = TODAY.isoformat()
        record["candidates"] = [e["id"] for e in exact]
        record["conflicts"] = []
        if len(matches) != 1:
            record["resolution"] = "ambiguous" if len(matches) > 1 or exact else "not_found"
            continue
        entity = matches[0]
        if record.get("wikidata") and record["wikidata"] != entity["id"]:
            record["resolution"] = "identity_conflict"
            continue
        record["wikidata"] = entity["id"]
        record["resolution"] = "corroborated"
        for platform, url in wikidata_links(entity).items():
            previous = record["links"].get(platform)
            if previous and previous["url"].rstrip("/") != url.rstrip("/"):
                if not (platform == "appleMusic" and previous["url"].rsplit("/", 1)[-1] == url.rsplit("/", 1)[-1]):
                    record["conflicts"].append(platform)
                continue
            if not previous and (slug, platform) not in PROFILE_REVIEW_HOLDS:
                record["links"][platform] = entry_link(url, "Wikidata", ["https://www.wikidata.org/wiki/" + entity["id"],
                                                                      "Corroborated by existing artist identity anchor"])
    # The scheduled discoverer now runs as a separate strict maintenance job.
    # An explicitly requested legacy manual lookup must still respect global
    # ownership and review holds. Never discard an existing link to fix a
    # prospective collision; only remove newly proposed provider-owned slots.
    def ownership_key(platform, url):
        u = urlsplit(url)
        path = u.path.rstrip("/")
        if platform == "appleMusic":
            return platform, path.rsplit("/", 1)[-1]
        if platform in {"facebook", "instagram"} or path.startswith("/@"):
            path = path.casefold()
        return platform, (u.hostname or "").removeprefix("www."), path
    owners = defaultdict(set)
    for slug, record in result.items():
        for platform, item in record["links"].items():
            owners[ownership_key(platform, item["url"])].add(slug)
        if aid := record.get("anchors", {}).get("apple"):
            owners["appleMusic", aid].add(slug)
    for slug, record in result.items():
        previous_links = prior.get(slug, {}).get("links", {})
        for platform, item in list(record["links"].items()):
            if (platform not in previous_links and item["source"] == "Wikidata"
                    and len(owners[ownership_key(platform, item["url"])]) > 1):
                del record["links"][platform]
                record.setdefault("conflicts", []).append(platform)
        for platform, item in record["links"].items():
            before = previous_links.get(platform, {})
            if before and all(before.get(k) == item.get(k) for k in ("url", "source", "evidence", "confidence")):
                item["verifiedOn"] = before["verifiedOn"]
    return validate_registry({"schemaVersion": 1, "artists": result})


def report(data):
    rows = data["artists"]
    counts = Counter(p for r in rows.values() for p in r["links"])
    states = Counter(r.get("resolution", "not_checked") for r in rows.values())
    lines = ["# Electric Eye artist external links", "", f"Indexed artists: **{len(rows)}**", "",
             "| Link | Verified/corroborated |", "|---|---:|"]
    lines += [f"| {p} | {counts[p]} |" for p in PLATFORMS]
    lines += ["", f"Artists with at least one link: **{sum(bool(r['links']) for r in rows.values())}**",
              f"Corroborated MusicBrainz identities: **{sum(bool(r.get('musicbrainz')) for r in rows.values())}**",
              "", "## Identity resolution", "", "| State | Artists |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(states.items())]
    def esc(s):
        return str(s).replace("\\", "\\\\").replace("|", "\\|").replace("[", "\\[").replace("]", "\\]").replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")

    labels = {"website": "Website", "facebook": "Facebook", "instagram": "Instagram",
              "appleMusic": "Apple Music", "youtube": "YouTube"}
    resolved = [(slug, r) for slug, r in rows.items() if r["links"]]
    resolved.sort(key=lambda pair: (-len(pair[1]["links"]), normalized(pair[1]["name"]), pair[0]))
    complete = sum(len(r["links"]) == len(PLATFORMS) for _, r in resolved)
    lines += ["", "## Resolved artists", "",
              f"**{len(resolved)}** artists with at least one verified link; **{complete}** with all five.",
              "Most complete profiles first; missing links are shown as —.", "",
              "| Artist | Links | " + " | ".join(labels[p] for p in PLATFORMS) + " |",
              "|---|---:|" + "---|" * len(PLATFORMS)]
    for slug, r in resolved:
        name = esc(r["name"])
        if SLUG.fullmatch(slug):
            name = f"[{name}](https://archive.electriceyerock.com/artist/{slug}/)"
        cells = []
        for platform in PLATFORMS:
            url = safe_url(platform, r["links"].get(platform, {}).get("url"))
            if not url:
                cells.append("—")
                continue
            if platform == "appleMusic":
                # Keep the canonical registry untouched; only display links carry tracking.
                url += "?" + urlencode({"at": "1010lScn", "app": "music", "ct": "ee-artist-index", "ls": "1"})
            destination = quote(url, safe=":/?&=+%~!$'*,;@._-")
            cells.append(f"[{labels[platform]}]({destination})")
        lines.append(f"| {name} | {len(r['links'])}/{len(PLATFORMS)} | " + " | ".join(cells) + " |")

    lines += ["", "## Review queue", "", "| Artist | Missing | Candidates | Conflicts |", "|---|---|---|---|"]
    for slug, r in sorted(rows.items()):
        missing = [p for p in PLATFORMS if p not in r["links"]]
        if missing or r.get("conflicts") or r.get("musicbrainzConflicts"):
            candidates = ", ".join(f"[{q}](https://www.wikidata.org/wiki/{q})" for q in r.get("candidates", []) if QID.fullmatch(q))
            lines.append(f"| {esc(r['name'])} | {', '.join(missing)} | {candidates} | {', '.join(sorted(set(r.get('conflicts', []) + r.get('musicbrainzConflicts', []))))} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manual", type=Path, default=Path("concert_calendar/artist_external_link_overrides.json"))
    parser.add_argument("--identity-overrides", type=Path, default=Path("concert_calendar/artist_identity_overrides.json"))
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if not 0 <= args.limit <= 400:
        parser.error("limit must be 0–400")
    index = json.loads((args.proof / "artist-index.json").read_text())
    index["officialSites"] = json.loads(args.identity_overrides.read_text()).get("officialSites", {})
    manual = json.loads(args.manual.read_text())
    old = json.loads(args.previous.read_text()) if args.previous.is_file() else None
    data = build(index, manual, old, args.proof, client=Wikidata() if args.limit else None, limit=args.limit)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "artist-links.json").write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    (args.output / "README.md").write_text(report(data))
    print(report(data).split("## Resolved artists")[0])


if __name__ == "__main__":
    main()



