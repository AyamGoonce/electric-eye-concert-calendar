import json
import unittest
from unittest.mock import patch
from scripts import artist_official_site_profiles as site
from scripts.artist_external_links import entry_link


def markup(nodes):
    return '<script type="application/ld+json">' + json.dumps(nodes) + '</script>'


def node(name='Alpha', url='https://alpha.example/', **kwargs):
    return {'@type':'MusicGroup','name':name,'url':url,'sameAs':['https://www.facebook.com/alpha'],**kwargs}


class WebsiteTests(unittest.TestCase):
    def test_exact_typed_artist_website_only(self):
        self.assertEqual({'facebook':'https://www.facebook.com/alpha'},site.extract(markup({'@graph':[node()]}),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(markup(node(name='Beta')),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(markup(node(url='https://beta.example/')),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(markup(node(**{'@type':'Organization'})),'https://alpha.example/',['Alpha']))

    def test_shared_and_nonprofile_urls_rejected(self):
        self.assertEqual({},site.extract(markup([node(),node()]),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(markup(node(sameAs=['https://www.facebook.com/alpha','https://www.facebook.com/wrong','https://www.youtube.com/watch?v=abc'])),'https://alpha.example/',['Alpha']))


    def test_explicit_rel_me_requires_exact_artist_title_and_no_conflict(self):
        def html(title, link):
            return '<title>'+title+'</title>'+link
        me='<a rel="me noopener" href="https://www.instagram.com/alpha">IG</a>'
        self.assertEqual({'instagram':'https://www.instagram.com/alpha'},site.extract(html('Alpha | Official Website',me),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(html('Alpha tribute band',me),'https://alpha.example/',['Alpha']))
        self.assertEqual({},site.extract(html('Alpha',me.replace('rel="me noopener"','rel="noopener"')),'https://alpha.example/',['Alpha']))
        conflict=markup(node(sameAs=['https://www.instagram.com/other']))
        self.assertEqual({},site.extract(html('Alpha',me)+conflict,'https://alpha.example/',['Alpha']))

    def test_robots_and_redirect_refused(self):
        calls=[]
        def fetch(url,**kwargs):
            calls.append(url)
            return 200,'text/plain',None,'User-agent: *\nDisallow: /'
        self.assertEqual((None,'robots_disallowed'),site.read_website('https://alpha.example/',fetch))
        self.assertEqual(['https://alpha.example/robots.txt'],calls)
        self.assertEqual((None,'robots_unavailable'),site.read_website('https://alpha.example/',lambda *a,**k:(302,'','https://unknown.example/','')))
        self.assertEqual((None,'robots_unreadable'),site.read_website('https://alpha.example/',lambda *a,**k:(200,'text/html',None,'<html></html>')))
        self.assertFalse(site.direct_root('https://alpha.bandcamp.com/'))
        self.assertFalse(site.direct_root('https://label.example/artists/alpha'))

    def test_ssrf_private_address_refused(self):
        with patch.object(site.socket,'getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',443))]):
            with self.assertRaisesRegex(ValueError,'Non-public'):
                site.public_addresses('alpha.example')

    def test_unique_reviewed_root_selection(self):
        web=entry_link('https://alpha.example/','Editorial review',['independent'],manual=True)
        r={'artists':{'alpha':{'name':'Alpha','anchors':{'website':web['url']},'links':{'website':web}}}}
        i={'artists':[{'slug':'alpha','canonicalName':'Alpha'}]}
        self.assertEqual({'alpha':(web['url'],['Alpha'])},site.select(r,i))
        web['confidence']='corroborated'
        self.assertEqual({},site.select(r,i))


if __name__=='__main__':
    unittest.main()
