import unittest
from copy import deepcopy
try:
    from scripts.artist_wikidata_exact_ids import TODAY, anchors_for, plan, apply
    from scripts.artist_external_links import entry_link
except ModuleNotFoundError:
    from artist_wikidata_exact_ids import TODAY, anchors_for, plan, apply
    from artist_external_links import entry_link


def artist(slug, name, aid=None, mbid=None):
    r={'name':name,'anchors':{},'links':{}}
    if aid:
        r['anchors']['apple']=aid
        r['links']['appleMusic']=entry_link('https://music.apple.com/artist/'+aid,'Electric Eye exact Apple catalogue',['independent album'])
    if mbid:
        r['musicbrainz']=mbid
        r['musicbrainzMemberEvidence']=['verified member A','verified member B']
    return slug, r


def reg(*artists):
    return {'schemaVersion':1,'artists':dict(artists)}


def idx(registry):
    return {'artists':[{'slug':s,'canonicalName':r['name'],'aliases':[]} for s,r in registry['artists'].items()]}


def claim(value, rank='normal'):
    return {'rank':rank,'mainsnak':{'datavalue':{'value':value}}}


def entity(qid,name,claims):
    return {'id':qid,'labels':{'en':{'value':name}},'claims':{p:[claim(v) for v in vs] for p,vs in claims.items()}}


def cache(ids, entities):
    return {'schemaVersion':1,'identifiers':{k:{'checkedOn':TODAY.isoformat(),'qids':v} for k,v in ids.items()},
            'entities':{q:{'checkedOn':TODAY.isoformat(),'entity':v} for q,v in entities.items()}}


class ExactIdTests(unittest.TestCase):
    mbid='61fa2e26-551b-45b6-ac14-883587a2274a'
    def test_exact_apple_and_alias_preserve_existing(self):
        r=reg(artist('foo','Foo',aid='123'))
        e=entity('Q1','Alias',{'P2850':['123'],'P2013':['foo'],'P856':['https://foo.org/']})
        e['aliases']={'fr':[{'value':'Foo'}]}
        p,_=plan(r,idx(r)); n,s,o=apply(r,p,cache({'apple:123':['Q1']},{'Q1':e}))
        self.assertEqual(s['artists_improved'],1)
        self.assertEqual(n['artists']['foo']['links']['appleMusic'],r['artists']['foo']['links']['appleMusic'])
        self.assertEqual(n['artists']['foo']['links']['facebook']['url'],'https://www.facebook.com/foo')
    def test_unresolved_typed_membership_backlink(self):
        r=reg(artist('foo','Foo',mbid=self.mbid))
        p,_=plan(r,idx(r)); e=entity('Q1','Foo',{'P434':[self.mbid],'P856':['https://foo.org/']})
        n,s,o=apply(r,p,cache({'musicbrainz:'+self.mbid:['Q1']},{'Q1':e}))
        self.assertEqual(s['artists_newly_resolved'],1)
        self.assertEqual(n['artists']['foo']['musicbrainz'],self.mbid)
    def test_reject_name_only_and_unverified_mbid(self):
        r=reg(artist('foo','Foo'))
        r['artists']['foo']['musicbrainz']=self.mbid
        self.assertEqual(anchors_for(r['artists']['foo']),{})
        p,s=plan(r,idx(r)); self.assertEqual(p,{})
    def test_reject_ambiguous_qid_and_pending_cache(self):
        r=reg(artist('foo','Foo',aid='123'))
        p,_=plan(r,idx(r)); e=entity('Q1','Foo',{'P2850':['123'],'P2013':['foo']})
        n,s,o=apply(r,p,cache({'apple:123':['Q1','Q2']},{'Q1':e})); self.assertEqual(n,r)
        self.assertEqual(o['foo']['status'],'ambiguous_or_conflicting_qid')
        n,s,o=apply(r,p,cache({},{})); self.assertEqual(o['foo']['status'],'lookup_pending')
    def test_reject_shared_qid_between_apple_and_mbid(self):
        r=reg(artist('foo','Foo',aid='123'),artist('bar','Bar',mbid=self.mbid))
        p,_=plan(r,idx(r)); e=entity('Q1','Foo',{'P2850':['123'],'P434':[self.mbid],'P856':['https://foo.org/']});e['aliases']={'en':[{'value':'Bar'}]}
        n,s,o=apply(r,p,cache({'apple:123':['Q1'],'musicbrainz:'+self.mbid:['Q1']},{'Q1':e}))
        self.assertEqual(n,r);self.assertEqual(s['shared_qid_rejected'],2)
    def test_reject_multiple_active_ids_even_preferred(self):
        r=reg(artist('foo','Foo',aid='123'))
        p,_=plan(r,idx(r)); e=entity('Q1','Foo',{'P2850':['123'],'P2013':['foo']});e['claims']['P2850'][0]['rank']='preferred';e['claims']['P2850'].append(claim('456'))
        n,s,o=apply(r,p,cache({'apple:123':['Q1']},{'Q1':e}));self.assertEqual(n,r);self.assertEqual(o['foo']['status'],'conflicting_active_ids')
    def test_reject_shared_proposed_link_both_artists(self):
        r=reg(artist('foo','Foo',aid='123'),artist('bar','Bar',aid='456'))
        p,_=plan(r,idx(r));e=entity('Q1','Foo',{'P2850':['123'],'P2013':['same']});f=entity('Q2','Bar',{'P2850':['456'],'P2013':['same']})
        n,s,o=apply(r,p,cache({'apple:123':['Q1'],'apple:456':['Q2']},{'Q1':e,'Q2':f}));self.assertEqual(n,r);self.assertEqual(s['shared_url_rejected'],2)


if __name__=='__main__': unittest.main()
