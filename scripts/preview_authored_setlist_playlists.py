"""Read-only inventory of authored Apple Music setlists. No Apple requests.
Candidate evidence only: ownership, artist IDs and tracks must be validated independently
using a permitted API or user-exported data before any identity assignment.
"""
import json,re,unicodedata
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit
try:
    from .preview_authored_website_anchors import primary,feed_entry_valid
except ImportError:
    from preview_authored_website_anchors import primary,feed_entry_valid

def key(s):
 return '-'.join(re.findall('[a-z0-9]+',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().casefold()))
class Setlists(HTMLParser):
 def __init__(self):
  super().__init__(convert_charrefs=True); self.parts=[];self.results=[];self.ignore=0
 def handle_starttag(self,t,attrs):
  if t in {'script','style','blockquote'}:self.ignore+=1
  if self.ignore or t not in {'iframe','a'}:return
  u=dict(attrs).get('src' if t=='iframe' else 'href','')
  try:p=urlsplit(u)
  except ValueError:return
  if p.scheme!='https' or p.netloc not in {'embed.music.apple.com','music.apple.com'}:return
  m=re.fullmatch(r'/([a-z]{2})/playlist/([^/]+)/(pl\.u-[A-Za-z0-9]+)',p.path)
  if m and re.search(r'\bSETLIST\b',' '.join(self.parts)[-240:],re.I):
   self.results.append((m.group(1),m.group(2),m.group(3),t))
 def handle_endtag(self,t):
  if t in {'script','style','blockquote'}: self.ignore=max(0,self.ignore-1)
 def handle_data(self,t):
  if not self.ignore:self.parts.append(t)
def inventory(r,ix,entries):
 rows=[];counts=Counter()
 for slug,rr in r.items():
  if rr.get('links'): continue
  for off in ix['artists'].get(slug,{}).get('da',[]):
   p=ix['articles'][off];e=entries.get(str(p['pi']))
   if not e or p.get('y')!='concert_review' or not primary(p,rr['name'],slug) or not feed_entry_valid(e,p,rr['name']):continue
   counts['eligibleReviews']+=1
   artist,at,venue=p['t'].partition(' @ ')
   place,sep,_=venue.rpartition(' - ')
   if not at or not sep or key(artist)!=key(rr['name']) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',p.get('d','')):continue
   q=Setlists();q.feed((e.get('content') or {}).get('$t',''))
   expected=key(artist)+'-'+p['d']+'-'+key(place)
   for store,playlist,pid,source in set(q.results):
    counts['captionedPlaylistRefs']+=1
    if key(playlist)!=expected:counts['nameDateVenueMismatch']+=1;continue
    rows.append(dict(slug=slug,name=rr['name'],articleTitle=p['t'],articleUrl=p['u'],postId=str(p['pi']),date=p['d'],venue=place,playlistId=pid,playlistUrl='https://music.apple.com/'+store+'/playlist/'+playlist+'/'+pid,source=source))
 return rows,counts
if __name__=='__main__':
 r=json.load(open('registry.json'))['artists']; ix=json.JSONDecoder().raw_decode(open('content.js').read().split('Object.freeze(',1)[1])[0];entries=json.load(open('target-feed.json'))
 rows,counts=inventory(r,ix,entries)
 json.dump({'stats':dict(counts),'candidates':rows},open('authored-setlist-playlists.json','w'),ensure_ascii=False,indent=2)
 print(dict(counts),'exact candidate playlist IDs',len({x['playlistId'] for x in rows}),'artists',len({x['slug'] for x in rows}))
