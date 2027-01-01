"""Preserve explicit source-card genre tags without changing existing raw genres.

Use the existing structured tags field with an event-bound, publisher-specific
record, so source merge/retention cannot apply a stale tag to a renamed or
expanded bill. The final additive discovery pass alone consumes these facts.
"""
import json
from urllib.parse import urlsplit

from concert_calendar.artist_identity_catalog import artist_candidate
from concert_calendar.genres import PUBLIC_GENRES

_PREFIX="ee-explicit-programme-genre-v1:"
_BOULENOIRE={
    "pop":"Pop","rap":"Hip-hop / Rap","hip-hop":"Hip-hop / Rap",
    "rock":"Rock / Indie / Punk","indie-rock":"Rock / Indie / Punk",
    "punk":"Rock / Indie / Punk","metal":"Metal / Hard Rock",
    "hard-rock":"Metal / Hard Rock","jazz":"Jazz / Blues","blues":"Jazz / Blues",
    "soul":"R&B / Soul / Funk","funk":"R&B / Soul / Funk","rnb":"R&B / Soul / Funk",
    "electro":"Electronic","electronic":"Electronic","reggae":"Reggae / Dub / Ska",
    "folk":"Folk / Country","country":"Folk / Country",
    "chanson":"Chanson Française / Variétés","world":"World / Latin","latin":"World / Latin",
}


def _key(value):
    return " ".join((value or "").casefold().split())


def _url(value):
    try:
        p=urlsplit(value or "")
        return (p.scheme=="https" and p.hostname in {"laboule-noire.fr","www.laboule-noire.fr"}
                and not p.username and not p.password and not p.port
                and p.path not in ("","/","/impression/") and not p.fragment)
    except ValueError:
        return False


def boule_noire_genre_tags(card,event):
    """WordPress tag-* classes on the official event article, not status tags."""
    article=card if card.name=="article" else card.find_parent("article",class_="elementor-post")
    classes=(article.get("class") or []) if article else []
    tokens=sorted({c.casefold()[4:] for c in classes if c.casefold().startswith("tag-")})
    if (not tokens or any(t not in _BOULENOIRE for t in tokens)
            or not _url(event.ticket_url) or not artist_candidate(event.headliner)
            or event.co_headliners or event.openers or event.festival_name or event.series_name):
        return None
    genres=[g for g in PUBLIC_GENRES if g in {_BOULENOIRE[t] for t in tokens}]
    payload={"source":"La Boule Noire","date":event.date[:10],"venue":_key(event.venue),
             "artist":_key(event.headliner),"url":event.ticket_url,"tokens":tokens,"genres":genres}
    return [_PREFIX+json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"))]


def structured_programme_genres(event,names):
    """Accept only exact single-act official cards that still describe this event."""
    if len(names)!=1 or "La Boule Noire" not in (event.source_names or []):
        return None
    records=[]
    for tag in event.tags or []:
        if not isinstance(tag,str) or not tag.startswith(_PREFIX):
            continue
        try:
            row=json.loads(tag[len(_PREFIX):])
            tokens=row["tokens"]
            known=[g for g in PUBLIC_GENRES if g in {_BOULENOIRE[t] for t in tokens}]
            if (row["source"]!="La Boule Noire" or row["date"]!=event.date[:10]
                    or row["venue"]!=_key(event.venue) or row["artist"]!=_key(names[0])
                    or row["url"]!=event.ticket_url or not _url(row["url"])
                    or not known or row["genres"]!=known):
                continue
            records.append({"genres":known,"source":"Official La Boule Noire event tags "+row["url"],
                            "kind":"boule_noire_card"})
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    if not records or len({tuple(r["genres"]) for r in records})!=1:
        return None
    return records[0]
