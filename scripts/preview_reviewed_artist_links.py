"""Preview additive reviewed artist links without overwriting existing identities.

This is intentionally not an identity resolver: input candidates must already be
independently reviewed. It checks registry ownership and compatibility with the
existing artist_external_link_overrides.json format, then emits a draft override
file and a projected registry. No external requests or publication occur.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .artist_external_links import PLATFORMS, safe_url, entry_link, validate_registry
except ImportError:
    from artist_external_links import PLATFORMS, safe_url, entry_link, validate_registry


def ownership_key(platform, url):
    u = urlsplit(url)
    path = u.path.rstrip('/')
    if platform == 'appleMusic':
        return platform, path.rsplit('/', 1)[-1]
    if platform in {'facebook', 'instagram'} or path.startswith('/@'):
        path = path.casefold()
    return platform, (u.hostname or '').removeprefix('www.'), path


def preview(registry, index, overrides, proposals):
    validate_registry(registry)
    prior = registry['artists']
    index_names = {a['slug']: a['canonicalName'] for a in index['artists'] if not a.get('hideFromArtistIndex')}
    new_overrides = copy.deepcopy(overrides)
    candidate = copy.deepcopy(registry)
    owners, claims = defaultdict(set), defaultdict(set)
    for slug, record in prior.items():
        for p, link in record.get('links', {}).items():
            owners[ownership_key(p, link['url'])].add(slug)
    for slug, record in overrides.get('artists', {}).items():
        for p, link in record.get('links', {}).items():
            if safe_url(p, link.get('url')):
                owners[ownership_key(p, link['url'])].add(slug)
    for item in proposals:
        p, url, slug = item.get('platform'), item.get('url'), item.get('slug')
        if p in PLATFORMS and safe_url(p, url):
            claims[ownership_key(p, url)].add(slug)
    stats, accepted, rejected = Counter(), [], []
    proposed_slots = defaultdict(set)
    for item in proposals:
        p, url, slug = item.get('platform'), item.get('url'), item.get('slug')
        if p in PLATFORMS and safe_url(p, url):
            proposed_slots[(slug, p)].add(ownership_key(p, url))
    def reject(item, reason):
        rejected.append({'proposal': item, 'reason': reason}); stats[reason] += 1
    for item in proposals:
        p, url, slug = item.get('platform'), item.get('url'), item.get('slug')
        name, evidence = item.get('name'), item.get('evidence')
        if not slug or slug not in prior or index_names.get(slug) != name or prior[slug]['name'] != name:
            reject(item,'identity_not_current'); continue
        if p not in PLATFORMS or not safe_url(p,url):
            reject(item,'unsupported_or_invalid_url'); continue
        if not isinstance(evidence, list) or not item.get('source') or not all(isinstance(v,str) and v.strip() for v in evidence) or len({v for v in evidence if v.startswith('https://')}) < 2:
            reject(item,'insufficient_reviewed_evidence'); continue
        key = ownership_key(p,url)
        if len(proposed_slots[(slug,p)]) != 1:
            reject(item,'multiple_proposed_identities'); continue
        if any(other != slug for other in owners[key] | claims[key]):
            reject(item,'shared_or_conflicting_owner'); continue
        current = candidate['artists'][slug]['links'].get(p)
        manual = new_overrides.get('artists',{}).get(slug,{}).get('links',{}).get(p)
        if current or manual:
            existing = (current or manual)['url']
            reject(item,'already_present' if ownership_key(p,existing)==key else 'would_overwrite_existing_link'); continue
        if p == 'appleMusic':
            anchor = prior[slug].get('anchors',{}).get('apple')
            if anchor and anchor != key[-1]:
                reject(item,'conflicting_apple_anchor'); continue
        slot = new_overrides.setdefault('artists',{}).setdefault(slug,{'name':name,'links':{}})
        if slot['name'] != name:
            reject(item,'override_name_conflict'); continue
        slot['links'][p]={'url':url,'evidence':evidence}
        candidate['artists'][slug]['links'][p]=entry_link(url,'Editorial review',evidence,manual=True)
        accepted.append(item); stats['accepted']+=1
        owners[key].add(slug)
    validate_registry(candidate)
    # No previously published link may be dropped or changed in this preview.
    for slug, rec in prior.items():
        if any(candidate['artists'][slug]['links'].get(p)!=v for p,v in rec.get('links',{}).items()):
            raise ValueError(f'non-additive candidate: {slug}')
    return {'registry':candidate,'overrides':new_overrides,'accepted':accepted,'rejected':rejected,'stats':dict(stats)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('registry','index','overrides','proposals','output'):
        parser.add_argument('--'+arg,type=Path,required=True)
    args=parser.parse_args()
    read=lambda p: json.loads(p.read_text())
    result=preview(read(args.registry),read(args.index),read(args.overrides),read(args.proposals))
    args.output.mkdir(parents=True,exist_ok=True)
    for name,value in result.items():
        (args.output/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result['stats'],sort_keys=True))


if __name__=='__main__':
    main()
