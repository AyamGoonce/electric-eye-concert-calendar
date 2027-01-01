"""Read-only website anchor preview. Match direct authored links to exact CC0 typed official-homepage relationships.
No external website, social platform or MusicBrainz calls. The candidate must be unambiguously linked by the artist's direct editorial evidence.
"""
from collections import defaultdict, Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit
import argparse,json,re
from pathlib import Path
try:
    from .artist_external_links import safe_url, normalized, MBID
except ImportError:
    from artist_external_links import safe_url, normalized, MBID
OFFICIAL_GUID='fe33d22f-c3b0-4d68-bd53-a856badf2b15'

class Links(HTMLParser):
 def __init__(self): super().__init__(convert_charrefs=True); self.links=[]; self.ignore=0; self.a=None
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag in {'script','style','iframe','blockquote'}: self.ignore+=1
  if self.ignore: return
  if tag=='a': self.a=[a.get('href',''),'']
 def handle_data(self,data):
  if not self.ignore and self.a: self.a[1]+=data
 def handle_endtag(self,tag):
  if tag in {'script','style','iframe','blockquote'}: self.ignore=max(0,self.ignore-1)
  if tag=='a' and self.a and not self.ignore:
   self.links.append(tuple(self.a)); self.a=None

def sitekey(url):
 # Legacy HTTP snapshot records can compare to actual authored HTTPS links;
 # we never publish an HTTP URL or invent an upgrade.
 try:
  u=urlsplit(url)
  if u.scheme not in {'http','https'} or u.username or u.password or u.port or u.query or u.fragment:return None
  host=(u.hostname or '').removeprefix('www.')
  path=u.path.rstrip('/')
  if not safe_url('website','https://'+host+path):return None
  return (host,path)
 except (ValueError,TypeError):return None

def primary(post,name,slug):
 if post.get('y') not in {'concert_review','album_review','news','interview'} or post.get('a') != [slug]: return False
 title=normalized(post.get('t')); n=normalized(name)
 if n not in {normalized(x) for x in post.get('l',[])}:return False
 # Require the headline to identify the sole article subject. Case-insensitively
 # exact names, no fuzzy or substring matches and no artist aliases without review.
 return bool(re.search(r'(?<!\w)'+re.escape(n)+r'(?!\w)',title))

def feed_entry_valid(e,p,name):
 return normalized(e.get('title',{}).get('$t'))==normalized(p.get('t')) and normalized(name) in {normalized(x.get('term')) for x in e.get('category',[])} and any(x.get('rel')=='alternate' and x.get('href')==p.get('u') for x in e.get('link',[]))

def plan(registry,index,audit,entries):
 artists=registry['artists']; idx=index['artists']; posts=index['articles']; stats=Counter(); rows=[]
 typedowners=defaultdict(set); byslug=defaultdict(list)
 for a in audit:
  for c in a['options']:
   if not MBID.fullmatch(c['mbid']):raise ValueError('bad typed snapshot id')
   for _,guid,val in c['raw']:
    if guid!=OFFICIAL_GUID:continue
    key=sitekey(val)
    if key:
     typedowners[key].add(c['mbid'])
     byslug[a['slug']].append((c['name'],c['mbid'],key,val))
 regowners=defaultdict(set)
 mbowners=defaultdict(set)
 for slug,r in artists.items():
  if r.get('musicbrainz'): mbowners[r['musicbrainz']].add(slug)
  if w:=r.get('links',{}).get('website',{}).get('url'):
   if k:=sitekey(w):regowners[k].add(slug)
 for slug,r in artists.items():
  if r.get('links') or r.get('anchors') or r.get('musicbrainz') or r.get('wikidata'):continue
  stats['unresolved']+=1
  if slug not in idx or idx[slug].get('n')!=r['name']:stats['index_mismatch']+=1; continue
  choices=[(mbid,key,val) for name,mbid,key,val in byslug[slug] if normalized(name)==normalized(r['name'])]
  if not choices:stats['no_typed_official_candidate']+=1;continue
  stats['with_typed_official_candidate']+=1
  found=defaultdict(list)
  for k in idx[slug].get('da',[]):
   p=posts[k]; pid=str(p.get('pi')); e=entries.get(pid)
   if not primary(p,r['name'],slug) or not e or not feed_entry_valid(e,p,r['name']):continue
   stats['eligible_direct_articles']+=1
   html=(e.get('content') or {}).get('$t','')
   parser=Links(); parser.feed(html)
   for href,text in parser.links:
    if not safe_url('website',href):continue
    key=sitekey(href)
    if not key: continue
    for mbid,other,val in choices:
     if key!=other:continue
     if typedowners[key]!={mbid} or mbowners[mbid]-{slug} or regowners[key]-{slug}:
      stats['shared_typed_or_existing_owner']+=1;continue
     found[(mbid,key)].append({'href':href,'text':text.strip()[:120],'postId':pid,'articleUrl':p['u'],'articleTitle':p['t'],'typedHomepage':val})
  if len({x[0] for x in found})!=1 or len(found)!=1:
   stats['no_exact_authored_link' if not found else 'conflicting_typed_homepage']+=1;continue
  (mbid,key), evidence = next(iter(found.items()))
  # The article must explicitly label the link as the artist name or official site.
  # We reject a coincidental link in author text or the picture gallery.
  name=normalized(r['name'])
  evidence=[e for e in evidence if normalized(e['text'])==name or re.fullmatch(r'(?:official (?:web\s?site|site)|site officiel|site web officiel|website|web\s?site officiel)',normalized(e['text']))]
  if not evidence:stats['no_explicit_artist_site_caption']+=1;continue
  rows.append({'slug':slug,'name':r['name'],'mbid':mbid,'website':evidence[0]['href'],'evidence':evidence})
 stats['accepted_preview']=len(rows)
 return rows,dict(stats)

def main():
 p=argparse.ArgumentParser()
 for arg in ('registry','index','audit','feed','output'):p.add_argument('--'+arg,type=Path,required=True)
 a=p.parse_args(); index=json.JSONDecoder().raw_decode(a.index.read_text().split('Object.freeze(',1)[1])[0]
 rows,stats=plan(json.loads(a.registry.read_text()),index,json.loads(a.audit.read_text()),json.loads(a.feed.read_text()))
 a.output.write_text(json.dumps({'stats':stats,'rows':rows},ensure_ascii=False,indent=2)); print(json.dumps(stats,indent=2));print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
