import unittest
from scripts.preview_reviewed_artist_links import preview


class PreviewReviewedTests(unittest.TestCase):
    def setUp(self):
        self.registry={'schemaVersion':1,'artists':{'one':{'name':'One','links':{}},'two':{'name':'Two','links':{}}}}
        self.index={'artists':[{'slug':'one','canonicalName':'One'},{'slug':'two','canonicalName':'Two'}]}
        self.overrides={'schemaVersion':1,'artists':{}}
    def item(self,slug='one',name='One',url='https://www.instagram.com/artist1/',platform='instagram',evidence=None):
        return {'slug':slug,'name':name,'platform':platform,'url':url,'source':'Reviewed official profile','evidence':evidence if evidence is not None else ['https://www.electriceyerock.com/example','https://official.example.com/artist']}
    def run_preview(self,items):return preview(self.registry,self.index,self.overrides,items)
    def test_additive(self):
        r=self.run_preview([self.item()]);self.assertEqual(r['stats'],{'accepted':1});self.assertEqual(r['overrides']['artists']['one']['links']['instagram']['url'],self.item()['url']);self.assertFalse(self.registry['artists']['one']['links'])
    def test_shared_handle_case(self):
        r=self.run_preview([self.item(),self.item('two','Two','https://instagram.com/ARTIST1')]);self.assertEqual(r['stats'],{'shared_or_conflicting_owner':2})
    def test_existing_link_preserved(self):
        existing=self.run_preview([self.item()]);self.registry=existing['registry'];r=self.run_preview([self.item(url='https://instagram.com/other_artist')]);self.assertEqual(r['stats'],{'would_overwrite_existing_link':1});self.assertEqual(r['registry'],self.registry)
    def test_invalid_and_stale(self):
        r=self.run_preview([self.item(name='Wrong'),self.item(url='https://instagram.com/p/ABC'),self.item(evidence=['https://only.example.com'])]);self.assertEqual(r['stats'],{'identity_not_current':1,'unsupported_or_invalid_url':1,'insufficient_reviewed_evidence':1})
    def test_conflicting_apple_anchor(self):
        self.registry['artists']['one']['anchors']={'apple':'12'};r=self.run_preview([self.item(url='https://music.apple.com/artist/123',platform='appleMusic')]);self.assertEqual(r['stats'],{'conflicting_apple_anchor':1})
    def test_competing_proposals(self):
        r=self.run_preview([self.item(),self.item(url='https://instagram.com/other_artist')]);self.assertEqual(r['stats'],{'multiple_proposed_identities':2})


if __name__=='__main__':unittest.main()
