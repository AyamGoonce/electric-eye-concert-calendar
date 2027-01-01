import unittest
from scripts.artist_discogs_profiles import preview,profile,artist_name,RELATION_GUID

def l(url):return {'url':url,'confidence':'corroborated','source':'Test','evidence':['Test'],'verifiedOn':'2026-12-31'}
def make():
 r={'schemaVersion':1,'artists':{'test-band':{'name':'Test Band','links':{'appleMusic':l('https://music.apple.com/artist/123')},'anchors':{'apple':'123'}}}}
 i={'test-band':{'identity':{'canonicalName':'Test Band','directSubjectArticleCount':1,'members':['Jane Smith','John Doe'],'identityEvidence':['Reviewed']}}}
 a=[{'slug':'test-band','options':[{'mbid':'00000000-0000-0000-0000-000000000001','name':'Test Band','raw':[['discogs',RELATION_GUID,'https://www.discogs.com/artist/21'],['purchase for download','x','https://music.apple.com/artist/123'],['social network','x','https://www.instagram.com/testband'],['official homepage','x','https://testband.com/']]}]}]
 d={'21':{'name':'Test Band (10)','quality':'Correct','urls':['http://instagram.com/TestBand/','https://testband.com','https://www.facebook.com/testband'],'members':[['10','Jane Smith'],['11','John Doe']]}}
 return r,i,a,d
class TestDiscogs(unittest.TestCase):
 def test_no_name_only(self):
  r,i,a,d=make();r['artists']['test-band']['anchors']={};r['artists']['test-band']['links']={};i['test-band']['identity']['members']=[]
  self.assertFalse(preview(r,i,a,d)[2])
 def test_exact_typed_corroboration(self):
  r,i,a,d=make();out,stats,adds,deferred,_=preview(r,i,a,d)
  self.assertEqual(stats['new_links'],2);self.assertEqual(out['artists']['test-band']['links']['appleMusic'],r['artists']['test-band']['links']['appleMusic']);self.assertEqual(deferred[0]['platform'],'facebook')
 def test_two_reviewed_members(self):
  r,i,a,d=make();r['artists']['test-band']['anchors']={};r['artists']['test-band']['links']={};out,stats,adds,deferred,_=preview(r,i,a,d)
  self.assertEqual(stats['newly_resolved'],1);self.assertEqual(stats['new_links'],2)
 def test_conflicting_apple(self):
  r,i,a,d=make();d['21']['urls'].append('https://music.apple.com/artist/222');self.assertFalse(preview(r,i,a,d)[2])
 def test_shared_url(self):
  r,i,a,d=make();d['99']={'name':'Other Artist','urls':['https://instagram.com/testband'],'quality':'Correct','members':[]};self.assertNotIn('instagram',preview(r,i,a,d)[0]['artists']['test-band']['links'])
 def test_reject_unsafe_and_untyped(self):
  r,i,a,d=make();self.assertIsNone(profile('https://instagram.com/p/abc'));self.assertIsNone(profile('https://discogs.com/artist/1'));self.assertEqual(artist_name('Artist (10)'), 'artist');a[0]['options'][0]['raw'][2][0]='other databases';self.assertNotIn('instagram',preview(r,i,a,d)[0]['artists']['test-band']['links'])
 def test_multiple_candidates(self):
  r,i,a,d=make();d['22']={'name':'Test Band (2)','quality':'Correct','urls':['https://music.apple.com/artist/123'],'members':[['10','Jane Smith'],['11','John Doe']]};self.assertFalse(preview(r,i,a,d)[2])
if __name__=='__main__':unittest.main()
