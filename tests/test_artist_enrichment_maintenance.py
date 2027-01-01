from copy import deepcopy
import tempfile
from pathlib import Path
import unittest

from scripts import artist_enrichment_maintenance as maintenance
from scripts.artist_external_links import entry_link


def payload(names):
    return {'schemaVersion': 1, 'artists': {
        slug: {'name': name, 'links': {}, 'anchors': {}}
        for slug, name in names}}


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.base = payload([('alpha', 'Alpha'), ('beta', 'Beta')])
        self.base['artists']['alpha']['links']['website'] = entry_link(
            'https://alpha.example/', 'Editorial review', ['verified artist site'])
        self.base['artists']['alpha']['anchors']['website'] = 'https://alpha.example/'
        self.idx = {'artists': [
            {'slug': s, 'canonicalName': a['name']}
            for s, a in self.base['artists'].items()]}

    def test_existing_link_guard(self):
        a = deepcopy(self.base)
        a['artists']['alpha']['links']['website']['url'] = 'https://different.example/'
        with self.assertRaisesRegex(ValueError, 'Existing profile changed'):
            maintenance.preserve(self.base, a, {'Wikidata'})

    def test_existing_name_and_anchor_guard(self):
        a = deepcopy(self.base)
        a['artists']['alpha']['anchors']['website'] = 'https://different.example/'
        with self.assertRaisesRegex(ValueError, 'anchor changed'):
            maintenance.preserve(self.base, a, {'Wikidata'})

    def test_shared_url_and_source_guard(self):
        r = deepcopy(self.base)
        for slug in r['artists']:
            r['artists'][slug]['links']['facebook'] = entry_link(
                'https://www.facebook.com/same', 'Wikidata', ['exact source'])
        with self.assertRaisesRegex(ValueError, 'shared added profile'):
            maintenance.preserve(self.base, r, {'Wikidata'})
        r = deepcopy(self.base)
        r['artists']['beta']['links']['facebook'] = entry_link(
            'https://www.facebook.com/beta', 'Name guess', ['unsafe source'])
        with self.assertRaisesRegex(ValueError, 'Unapproved source'):
            maintenance.preserve(self.base, r, {'Wikidata'})

    def test_shared_qid_guard(self):
        r = deepcopy(self.base)
        r['artists']['alpha']['wikidata'] = 'Q123'
        r['artists']['beta']['wikidata'] = 'Q123'
        with self.assertRaisesRegex(ValueError, 'Shared new identity'):
            maintenance.preserve(self.base, r, {'Wikidata'})

    def test_incremental_missing_audit_does_not_consume_new_anchor(self):
        initial, state, stats = maintenance.typed_incremental(self.base, self.idx, {}, None)
        self.assertEqual(self.base, initial)
        self.assertEqual(stats['seeded'], 2)
        r = deepcopy(self.base)
        r['artists']['beta']['anchors']['apple'] = '123'
        latest, next_state, stats = maintenance.typed_incremental(
            r, self.idx, {'typed_signatures': state}, None)
        self.assertEqual(r, latest)
        self.assertEqual(state, next_state)
        self.assertEqual(stats['audit_unavailable'], 1)

    def test_cached_only_replay_and_quality_audit(self):
        original = deepcopy(self.base)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            result, stats = maintenance.run(self.base, self.idx, d/'cache', d/'out',
                                            cached_only=True)
            self.assertEqual(result, original)
            self.assertEqual(self.base, original)
            self.assertEqual(stats['existing_links_changed'], 0)
            self.assertEqual(stats['added_links'], 0)
            self.assertTrue((d/'out'/'quality-audit.json').is_file())
            self.assertTrue((d/'cache'/'state.json').is_file())

    def test_review_holds_and_single_sources_not_automatically_published(self):
        old = payload([('bones','Bones'), ('alpha','Alpha')])
        w = deepcopy(old)
        w['artists']['bones']['links']['facebook'] = entry_link(
            'https://www.facebook.com/TeamSESH','Wikidata',['exact ID'])
        w['artists']['alpha']['links']['instagram'] = entry_link(
            'https://www.instagram.com/alpha','Wikidata',['exact ID'])
        result, queue = maintenance.combine(old,w,old,old)
        self.assertEqual(result,old)
        self.assertEqual({q['slug']:q['status'] for q in queue},
                         {'alpha':'review_single_provider','bones':'review_hold: TeamSESH shared collective account'})

    def test_dual_provider_agreement_and_official_direct_proof(self):
        old = deepcopy(self.base)
        w,t,o = deepcopy(old),deepcopy(old),deepcopy(old)
        w['artists']['alpha']['links']['facebook'] = entry_link(
            'https://www.facebook.com/alpha','Wikidata',['exact ID'])
        t['artists']['alpha']['links']['facebook'] = entry_link(
            'https://facebook.com/alpha/','MusicBrainz CC0 core snapshot',['typed link'])
        o['artists']['beta']['links']['instagram'] = entry_link(
            'https://www.instagram.com/beta','Verified official website structured profiles',['sameAs'])
        r,queue = maintenance.combine(old,w,t,o)
        self.assertEqual(r['artists']['alpha']['links']['facebook']['source'],'Wikidata and MusicBrainz CC0 agreement')
        self.assertIn('instagram',r['artists']['beta']['links'])
        o['artists']['alpha']['links']['facebook'] = entry_link(
            'https://www.facebook.com/competing','Verified official website structured profiles',['sameAs'])
        r,queue = maintenance.combine(old,w,t,o)
        self.assertNotIn('facebook',r['artists']['alpha']['links'])

    def test_audit_marks_existing_shared_links_without_modifying_them(self):
        r = deepcopy(self.base)
        r['artists']['beta']['links']['website'] = r['artists']['alpha']['links']['website']
        audit = maintenance.structural_audit(r)
        self.assertEqual(1, len(audit['shared']))
        self.assertEqual(['alpha', 'beta'], audit['shared'][0]['owners'])
        self.assertEqual(2, audit['linked'])
        self.assertEqual(r, maintenance.preserve(r, deepcopy(r), {'Wikidata'}))


if __name__ == '__main__':
    unittest.main()
