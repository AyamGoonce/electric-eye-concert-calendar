"""Conservative, incremental missing-profile enrichment with a durable audit.

The input registry is already published by the independent artist-link job.
Never infer identity solely from a name and never modify a pre-existing link.
Only exact independently corroborated Wikidata identifiers/official websites
and the already cached, typed MusicBrainz audit may be used. No MB service calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from scripts import artist_wikidata_exact_ids as exact
from scripts import artist_wikidata_site_crossrefs as site
from scripts.artist_external_links import PLATFORMS, report, validate_registry
from scripts.artist_musicbrainz_core import audit_candidates, enrich
from scripts.artist_wikidata_crossrefs import link_key

SNAPSHOT = '20261230-002619'


def signature(record):
    return {'name': record['name'], 'anchors': record.get('anchors', {}),
            'independent_ids': exact.anchors_for(record)}


def structural_audit(registry):
    owners = defaultdict(set)
    counts = Counter()
    unresolved, partial, conflicts = [], [], []
    for slug, record in registry['artists'].items():
        links = record['links']
        for p, item in links.items():
            counts[p] += 1
            owners[link_key(p, item['url'])].add(slug)
        for k, v in signature(record)['independent_ids'].items():
            owners['identity', k, v].add(slug)
        if q := record.get('wikidata'):
            owners['qid', q].add(slug)
        if not links:
            unresolved.append({'slug': slug, 'name': record['name']})
        elif len(links) < len(PLATFORMS):
            partial.append({'slug': slug, 'name': record['name'],
                            'missing': [p for p in PLATFORMS if p not in links]})
        if record.get('conflicts') or record.get('musicbrainzConflicts') or record.get('musicbrainzConflict'):
            conflicts.append({'slug': slug, 'name': record['name'],
                              'wikidata': record.get('conflicts', []),
                              'musicbrainz': record.get('musicbrainzConflicts', []),
                              'musicbrainzIdentity': bool(record.get('musicbrainzConflict'))})
    shared = [{'key': list(k), 'owners': sorted(v)} for k, v in owners.items() if len(v) > 1]
    return {'artists': len(registry['artists']), 'linked': len(registry['artists']) - len(unresolved),
            'complete': len(registry['artists']) - len(unresolved) - len(partial),
            'links': sum(counts.values()), 'platforms': dict(counts),
            'unresolved': unresolved, 'partial': partial, 'shared': shared, 'conflicts': conflicts}


def preserve(base, candidate, allowed_sources):
    """Fail closed if *any* identity or existing URL changes or new URL is shared."""
    validate_registry(base)
    validate_registry(candidate)
    old, new = base['artists'], candidate['artists']
    if old.keys() != new.keys():
        raise ValueError('Artist inventory changed')
    owners = defaultdict(set)
    for slug, record in new.items():
        for p, v in record['links'].items():
            owners[link_key(p, v['url'])].add(slug)
        if aid := record.get('anchors', {}).get('apple'):
            owners['appleMusic', aid].add(slug)
        if q := record.get('wikidata'):
            owners['qid', q].add(slug)
        if mb := record.get('musicbrainz'):
            owners['mbid', mb].add(slug)
    for slug, before in old.items():
        after = new[slug]
        if before['name'] != after['name'] or before.get('anchors') != after.get('anchors'):
            raise ValueError('Identity name or independent anchor changed: ' + slug)
        for key in ('wikidata', 'musicbrainz'):
            if before.get(key) and before[key] != after.get(key):
                raise ValueError('Existing identity changed: ' + slug)
        for p, v in before['links'].items():
            if after['links'].get(p) != v:
                raise ValueError('Existing profile changed: ' + slug + '/' + p)
        for p, v in after['links'].items():
            if p not in before['links']:
                if p == 'appleMusic' and before.get('anchors', {}).get('apple') not in (None, link_key(p, v['url'])[-1]):
                    raise ValueError('Added Apple profile conflicts with independent ID: ' + slug)
                if v['source'] not in allowed_sources or owners[link_key(p, v['url'])] != {slug}:
                    raise ValueError('Unapproved source or shared added profile: ' + slug + '/' + p)
        for key, prefix in [('wikidata', 'qid'), ('musicbrainz', 'mbid')]:
            if after.get(key) and not before.get(key) and owners[prefix, after[key]] != {slug}:
                raise ValueError('Shared new identity: ' + slug)
    return candidate


def typed_incremental(registry, index, state, candidates):
    """Replay typed audit only for fresh independent anchors, not rejected old candidates.

    First execution seeds the fingerprints. New or newly anchored records are
    eligible on subsequent runs. Missing audit leaves the queue pending.
    This audit is an older bounded artist inventory, not the complete archive.
    """
    now = {slug: signature(r) for slug, r in registry['artists'].items()}
    old = state.get('typed_signatures')
    if old is None:
        return deepcopy(registry), now, {'seeded': len(now)}
    pending = {slug for slug, sig in now.items() if sig != old.get(slug) and sig['anchors']}
    if candidates is None:
        return deepcopy(registry), old, {'audit_unavailable': len(pending)}
    # Run the existing typed resolver with the full registry (global Apple IDs).
    full = enrich(deepcopy(registry), index, candidates, SNAPSHOT)
    result = deepcopy(registry)
    owners = defaultdict(set)
    for slug, rec in full['artists'].items():
        for p, item in rec['links'].items():
            owners[link_key(p, item['url'])].add(slug)
        if mb := rec.get('musicbrainz'):
            owners['mbid', mb].add(slug)
    stats = Counter(eligible=len(pending))
    next_state = deepcopy(now)
    for slug in pending:
        before, rec = registry['artists'][slug], full['artists'][slug]
        mbid = rec.get('musicbrainz')
        if not mbid or owners['mbid', mbid] != {slug}:
            continue
        if before.get('musicbrainz') and before['musicbrainz'] != mbid:
            continue
        additions = {p: v for p, v in rec['links'].items() if p not in before['links']
                     and owners[link_key(p, v['url'])] == {slug}
                     and v['source'] == 'MusicBrainz CC0 core snapshot'}
        if additions:
            result['artists'][slug]['links'].update(additions)
            result['artists'][slug]['musicbrainz'] = mbid
            stats['artists_improved'] += 1
            stats['links_added'] += len(additions)
            # Preview may not publish. Keep this identity pending until the next
            # live registry actually contains its verified additions.
            if slug in old:
                next_state[slug] = old[slug]
            else:
                next_state.pop(slug, None)
    return preserve(registry, result, {'MusicBrainz CC0 core snapshot'}), next_state, dict(stats)


def run(base, index, cache_dir, output, *, max_ids=60, max_sites=24, cached_only=False, audit=None):
    base = validate_registry(base)
    cache_dir.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    exact_path = cache_dir / 'exact.json'
    site_path = cache_dir / 'site.json'
    state_path = cache_dir / 'state.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    ids_cache = exact.load_cache(exact_path)
    plans, selection = exact.plan(base, index)
    looked = {} if cached_only else exact.collect(plans, ids_cache, exact_path, max_ids=max_ids, limit_qids=max_ids)
    first, first_stats, first_outcomes = exact.apply(base, plans, ids_cache)
    preserve(base, first, {'Wikidata'})
    exact.write_json(exact_path, ids_cache)

    sites_cache = json.loads(site_path.read_text()) if site_path.exists() else {'schemaVersion': 1, 'sites': {}, 'entities': {}}
    if sites_cache.get('schemaVersion') != 1:
        raise ValueError('Unexpected P856 cache version')
    for q, e in ids_cache['entities'].items():
        if exact.valid_cache(e, days=30) and not exact.valid_cache(sites_cache['entities'].get(q), days=30):
            sites_cache['entities'][q] = e
    # select() also checks URL ownership and independent reviewed website provenance.
    # An empty previous inventory permits initial coverage then TTL cache governs retries.
    site_plans = site.select(first, index, {'artists': {}}, include_id_anchors=True)
    site_lookup = {} if cached_only else site.collect(site_plans, sites_cache, site_path, max_sites)
    second, site_stats, site_outcomes = site.apply(first, site_plans, sites_cache)
    preserve(first, second, {'Wikidata'})
    exact.write_json(site_path, sites_cache)
    candidates = audit_candidates(audit) if audit and audit.is_file() else None
    final, signatures, typed_stats = typed_incremental(second, index, state, candidates)
    # A cached audit could only add links; check the whole merged result again.
    preserve(base, final, {'Wikidata', 'MusicBrainz CC0 core snapshot'})
    exact.write_json(state_path, {'typed_signatures': signatures})
    added = []
    for slug, row in final['artists'].items():
        for p, v in row['links'].items():
            if p not in base['artists'][slug]['links']:
                added.append({'slug': slug, 'name': row['name'], 'platform': p, **v})
    before, after = structural_audit(base), structural_audit(final)
    stats = {'before': {k: before[k] for k in ('artists', 'linked', 'complete', 'links', 'platforms')},
             'after': {k: after[k] for k in ('artists', 'linked', 'complete', 'links', 'platforms')},
             'added_links': len(added), 'existing_links_changed': 0,
             'exact': {**selection, **looked, **first_stats},
             'site': {'eligible': len(site_plans), **site_lookup, **site_stats},
             'typed': typed_stats, 'shared_existing': len(before['shared']),
             'conflicts_existing': len(before['conflicts'])}
    for filename, value in [('artist-links.json', final), ('stats.json', stats), ('additions.json', added),
                            ('quality-audit.json', after), ('exact-outcomes.json', first_outcomes),
                            ('site-outcomes.json', site_outcomes)]:
        exact.write_json(output / filename, value)
    (output / 'README.md').write_text(report(final))
    print(json.dumps(stats, indent=2), flush=True)
    return final, stats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('registry', 'index', 'cache-dir', 'output'):
        p.add_argument('--' + key, type=Path, required=True)
    p.add_argument('--typed-audit', type=Path)
    p.add_argument('--max-ids', type=int, default=60)
    p.add_argument('--max-sites', type=int, default=24)
    p.add_argument('--cached-only', action='store_true')
    a = p.parse_args()
    if not 0 <= a.max_ids <= 120 or not 0 <= a.max_sites <= 48:
        p.error('Lookup budget out of range')
    run(json.loads(a.registry.read_text()), json.loads(a.index.read_text()), a.cache_dir, a.output,
        max_ids=a.max_ids, max_sites=a.max_sites, cached_only=a.cached_only, audit=a.typed_audit)
    (a.output / 'registry.sha256').write_text(hashlib.sha256(a.registry.read_bytes()).hexdigest() + '\n')


if __name__ == '__main__':
    main()
