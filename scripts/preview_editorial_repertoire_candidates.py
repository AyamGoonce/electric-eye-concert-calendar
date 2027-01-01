"""Read-only inventory of user-authored direct concert-review repertoire mentions.
Candidates are not ownership proof. No source requests or music content. Scripts, styles, embeds, blockquotes excluded.
"""
from html.parser import HTMLParser
from collections import Counter
from pathlib import Path
import json,re
try:
    from .preview_authored_website_anchors import primary, feed_entry_valid
except ImportError:
    from preview_authored_website_anchors import primary, feed_entry_valid
class Text(HTMLParser):
 def __init__(self): super().__init__(convert_charrefs=True); self.parts=[];self.italics=[];self.ig=0;self.ix=0;self.spans=[]
 def handle_starttag(self,t,a):
  if t in {'script','style','iframe','blockquote'}:self.ig+=1
  if self.ig:return
  if t in {'i','em'}:self.ix+=1
 def handle_endtag(self,t):
  if t in {'script','style','iframe','blockquote'}:self.ig=max(0,self.ig-1)
  if self.ig:return
  if t in {'i','em'}:self.ix=max(0,self.ix-1)
 def handle_data(self,t):
  if self.ig:return
  self.parts.append(t)
  if self.ix:self.italics.append(t)

def find_terms(html):
 t=Text();t.feed(html); text=' '.join(t.parts); q=[]
 for m in re.finditer(r'“([^”\n]{4,90})”|"([^"\n]{4,90})"',text):
  term=(m.group(1) or m.group(2)).strip(' ,.!?;:');q.append((term,'quoted'))
 q.extend((x.strip(' ,.!?;:'),'italic') for x in t.italics)
 ret=[];seen=set()
 for term,kind in q:
  if not 6<=len(term)<=75 or not re.search(r'[a-zA-Z]',term) or term.casefold() in seen:continue
  seen.add(term.casefold()); loc=text.casefold().find(term.casefold());win=text[max(0,loc-80):loc+len(term)+80]
  ret.append({'title':term,'sourceType':kind,'albumMention':bool(re.search(r'\b(?:album|record|LP|EP|discography)\b',win,re.I)),'songMention':bool(re.search(r'\b(?:song|track|single|setlist|repertoire)\b',win,re.I))})
 return ret

def main():
 r=json.load(open('registry.json'))['artists']; ix=json.JSONDecoder().raw_decode(open('content.js').read().split('Object.freeze(',1)[1])[0]; entries=json.load(open('target-feed.json')); out=[];stats=Counter()
 for slug,rr in r.items():
  a=ix['artists'].get(slug,{})
  if rr.get('links') or not a:continue
  for off in a.get('da',[]):
   p=ix['articles'][off]; e=entries.get(str(p['pi']))
   if not e or not primary(p,rr['name'],slug) or not feed_entry_valid(e,p,rr['name']):continue
   row={'slug':slug,'name':rr['name'],'postId':str(p['pi']),'articleUrl':p['u'],'articleTitle':p['t'],'articleType':p['y'],'candidates':find_terms((e.get('content') or {}).get('$t',''))}
   # Explicit album-review title is separate stronger source than editorial prose.
   if p['y']=='album_review':
    pattern=r'^album review\s*:\s*'+re.escape(rr['name'])+r'\s+[-–—]\s+(.+)$'; m=re.fullmatch(pattern,p['t'],re.I)
    if m:row['albumHeadline']=m[1]
   if row['candidates'] or row.get('albumHeadline'):out.append(row);stats[p['y']]+=1
 json.dump(out,open('editorial-repertoire-candidates.json','w'),ensure_ascii=False,indent=2)
 print(len({x['slug'] for x in out}),'artists',len(out),'articles',dict(stats))
if __name__=='__main__':main()
