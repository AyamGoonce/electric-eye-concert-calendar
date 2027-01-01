import unittest
from scripts.preview_authored_website_anchors import primary,feed_entry_valid,sitekey,Links,plan,OFFICIAL_GUID
from scripts.preview_editorial_repertoire_candidates import find_terms
from scripts.preview_authored_setlist_playlists import Setlists
class TestPreview(unittest.TestCase):
 def setUp(self):
  self.p={'t':'Example Band @ Music Hall, Paris - May 1st, 2025','u':'https://example.test/review','l':['Example Band'],'a':['example-band'],'y':'concert_review','d':'2025-05-01','pi':'42'}
  self.e={'title':{'$t':self.p['t']},'category':[{'term':'Example Band'}],'link':[{'rel':'alternate','href':self.p['u']}],'content':{'$t':'<a href="https://example-band.com/">Official website</a>'}}
 def test_subject(self):
  self.assertTrue(primary(self.p,'Example Band','example-band'))
  self.assertFalse(primary(dict(self.p,a=['example-band','other']),'Example Band','example-band'))
  self.assertFalse(primary(dict(self.p,l=['Other']),'Example Band','example-band'))
  self.assertFalse(primary(dict(self.p,t='Example Bands @ Hall'),'Example Band','example-band'))
 def test_feed_integrity(self):
  self.assertTrue(feed_entry_valid(self.e,self.p,'Example Band'))
  for k,v in [('title',{'$t':'changed'}),('link',[]),('category',[])]:
   self.assertFalse(feed_entry_valid(dict(self.e,**{k:v}),self.p,'Example Band'))
 def test_safe_url(self):
  self.assertEqual(sitekey('http://www.example-band.com/'),sitekey('https://example-band.com'))
  for u in ['javascript:evil','https://user@example.com','https://example.com:81','https://example.com/?different=1','https://example.com/#fragment']:
   self.assertIsNone(sitekey(u))
 def test_links_exclude_non_editorial(self):
  q=Links();q.feed('<blockquote><a href="https://bad.example">Official website</a></blockquote><a href="https://good.example">Artist</a>')
  self.assertEqual(q.links,[('https://good.example','Artist')])
 def test_repertoire(self):
  c=find_terms('<p>The album <em>Arcade Dreams</em> and song "Morning Light".</p><script>"Fake Record"</script><blockquote>"Fake Quote"</blockquote>')
  self.assertEqual({x['title'] for x in c},{'Arcade Dreams','Morning Light'})
 def test_setlist(self):
  q=Setlists();q.feed('<p>SETLIST</p><iframe src="https://embed.music.apple.com/fr/playlist/example-band-2025-05-01-music-hall-paris/pl.u-AbC?tracking=foo"></iframe><iframe src="https://notmusic.example/fr/playlist/a/pl.u-AbC"></iframe>')
  self.assertEqual(q.results,[('fr','example-band-2025-05-01-music-hall-paris','pl.u-AbC','iframe')])
  q=Setlists();q.feed('<p>Other text</p><iframe src="https://embed.music.apple.com/fr/playlist/example-band-2025-05-01-music-hall-paris/pl.u-AbC"></iframe>')
  self.assertFalse(q.results)
 def test_typed_owner_conflict(self):
  r={'artists':{'example-band':{'name':'Example Band','links':{}}}}
  ix={'artists':{'example-band':{'n':'Example Band','da':[0]}},'articles':[self.p]}
  aud=[{'slug':'example-band','options':[{'name':'Example Band','mbid':'00000000-0000-0000-0000-000000000001','raw':[['url',OFFICIAL_GUID,'http://example-band.com/']]}]}]
  rows,stats=plan(r,ix,aud,{'42':self.e});self.assertEqual(len(rows),1)
  aud[0]['options'].append({'name':'Another','mbid':'00000000-0000-0000-0000-000000000002','raw':[['url',OFFICIAL_GUID,'http://example-band.com/']]})
  rows,stats=plan(r,ix,aud,{'42':self.e});self.assertFalse(rows);self.assertEqual(stats['shared_typed_or_existing_owner'],1)
if __name__=='__main__':unittest.main()
