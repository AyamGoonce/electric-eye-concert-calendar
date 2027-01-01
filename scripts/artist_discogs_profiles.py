"""Read-only CC0 Discogs artist dump profile candidates.

Input: checksum-verified compact selected dump rows, authenticated live Electric Eye
index and its registry, existing typed MusicBrainz core audit. No provider requests.
Do not treat candidate links as verified unless ownership is independently supported.
"""
from collections import defaultdict, Counter
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import argparse,json,re,unicodedata
try:
    from .artist_external_links import safe_url, normalized, validate_registry, entry_link, PLATFORMS, DIGITS, MBID, QID
except ImportError:
    from artist_external_links import safe_url, normalized, validate_registry, entry_link, PLATFORMS, DIGITS, MBID, QID

SOURCE = 'Discogs CC0 artist dump; corroborated identity and profile ownership'
DUMP = 'https://data.discogs.com/?download=data/2026/discogs_20261201_artists.xml.gz'
SHA = 'b03b1b463f8117ea124e760330c5db79be51531ce86a990f4b51e24e80e02acf'
RELATION_GUID = '04a5b104-a4c2-4bac-99a1-7b837c37d9e4'
BLOCKED = {'discogs.com','allmusic.com','last.fm','soundcloud.com','songkick.com','songkick.com','bandcamp.com','rateyourmusic.com','genius.com','tidal.com','deezer.com','qobuz.com','imdb.com','myspace.com','twitter.com','x.com','threads.net','tiktok.com','archive.org','wikipedia.org','wikidata.org','musicbrainz.org','viaf.org','worldcat.org','d-nb.info','id.loc.gov','spotify.com','amazon.com','facebook.com','instagram.com','youtube.com','youtu.be','apple.com','linktr.ee','google.com','pinterest.com','vimeo.com','flickr.com','reddit.com','reverbnation.com','residentadvisor.net','ra.co','beatport.com','mixcloud.com','dailymotion.com','traxsource.com','juno.co.uk','juno.com','juno.co.uk','blogspot.com','wordpress.com','tumblr.com'}

def artist_name(name):
    return normalized(re.sub(r'\s+\((?:[2-9]|[1-9][0-9]+)\)$','',name or ''))

def profile(raw):
    """Normalize only plain profile URLs. A generic website is not necessarily official."""
    if not isinstance(raw,str) or len(raw)>400:return None
    try:
        u=urlsplit(raw.strip())
        if u.scheme not in {'http','https'} or u.username or u.password or u.port or u.query or u.fragment:return None
        host=u.hostname or '';path=u.path.rstrip('/')
        if host in {'itunes.apple.com','music.apple.com'}:
            m=re.fullmatch(r'/(?:[a-z]{2}/)?artist/(?:[^/]+/)?(?:id)?([1-9][0-9]{0,19})',path)
            if m:return 'appleMusic','https://music.apple.com/artist/'+m[1]
            return None
        if host in {'facebook.com','www.facebook.com','instagram.com','www.instagram.com','youtube.com','www.youtube.com'}:
            platform='facebook' if 'facebook.com' in host else 'instagram' if 'instagram.com' in host else 'youtube'
            if platform in {'facebook','instagram'}:path=path.lower()
            elif path.startswith('/@'):path=path.lower()
            value='https://www.'+platform+'.com'+path
            if safe_url(platform,value):return platform,value
            return None
        if host in {'wikidata.org','www.wikidata.org'}:
            qid=path.rsplit('/',1)[-1]
            if path.startswith('/wiki/') and QID.fullmatch(qid):return 'wikidata',qid
            return None
        if any(host==x or host.endswith('.'+x) for x in BLOCKED):return None
        clean=urlunsplit(('https',host,path,'',''))
        if safe_url('website',clean):return 'website',clean
    except (ValueError,TypeError):return None
    return None

def profile_key(platform,url):
    p=profile(url)
    if p and p[0]==platform:
        value=p[1]
        if platform=='website':
            u=urlsplit(value); value=urlunsplit(('https',u.hostname.removeprefix('www.'),u.path,'',''))
        return value
    return None

def discogs_id(raw):
    m=re.fullmatch(r'https?://(?:www\.)?discogs\.com/artist/([1-9][0-9]*)(?:-[^/?#]*)?/?',str(raw))
    return m[1] if m else None

def typed_option(op):
    links=defaultdict(set); ds=set(); qids=set()
    for kind,guid,url in op.get('raw',[]):
        if kind=='discogs' and guid==RELATION_GUID and (did:=discogs_id(url)):
            ds.add(did);continue
        parsed=profile(url)
        if not parsed:continue
        p,v=parsed
        if p=='wikidata' and kind=='wikidata':qids.add(v)
        elif ((p in ('facebook','instagram') and kind=='social network') or
              (p=='youtube' and kind=='youtube') or
              (p=='website' and kind=='official homepage') or
              (p=='appleMusic' and kind in ('purchase for download','streaming','free streaming'))):
            links[p].add(v)
    return {'mbid':op.get('mbid'),'name':op.get('name'),'discogs':ds,'qids':qids,'links':links}

def dump_profiles(row):
    found=defaultdict(set)
    for raw in row.get('urls',[]):
        if p:=profile(raw):found[p[0]].add(p[1])
    return found

def preview(registry,index,audit,selected):
    result=deepcopy(registry); rows=registry['artists']; by_audit={r['slug']:r for r in audit}
    by_name=defaultdict(set); all_owners=defaultdict(set); typed_owners=defaultdict(set)
    options={}; profiles={did:dump_profiles(row) for did,row in selected.items()}
    for did,row in selected.items():
        by_name[artist_name(row['name'])].add(did)
        for p,values in profiles[did].items():
            for v in values:
                if p in PLATFORMS and (key:=profile_key(p,v)):all_owners[(p,key)].add(did)
    for slug,a in by_audit.items():
        options[slug]=[typed_option(op) for op in a['options']]
        for op in options[slug]:
            for p,values in op['links'].items():
                for v in values:
                    if key:=profile_key(p,v):typed_owners[(p,key)].add(op['mbid'])
    registry_owners=defaultdict(set)
    for slug,r in rows.items():
        for p,l in r.get('links',{}).items():
            if key:=profile_key(p,l['url']):registry_owners[(p,key)].add(slug)
    matches={}; stats=Counter(); deferred=[]
    for slug,r in rows.items():
        a=(index.get(slug) or {}).get('identity',{})
        if a.get('canonicalName')!=r['name'] or a.get('hideFromArtistIndex') or a.get('directSubjectArticleCount',0)<1:
            stats['no_current_direct_identity']+=1;continue
        names={normalized(n) for n in [r['name'],*a.get('aliases',[]),*a.get('alternateSpellings',[])]}
        member_names={normalized(n) for n in [*a.get('members',[]),*a.get('formerMembers',[])] if len(n.split())>=2} if a.get('identityEvidence') else set()
        dids=set().union(*(by_name[n] for n in names)); op_rows=options.get(slug,[])
        anchor=r.get('anchors',{}); mbid=anchor.get('musicbrainz') or r.get('musicbrainz'); aid=anchor.get('apple')
        if not aid and r.get('links',{}).get('appleMusic'):
            aid=r['links']['appleMusic']['url'].rstrip('/').rsplit('/',1)[-1]
        qid=r.get('wikidata'); ws=anchor.get('website') or (r.get('links',{}).get('website') or {}).get('url')
        choices=[]
        for did in dids:
            d=selected[did]; dp=profiles[did]
            if not d.get('quality') or d['quality']=='Needs Major Changes':continue
            relevant=[op for op in op_rows if op['discogs']=={did} and normalized(op['name']) in names]
            # Never override conflicting explicit IDs, including candidate backlinks.
            if mbid and relevant and all(op['mbid']!=mbid for op in relevant):continue
            apple_ids={v.rsplit('/',1)[-1] for v in dp['appleMusic']}
            if aid and apple_ids and apple_ids!={aid}:continue
            if qid and dp['wikidata'] and dp['wikidata']!={qid}:continue
            strong=[];methods=[]
            for op in relevant:
                oa={v.rsplit('/',1)[-1] for v in op['links']['appleMusic']}
                sites={profile_key('website',v) for v in op['links']['website']}
                if mbid and op['mbid']!=mbid:continue
                if aid and oa and oa!={aid}:continue
                if qid and op['qids'] and op['qids']!={qid}:continue
                if (mbid and op['mbid']==mbid) or (aid and oa=={aid}) or (qid and op['qids']=={qid}) or (ws and profile_key('website',ws) in sites):strong.append(op)
            if len(strong)==1:methods.append('independent verified Electric Eye identifier + typed MusicBrainz–Discogs relation')
            if aid and apple_ids=={aid}:methods.append('exact Apple artist ID in Discogs')
            if qid and dp['wikidata']=={qid}:methods.append('exact Wikidata entity ID in Discogs')
            if ws and profile_key('website',ws) in {profile_key('website',v) for v in dp['website']}:
                methods.append('exact verified artist website in Discogs')
            members={name: {n for i,n in d.get('members',[]) if artist_name(n)==name} for name in member_names}
            common=sorted(name for name,found in members.items() if found)
            member_ids={i for i,n in d.get('members',[]) if artist_name(n) in common}
            if len(common)>=2 and len(member_ids)>=2:methods.append('at least two distinct reviewed Electric Eye members in Discogs')
            if methods:
                # For membership-only matches, the typed relation is useful only if unique.
                match_op=strong[0] if len(strong)==1 else relevant[0] if len(relevant)==1 else None
                if mbid and match_op and match_op['mbid']!=mbid:continue
                choices.append((did,methods,match_op,common))
        if len(choices)!=1:
            stats['identity_unverified' if not choices else 'ambiguous_identity']+=1;continue
        matches[slug]=choices[0]
    did_owners=defaultdict(set)
    for slug,(did,*_) in matches.items():did_owners[did].add(slug)
    for slug,(did,methods,op,common) in sorted(matches.items()):
        r=rows[slug];d=selected[did];dst=result['artists'][slug];dp=profiles[did]
        if did_owners[did]!={slug}:stats['shared_discogs_identity']+=1;continue
        stats['identity_corroborated']+=1
        if not r['links']:stats['unresolved_identity_corroborated']+=1
        # Accept links present in both datasets, with typed official relation; ignore broad Discogs URL list alone.
        for p in PLATFORMS:
            if p in r['links']:continue
            values={profile_key(p,v):v for v in dp[p] if profile_key(p,v)}
            verified={}
            if op:
                proof={profile_key(p,v):v for v in op['links'][p] if profile_key(p,v)}
                for key,val in values.items():
                    if key not in proof:continue
                    if all_owners[(p,key)]!={did} or typed_owners[(p,key)]!={op['mbid']} or registry_owners[(p,key)]-{slug}:
                        stats['shared_profile_rejected']+=1;continue
                    verified[key]=val
            if len(verified)==1:
                val=next(iter(verified.values())); evidence=['https://www.discogs.com/artist/'+did,DUMP,'Discogs dump SHA-256 '+SHA,'https://musicbrainz.org/artist/'+op['mbid'],*methods,*['Reviewed member: '+n for n in common]]
                dst['links'][p]=entry_link(val,SOURCE,evidence)
                stats['new_'+p]+=1;stats['new_links']+=1
            elif values:
                stats['unverified_profile_candidates']+=len(values)
                deferred.append({'slug':slug,'name':r['name'],'discogs_id':did,'platform':p,'urls':sorted(values.values()),'methods':methods,'reason':'multiple corroborated profiles' if len(verified)>1 else 'no unique independently typed profile ownership'})
    # Never infer a provider link for a second artist from a newly written result.
    links_added=[]
    for slug,r in rows.items():
        new={k:v for k,v in result['artists'][slug]['links'].items() if k not in r['links']}
        if new:
            stats['artists_enriched']+=1
            if not r['links']:stats['newly_resolved']+=1
            links_added.append({'slug':slug,'name':r['name'],'newly_resolved':not bool(r['links']),'links':new})
    validate_registry(result)
    return result,dict(stats),links_added,deferred,matches

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('registry','index','audit','selected','output'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args(); registry=json.loads(a.registry.read_text()); raw=a.index.read_text()
    index=json.loads(re.match(r'window.ElectricEyeContentIndex=Object.freeze\((\{.*\})\);',raw,re.S)[1])['artists'] if raw.startswith('window.') else json.loads(raw)['artists']
    result,stats,adds,deferred,matches=preview(registry,index,json.loads(a.audit.read_text()),json.loads(a.selected.read_text()))
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'artist-links-preview.json').write_text(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    for filename,value in [('stats.json',stats),('added.json',adds),('deferred.json',deferred)]:
        (a.output/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(stats,indent=2))
if __name__=='__main__':main()
