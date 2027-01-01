"""Preview exact independently verified official website → Wikidata artist links.

No name-only matches. Lookup URL identity only, allowing HTTP/HTTPS, www and trailing
slash variants of same host/path; never cross-domain or broad path matching.
"""
from __future__ import annotations
import argparse,hashlib,json,re,time
from collections import Counter,defaultdict
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit,urlencode
from urllib.request import Request,urlopen
try:
 from scripts.artist_external_links import QID,UA,Wikidata,safe_url,entity_names,normalized,entry_link,validate_registry,wikidata_links,report
 from scripts.artist_wikidata_exact_ids import TODAY,LANGS,ENDPOINT,PROPS,anchors_for,all_active_claim_values,compact_entity,valid_cache,write_json
 from scripts.artist_wikidata_crossrefs import link_key
except ModuleNotFoundError:
 from artist_external_links import QID,UA,Wikidata,safe_url,entity_names,normalized,entry_link,validate_registry,wikidata_links,report
 from artist_wikidata_exact_ids import TODAY,LANGS,ENDPOINT,PROPS,anchors_for,all_active_claim_values,compact_entity,valid_cache,write_json
 from artist_wikidata_crossrefs import link_key


def site_key(url):
 if not isinstance(url,str):return None
 try:
  u=urlsplit(url)
  if u.scheme not in {'http','https'} or u.username or u.password or u.port or u.query or u.fragment:return None
  https=urlunsplit(('https',u.netloc,u.path,'',''))
  if not safe_url('website',https) or not re.fullmatch(r"(?:/[A-Za-z0-9._~%/@!$&'()*+,;=:-]*)?",u.path):return None
  return (u.hostname.removeprefix('www.'),u.path.rstrip('/'))
 except ValueError:return None


def key_string(k):return k[0]+k[1]


def variants(url):
 k=site_key(url)
 if not k:return []
 host,path=k
 return sorted({urlunsplit((scheme,h,p,'','')) for scheme in ('http','https') for h in (host,'www.'+host) for p in (path,path+'/')})


def select(registry,index,previous,*,include_id_anchors=False):
 artists={a['slug']:a for a in index['artists'] if not a.get('hideFromArtistIndex')}; owners=defaultdict(set);out={}
 for slug,r in registry['artists'].items():
  if k:=site_key(r['links'].get('website',{}).get('url')):owners[k].add(slug)
 for slug,r in registry['artists'].items():
  if len(r['links'])==5 or (anchors_for(r) and not include_id_anchors):continue
  a=artists.get(slug);site=r.get('anchors',{}).get('website');link=r['links'].get('website',{});k=site_key(site)
  if (not a or a['canonicalName']!=r['name'] or not k or owners[k]!={slug} or site!=link.get('url')
   or link.get('confidence')!='verified' or link.get('source') not in {'Editorial review','Electric Eye reviewed website'}
   or previous['artists'].get(slug,{}).get('anchors',{}).get('website')==site):continue
  out[slug]=(site,a,anchors_for(r))
 return out


def query_sites(urls):
 urls=sorted(set(urls));groups={}
 for url in urls:
  k=site_key(url)
  if not k:raise ValueError('Unsafe input')
  for v in variants(url):groups[v]=key_string(k)
 if not groups or len(groups)>160:raise ValueError('Unsafe batch')
 query='''SELECT DISTINCT ?site ?item WHERE { VALUES ?site { %s }
  ?item p:P856 ?s . ?s ps:P856 ?site .
  FILTER NOT EXISTS {?s wikibase:rank wikibase:DeprecatedRank}
  FILTER NOT EXISTS {?s pq:P582 ?end} }''' % ' '.join('<'+v+'>' for v in groups)
 req=Request(ENDPOINT+'?'+urlencode({'query':query,'format':'json'}),headers={'User-Agent':UA,'Accept':'application/sparql-results+json'})
 with urlopen(req,timeout=60) as f:raw=f.read(2_000_001)
 if len(raw)>2_000_000:raise RuntimeError('Response too large')
 out={key_string(site_key(u)):set() for u in urls}
 for row in json.loads(raw)['results']['bindings']:
  u=row.get('site',{}).get('value');q=row.get('item',{}).get('value','').rsplit('/',1)[-1]
  if u not in groups or not QID.fullmatch(q):raise RuntimeError('Unexpected P856 result')
  out[groups[u]].add(q)
 return {k:sorted(v) for k,v in out.items()}


def collect(plans,cache,path,max_sites=150):
 stats=Counter();sites=sorted({u for u,_,_ in plans.values()});due=[u for u in sites if not valid_cache(cache['sites'].get(key_string(site_key(u))),days=30 if cache['sites'].get(key_string(site_key(u)),{}).get('qids') else 7)][:max_sites]
 for start in range(0,len(due),12):
  try:vals=query_sites(due[start:start+12])
  except (RuntimeError,ValueError,OSError,KeyError) as e:print('P856 lookup deferred',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;return dict(stats)
  for key,qids in vals.items():cache['sites'][key]={'checkedOn':TODAY.isoformat(),'qids':qids}
  stats['queried_sites']+=len(vals);write_json(path,cache);print('P856 checked sites',stats['queried_sites'],flush=True);time.sleep(1)
 qids=sorted({q for u in sites if valid_cache(cache['sites'].get(key_string(site_key(u))),days=30) for q in cache['sites'][key_string(site_key(u))]['qids']})
 due=[q for q in qids if not valid_cache(cache['entities'].get(q),days=30)];w=Wikidata()
 for start in range(0,len(due),25):
  batch=due[start:start+25]
  try:data=w.request(action='wbgetentities',ids='|'.join(batch),props='labels|aliases|claims',languages=LANGS,languagefallback=1)
  except (RuntimeError,ValueError,OSError,KeyError) as e:print('P856 entity lookup deferred',type(e).__name__,e,flush=True);stats['provider_deferred']+=1;break
  for q in batch:
   if e:=data.get('entities',{}).get(q):cache['entities'][q]={'checkedOn':TODAY.isoformat(),'entity':compact_entity(e)}
  stats['queried_entities']+=len(batch);write_json(path,cache)
 return dict(stats)


def apply(registry,plans,cache):
 result=deepcopy(registry);stats=Counter();outcomes={};proposed={};owners=defaultdict(set)
 for slug,r in registry['artists'].items():
  if q:=r.get('wikidata'):owners['qid',q].add(slug)
  for p,l in r['links'].items():owners[link_key(p,l['url'])].add(slug)
 candidate_owners=defaultdict(set)
 for slug,(site,_,_) in plans.items():
  entry=cache['sites'].get(key_string(site_key(site)))
  if valid_cache(entry,days=30 if entry and entry.get('qids') else 7):
   for q in entry['qids']:candidate_owners[q].add(slug)
 for slug,(site,a,anchors) in plans.items():
  r=registry['artists'][slug];entry=cache['sites'].get(key_string(site_key(site)))
  def reject(reason):stats[reason]+=1;outcomes[slug]={'status':reason,'site':site}
  if not valid_cache(entry,days=30 if entry and entry.get('qids') else 7):reject('lookup_pending');continue
  qids=entry['qids']
  if len(qids)!=1:reject('no_qid' if not qids else 'ambiguous_qid');continue
  q=qids[0]
  if candidate_owners[q]!={slug} or owners['qid',q]-{slug}:reject('shared_qid');continue
  if r.get('wikidata') and r['wikidata']!=q:reject('prior_qid_conflict');continue
  stored=cache['entities'].get(q)
  if not valid_cache(stored,days=30):reject('entity_pending');continue
  e=stored['entity'];claims=all_active_claim_values(e,'P856');keys={site_key(v) for v in claims}
  if e.get('id')!=q or keys!={site_key(site)}:reject('competing_or_missing_site_claim');continue
  names={normalized(a['canonicalName']),*map(normalized,a.get('aliases',[]))}
  if not names&entity_names(e):reject('name_mismatch');continue
  if any((ids:=all_active_claim_values(e,PROPS[k][0])) and ids!={v} for k,v in anchors.items()):reject('existing_id_conflict');continue
  links={p:u for p,u in wikidata_links(e).items() if p not in r['links']}
  if not links:reject('no_new_unique_platform');continue
  owners['qid',q].add(slug)
  for p,u in links.items():owners[link_key(p,u)].add(slug)
  proposed[slug]=(q,site,links)
 for slug,(q,site,ls) in proposed.items():
  if owners['qid',q]!={slug}:stats['shared_qid']+=1;outcomes[slug]={'status':'shared_qid','qid':q};continue
  links={};r=result['artists'][slug]
  for p,u in ls.items():
   if owners[link_key(p,u)]!={slug}:stats['shared_url_rejected']+=1;continue
   r['links'][p]=entry_link(u,'Wikidata',['https://www.wikidata.org/wiki/'+q,'Exact independently verified official website P856: '+site]+r['links']['website']['evidence']);links[p]=u;stats['added_'+p]+=1
  if links:r['wikidata']=q;stats['artists_improved']+=1;outcomes[slug]={'status':'additive_preview','qid':q,'site':site,'links':links}
  else:stats['all_links_shared']+=1;outcomes[slug]={'status':'all_links_shared','qid':q}
 return validate_registry(result),dict(stats),outcomes


def main():
 p=argparse.ArgumentParser()
 for f in ('registry','index','previous','output'):p.add_argument('--'+f,type=Path,required=True)
 p.add_argument('--cache',type=Path);p.add_argument('--entity-cache',type=Path);p.add_argument('--max-sites',type=int,default=150);p.add_argument('--cached-only',action='store_true');p.add_argument('--include-id-anchors',action='store_true');args=p.parse_args()
 r=validate_registry(json.loads(args.registry.read_text()));idx=json.loads(args.index.read_text());previous=validate_registry(json.loads(args.previous.read_text()));plans=select(r,idx,previous,include_id_anchors=args.include_id_anchors);args.output.mkdir(parents=True,exist_ok=True);path=args.output/'wikidata-site-cache.json';source=args.cache or path
 c=json.loads(source.read_text()) if source.exists() else {'schemaVersion':1,'sites':{},'entities':{}}
 if c.get('schemaVersion')!=1:raise ValueError('Unexpected cache')
 if args.entity_cache:
  for q,e in json.loads(args.entity_cache.read_text())['entities'].items():
   if q not in c['entities'] and valid_cache(e,days=30):c['entities'][q]=e
 lookup={} if args.cached_only else collect(plans,c,path,args.max_sites)
 result,stats,outcomes=apply(r,plans,c);stats={'registry_sha256':hashlib.sha256(args.registry.read_bytes()).hexdigest(),'eligible_artists':len(plans),**lookup,**stats}
 for name,value in [('artist-links.json',result),('wikidata-site-cache.json',c),('wikidata-site-stats.json',stats),('wikidata-site-outcomes.json',outcomes)]:write_json(args.output/name,value)
 print(json.dumps(stats,indent=2));(args.output/'README.md').write_text(report(result))

if __name__=='__main__':main()
