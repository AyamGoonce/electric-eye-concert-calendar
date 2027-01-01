"""Candidate-only exact Discogs master/artist identity and Apple catalogue resolver.

Inputs are a checksum-pinned CC0 master dump, current authenticated compact
Electric Eye content index, original-editorial repertoire candidates, and an
explicitly reviewed album evidence file. The raw dump and raw provider payloads
are never retained by this module; only bounded compact provenance is emitted.
No MusicBrainz or Discogs APIs, no name-only or song-only publication path.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import argparse,gzip,json,re,time,xml.etree.ElementTree as ET
try:
    from .artist_external_links import normalized,safe_url
except ImportError:
    from artist_external_links import normalized,safe_url

MAX_DUMP_BYTES=2_000_000_000
ID=re.compile(r'[1-9][0-9]{0,19}\Z')
SHA=re.compile(r'[0-9a-f]{64}\Z')
UA='ElectricEyeArtistLinks/1.0 (metadata verification)'

def title_key(x):return normalized(x).replace('’',"'").replace('‘',"'")
def name_key(x):return title_key(re.sub(r'\s+\((?:[2-9]|[1-9][0-9]+)\)$','',x or ''))
def compatible_apple(n,names):
    n=title_key(n)
    return n in names or bool(n and any(n.removeprefix('the ')==x.removeprefix('the ') for x in names))
def names_for(a):return {title_key(n) for n in [a['canonicalName'],*a.get('aliases',[]),*a.get('alternateSpellings',[])] if n}
def compatible(n,names):
    n=name_key(n)
    return n in names or bool(n and any(n.removeprefix('the ')==x.removeprefix('the ') for x in names))

def verify_digest(path,expected):
    if not SHA.fullmatch(str(expected)) or Path(path).stat().st_size>MAX_DUMP_BYTES:raise ValueError('Invalid source checksum or size')
    h=sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    if h.hexdigest()!=expected:raise ValueError('Source checksum mismatch')
    return expected

def load_index(path,digest):
    verify_digest(path,digest); raw=Path(path).read_text()
    if raw.startswith('window.'):
        prefix='window.ElectricEyeContentIndex=Object.freeze('
        if not raw.startswith(prefix):raise ValueError('Invalid compact index wrapper')
        data,used=json.JSONDecoder().raw_decode(raw[len(prefix):]);tail=raw[len(prefix)+used:].strip()
        if tail not in (');',");\ndocument.dispatchEvent(new CustomEvent('ee:content-index-ready'));"):raise ValueError('Unexpected index wrapper suffix')
    else:data=json.loads(raw)
    if not isinstance(data.get('artists'),dict) or not isinstance(data.get('articles'),list):raise ValueError('Invalid compact index')
    return data

def direct_article(index,slug,name,pid,url,title):
    """Current direct subject, exact index article ID/URL/title and canonical label."""
    node=index['artists'].get(slug,{})
    a=node.get('identity',{})
    if a.get('canonicalName')!=name or a.get('hideFromArtistIndex') or a.get('directSubjectArticleCount',0)<1:return None
    names=names_for(a)
    for i in node.get('da',[]):
        if isinstance(i,bool) or not isinstance(i,int) or not 0<=i<len(index['articles']):raise ValueError('Invalid direct-article index')
        article=index['articles'][i]
        if str(article.get('pi'))!=str(pid):continue
        if article.get('u')!=url or normalized(article.get('t'))!=normalized(title):return None
        if article.get('a')!=[slug] or not (names & {title_key(x) for x in article.get('l',[])}):return None
        return a
    return None

def candidate_inventory(index,repertoire):
    """Inventory all exact candidate titles for diagnostics, NOT identity proof.

    Reviewed explicit album evidence is required later, even if an upstream
    heuristic labels a title as albumMention. Includes weak title candidates
    only to detect potentially conflicting identities (never auto-publish).
    """
    targets=defaultdict(list);stats=Counter()
    for row in repertoire:
        slug,name=row.get('slug'),row.get('name')
        a=direct_article(index,slug,name,row.get('postId'),row.get('articleUrl'),row.get('articleTitle'))
        if not a:stats['stale_or_not_direct']+=1;continue
        titles=list(row.get('candidates') or [])
        if row.get('albumHeadline'):titles.append({'title':row['albumHeadline'],'albumHeadline':True})
        names=names_for(a)
        for item in titles:
            t=title_key(item.get('title'))
            if len(t)<3 or t in names or len(t)>300:stats['generic_or_eponymous']+=1;continue
            for n in names:
                proof={'slug':slug,'name':name,'postId':str(row['postId']),'articleUrl':row['articleUrl'],'articleTitle':row['articleTitle'],'candidateTitle':item['title'],'candidateAlbumHeadline':bool(item.get('albumHeadline')),'candidateAlbumMention':bool(item.get('albumMention')),'candidateSongMention':bool(item.get('songMention')),'strictName':n}
                targets[(n.removeprefix('the '),t)].append(proof)
    return targets,dict(stats)

def scan_masters(path,expected_sha,index,repertoire):
    """Streaming, checksum-pinned sole-artist master lookup; no raw prose kept."""
    verify_digest(path,expected_sha); targets,stats=candidate_inventory(index,repertoire); title_keys={x[1] for x in targets}
    matches=[];seen=set();count=0
    with gzip.open(path,'rb') as f:
        parser=ET.iterparse(f,events=('start','end'));_,root=next(parser)
        if root.tag!='masters':raise ValueError('Unexpected master dump root')
        for event,el in parser:
            if event!='end' or el.tag!='master':continue
            count+=1; mid=el.get('id'); title=el.findtext('title'); tk=title_key(title)
            if tk in title_keys and ID.fullmatch(str(mid)) and el.findtext('data_quality')!='Needs Major Changes':
                artists=el.findall('artists/artist');rawyear=el.findtext('year') or ''
                if len(artists)==1 and re.fullmatch(r'[12][0-9]{3}',rawyear):
                    artist=artists[0];did=artist.findtext('id');name=artist.findtext('name');year=int(rawyear);nk=name_key(name)
                    if ID.fullmatch(str(did)):
                        for proof in targets.get((nk.removeprefix('the '),tk),[]):
                            m=re.search(r'/([12][0-9]{3})/',proof['articleUrl'])
                            if not m or year>int(m[1])+1:continue
                            k=(proof['slug'],proof['postId'],mid,tk)
                            if k in seen:continue
                            seen.add(k);matches.append(dict(proof,masterId=mid,discogsArtistId=did,discogsName=name,title=title,year=year))
            root.clear()
    stats.update(masters_scanned=count,candidate_rows=len(matches),candidate_artists=len({x['slug'] for x in matches}))
    return matches,stats

def validate_reviewed(masters,index,reviewed,*,dataset_sha,source_url):
    """Explicit album-only reviewed manifest must reference exact current candidate rows.
    Caller, not the parser, is responsible for reading authored prose to verify
    that each title is actually the artist's album/release (not a song or cover).
    """
    if not SHA.fullmatch(str(dataset_sha)) or not isinstance(source_url,str) or not source_url.startswith('https://data.discogs.com/'):raise ValueError('Unpinned source')
    by={(r['slug'],str(r['postId']),str(r['masterId']),title_key(r['title']),r['year']):r for r in masters}
    possibilities=defaultdict(set)
    for r in masters:possibilities[r['slug']].add(str(r['discogsArtistId']))
    jobs=defaultdict(list);rejected=[]
    for r in reviewed:
        slug=r.get('slug');k=(slug,str(r.get('postId')),str(r.get('masterId')),title_key(r.get('title')),r.get('year'))
        # Never accept heuristics as reviewed authorization; explicit typed evidence
        # is required and contains a concise review of the original article.
        if r.get('reviewedAuthoredAlbum') is not True or not isinstance(r.get('reviewedContext'),str) or not r['reviewedContext'].strip() or k not in by:
            rejected.append({'slug':slug,'reason':'missing reviewed authored-album evidence'});continue
        hit=by[k]
        if possibilities[slug]!={str(hit['discogsArtistId'])}:
            rejected.append({'slug':slug,'reason':'conflicting master artist IDs'});continue
        artist=direct_article(index,slug,hit['name'],hit['postId'],hit['articleUrl'],hit['articleTitle'])
        if not artist or title_key(hit['title']) in names_for(artist) or not compatible(hit['discogsName'],names_for(artist)):
            rejected.append({'slug':slug,'reason':'identity/title no longer eligible'});continue
        jobs[slug].append(dict(hit,reviewedContext=r['reviewedContext']))
    result=[]
    for slug,rows in sorted(jobs.items()):
        first=rows[0]; artist=index['artists'][slug]['identity']
        result.append({'slug':slug,'name':first['name'],'aliases':sorted(names_for(artist)-{title_key(first['name'])}),'discogsArtistId':str(first['discogsArtistId']),'evidence':rows,'dataset_sha256':dataset_sha,'source_url':source_url})
    return result,rejected

def matching_album_metadata(rows,job,artist_id=None):
    names={title_key(job['name']),*map(title_key,job.get('aliases',[]))};titles={title_key(x['title']) for x in job['evidence']}
    return [dict(artistId=r['artistId'],artistName=r['artistName'],collectionId=r['collectionId'],collectionName=r['collectionName']) for r in rows
        if isinstance(r,dict) and r.get('wrapperType')=='collection' and r.get('collectionType')=='Album'
        and compatible_apple(r.get('artistName'),names) and title_key(r.get('collectionName')) in titles
        and isinstance(r.get('artistId'),int) and not isinstance(r['artistId'],bool) and r['artistId']>0
        and isinstance(r.get('collectionId'),int) and not isinstance(r['collectionId'],bool) and r['collectionId']>0
        and (artist_id is None or str(r['artistId'])==artist_id)]

def artist_wrapper(rows,job,artist_id):
    names={title_key(job['name']),*map(title_key,job.get('aliases',[]))}
    return any(isinstance(r,dict) and r.get('wrapperType')=='artist' and str(r.get('artistId'))==artist_id and compatible_apple(r.get('artistName'),names) for r in rows)

class BudgetExhausted(Exception):pass
class ProviderStopped(Exception):pass
class AppleClient:
    """Strictly serial bounded metadata calls; stop on HTTP/access or malformed responses."""
    def __init__(self,max_requests=40,fetch=None,pause=time.sleep,clock=time.monotonic):
        if isinstance(max_requests,bool) or not isinstance(max_requests,int) or not 2<=max_requests<=100:raise ValueError('Invalid request budget')
        self.max=max_requests;self.count=0;self.last=None;self.fetch=fetch or self.network;self.pause=pause;self.clock=clock
    @staticmethod
    def network(url):
        request=Request(url,headers={'User-Agent':UA,'Accept':'application/json'})
        with urlopen(request,timeout=20) as res:
            raw=res.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError('Apple response too large')
            return json.loads(raw)
    def query(self,endpoint,**params):
        if endpoint not in {'search','lookup'}:raise ValueError('Invalid endpoint')
        if self.count>=self.max:raise BudgetExhausted()
        if self.last is not None:self.pause(max(0,3.2-(self.clock()-self.last)))
        self.last=self.clock();self.count+=1;url='https://itunes.apple.com/'+endpoint+'?'+urlencode(params)
        try:
            data=self.fetch(url);rows=data.get('results')
            if not isinstance(rows,list):raise ValueError('Malformed metadata')
        except Exception as exc:raise ProviderStopped(type(exc).__name__+(':'+str(exc.code) if isinstance(exc,HTTPError) else '')) from exc
        return url,rows

def resolve_apple(job,client,typed_apple_ids=()):
    """Return only exact stable artist wrapper + album title (no fuzzy or name-only)."""
    ids={str(i) for i in typed_apple_ids}
    if len(ids)>1 or any(not ID.fullmatch(i) for i in ids):return {'status':'conflicting_provider_ids'}
    queries=[];first=job['evidence'][0]['title'];term=job['name']+' '+first
    if ids:
        aid=next(iter(ids));u,rows=client.query('lookup',id=aid,entity='album',country='fr',limit=200);queries.append(u)
        if not artist_wrapper(rows,job,aid):return {'status':'artist_wrapper_unverified','queries':queries}
        albums=matching_album_metadata(rows,job,aid)
        if not albums:
            u,rows=client.query('search',term=term,entity='album',country='fr',limit=25);queries.append(u);albums=matching_album_metadata(rows,job,aid)
    else:
        u,rows=client.query('search',term=term,entity='album',country='fr',limit=25);queries.append(u);albums=matching_album_metadata(rows,job)
        found={str(a['artistId']) for a in albums}
        if len(found)!=1:return {'status':'no_unique_exact_apple_album_id','queries':queries}
        aid=next(iter(found));u,rows=client.query('lookup',id=aid,entity='musicArtist',country='fr');queries.append(u)
        if not artist_wrapper(rows,job,aid):return {'status':'artist_wrapper_unverified','queries':queries}
    if not albums:return {'status':'exact_album_unverified','queries':queries}
    return {'status':'verified','artist_id':aid,'artist_wrapper_verified':True,'albums':albums,'queries':queries}

def fingerprint(job,typed):
    # Ignore transient candidate-only fields and row ordering. The durable
    # identity and actual reviewed article/master evidence are the cache key.
    evidence=sorted({(str(x.get('postId','')),x.get('articleUrl',''),x.get('articleTitle',''),str(x.get('masterId','')),title_key(x.get('title')),str(x.get('year','')),x.get('reviewedContext','')) for x in job['evidence']})
    stable=[job.get('slug'),job.get('name'),sorted(job.get('aliases',[])),str(job.get('discogsArtistId','')),job.get('dataset_sha256'),job.get('source_url'),evidence,sorted(map(str,typed))]
    return sha256(json.dumps(stable,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def run_apple_jobs(jobs,registry,typed_ids,cache,*,client,now=None):
    """Cache exact positive/negative outcomes and persistent provider backoff.
    Cache is input-digest-bound, and current registry owners are rechecked on
    every run. Results are preview-only, compact evidence; no registry writes.
    """
    now=now or datetime.now(timezone.utc);out=json.loads(json.dumps(cache or {'schema_version':1,'entries':{},'backoff_until':None}));entries=out.get('entries')
    if out.get('schema_version')!=1 or not isinstance(entries,dict):raise ValueError('Invalid cache')
    rows=registry['artists'];owners=defaultdict(set);proposals=[];stats=Counter();contested=set()
    for slug,r in rows.items():
        link=r.get('links',{}).get('appleMusic',{}).get('url')
        if link and safe_url('appleMusic',link):owners[link.rstrip('/').rsplit('/',1)[-1]].add(slug)
    if out.get('backoff_until') and datetime.fromisoformat(out['backoff_until'])>now:return [],out,{'status':'provider_backoff'}
    for job in sorted(jobs,key=lambda j:(bool(rows.get(j['slug'],{}).get('links')),j['slug'])):
        slug=job['slug'];record=rows.get(slug)
        if not record or record.get('name')!=job['name'] or 'appleMusic' in record.get('links',{}):continue
        typed=typed_ids.get(slug,[]); anchor=str(record.get('anchors',{}).get('apple') or '')
        if anchor and (not ID.fullmatch(anchor) or typed and set(map(str,typed))!={anchor}):stats['conflicting_registry_anchor']+=1;continue
        if anchor:typed=[anchor]
        fp=fingerprint(job,typed);old=entries.get(slug,{})
        try:
            valid=old.get('fingerprint')==fp and datetime.fromisoformat(old.get('expires_at',''))>now
        except (ValueError,TypeError):valid=False
        try:
            if not valid and client.max-client.count<2:raise BudgetExhausted()
            result=old['result'] if valid else resolve_apple(job,client,typed)
            if valid:stats['cache_hits']+=1
            else:
                entries[slug]={'fingerprint':fp,'checked_at':now.isoformat(),'expires_at':(now+timedelta(days=120 if result.get('status')=='verified' else 30)).isoformat(),'result':result}
        except BudgetExhausted:stats['budget_exhausted']+=1;break
        except ProviderStopped as exc:out['backoff_until']=(now+timedelta(hours=1)).isoformat();stats['provider_error']+=1;break
        if result.get('status')!='verified':stats[result.get('status','invalid')]+=1;continue
        aid=str(result.get('artist_id',''));albums=result.get('albums') or []
        # Validate compact cached values again; never trust a malformed cache.
        as_rows=[dict(a,wrapperType='collection',collectionType='Album') for a in albums if isinstance(a,dict)]
        if not ID.fullmatch(aid) or result.get('artist_wrapper_verified') is not True or (typed and set(map(str,typed))!={aid}) or not matching_album_metadata(as_rows,job,aid):stats['conflict_or_invalid_cache']+=1;continue
        if owners[aid]-{slug}:contested.add(aid);stats['shared_apple_id']+=1;continue
        proof=['https://www.discogs.com/artist/'+job['discogsArtistId'],job['source_url'],'Discogs master dump SHA-256 '+job['dataset_sha256']]
        for e in job['evidence']:proof.extend([e['articleUrl'],'https://www.discogs.com/master/'+str(e['masterId']),e['reviewedContext']])
        proof.extend(result.get('queries',[]))
        for a in albums:proof.extend(['https://music.apple.com/fr/album/'+str(a['collectionId']),f"Exact Apple album and stable artist metadata: {a['collectionName']} / {aid}"])
        # Multiple proposed owners are detected even when both were unresolved.
        owners[aid].add(slug)
        proposals.append({'slug':slug,'name':job['name'],'platform':'appleMusic','url':'https://music.apple.com/artist/'+aid,'evidence':list(dict.fromkeys(proof)),'source':'Discogs CC0 exact reviewed authored master identity + Apple public catalogue metadata'})
    conflicts={aid for aid,slugs in owners.items() if len(slugs)>1}|contested
    proposals=[p for p in proposals if p['url'].rsplit('/',1)[-1] not in conflicts]
    stats['requests']=client.count;stats['proposals']=len(proposals)
    return proposals,out,dict(stats)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('scan');s.add_argument('--archive',type=Path,required=True);s.add_argument('--sha256',required=True);s.add_argument('--index',type=Path,required=True);s.add_argument('--index-sha256',required=True);s.add_argument('--repertoire',type=Path,required=True);s.add_argument('--output',type=Path,required=True)
    v=sub.add_parser('validate');v.add_argument('--matches',type=Path,required=True);v.add_argument('--reviewed',type=Path,required=True);v.add_argument('--index',type=Path,required=True);v.add_argument('--index-sha256',required=True);v.add_argument('--sha256',required=True);v.add_argument('--source-url',required=True);v.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('apple');a.add_argument('--jobs',type=Path,required=True);a.add_argument('--registry',type=Path,required=True);a.add_argument('--typed-ids',type=Path,required=True);a.add_argument('--cache',type=Path,required=True);a.add_argument('--budget',type=int,default=40);a.add_argument('--output',type=Path,required=True)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    if args.command=='scan':
        matches,stats=scan_masters(args.archive,args.sha256,load_index(args.index,args.index_sha256),json.loads(args.repertoire.read_text()));(args.output/'master-candidates.json').write_text(json.dumps(matches,ensure_ascii=False,indent=2));(args.output/'stats.json').write_text(json.dumps(stats,indent=2));print(json.dumps(stats))
    elif args.command=='validate':
        jobs,rejected=validate_reviewed(json.loads(args.matches.read_text()),load_index(args.index,args.index_sha256),json.loads(args.reviewed.read_text()),dataset_sha=args.sha256,source_url=args.source_url);(args.output/'jobs.json').write_text(json.dumps(jobs,ensure_ascii=False,indent=2));(args.output/'rejected.json').write_text(json.dumps(rejected,indent=2));print(json.dumps({'jobs':len(jobs),'rejected':len(rejected)}))
    else:
        proposals,cache,stats=run_apple_jobs(json.loads(args.jobs.read_text()),json.loads(args.registry.read_text()),json.loads(args.typed_ids.read_text()),json.loads(args.cache.read_text()) if args.cache.exists() else {},client=AppleClient(max_requests=args.budget));tmp=args.cache.with_suffix(args.cache.suffix+'.tmp');tmp.write_text(json.dumps(cache,ensure_ascii=False,indent=2));tmp.replace(args.cache);(args.output/'proposals.json').write_text(json.dumps(proposals,ensure_ascii=False,indent=2));print(json.dumps(stats))
