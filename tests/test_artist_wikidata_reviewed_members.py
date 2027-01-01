import unittest
from copy import deepcopy
try:
    from scripts.artist_wikidata_reviewed_members import select,apply,TODAY,REVIEWED
    from scripts.artist_external_links import entry_link
except ModuleNotFoundError:
    from artist_wikidata_reviewed_members import select,apply,TODAY,REVIEWED
    from artist_external_links import entry_link

def record(slug,name):return slug,{'name':name,'anchors':{},'links':{}}
def registry(*artists):return {'schemaVersion':1,'artists':dict(artists)}
def index(r):return {'artists':[{'slug':s,'canonicalName':a['name'],'aliases':[],'members':['Member A','Member B'], 'directSubjectArticleCount':1,'identityEvidence':[REVIEWED]} for s,a in r['artists'].items()]}
def label(qid,name):return {'id':qid,'labels':{'en':{'value':name}}}
def claim(v):return {'rank':'normal','mainsnak':{'datavalue':{'value':v}}}
def group(qid,name,website,groupclass='Q215380'):
    e=label(qid,name);e['claims']={'P31':[claim({'id':groupclass})],'P856':[claim(website)]};return e

def cache(groups):
    out={'schemaVersion':1,'search':{},'relations':{},'member_entities':{}}
    for i,(slug,g) in enumerate(groups.items(),1):
        q=g['id'];out['search'][slug]={'checkedOn':TODAY.isoformat(),'name':g['labels']['en']['value'],'entities':[g]}
        m1='Q'+str(100+i*2);m2='Q'+str(101+i*2);out['relations'][q]={'checkedOn':TODAY.isoformat(),'members':{m1:['P527'],m2:['P463']}}
        out['member_entities'][m1]={'checkedOn':TODAY.isoformat(),'entity':label(m1,'Member A')};out['member_entities'][m2]={'checkedOn':TODAY.isoformat(),'entity':label(m2,'Member B')}
    return out

class MembershipTests(unittest.TestCase):
    def test_exact_group_two_members_new_resolution(self):
        r=registry(record('foo','Foo'));i=index(r);p=select(r,i);c=cache({'foo':group('Q1','Foo','https://foo.org/')});n,s,o=apply(r,p,c)
        self.assertEqual(s['artists_newly_resolved'],1);self.assertEqual(n['artists']['foo']['links']['website']['url'],'https://foo.org/')
        self.assertEqual(len(o['foo']['members']),2);self.assertEqual(len(n['artists']['foo']['links']['website']['evidence']),4)
    def test_insufficient_one_member(self):
        r=registry(record('foo','Foo'));p=select(r,index(r));c=cache({'foo':group('Q1','Foo','https://foo.org/')});del c['relations']['Q1']['members']['Q103'];n,s,o=apply(r,p,c)
        self.assertEqual(n,r);self.assertEqual(o['foo']['status'],'insufficient_reviewed_membership')
    def test_unreviewed_member_fields_not_eligible(self):
        r=registry(record('foo','Foo'));i=index(r);i['artists'][0]['identityEvidence']=[];self.assertEqual(select(r,i),{})
    def test_reject_event_and_name_only(self):
        r=registry(record('foo','Foo'));p=select(r,index(r));c=cache({'foo':group('Q1','Foo','https://foo.org/','Q1656682')});n,s,o=apply(r,p,c)
        self.assertEqual(n,r);self.assertEqual(o['foo']['status'],'insufficient_reviewed_membership')
    def test_reject_missing_member_labels(self):
        r=registry(record('foo','Foo'));p=select(r,index(r));c=cache({'foo':group('Q1','Foo','https://foo.org/')});del c['member_entities']['Q103'];n,s,o=apply(r,p,c)
        self.assertEqual(n,r);self.assertEqual(o['foo']['status'],'membership_pending')
    def test_reject_competing_group_with_same_reviewed_members(self):
        r=registry(record('foo','Foo'));p=select(r,index(r));c=cache({'foo':group('Q1','Foo','https://foo.org/'),'other':group('Q2','Foo','https://another.org/')});c['search']['foo']['entities']+=c['search']['other']['entities'];n,s,o=apply(r,p,c)
        self.assertEqual(n,r);self.assertEqual(o['foo']['status'],'ambiguous_group')
    def test_conflicting_existing_owner_preserves_registry(self):
        r=registry(record('foo','Foo'),record('bar','Bar'));r['artists']['bar']['links']['website']=entry_link('https://foo.org/','Editorial review',['independent'],manual=True)
        p=select(r,index(r));c=cache({'foo':group('Q1','Foo','https://foo.org/')});n,s,o=apply(r,p,c)
        self.assertEqual(n,r);self.assertEqual(s['shared_url_rejected'],1)

if __name__=='__main__':unittest.main()
