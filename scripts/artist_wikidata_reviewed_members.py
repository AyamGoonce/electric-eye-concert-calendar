"""Preview artist links from an exact musical-group name and two reviewed memberships.

Official Wikidata Action API + SPARQL only. Group member names come exclusively from
reviewed Electric Eye artist-index relationships. A mere name hit cannot resolve an artist.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from scripts.artist_external_links import (PLATFORMS,QID,UA,Wikidata,entity_names,entry_link,normalized,report,validate_registry,wikidata_links)
    from scripts.artist_wikidata_crossrefs import link_key
    from scripts.artist_wikidata_exact_ids import TODAY,LANGS,ENDPOINT,compact_entity,valid_cache,write_json
except ModuleNotFoundError:
    from artist_external_links import (PLATFORMS,QID,UA,Wikidata,entity_names,entry_link,normalized,report,validate_registry,wikidata_links)
    from artist_wikidata_crossrefs import link_key
    from artist_wikidata_exact_ids import TODAY,LANGS,ENDPOINT,compact_entity,valid_cache,write_json

# Explicit classes only: musical group and rock band. No generic event/project class.
GROUP_CLASSES={'Q215380','Q5741069'}
REVIEWED='Reviewed Electric Eye artist relationship'


def entity_claim_ids(entity, prop):
    return {v['id'] for c in entity.get('claims',{}).get(prop,[]) if c.get('rank')!='deprecated'
            if isinstance(v:=c.get('mainsnak',{}).get('datavalue',{}).get('value'),dict)
            if QID.fullmatch(str(v.get('id','')))}


def select(registry,index):
    result={}
    for a in index['artists']:
        slug=a['slug']; r=registry['artists'].get(slug)
        names={normalized(n):n for n in a.get('members',[]) if isinstance(n,str) and normalized(n)}
        if (not r or r['links'] or r['name']!=a['canonicalName'] or a.get('hideFromArtistIndex') or
            not a.get('directSubjectArticleCount') or REVIEWED not in a.get('identityEvidence',[]) or len(names)<2):
            continue
        result[slug]=(a, list(names.values()))
    return result


def group_candidates(artist,entities):
    names={normalized(artist['canonicalName']), *map(normalized,artist.get('aliases',[]))}
    return [e for e in entities if QID.fullmatch(str(e.get('id',''))) and entity_names(e)&names
            and entity_claim_ids(e,'P31')&GROUP_CLASSES]


def query_membership(qids):
    qids=sorted(set(qids))
    if not qids or len(qids)>30 or any(not QID.fullmatch(q) for q in qids):raise ValueError('Unsafe group batch')
    query='''SELECT DISTINCT ?band ?member ?relation WHERE {
      VALUES ?band { %s }
      { ?band p:P527 ?s . ?s ps:P527 ?member . BIND("P527" AS ?relation) }
      UNION { ?member p:P463 ?s . ?s ps:P463 ?band . BIND("P463" AS ?relation) }
      FILTER NOT EXISTS { ?s wikibase:rank wikibase:DeprecatedRank }
      ?member wdt:P31 wd:Q5
    }''' % ' '.join('wd:'+q for q in qids)
    req=Request(ENDPOINT+'?'+urlencode({'query':query,'format':'json'}),headers={'User-Agent':UA,'Accept':'application/sparql-results+json'})
    with urlopen(req,timeout=60) as response:raw=response.read(2_000_001)
    if len(raw)>2_000_000:raise RuntimeError('Wikidata membership response too large')
    result={q:defaultdict(set) for q in qids}
    for row in json.loads(raw)['results']['bindings']:
        q=row.get('band',{}).get('value','').rsplit('/',1)[-1]; m=row.get('member',{}).get('value','').rsplit('/',1)[-1]; relation=row.get('relation',{}).get('value')
        if q not in result or not QID.fullmatch(m) or relation not in {'P527','P463'}:raise RuntimeError('Unexpected membership response')
        result[q][m].add(relation)
    return {q:{m:sorted(rels) for m,rels in mem.items()} for q,mem in result.items()}


def compact_group(e):
    data=compact_entity(e)
    data['claims']['P31']=[{'rank':c.get('rank'),'mainsnak':{'datavalue':c.get('mainsnak',{}).get('datavalue',{})}}
                         for c in e.get('claims',{}).get('P31',[])]
    return data


def collect(plans,cache,path,max_groups):
    stats=Counter(); client=Wikidata(); stop=False
    for slug,(artist,_) in sorted(plans.items()):
        old=cache['search'].get(slug)
        if valid_cache(old,days=30 if old and old.get('entities') else 7) and old.get('name')==artist['canonicalName']:
            continue
        if stats['queried_groups']>=max_groups:break
        try:
            entities=[compact_group(e) for e in group_candidates(artist,client.candidates(artist['canonicalName']))]
        except (OSError,ValueError,RuntimeError,KeyError) as exc:
            print('Wikidata search deferred:',type(exc).__name__,exc,flush=True);stats['provider_deferred']+=1;stop=True;break
        cache['search'][slug]={'name':artist['canonicalName'],'checkedOn':TODAY.isoformat(),'entities':entities}
        stats['queried_groups']+=1;write_json(path,cache)
    if stop:return dict(stats)
    qids=sorted({e['id'] for slug,(a,_) in plans.items() if valid_cache(cache['search'].get(slug),days=30)
                 and cache['search'][slug].get('name')==a['canonicalName'] for e in cache['search'][slug]['entities']})
    due=[q for q in qids if not valid_cache(cache['relations'].get(q),days=30)]
    for start in range(0,len(due),20):
        try:relations=query_membership(due[start:start+20])
        except (OSError,ValueError,RuntimeError,KeyError) as exc:
            print('Wikidata membership query deferred:',type(exc).__name__,exc,flush=True);stats['provider_deferred']+=1;stop=True;break
        for q,members in relations.items():cache['relations'][q]={'members':members,'checkedOn':TODAY.isoformat()}
        stats['queried_relations']+=len(relations);write_json(path,cache);time.sleep(1)
    if stop:return dict(stats)
    member_qids=sorted({m for q in qids if valid_cache(cache['relations'].get(q),days=30) for m in cache['relations'][q]['members']})
    due=[q for q in member_qids if not valid_cache(cache['member_entities'].get(q),days=30)]
    for start in range(0,len(due),25):
        batch=due[start:start+25]
        try:data=client.request(action='wbgetentities',ids='|'.join(batch),props='labels|aliases',languages=LANGS,languagefallback=1)
        except (OSError,ValueError,RuntimeError,KeyError) as exc:
            print('Wikidata member-label query deferred:',type(exc).__name__,exc,flush=True);stats['provider_deferred']+=1;break
        for q in batch:
            if e:=data.get('entities',{}).get(q):cache['member_entities'][q]={'entity':e,'checkedOn':TODAY.isoformat()}
        stats['queried_members']+=len(batch);write_json(path,cache)
    return dict(stats)


def verified_matches(names,relations,members):
    matched={}
    if not all(valid_cache(members.get(q),days=30) for q in relations):return None
    for name in names:
        matches=[q for q in relations if normalized(name) in entity_names(members[q]['entity'])]
        if len(matches)==1:matched[name]={'qid':matches[0],'relations':relations[matches[0]]}
    if len({v['qid'] for v in matched.values()})!=len(matched):return {}
    return matched


def apply(registry,plans,cache):
    result=deepcopy(registry);stats=Counter();outcomes={};proposed={};owners=defaultdict(set)
    for slug,r in registry['artists'].items():
        if r.get('wikidata'):owners['qid',r['wikidata']].add(slug)
        for p,l in r['links'].items():owners[link_key(p,l['url'])].add(slug)
    # Collect all eligible identities before evaluating ownership.
    candidates={}
    for slug,(artist,names) in plans.items():
        r=registry['artists'][slug]; row=cache['search'].get(slug)
        def reject(reason):
            stats[reason]+=1;outcomes[slug]={'status':reason}
        if not valid_cache(row,days=30 if row and row.get('entities') else 7) or row.get('name')!=artist['canonicalName']:
            reject('search_pending');continue
        hits=group_candidates(artist,row['entities']); matches=[];pending=False
        for e in hits:
            q=e['id']; rel=cache['relations'].get(q)
            if not valid_cache(rel,days=30):pending=True;continue
            matched=verified_matches(names,rel['members'],cache['member_entities'])
            if matched is None:pending=True
            elif len(matched)>=2:matches.append((e,matched))
        if pending:reject('membership_pending');continue
        if len(matches)!=1:reject('ambiguous_group' if len(matches)>1 else 'insufficient_reviewed_membership');continue
        e,matched=matches[0];qid=e['id']
        if r.get('wikidata') and r['wikidata']!=qid:reject('prior_qid_conflict');continue
        owners['qid',qid].add(slug)
        candidates[slug]=(e,matched)
        for p,u in wikidata_links(e).items():owners[link_key(p,u)].add(slug)
    for slug,(e,matched) in candidates.items():
        qid=e['id'];r=result['artists'][slug]
        if owners['qid',qid]!={slug}:
            stats['shared_qid_rejected']+=1;outcomes[slug]={'status':'shared_qid_rejected','qid':qid};continue
        links={}
        for p,u in wikidata_links(e).items():
            if owners[link_key(p,u)]!={slug}:
                stats['shared_url_rejected']+=1;continue
            ev=['https://www.wikidata.org/wiki/'+qid,REVIEWED]
            for n,v in matched.items():ev.append(f"{n}: https://www.wikidata.org/wiki/{v['qid']} (documented membership via {','.join(v['relations'])})")
            r['links'][p]=entry_link(u,'Wikidata',ev)
            links[p]=u;stats['added_'+p]+=1
        if links:
            r['wikidata']=qid;stats['artists_newly_resolved']+=1
            outcomes[slug]={'status':'additive_preview','qid':qid,'members':matched,'links':links}
        else:
            stats['verified_group_without_unique_links']+=1
            outcomes[slug]={'status':'verified_group_without_unique_links','qid':qid,'members':matched}
    validate_registry(result)
    assert all(all(result['artists'][s]['links'].get(p)==v for p,v in r['links'].items()) for s,r in registry['artists'].items())
    return result,dict(stats),outcomes


def main():
    p=argparse.ArgumentParser()
    for f in ('registry','index','output'):p.add_argument('--'+f,type=Path,required=True)
    p.add_argument('--cache',type=Path);p.add_argument('--max-groups',type=int,default=20);p.add_argument('--cached-only',action='store_true')
    args=p.parse_args();r=validate_registry(json.loads(args.registry.read_text()));idx=json.loads(args.index.read_text());plans=select(r,idx)
    args.output.mkdir(parents=True,exist_ok=True);path=args.output/'wikidata-members-cache.json';source=args.cache or path
    cache=json.loads(source.read_text()) if source.exists() else {'schemaVersion':1,'search':{},'relations':{},'member_entities':{}}
    if cache.get('schemaVersion')!=1:raise ValueError('Unexpected membership cache schema')
    lookup={} if args.cached_only else collect(plans,cache,path,args.max_groups)
    result,stats,outcomes=apply(r,plans,cache)
    stats={'registry_sha256':hashlib.sha256(args.registry.read_bytes()).hexdigest(),'index_sha256':hashlib.sha256(args.index.read_bytes()).hexdigest(),'eligible_artists':len(plans),**lookup,**stats}
    for name,value in [('artist-links.json',result),('wikidata-members-cache.json',cache),('wikidata-members-stats.json',stats),('wikidata-members-outcomes.json',outcomes)]:write_json(args.output/name,value)
    (args.output/'README.md').write_text(report(result));print(json.dumps(stats,indent=2))


if __name__=='__main__':main()
