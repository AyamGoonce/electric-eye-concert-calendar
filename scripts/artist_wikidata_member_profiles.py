"""Preview own-profile artist links via reviewed membership in independently anchored bands.

Band IDs must corroborate current independent Apple or typed snapshot IDs. The member
must have one exact named human identity documented as P527/P463 of that band. Do not
inherit band URLs. No MusicBrainz service calls, social login, or name-only search.
"""
from __future__ import annotations
import argparse,hashlib,json
from collections import Counter,defaultdict
from copy import deepcopy
from pathlib import Path
try:
 from scripts.artist_external_links import Wikidata,QID,entity_names,normalized,entry_link,validate_registry,wikidata_links,report
 from scripts.artist_wikidata_reviewed_members import REVIEWED,entity_claim_ids,compact_group,query_membership,GROUP_CLASSES
 from scripts.artist_wikidata_exact_ids import TODAY,LANGS,PROPS,anchors_for,all_active_claim_values,valid_cache,write_json
 from scripts.artist_wikidata_crossrefs import link_key
except ModuleNotFoundError:
 from artist_external_links import Wikidata,QID,entity_names,normalized,entry_link,validate_registry,wikidata_links,report
 from artist_wikidata_reviewed_members import REVIEWED,entity_claim_ids,compact_group,query_membership,GROUP_CLASSES
 from artist_wikidata_exact_ids import TODAY,LANGS,PROPS,anchors_for,all_active_claim_values,valid_cache,write_json
 from artist_wikidata_crossrefs import link_key


def select(registry,index):
 artists=registry['artists'];by_name=defaultdict(set);qid_owners=defaultdict(set)
 for slug,r in artists.items():
  by_name[normalized(r['name'])].add(slug)
  if q:=r.get('wikidata'):qid_owners[q].add(slug)
 plans=defaultdict(list)
 for a in index['artists']:
  band=a['slug'];r=artists.get(band,{});q=r.get('wikidata');anchors=anchors_for(r)
  if (not q or not QID.fullmatch(q) or qid_owners[q]!={band} or not anchors or r.get('name')!=a['canonicalName']
      or REVIEWED not in a.get('identityEvidence',[]) or a.get('hideFromArtistIndex')):continue
  for name in set(a.get('members',[])+a.get('formerMembers',[])):
   if not isinstance(name,str):continue
   candidates=by_name[normalized(name)]
   if len(candidates)!=1:continue
   slug=next(iter(candidates));person=artists[slug]
   if slug==band or person['links'] or person.get('anchors') or person.get('wikidata') or person.get('musicbrainz'):continue
   plans[slug].append({'band':band,'band_name':r['name'],'qid':q,'member':name,'anchors':anchors})
 return dict(plans)


def verified_band(row,e):
 if (e.get('id')!=row['qid'] or normalized(row['band_name']) not in entity_names(e)
     or not entity_claim_ids(e,'P31')&GROUP_CLASSES):return False
 claims={k:all_active_claim_values(e,p) for k,(p,_) in PROPS.items()}
 if any(claims[k] and claims[k]!={v} for k,v in row['anchors'].items()):return False
 return any(claims[k]=={v} for k,v in row['anchors'].items())


def match_person(registry,plans,cache):
 matched={};outcomes={};stats=Counter()
 for slug,rows in plans.items():
  options=[];pending=False;ambiguous=False
  for row in rows:
   q=row['qid'];band=cache['bands'].get(q)
   if not valid_cache(band,days=30):pending=True;continue
   if not verified_band(row,band['entity']):stats['band_backlink_conflict']+=1;continue
   relations=cache['relations'].get(q)
   if not valid_cache(relations,days=30):pending=True;continue
   members=relations['members']
   if not all(valid_cache(cache['member_labels'].get(m),days=30) for m in members):pending=True;continue
   ids=[m for m in members if normalized(row['member']) in entity_names(cache['member_labels'][m]['entity'])]
   if len(ids)>1:ambiguous=True
   elif len(ids)==1:options.append({**row,'person_qid':ids[0],'relations':members[ids[0]]})
  if pending:status='membership_lookup_pending'
  elif ambiguous or len({o['person_qid'] for o in options})>1:status='ambiguous_member_identity'
  elif not options:status='no_unique_membership'
  else:matched[slug]=options;continue
  outcomes[slug]={'status':status};stats[status]+=1
 return matched,outcomes,stats


def collect(registry,plans,cache,path,max_bands):
 client=Wikidata();stats=Counter()
 all_bands=sorted({row['qid'] for rows in plans.values() for row in rows})
 due=[q for q in all_bands if not valid_cache(cache['bands'].get(q),days=30)][:max_bands]
 def fetch(ids,dest,props,compact):
  for start in range(0,len(ids),25):
   batch=ids[start:start+25]
   try:data=client.request(action='wbgetentities',ids='|'.join(batch),props=props,languages=LANGS,languagefallback=1)
   except (RuntimeError,ValueError,OSError,KeyError) as e:
    print('Wikidata member profile lookup deferred:',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;return False
   for q in batch:
    if e:=data.get('entities',{}).get(q):cache[dest][q]={'checkedOn':TODAY.isoformat(),'entity':compact(e)}
   stats['queried_'+dest]+=len(batch);write_json(path,cache)
  return True
 if not fetch(due,'bands','labels|aliases|claims',compact_group):return dict(stats)
 valid={row['qid'] for rows in plans.values() for row in rows if valid_cache(cache['bands'].get(row['qid']),days=30) and verified_band(row,cache['bands'][row['qid']]['entity'])}
 due=sorted(q for q in valid if not valid_cache(cache['relations'].get(q),days=30))
 for start in range(0,len(due),15):
  try:data=query_membership(due[start:start+15])
  except (RuntimeError,ValueError,OSError,KeyError) as e:
   print('Wikidata relationship lookup deferred:',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;return dict(stats)
  for q,members in data.items():cache['relations'][q]={'checkedOn':TODAY.isoformat(),'members':members}
  stats['queried_relations']+=len(data);write_json(path,cache)
 labels=sorted({m for q in valid if valid_cache(cache['relations'].get(q),days=30) for m in cache['relations'][q]['members']})
 if not fetch([m for m in labels if not valid_cache(cache['member_labels'].get(m),days=30)],'member_labels','labels|aliases',lambda e:e):return dict(stats)
 matches,_,_=match_person(registry,plans,cache);due=sorted({o['person_qid'] for ms in matches.values() for o in ms if not valid_cache(cache['people'].get(o['person_qid']),days=30)})
 fetch(due,'people','labels|aliases|claims',compact_group);return dict(stats)


def apply(registry,plans,cache):
 result=deepcopy(registry);matched,outcomes,stats=match_person(registry,plans,cache);owners=defaultdict(set);proposed={}
 for slug,r in registry['artists'].items():
  if q:=r.get('wikidata'):owners['qid',q].add(slug)
  for p,l in r['links'].items():owners[link_key(p,l['url'])].add(slug)
 # Never allow a band's own URL on a member even if not yet published for the band.
 for q,band in cache['bands'].items():
  if valid_cache(band,days=30):
   for p,u in wikidata_links(band['entity']).items():owners[link_key(p,u)].add('band:'+q)
 for slug,options in matched.items():
  q=options[0]['person_qid'];stored=cache['people'].get(q)
  if not valid_cache(stored,days=30):stats['person_lookup_pending']+=1;outcomes[slug]={'status':'person_lookup_pending','qid':q};continue
  person=stored['entity']
  if person.get('id')!=q or 'Q5' not in entity_claim_ids(person,'P31') or normalized(registry['artists'][slug]['name']) not in entity_names(person):
   stats['person_entity_mismatch']+=1;outcomes[slug]={'status':'person_entity_mismatch','qid':q};continue
  owners['qid',q].add(slug);proposed[slug]=(person,options)
  for p,u in wikidata_links(person).items():owners[link_key(p,u)].add(slug)
 for slug,(person,options) in proposed.items():
  q=person['id'];r=result['artists'][slug]
  if owners['qid',q]!={slug}:stats['shared_qid_rejected']+=1;outcomes[slug]={'status':'shared_qid_rejected','qid':q};continue
  links={};ev=['https://www.wikidata.org/wiki/'+q,REVIEWED]
  for o in options:
   ev.append(f"{o['band_name']}: https://www.wikidata.org/wiki/{o['qid']} (documented membership via {','.join(o['relations'])})")
   for k,v in o['anchors'].items():
    if all_active_claim_values(cache['bands'][o['qid']]['entity'],PROPS[k][0])!={v}:continue
    url='https://music.apple.com/artist/'+v if k=='apple' else 'https://musicbrainz.org/artist/'+v+' (existing verified snapshot identity; no service lookup)'
    ev.append('Independent band anchor: '+url)
  for p,u in wikidata_links(person).items():
   if owners[link_key(p,u)]!={slug}:stats['band_or_shared_url_rejected']+=1;continue
   r['links'][p]=entry_link(u,'Wikidata',ev);links[p]=u;stats['added_'+p]+=1
  if links:r['wikidata']=q;stats['artists_newly_resolved']+=1;outcomes[slug]={'status':'additive_preview','qid':q,'memberships':options,'links':links}
  else:stats['verified_member_without_own_unique_links']+=1;outcomes[slug]={'status':'verified_member_without_own_unique_links','qid':q,'memberships':options}
 return validate_registry(result),dict(stats),outcomes


def main():
 p=argparse.ArgumentParser()
 for arg in ('registry','index','output'):p.add_argument('--'+arg,type=Path,required=True)
 p.add_argument('--cache',type=Path);p.add_argument('--max-bands',type=int,default=20);p.add_argument('--cached-only',action='store_true');args=p.parse_args()
 r=validate_registry(json.loads(args.registry.read_text()));idx=json.loads(args.index.read_text());plans=select(r,idx);args.output.mkdir(parents=True,exist_ok=True);path=args.output/'wikidata-member-profiles-cache.json';source=args.cache or path
 cache=json.loads(source.read_text()) if source.exists() else {'schemaVersion':1,'bands':{},'relations':{},'member_labels':{},'people':{}}
 if cache.get('schemaVersion')!=1:raise ValueError('Unexpected cache schema')
 lookup={} if args.cached_only else collect(r,plans,cache,path,args.max_bands)
 result,stats,outcomes=apply(r,plans,cache)
 stats={'registry_sha256':hashlib.sha256(args.registry.read_bytes()).hexdigest(),'index_sha256':hashlib.sha256(args.index.read_bytes()).hexdigest(),'eligible_artists':len(plans),**lookup,**stats}
 for name,value in [('artist-links.json',result),('wikidata-member-profiles-cache.json',cache),('wikidata-member-profiles-stats.json',stats),('wikidata-member-profiles-outcomes.json',outcomes)]:write_json(args.output/name,value)
 print(json.dumps(stats,indent=2));(args.output/'README.md').write_text(report(result))

if __name__=='__main__':main()
