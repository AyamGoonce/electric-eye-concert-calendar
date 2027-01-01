"""Read the official CC0 Artist XML dump into targeted compact identity facts.
No network access, no biographies/text copied, no registry writes. Cache selection
can be replayed and an independent global ownership pass rejects shared URLs.
"""
from collections import defaultdict,Counter
from pathlib import Path
import argparse,gzip,json,xml.etree.ElementTree as ET
try:
    from .artist_discogs_master_evidence import verify_digest,load_index,ID
    from .artist_discogs_profiles import artist_name,normalized,typed_option,profile,profile_key,PLATFORMS
except ImportError:
    from artist_discogs_master_evidence import verify_digest,load_index,ID
    from artist_discogs_profiles import artist_name,normalized,typed_option,profile,profile_key,PLATFORMS

def records(path,expected_sha):
    verify_digest(path,expected_sha)
    with gzip.open(path,'rb') as f:
        parser=ET.iterparse(f,events=('start','end'));_,root=next(parser)
        if root.tag!='artists':raise ValueError('Unexpected artist dump root')
        for event,el in parser:
            if event!='end' or el.tag!='artist':continue
            did=el.findtext('id');name=el.findtext('name')
            if not ID.fullmatch(str(did)) or not isinstance(name,str) or not name.strip():raise ValueError('Malformed artist identity')
            yield did,name,el
            root.clear()

def select_artists(path,expected_sha,index,registry,audit,additional_ids=()):
    names=set();ids=set(map(str,additional_ids));selected={};count=0
    if any(not ID.fullmatch(x) for x in ids):raise ValueError('Invalid explicit artist ID')
    for slug,r in registry['artists'].items():
        a=(index['artists'].get(slug) or {}).get('identity',{})
        if a.get('canonicalName')!=r.get('name') or a.get('hideFromArtistIndex'):continue
        names.update(normalized(n) for n in [r['name'],*a.get('aliases',[]),*a.get('alternateSpellings',[]),*a.get('members',[]),*a.get('formerMembers',[])] if n)
    for row in audit:
        for op in row.get('options',[]):ids.update(typed_option(op)['discogs'])
    for did,name,el in records(path,expected_sha):
        count+=1
        if did not in ids and artist_name(name) not in names:continue
        if did in selected:raise ValueError('Duplicate selected artist ID')
        urls=[x.text for x in el.findall('urls/url') if x.text and profile(x.text)]
        if len(urls)>500:raise ValueError('Profile count outside bound')
        row={'name':name,'quality':el.findtext('data_quality'),'urls':urls}
        for k in ('members','groups','aliases'):
            row[k]=[[m.get('id'),m.text] for m in el.findall(k+'/name') if ID.fullmatch(str(m.get('id'))) and m.text]
        selected[did]=row
    return selected,{'dataset_sha256':expected_sha,'artist_records_scanned':count,'selected_records':len(selected),'target_ids':len(ids),'target_names':len(names)}

def check_global_owners(path,expected_sha,proposals):
    """Independent exact normalized URL ownership across the full pinned dump.
    Caller must compare to expected Discogs identity and reject collisions.
    """
    targets={};seen=set();count=0
    for p in proposals:
        platform=p.get('platform');key=profile_key(platform,p.get('url'))
        if platform not in PLATFORMS or not key:raise ValueError('Unsafe proposed profile')
        k=(platform,key);targets.setdefault(k,set()).add(p.get('slug',''));seen.add(k)
    owners=defaultdict(set)
    for did,_,el in records(path,expected_sha):
        count+=1
        for x in el.findall('urls/url'):
            pair=profile(x.text)
            if pair and (k:=(pair[0],profile_key(*pair))) in seen:owners[k].add(did)
    rows=[{'platform':platform,'url_key':key,'slugs':sorted(targets[(platform,key)]),'discogs_ids':sorted(owners[(platform,key)])} for platform,key in sorted(targets)]
    return rows,{'dataset_sha256':expected_sha,'artist_records_scanned':count,'profile_keys_checked':len(rows),'shared_keys':sum(len(x['discogs_ids'])>1 or len(x['slugs'])>1 for x in rows)}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('select');s.add_argument('--archive',type=Path,required=True);s.add_argument('--sha256',required=True);s.add_argument('--index',type=Path,required=True);s.add_argument('--index-sha256',required=True);s.add_argument('--registry',type=Path,required=True);s.add_argument('--audit',type=Path,required=True);s.add_argument('--master-jobs',type=Path);s.add_argument('--output',type=Path,required=True)
    c=sub.add_parser('owners');c.add_argument('--archive',type=Path,required=True);c.add_argument('--sha256',required=True);c.add_argument('--proposals',type=Path,required=True);c.add_argument('--output',type=Path,required=True)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    if args.command=='select':
        ids=[j['discogsArtistId'] for j in json.loads(args.master_jobs.read_text())] if args.master_jobs else []
        selected,stats=select_artists(args.archive,args.sha256,load_index(args.index,args.index_sha256),json.loads(args.registry.read_text()),json.loads(args.audit.read_text()),ids);(args.output/'selected.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2));(args.output/'stats.json').write_text(json.dumps(stats,indent=2))
    else:
        owners,stats=check_global_owners(args.archive,args.sha256,json.loads(args.proposals.read_text()));(args.output/'owners.json').write_text(json.dumps(owners,ensure_ascii=False,indent=2));(args.output/'stats.json').write_text(json.dumps(stats,indent=2))
    print(json.dumps(stats))
