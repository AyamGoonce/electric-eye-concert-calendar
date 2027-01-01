"""Add missing artist profiles via exact independently corroborated Wikidata IDs.
Only public Wikidata SPARQL/Action API; no MusicBrainz service calls. Preview only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from scripts.artist_external_links import (DIGITS, MBID, PLATFORMS, QID, UA, Wikidata,
        claim_values, eligible_entities, entry_link, report, validate_registry, wikidata_links)
    from scripts.artist_wikidata_crossrefs import link_key
except ModuleNotFoundError:
    from artist_external_links import (DIGITS, MBID, PLATFORMS, QID, UA, Wikidata,
        claim_values, eligible_entities, entry_link, report, validate_registry, wikidata_links)
    from artist_wikidata_crossrefs import link_key

ENDPOINT = 'https://query.wikidata.org/sparql'
PROPS = {'apple': ('P2850', DIGITS), 'musicbrainz': ('P434', MBID)}
TODAY = datetime.now(timezone.utc).date()
LANGS = 'en|fr|de|es|it|nl|pt|pl|sv|no|da|fi|cs|hu|ja|ko|ar|ru|uk|he'


def anchors_for(record):
    """Use retained/editorial Apple anchors or independently corroborated typed MBIDs.

    Never treat a link first recovered from Wikidata alone as independent proof.
    A direct Apple source stays eligible even if the primary index lacks the ID.
    """
    anchors = record.get('anchors', {})
    links = record.get('links', {})
    result = {}
    apple_link = links.get('appleMusic', {})
    apple_id = apple_link.get('url', '').rstrip('/').rsplit('/', 1)[-1]
    apple = anchors.get('apple')
    if DIGITS.fullmatch(str(apple)) and apple == apple_id and apple_link.get('source') != 'Wikidata':
        result['apple'] = apple
    elif (DIGITS.fullmatch(apple_id) and not apple and apple_link.get('source') not in {None, 'Wikidata'}
          and apple_link.get('confidence') in {'verified', 'corroborated'}):
        result['apple'] = apple_id
    mbid = record.get('musicbrainz') or anchors.get('musicbrainz')
    independent_mb = (anchors.get('musicbrainz') == mbid or record.get('musicbrainzMemberEvidence') or
                      any(link.get('source') == 'MusicBrainz CC0 core snapshot' and
                          any(mbid and mbid in e for e in link.get('evidence', []))
                          for link in links.values()))
    if MBID.fullmatch(str(mbid)) and independent_mb:
        result['musicbrainz'] = mbid
    return result


def plan(registry, index):
    artists = {a['slug']: a for a in index['artists'] if not a.get('hideFromArtistIndex')}
    owners = defaultdict(set)
    anchored = {}
    for slug, record in registry['artists'].items():
        anchors = anchors_for(record)
        anchored[slug] = anchors
        for k, v in anchors.items():
            owners[k, v].add(slug)
        if qid := record.get('wikidata'):
            owners['qid', qid].add(slug)
    result = {}
    stats = Counter()
    for slug, record in registry['artists'].items():
        if len(record['links']) == len(PLATFORMS):
            continue
        a = artists.get(slug)
        if not a or a['canonicalName'] != record['name']:
            stats['index_mismatch_or_missing'] += 1
            continue
        anchors = anchored[slug]
        if not anchors:
            stats['no_independent_anchor'] += 1
            continue
        if any(owners[k, v] != {slug} for k, v in anchors.items()):
            stats['duplicate_registry_anchor'] += 1
            continue
        result[slug] = (anchors, a)
    stats['eligible_artists'] = len(result)
    return result, dict(stats)


def query_ids(kind, ids, *, timeout=60):
    prop, pattern = PROPS[kind]
    ids = sorted(set(ids))
    if not ids or len(ids) > 40 or any(not pattern.fullmatch(i) for i in ids):
        raise ValueError('Unsafe Wikidata query batch')
    values = ' '.join(json.dumps(i) for i in ids)
    query = f'''SELECT DISTINCT ?id ?item WHERE {{
 VALUES ?id {{ {values} }}
 ?item p:{prop} ?statement . ?statement ps:{prop} ?id .
 FILTER NOT EXISTS {{ ?statement pq:P582 ?ended }}
 FILTER NOT EXISTS {{ ?statement wikibase:rank wikibase:DeprecatedRank }}
}}'''
    req = Request(ENDPOINT + '?' + urlencode({'query': query, 'format': 'json'}),
                  headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
    with urlopen(req, timeout=timeout) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise RuntimeError('Wikidata response too large')
    rows = json.loads(raw)['results']['bindings']
    result = {i: set() for i in ids}
    for row in rows:
        aid = row.get('id', {}).get('value', '')
        qid = row.get('item', {}).get('value', '').rsplit('/', 1)[-1]
        if aid not in result or not QID.fullmatch(qid):
            raise RuntimeError('Unexpected Wikidata query result')
        result[aid].add(qid)
    return {i: sorted(qids) for i, qids in result.items()}


def valid_cache(entry, *, days):
    return bool(entry and entry.get('checkedOn', '') >= (TODAY-timedelta(days=days)).isoformat())


def load_cache(path):
    if path and path.exists():
        value = json.loads(path.read_text())
        if value.get('schemaVersion') != 1:
            raise ValueError('Unexpected cache version')
        return value
    return {'schemaVersion': 1, 'identifiers': {}, 'entities': {}}


def write_json(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def compact_entity(entity):
    # Retain exactly the public statements used by identity and link validation.
    # Larger entity descriptions, media and unrelated claims are unnecessary.
    fields = {'P2850', 'P434', 'P856', 'P2013', 'P2003', 'P2397'}
    compact = {key:entity[key] for key in ('id','missing','labels','aliases') if key in entity}
    compact['claims'] = {}
    for prop in fields:
        claims = entity.get('claims', {}).get(prop, [])
        if claims:
            compact['claims'][prop] = [{
                'rank': c.get('rank'),
                'mainsnak': {'datavalue': c.get('mainsnak', {}).get('datavalue', {})},
                'qualifiers': {'P582': c['qualifiers']['P582']} if c.get('qualifiers', {}).get('P582') else {},
            } for c in claims]
    return compact


def collect(plans, cache, out_cache, *, max_ids=500, limit_qids=500):
    wanted = {k: sorted({a[k] for a, _ in plans.values() if k in a}) for k in PROPS}
    stats = Counter()
    stop = False
    last = 0.0
    for kind, ids in wanted.items():
        todo = []
        for i in ids:
            old = cache['identifiers'].get(kind+':'+i)
            if valid_cache(old, days=30 if old and old.get('qids') else 7):
                stats['cached_ids'] += 1
            else:
                todo.append(i)
        todo = todo[:max(0, max_ids-stats['queried_ids'])]
        for start in range(0, len(todo), 30):
            batch = todo[start:start+30]
            try:
                time.sleep(max(0, 1.0-(time.monotonic()-last)))
                last = time.monotonic()
                values = query_ids(kind, batch)
            except (OSError, RuntimeError, ValueError, KeyError) as e:
                print(f'Wikidata exact-ID lookup deferred: {type(e).__name__}: {e}', flush=True)
                stats['deferred_queries'] += 1
                stop = True
                break
            for i, qids in values.items():
                cache['identifiers'][kind+':'+i] = {'qids': qids, 'checkedOn': TODAY.isoformat()}
            stats['queried_ids'] += len(batch)
            write_json(out_cache, cache)
            print(f'Wikidata looked up {kind} IDs: {stats["queried_ids"]}', flush=True)
        if stop:
            break
    wanted_qids = set()
    for kind, ids in wanted.items():
        for i in ids:
            entry = cache['identifiers'].get(kind+':'+i)
            if valid_cache(entry, days=30 if entry and entry.get('qids') else 7):
                wanted_qids.update(entry['qids'])
    todo_qids = sorted(q for q in wanted_qids if not valid_cache(cache['entities'].get(q), days=30))[:limit_qids]
    if not stop:
        client = Wikidata()
        for start in range(0, len(todo_qids), 25):
            batch = todo_qids[start:start+25]
            try:
                data = client.request(action='wbgetentities', ids='|'.join(batch), props='labels|aliases|claims', languages=LANGS, languagefallback=1)
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                print(f'Wikidata entity lookup deferred: {type(exc).__name__}: {exc}', flush=True)
                stats['deferred_entities'] += 1
                break
            for q in batch:
                if entity := data.get('entities', {}).get(q):
                    cache['entities'][q] = {'entity': compact_entity(entity), 'checkedOn': TODAY.isoformat()}
            stats['queried_entities'] += len(batch)
            write_json(out_cache, cache)
            print(f'Wikidata retrieved {stats["queried_entities"]} entities', flush=True)
    return dict(stats)


def all_active_claim_values(entity, prop):
    # Identity claims may have both a preferred and a competing normal-rank ID.
    # Treat those as conflicts rather than silently accepting the preferred value.
    return {v for c in entity.get('claims', {}).get(prop, [])
            if c.get('rank') != 'deprecated' and not c.get('qualifiers', {}).get('P582')
            if isinstance(v := c.get('mainsnak', {}).get('datavalue', {}).get('value'), str)}


def apply(registry, plans, cache):
    """Pure preflight + additive application; ambiguous/shared identities never write."""
    result = deepcopy(registry)
    stats = Counter()
    outcomes = {}
    proposed = {}
    owners = defaultdict(set)
    for slug, r in registry['artists'].items():
        for platform, item in r['links'].items():
            owners[link_key(platform, item['url'])].add(slug)
        if r.get('wikidata'):
            owners['qid', r['wikidata']].add(slug)
    # Precompute all candidate QID ownership before evaluating any additions.
    # Two distinct registry slugs sharing a candidate QID must both defer.
    candidate_owners = defaultdict(set)
    for slug, (anchors, _) in plans.items():
        entries = [cache['identifiers'].get(k+':'+v) for k,v in anchors.items()]
        if all(valid_cache(e, days=30 if e and e.get('qids') else 7) for e in entries):
            for q in set(q for e in entries for q in e['qids']):
                candidate_owners[q].add(slug)
    for slug, (anchors, a) in plans.items():
        r = registry['artists'][slug]
        keys = [k+':'+v for k, v in anchors.items()]
        entries = [cache['identifiers'].get(k) for k in keys]
        def reject(reason):
            outcomes[slug] = {'status': reason, 'anchors': anchors}
            stats[reason] += 1
        if not all(valid_cache(e, days=30 if e and e.get('qids') else 7) for e in entries):
            reject('lookup_pending'); continue
        all_qids = set(q for e in entries for q in e['qids'])
        if not all_qids:
            reject('no_qid'); continue
        if len(all_qids) != 1:
            reject('ambiguous_or_conflicting_qid'); continue
        qid = next(iter(all_qids))
        if candidate_owners[qid] != {slug}:
            reject('shared_qid_rejected'); continue
        if r.get('wikidata') and r['wikidata'] != qid:
            reject('prior_qid_conflict'); continue
        if owners['qid', qid] - {slug}:
            reject('prior_qid_owner_conflict'); continue
        stored = cache['entities'].get(qid)
        if not valid_cache(stored, days=30):
            reject('entity_pending'); continue
        e = stored['entity']
        if e.get('id') != qid or 'missing' in e:
            reject('entity_missing'); continue
        claims = {k: all_active_claim_values(e, prop) for k, (prop, _) in PROPS.items()}
        if any(claims[k] and claims[k] != {v} for k, v in anchors.items()):
            reject('conflicting_active_ids'); continue
        # Query was exact, but current entity data must independently confirm it.
        exact = [k for k, v in anchors.items() if claims[k] == {v}]
        if not exact or len(eligible_entities(a, [e], anchors)[1]) != 1:
            reject('name_or_backlink_mismatch'); continue
        # Block a Wikidata Apple ID that maps to a different known artist even if the
        # target already has a separately corroborated MBID.
        for platform, url in wikidata_links(e).items():
            if platform in r['links'] and link_key(platform, r['links'][platform]['url']) != link_key(platform, url):
                stats['existing_platform_conflict'] += 1
        links = {p: u for p, u in wikidata_links(e).items() if p not in r['links']}
        if not links:
            reject('no_new_unique_platform'); continue
        owners['qid', qid].add(slug)
        for p, u in links.items():
            owners[link_key(p, u)].add(slug)
        proposed[slug] = (qid, exact, links)
    for slug, (qid, exact, links) in proposed.items():
        anchors, _ = plans[slug]
        if owners['qid', qid] != {slug}:
            outcomes[slug] = {'status':'shared_qid_rejected','anchors': anchors,'qid': qid}
            stats['shared_qid_rejected'] += 1
            continue
        r = result['artists'][slug]
        additions = {}
        for p, u in links.items():
            if owners[link_key(p, u)] != {slug}:
                stats['shared_url_rejected'] += 1
                continue
            evidence = ['https://www.wikidata.org/wiki/'+qid] + [f'Exact independently corroborated {k} ID: {anchors[k]}' for k in exact]
            r['links'][p] = entry_link(u, 'Wikidata', evidence)
            additions[p] = u
            stats['added_'+p] += 1
        if not additions:
            outcomes[slug] = {'status':'all_proposed_urls_shared','qid':qid,'anchors':anchors}
            continue
        r['wikidata'] = qid
        outcomes[slug] = {'status':'additive_preview','qid':qid,'anchors':anchors,'links': additions}
        stats['artists_improved'] += 1
        stats['artists_newly_resolved'] += not bool(registry['artists'][slug]['links'])
    validate_registry(result)
    for slug, old in registry['artists'].items():
        new = result['artists'][slug]
        assert all(new['links'].get(p)==v for p,v in old['links'].items())
        assert old.get('anchors') == new.get('anchors') and old.get('musicbrainz') == new.get('musicbrainz')
    return result, dict(stats), outcomes


def main():
    p = argparse.ArgumentParser()
    for arg in ('registry','index','output'):
        p.add_argument('--'+arg, required=True,type=Path)
    p.add_argument('--cache',type=Path)
    p.add_argument('--max-ids',type=int,default=300)
    p.add_argument('--max-entities',type=int,default=300)
    p.add_argument('--cached-only',action='store_true')
    args=p.parse_args()
    registry=validate_registry(json.loads(args.registry.read_text()))
    index=json.loads(args.index.read_text())
    plans, selection=plan(registry,index)
    args.output.mkdir(parents=True,exist_ok=True)
    out_cache=args.output/'wikidata-exact-cache.json'
    cache=load_cache(args.cache or out_cache)
    for stored in cache['entities'].values():
        stored['entity'] = compact_entity(stored['entity'])
    lookup={} if args.cached_only else collect(plans,cache,out_cache,max_ids=args.max_ids,limit_qids=args.max_entities)
    result, stats, outcomes=apply(registry,plans,cache)
    stats={'registry_sha256':hashlib.sha256(args.registry.read_bytes()).hexdigest(),
           'index_sha256':hashlib.sha256(args.index.read_bytes()).hexdigest(), **selection, **lookup, **stats}
    for name,value in [('artist-links.json',result),('wikidata-exact-cache.json',cache),('wikidata-exact-stats.json',stats),('wikidata-exact-outcomes.json',outcomes)]:
        write_json(args.output/name,value)
    (args.output/'README.md').write_text(report(result))
    print(json.dumps(stats,indent=2),flush=True)


if __name__ == '__main__':
    main()
