import unittest
try:
 from scripts.artist_wikidata_release_corroboration import TODAY,inventory,key,apply
 from scripts.artist_external_links import entry_link
except ModuleNotFoundError:
 from artist_wikidata_release_corroboration import TODAY,inventory,key,apply
 from artist_external_links import entry_link

def make():
 r={'schemaVersion':1,'artists':{'foo':{'name':'Foo','anchors':{},'links':{}}}}
 a={'foo':('Foo',{'1':{'t':'Album Review: Foo - Distinct Album','y':'album_review','u':'https://example.org/foo','l':['Foo']}})}
 return r,a

def claim(value):return {'rank':'normal','mainsnak':{'datavalue':{'value':value}}}
def album(qid='Q1',title='Distinct Album',artists=('Q2',),classid='Q482994'):
 return {'id':qid,'labels':{'en':{'value':title}},'claims':{'P31':[claim({'id':classid})],'P175':[claim({'id':q}) for q in artists]}}
def artist(qid='Q2',name='Foo',url='https://foo.org/'):
 return {'id':qid,'labels':{'en':{'value':name}},'claims':{'P31':[claim({'id':'Q215380'})],'P856':[claim(url)]}}
def cache(row,albums,artists):
 return {'search':{key(row):{'checkedOn':TODAY.isoformat(),'entities':albums}},'artists':{a['id']:{'checkedOn':TODAY.isoformat(),'entity':a} for a in artists}}

class ReleaseTests(unittest.TestCase):
 def test_valid_exact_release_artist(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album()],[artist()]));self.assertEqual(s['artists_newly_resolved'],1);self.assertEqual(n['artists']['foo']['links']['website']['url'],'https://foo.org/')
 def test_album_title_mismatch(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album(title='Other')],[artist()]));self.assertEqual(n,r)
 def test_artist_homonym_or_project_mismatch(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album()],[artist(name='Different Artist')]));self.assertEqual(n,r)
 def test_no_collaboration_inheritance(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album(artists=('Q2','Q3'))],[artist(),artist('Q3','Another Artist')]));self.assertEqual(n,r)
 def test_song_not_album(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album(classid='Q134556')],[artist()]));self.assertEqual(n,r)
 def test_title_not_direct_album_review(self):
  r,a=make();a['foo'][1]['1']['t']='Album Review: Different Band - Distinct Album';self.assertEqual(inventory(r,a),[])
 def test_existing_link_collision(self):
  r,a=make();r['artists']['bar']={'name':'Bar','anchors':{},'links':{'website':entry_link('https://foo.org/','Editorial review',['known'],manual=True)}};rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album()],[artist()]));self.assertEqual(n,r);self.assertEqual(s['shared_url_rejected'],1)
 def test_multiple_performer_entities_reject(self):
  r,a=make();rows=inventory(r,a);n,s,o=apply(r,rows,cache(rows[0],[album(),album('Q3',artists=('Q4',))],[artist(),artist('Q4','Foo','https://other.org/')])) ;self.assertEqual(n,r);self.assertEqual(s['ambiguous_or_conflicting_artist'],1)
if __name__=='__main__':unittest.main()
