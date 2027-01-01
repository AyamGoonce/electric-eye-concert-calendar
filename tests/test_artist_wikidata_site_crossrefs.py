import unittest
try:
 from scripts.artist_wikidata_site_crossrefs import site_key,variants,TODAY,select,apply
 from scripts.artist_external_links import entry_link
except ModuleNotFoundError:
 from artist_wikidata_site_crossrefs import site_key,variants,TODAY,select,apply
 from artist_external_links import entry_link

def claim(v):return {'rank':'normal','mainsnak':{'datavalue':{'value':v}}}
def setup():
 r={'schemaVersion':1,'artists':{'foo':{'name':'Foo','anchors':{'website':'https://www.foo.org/'},'links':{'website':entry_link('https://www.foo.org/','Editorial review',['independent official URL'],manual=True)}}}}
 prior={'schemaVersion':1,'artists':{'foo':{'name':'Foo','anchors':{},'links':{}}}}
 index={'artists':[{'slug':'foo','canonicalName':'Foo','aliases':[]}]}
 e={'id':'Q1','labels':{'en':{'value':'Foo'}},'claims':{'P856':[claim('http://foo.org')],'P2013':[claim('fooofficial')]}}
 c={'sites':{'foo.org':{'checkedOn':TODAY.isoformat(),'qids':['Q1']}},'entities':{'Q1':{'checkedOn':TODAY.isoformat(),'entity':e}}}
 return r,prior,index,c

class SiteCrossrefs(unittest.TestCase):
 def test_exact_url_equivalent(self):
  r,p,i,c=setup();n,s,o=apply(r,select(r,i,p),c);self.assertEqual(s['artists_improved'],1);self.assertEqual(n['artists']['foo']['links']['facebook']['url'],'https://www.facebook.com/fooofficial')
 def test_wrong_path(self):
  r,p,i,c=setup();c['entities']['Q1']['entity']['claims']['P856']=[claim('http://foo.org/another')];n,s,o=apply(r,select(r,i,p),c);self.assertEqual(n,r);self.assertEqual(s['competing_or_missing_site_claim'],1)
 def test_competing_claim(self):
  r,p,i,c=setup();c['entities']['Q1']['entity']['claims']['P856']+=[claim('https://unrelated.org/')];n,s,o=apply(r,select(r,i,p),c);self.assertEqual(n,r)
 def test_name_mismatch(self):
  r,p,i,c=setup();c['entities']['Q1']['entity']['labels']['en']['value']='Bar';n,s,o=apply(r,select(r,i,p),c);self.assertEqual(n,r);self.assertEqual(s['name_mismatch'],1)
 def test_ambiguous_qid(self):
  r,p,i,c=setup();c['sites']['foo.org']['qids']=['Q1','Q2'];n,s,o=apply(r,select(r,i,p),c);self.assertEqual(n,r);self.assertEqual(s['ambiguous_qid'],1)
 def test_no_requery_previous_verified_site(self):
  r,p,i,c=setup();self.assertEqual(select(r,i,r),{})
 def test_no_unverified_website_anchor(self):
  r,p,i,c=setup();r['artists']['foo']['links']['website']['confidence']='corroborated';self.assertEqual(select(r,i,p),{})
 def test_unsafe_variant_and_path(self):
  self.assertIsNone(site_key('https://foo.org/x>'));self.assertIsNone(site_key('https://foo.org/a?x=1'));self.assertNotEqual(site_key('https://foo.org/a'),site_key('https://foo.org/b'));self.assertIn('http://www.foo.org/',variants('https://foo.org'))
if __name__=='__main__':unittest.main()
