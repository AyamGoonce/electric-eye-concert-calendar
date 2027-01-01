"""Preview artist links from an exact, direct Electric Eye album review and Wikidata performer.

No name-only search, no MusicBrainz service calls, and no collaboration inheritance.
Public Wikidata API only. Cache exact search outcomes for bounded future refreshes.
"""
from __future__ import annotations
import argparse,hashlib,json,re
from collections import Counter,defaultdict
from copy import deepcopy
from pathlib import Path
try:
 from scripts.artist_external_links import Wikidata,entity_names,normalized,editorial_direct_articles,entry_link,validate_registry,wikidata_links,report,QID
 from scripts.artist_wikidata_reviewed_members import entity_claim_ids,GROUP_CLASSES,compact_group
 from scripts.artist_wikidata_exact_ids import TODAY,LANGS,valid_cache,write_json
 from scripts.artist_wikidata_crossrefs import link_key
except ModuleNotFoundError:
 from artist_external_links import Wikidata,entity_names,normalized,editorial_direct_articles,entry_link,validate_registry,wikidata_links,report,QID
 from artist_wikidata_reviewed_members import entity_claim_ids,GROUP_CLASSES,compact_group
 from artist_wikidata_exact_ids import TODAY,LANGS,valid_cache,write_json
 from artist_wikidata_crossrefs import link_key

RELEASE_CLASSES={'Q482994','Q169930','Q10590726'} # album, EP, live album
ARTIST_CLASSES=GROUP_CLASSES|{'Q5'}


def inventory(registry,authored):
 owners=defaultdict(set)
 for slug,r in registry['artists'].items():owners[normalized(r['name'])].add(slug)
 rows=[]
 for slug,r in registry['artists'].items():
  if r['links'] or r.get('anchors') or r.get('wikidata') or r.get('musicbrainz'):continue
  name,posts=authored.get(slug,('',{}));key=normalized(name)
  if name!=r['name'] or not key or owners[key]!={slug}:continue
  for pid,p in posts.items():
   if p.get('y')!='album_review':continue
   m=re.fullmatch(r'Album Review\s*:\s*(.+?)\s+[-–—]\s+(.+)',p.get('t',''),re.I)
   if not m:continue
   creator,title=[x.strip() for x in m.groups()]
   if normalized(creator)!=key or normalized(title)==key or not normalized(title):continue
   if len(normalized(title))<8 and normalized(title) not in {normalized(l) for l in p.get('l',[])}:continue
   rows.append({'slug':slug,'name':name,'title':title,'article':p['u'],'pid':str(pid)})
 return rows


def key(row):return json.dumps([row[k] for k in ('slug','name','title','article','pid')],ensure_ascii=False)


def release_hits(row,entities):
 return [e for e in entities if QID.fullmatch(str(e.get('id',''))) and entity_claim_ids(e,'P31')&RELEASE_CLASSES
         and normalized(row['title']) in entity_names(e) and len(entity_claim_ids(e,'P175'))==1]


def compact_release(e):
 compact={k:e[k] for k in ('id','labels','aliases') if k in e}
 compact['claims']={p:[{'rank':c.get('rank'),'mainsnak':{'datavalue':c.get('mainsnak',{}).get('datavalue',{})}} for c in e.get('claims',{}).get(p,[])] for p in ('P31','P175')}
 return compact


def collect(rows,cache,out,max_searches):
 w=Wikidata();stats=Counter();stop=False
 for row in rows:
  old=cache['search'].get(key(row))
  if valid_cache(old,days=30 if old and old.get('entities') else 7):continue
  if stats['queried_releases']>=max_searches:break
  try:
   matches=[compact_release(e) for e in release_hits(row,w.candidates(row['title']))]
  except (RuntimeError,OSError,ValueError,KeyError) as e:
   print('Wikidata release search deferred:',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;stop=True;break
  cache['search'][key(row)]={'checkedOn':TODAY.isoformat(),'entities':matches};stats['queried_releases']+=1;write_json(out,cache)
 if stop:return dict(stats)
 ids=sorted({q for row in rows if valid_cache(cache['search'].get(key(row)),days=30) for e in cache['search'][key(row)]['entities'] for q in entity_claim_ids(e,'P175')})
 due=[q for q in ids if not valid_cache(cache['artists'].get(q),days=30)]
 for start in range(0,len(due),25):
  batch=due[start:start+25]
  try:data=w.request(action='wbgetentities',ids='|'.join(batch),props='labels|aliases|claims|sitelinks',languages=LANGS,languagefallback=1)
  except (RuntimeError,OSError,ValueError,KeyError) as e:
   print('Wikidata performer lookup deferred:',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;break
  for q in batch:
   if e:=data.get('entities',{}).get(q):cache['artists'][q]={'checkedOn':TODAY.isoformat(),'entity':compact_group(e)}
  stats['queried_performers']+=len(batch);write_json(out,cache)
 return dict(stats)


def apply(registry,rows,cache):
 result=deepcopy(registry);stats=Counter();outcomes={};proposed={};owners=defaultdict(set);grouped=defaultdict(list)
 for row in rows:grouped[row['slug']].append(row)
 for slug,r in registry['artists'].items():
  for p,l in r['links'].items():owners[link_key(p,l['url'])].add(slug)
  if q:=r.get('wikidata'):owners['qid',q].add(slug)
 for slug,artist_rows in grouped.items():
  matches=[];pending=False
  for row in artist_rows:
   cached=cache['search'].get(key(row))
   if not valid_cache(cached,days=30 if cached and cached.get('entities') else 7):pending=True;continue
   for e in release_hits(row,cached['entities']):
    q=next(iter(entity_claim_ids(e,'P175')));stored=cache['artists'].get(q)
    if not valid_cache(stored,days=30):pending=True;continue
    a=stored['entity']
    if a.get('id')==q and entity_claim_ids(a,'P31')&ARTIST_CLASSES and normalized(row['name']) in entity_names(a):matches.append((row,e,a))
  if pending:stats['lookup_pending']+=1;outcomes[slug]={'status':'lookup_pending'};continue
  if not matches:stats['no_exact_album_artist_pair']+=1;outcomes[slug]={'status':'no_exact_album_artist_pair'};continue
  # Different editions may be separate QIDs, but require one sole artist identity.
  qids={a['id'] for _,_,a in matches}
  if len(qids)!=1:stats['ambiguous_or_conflicting_artist']+=1;outcomes[slug]={'status':'ambiguous_or_conflicting_artist'};continue
  q=next(iter(qids));owners['qid',q].add(slug)
  artist=matches[0][2];proposed[slug]=(artist,matches)
  for p,u in wikidata_links(artist).items():owners[link_key(p,u)].add(slug)
 for slug,(artist,matches) in proposed.items():
  q=artist['id'];r=result['artists'][slug]
  if owners['qid',q]!={slug}:stats['shared_qid_rejected']+=1;outcomes[slug]={'status':'shared_qid_rejected'};continue
  links={};ev=['https://www.wikidata.org/wiki/'+q]
  for row,release,_ in matches:ev.extend([row['article'],'https://www.wikidata.org/wiki/'+release['id']+' (exact album/EP label or alias; sole P175 performer)'])
  for p,u in wikidata_links(artist).items():
   if owners[link_key(p,u)]!={slug}:stats['shared_url_rejected']+=1;continue
   r['links'][p]=entry_link(u,'Wikidata',ev);links[p]=u;stats['added_'+p]+=1
  if not links:stats['matched_artist_without_unique_links']+=1;outcomes[slug]={'status':'matched_artist_without_unique_links','qid':q};continue
  r['wikidata']=q;stats['artists_newly_resolved']+=1
  outcomes[slug]={'status':'additive_preview','qid':q,'releases':[{'qid':e['id'],'article':row['article'],'title':row['title']} for row,e,_ in matches],'links':links}
 return validate_registry(result),dict(stats),outcomes


def main():
 p=argparse.ArgumentParser()
 for arg in ('registry','proof','output'):p.add_argument('--'+arg,type=Path,required=True)
 p.add_argument('--cache',type=Path);p.add_argument('--max-searches',type=int,default=30);p.add_argument('--cached-only',action='store_true');args=p.parse_args()
 r=validate_registry(json.loads(args.registry.read_text()));authored=editorial_direct_articles(args.proof);rows=inventory(r,authored)
 args.output.mkdir(parents=True,exist_ok=True);path=args.output/'wikidata-release-cache.json';source=args.cache or path
 cache=json.loads(source.read_text()) if source.exists() else {'schemaVersion':1,'search':{},'artists':{}}
 if cache.get('schemaVersion')!=1:raise ValueError('Unexpected release cache schema')
 lookup={} if args.cached_only else collect(rows,cache,path,args.max_searches)
 result,stats,outcomes=apply(r,rows,cache)
 stats={'registry_sha256':hashlib.sha256(args.registry.read_bytes()).hexdigest(),'eligible_artists':len({row['slug'] for row in rows}),'exact_review_rows':len(rows),**lookup,**stats}
 for name,value in [('artist-links.json',result),('wikidata-release-cache.json',cache),('wikidata-release-stats.json',stats),('wikidata-release-outcomes.json',outcomes)]:write_json(args.output/name,value)
 print(json.dumps(stats,indent=2));(args.output/'README.md').write_text(report(result))

if __name__=='__main__':main()
