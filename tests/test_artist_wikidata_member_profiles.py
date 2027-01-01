import unittest
try:
 from scripts.artist_wikidata_member_profiles import select,apply,TODAY,REVIEWED
 from scripts.artist_external_links import entry_link
except ModuleNotFoundError:
 from artist_wikidata_member_profiles import select,apply,TODAY,REVIEWED
 from artist_external_links import entry_link


def claim(v):return {'rank':'normal','mainsnak':{'datavalue':{'value':v}}}
def setup():
 r={'schemaVersion':1,'artists':{'band':{'name':'Band','anchors':{'apple':'123'},'wikidata':'Q1','links':{'appleMusic':entry_link('https://music.apple.com/artist/123','Electric Eye exact Apple catalogue',['independent album'])}},'artist':{'name':'Artist','anchors':{},'links':{}}}}
 index={'artists':[{'slug':'band','canonicalName':'Band','members':['Artist'],'formerMembers':[],'identityEvidence':[REVIEWED]}]}
 b={'id':'Q1','labels':{'en':{'value':'Band'}},'claims':{'P31':[claim({'id':'Q215380'})],'P2850':[claim('123')],'P2003':[claim('band')]}}
 a={'id':'Q2','labels':{'en':{'value':'Artist'}},'claims':{'P31':[claim({'id':'Q5'})],'P856':[claim('https://artist.org/')]}}
 cache={'bands':{'Q1':{'checkedOn':TODAY.isoformat(),'entity':b}},'relations':{'Q1':{'checkedOn':TODAY.isoformat(),'members':{'Q2':['P527']}}},'member_labels':{'Q2':{'checkedOn':TODAY.isoformat(),'entity':a}},'people':{'Q2':{'checkedOn':TODAY.isoformat(),'entity':a}}}
 return r,index,cache

class MemberProfileTests(unittest.TestCase):
 def test_valid_existing_band_anchor_and_member(self):
  r,i,c=setup();n,s,o=apply(r,select(r,i),c);self.assertEqual(s['artists_newly_resolved'],1);self.assertEqual(n['artists']['artist']['links']['website']['url'],'https://artist.org/')
 def test_conflicting_existing_band_anchor(self):
  r,i,c=setup();c['bands']['Q1']['entity']['claims']['P2850']=[claim('456')];n,s,o=apply(r,select(r,i),c);self.assertEqual(n,r);self.assertEqual(s['band_backlink_conflict'],1)
 def test_unreviewed_membership_not_eligible(self):
  r,i,c=setup();i['artists'][0]['identityEvidence']=[];self.assertEqual(select(r,i),{})
 def test_reject_band_url_even_not_yet_published(self):
  r,i,c=setup();c['people']['Q2']['entity']['claims']['P2003']=[claim('band')];n,s,o=apply(r,select(r,i),c);self.assertNotIn('instagram',n['artists']['artist']['links']);self.assertEqual(s['band_or_shared_url_rejected'],1)
 def test_member_name_conflict(self):
  r,i,c=setup();c['member_labels']['Q2']['entity']['labels']['en']['value']='Different Name';n,s,o=apply(r,select(r,i),c);self.assertEqual(n,r);self.assertEqual(s['no_unique_membership'],1)
 def test_missing_member_entity(self):
  r,i,c=setup();c['people']={};n,s,o=apply(r,select(r,i),c);self.assertEqual(n,r);self.assertEqual(s['person_lookup_pending'],1)
 def test_reject_band_as_member(self):
  r,i,c=setup();c['people']['Q2']['entity']['claims']['P31']=[claim({'id':'Q215380'})];n,s,o=apply(r,select(r,i),c);self.assertEqual(n,r);self.assertEqual(s['person_entity_mismatch'],1)
if __name__=='__main__':unittest.main()
