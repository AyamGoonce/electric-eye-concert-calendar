import gzip,hashlib,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
try:
    from scripts.artist_discogs_master_evidence import scan_masters,validate_reviewed,matching_album_metadata,AppleClient,resolve_apple,run_apple_jobs
except ImportError:
    from artist_discogs_master_evidence import scan_masters,validate_reviewed,matching_album_metadata,AppleClient,resolve_apple,run_apple_jobs

def fixture():
    url='https://www.electriceyerock.com/2026/01/test.html';title='Test Band - Exact Album'; pid='1234';name='Test Band';slug='test-band'
    i={'artists':{slug:{'da':[0],'identity':{'canonicalName':name,'directSubjectArticleCount':1,'aliases':[]}}},'articles':[{'pi':pid,'u':url,'t':title,'a':[slug],'l':[name]}]}
    reps=[{'slug':slug,'name':name,'postId':pid,'articleUrl':url,'articleTitle':title,'albumHeadline':'Exact Album','candidates':[{'title':'A Song','songMention':True}]}]
    review=[{'slug':slug,'postId':pid,'masterId':'7','title':'Exact Album','year':2025,'reviewedAuthoredAlbum':True,'reviewedContext':'Reviewed primary-subject article identifies this album.'}]
    xml=b'<masters><master id="7"><artists><artist><id>11</id><name>Test Band (2)</name></artist></artists><title>Exact Album</title><year>2025</year><data_quality>Correct</data_quality></master><master id="8"><artists><artist><id>11</id><name>Test Band (2)</name></artist><artist><id>22</id><name>Other</name></artist></artists><title>Exact Album</title><year>2025</year><data_quality>Correct</data_quality></master><master id="9"><artists><artist><id>11</id><name>Test Band (2)</name></artist></artists><title>A Song</title><year>2025</year><data_quality>Correct</data_quality></master></masters>'
    return i,reps,review,xml

def artist(aid=111,name='Test Band'):return {'wrapperType':'artist','artistId':aid,'artistName':name}
def album(aid=111,name='Test Band',title='Exact Album'):return {'wrapperType':'collection','collectionType':'Album','artistId':aid,'artistName':name,'collectionId':1001,'collectionName':title}
def job():return {'slug':'test-band','name':'Test Band','aliases':[],'discogsArtistId':'11','dataset_sha256':'a'*64,'source_url':'https://data.discogs.com/?download=test.gz','evidence':[{'title':'Exact Album','articleUrl':'https://www.electriceyerock.com/2026/01/test.html','masterId':'7','reviewedContext':'Reviewed authored album'}]}
def client(rows):return AppleClient(10,fetch=lambda url:{'results':rows},pause=lambda x:None,clock=lambda:1)
def reg():return {'artists':{'test-band':{'name':'Test Band','links':{}}}}
class TestMaster(unittest.TestCase):
 def test_scan_and_review_gate(self):
  i,reps,rev,xml=fixture()
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'data.gz';p.write_bytes(gzip.compress(xml));sha=hashlib.sha256(p.read_bytes()).hexdigest()
   rows,stats=scan_masters(p,sha,i,reps);self.assertEqual({x['masterId'] for x in rows},{'7','9'});self.assertEqual(stats['masters_scanned'],3)
   song={'slug':'test-band','postId':'1234','masterId':'9','title':'A Song','year':2025,'reviewedAuthoredAlbum':False,'reviewedContext':'Song'}
   jobs,rejected=validate_reviewed(rows,i,rev+[song],dataset_sha=sha,source_url='https://data.discogs.com/test');self.assertEqual(len(jobs),1);self.assertEqual(len(rejected),1)
   self.assertEqual(jobs[0]['evidence'][0]['title'],'Exact Album')
   with self.assertRaises(ValueError):scan_masters(p,'a'*64,i,reps)
 def test_stale_direct_subject(self):
  i,reps,rev,xml=fixture();i['articles'][0]['a']=['test-band','other']
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'data.gz';p.write_bytes(gzip.compress(xml));sha=hashlib.sha256(p.read_bytes()).hexdigest();rows,stats=scan_masters(p,sha,i,reps);self.assertFalse(rows);self.assertEqual(stats['stale_or_not_direct'],1)
 def test_exact_album_and_artist_wrapper(self):
  c=client([artist(),album()]);self.assertEqual(resolve_apple(job(),c,['111'])['status'],'verified')
  self.assertEqual(resolve_apple(job(),client([artist(),album(title='Wrong Album')]),['111'])['status'],'exact_album_unverified')
  self.assertEqual(resolve_apple(job(),client([album()]),['111'])['status'],'artist_wrapper_unverified')
 def test_ambiguous_search_and_crossrefs(self):
  self.assertEqual(resolve_apple(job(),client([artist(),album(),album(222)]))['status'],'no_unique_exact_apple_album_id')
  self.assertEqual(resolve_apple(job(),client([]),['111','222'])['status'],'conflicting_provider_ids')
 def test_negative_cache_and_retry(self):
  now=datetime(2027,1,1,tzinfo=timezone.utc);p,c,s=run_apple_jobs([job()],reg(),{'test-band':['111']},{},client=client([artist(),album(title='Wrong Album')]),now=now);self.assertFalse(p);self.assertEqual(s['requests'],2)
  c2=client([artist(),album()]);p,c,s=run_apple_jobs([job()],reg(),{'test-band':['111']},c,client=c2,now=now);self.assertFalse(p);self.assertEqual(c2.count,0)
 def test_registry_collision(self):
  r=reg();r['artists']['other']={'name':'Other','links':{'appleMusic':{'url':'https://music.apple.com/artist/111'}}}
  p,c,s=run_apple_jobs([job()],r,{'test-band':['111']},{},client=client([artist(),album()]));self.assertFalse(p)
 def test_new_jobs_collision_rejects_both(self):
  r=reg();r['artists']['test-band-two']={'name':'Test Band','links':{}};j2=dict(job(),slug='test-band-two')
  p,c,s=run_apple_jobs([job(),j2],r,{'test-band':['111'],'test-band-two':['111']},{},client=client([artist(),album()]));self.assertFalse(p)
 def test_provider_backoff(self):
  now=datetime(2027,1,1,tzinfo=timezone.utc)
  def broken(url):raise TimeoutError()
  p,c,s=run_apple_jobs([job()],reg(),{'test-band':['111']},{},client=AppleClient(fetch=broken,pause=lambda x:None),now=now);self.assertFalse(p);self.assertTrue(c['backoff_until']);p,c,s=run_apple_jobs([job()],reg(),{'test-band':['111']},c,client=client([artist(),album()]),now=now);self.assertEqual(s['status'],'provider_backoff')
if __name__=='__main__':unittest.main()
