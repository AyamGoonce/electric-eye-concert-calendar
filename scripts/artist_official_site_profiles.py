"""Conservative artist-owned HTTPS website structured profile discovery.

Read public JSON-LD sameAs or explicit rel=me identity links only, never
social-platform pages or scripts. A unique, independently reviewed root
website and an exact named artist entity or matching page title are required. Respect robots and refuse
redirects to unverified hosts, private network addresses or oversized content.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import timedelta
import http.client
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from scripts.artist_external_links import PLATFORMS, normalized, safe_url, entry_link
from scripts.artist_wikidata_crossrefs import link_key
from scripts.artist_wikidata_site_crossrefs import site_key
from scripts.artist_wikidata_exact_ids import TODAY, write_json

AGENT = 'ElectricEyeArtistLinks'
UA = AGENT + '/1.0 (+https://www.electriceyerock.com/p/contact-us.html)'
HOSTED = {'bandcamp.com','wixsite.com','wordpress.com','blogspot.com',
          'squarespace.com','linktr.ee','linktree.com','beacons.ai',
          'soundcloud.com','discogs.com','allmusic.com','last.fm',
          'songkick.com','bandsintown.com','reverbnation.com',
          'facebook.com','instagram.com','youtube.com','apple.com',
          'spotify.com','musicbrainz.org','wikidata.org','wikipedia.org',
          'metal-archives.com','github.io','notion.site','carrd.co'}
MAX_BODY = 600_000


def direct_root(url):
    k = site_key(url)
    if not k or k[1]:
        return False
    host = k[0]
    return not any(host == h or host.endswith('.'+h) for h in HOSTED)


def public_addresses(host):
    addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError('Non-public website destination')
    return addresses


class PinnedHTTPS(http.client.HTTPSConnection):
    """Connect to a checked public address, retaining TLS hostname verification."""
    def connect(self):
        addresses = public_addresses(self.host)
        last = None
        for ip in addresses:
            try:
                raw = socket.create_connection((ip, self.port), self.timeout)
                try:
                    self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
                    return
                except BaseException:
                    raw.close()
                    raise
            except OSError as exc:
                last = exc
        raise last or OSError('No public destination')


def get(url, *, max_body=MAX_BODY):
    u = urlsplit(url)
    if (u.scheme != 'https' or u.username or u.password or u.port or u.query or u.fragment
            or not u.hostname or not safe_url('website', url)):
        raise ValueError('Unsafe website request')
    connection = PinnedHTTPS(u.hostname, timeout=6, context=ssl.create_default_context())
    try:
        connection.request('GET', u.path or '/', headers={'User-Agent': UA, 'Accept': 'text/html,text/plain,application/xhtml+xml', 'Accept-Encoding': 'identity'})
        response = connection.getresponse()
        status, ctype, location = response.status, response.getheader('Content-Type',''), response.getheader('Location')
        if status != 200:
            return status, ctype, location, ''
        if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
            raise ValueError('Unexpected content encoding')
        if not (ctype.lower().startswith(('text/html','text/plain','application/xhtml+xml'))):
            raise ValueError('Unexpected website content type')
        raw = response.read(max_body + 1)
        if len(raw) > max_body:
            raise ValueError('Website response too large')
        return status, ctype, location, raw.decode('utf-8', errors='replace')
    finally:
        connection.close()


def read_website(url, fetch=get):
    # No redirect following, including redirects of robots.txt. A moved site
    # requires independently verified evidence before becoming a new anchor.
    if not direct_root(url):
        return None, 'not_independent_root'
    u = urlsplit(url)
    robots_url = 'https://' + u.hostname + '/robots.txt'
    status, robots_type, _, raw = fetch(robots_url, max_body=100_000)
    if status == 200:
        if not robots_type.lower().startswith("text/plain"):
            return None, "robots_unreadable"
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(raw.splitlines())
        if not parser.can_fetch(AGENT, url):
            return None, 'robots_disallowed'
        delay = parser.crawl_delay(AGENT) or 0
        if delay > 5:
            return None, 'robots_crawl_delay_deferred'
        time.sleep(max(0.5, delay))
    elif status not in (404,410):
        return None, 'robots_unavailable'
    status, ctype, _, raw = fetch(url)
    if status != 200:
        return None, 'http_' + str(status)
    if not ctype.lower().startswith(('text/html','application/xhtml+xml')):
        return None, 'not_html'
    return raw, 'ok'


class JsonLD(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values, self.buffer = [], None
        self.titles, self.title_buffer, self.me_links = [], None, []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = dict(attrs)
        if tag == 'script' and (a.get('type') or '').lower() == 'application/ld+json':
            self.buffer = []
        if tag == 'title':
            self.title_buffer = []
        if tag == 'meta' and a.get('property') == 'og:title' and a.get('content'):
            self.titles.append(a['content'])
        if tag in {'a','link'} and 'me' in (a.get('rel') or '').lower().split() and a.get('href'):
            self.me_links.append(a['href'])

    def handle_data(self, data):
        if self.buffer is not None:
            self.buffer.append(data)
        if self.title_buffer is not None:
            self.title_buffer.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == 'script' and self.buffer is not None:
            self.values.append(''.join(self.buffer))
            self.buffer = None
        if tag.lower() == 'title' and self.title_buffer is not None:
            self.titles.append(''.join(self.title_buffer))
            self.title_buffer = None


def nodes(value):
    # Limit traversal of arbitrary JSON-LD; nested MusicGroup/Person nodes may
    # appear as publisher/member/author, not the site's primary subject. Only
    # top-level and @graph entries qualify.
    if isinstance(value, list):
        for v in value:
            yield from nodes(v)
    elif isinstance(value, dict):
        yield value
        if isinstance(value.get('@graph'), list):
            yield from nodes(value['@graph'])


def extract(html, url, names):
    p = JsonLD()
    p.feed(html)
    wanted = {normalized(n) for n in names}
    matches = []
    for raw in p.values[:30]:
        try:
            values = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        for obj in nodes(values):
            types = obj.get('@type', [])
            types = [types] if isinstance(types, str) else types
            valid_type = isinstance(types, list) and any(t in {'Person','MusicGroup','PerformingGroup',
                'https://schema.org/Person','https://schema.org/MusicGroup','https://schema.org/PerformingGroup'} for t in types)
            if not valid_type or normalized(obj.get('name')) not in wanted:
                continue
            if site_key(obj.get('url')) != site_key(url):
                continue
            same = obj.get('sameAs', [])
            if isinstance(same, str):
                same = [same]
            if not isinstance(same, list):
                continue
            profiles = defaultdict(set)
            for raw_url in same:
                if isinstance(raw_url, str):
                    for platform in ('facebook','instagram','youtube','appleMusic'):
                        if safe_url(platform, raw_url):
                            profiles[platform].add(raw_url)
            if profiles:
                matches.append(profiles)
    if len(matches) > 1:
        return {}
    # rel=me is an explicit identity relationship, not an ordinary outbound
    # social link. Require an exact artist title on this independently reviewed
    # artist root, rather than a handle or substring guess.
    me = defaultdict(set)
    title_names = {normalized(x) for t in p.titles
                   for x in re.split(r'\s*[|–—]\s*|\s+-\s+', t)}
    allowed_titles = wanted | {n + ' official website' for n in wanted} | {n + ' official site' for n in wanted}
    if title_names & allowed_titles:
        for raw_url in p.me_links:
            for platform in ('facebook','instagram','youtube','appleMusic'):
                if safe_url(platform, raw_url):
                    me[platform].add(raw_url)
    combined = defaultdict(set)
    for profiles in matches + [me]:
        for platform, urls in profiles.items():
            combined[platform].update(urls)
    # Any conflict between explicit source signals is deferred for that slot.
    return {k: sorted(v)[0] for k,v in combined.items()
            if len({link_key(k,u) for u in v}) == 1}


def select(registry, index):
    names = {a['slug']:a for a in index['artists'] if not a.get('hideFromArtistIndex')}
    owner = defaultdict(set)
    for slug, record in registry['artists'].items():
        if k := site_key(record['links'].get('website',{}).get('url')):
            owner[k].add(slug)
    plans = {}
    for slug, r in registry['artists'].items():
        a = names.get(slug)
        web = r['links'].get('website', {})
        url = web.get('url')
        if (len(r['links']) == len(PLATFORMS) or not a or a['canonicalName'] != r['name']
                or not direct_root(url) or owner[site_key(url)] != {slug}
                or r.get('anchors',{}).get('website') != url
                or web.get('source') not in {'Editorial review','Electric Eye reviewed website'}
                or web.get('confidence') != 'verified'):
            continue
        plans[slug] = (url, [r['name'], *a.get('aliases',[])])
    return plans


def fresh(entry, url, names):
    if not entry or entry.get('site') != url or entry.get('names') != names or entry.get('extractorVersion') != 2:
        return False
    # Provider unavailability is retried later, not treated as a definitive absence.
    days = 30 if entry.get('profiles') else 7
    return entry.get('checkedOn','') >= (TODAY-timedelta(days=days)).isoformat()


def collect(plans, cache, path, *, max_sites=12, read=read_website):
    stats = Counter()
    due = sorted((s,u,n) for s,(u,n) in plans.items() if not fresh(cache.get(s),u,n))[:max_sites]
    for slug,url,names in due:
        try:
            raw,status = read(url)
            profiles = extract(raw,url,names) if raw else {}
        except (OSError, ValueError, http.client.HTTPException, RecursionError) as exc:
            status = 'deferred_' + type(exc).__name__
            profiles = {}
        cache[slug] = {'site':url,'names':names,'extractorVersion':2,'checkedOn':TODAY.isoformat(),'status':status,'profiles':profiles}
        write_json(path, cache)
        stats[status] += 1
        stats['checked'] += 1
        stats['with_structured_profiles'] += bool(profiles)
        time.sleep(0.5)
    return dict(stats)


def apply(registry, plans, cache):
    out = deepcopy(registry)
    owners = defaultdict(set)
    proposed = {}
    for slug,r in registry['artists'].items():
        for p,v in r['links'].items():
            owners[link_key(p,v['url'])].add(slug)
        if aid := r.get('anchors',{}).get('apple'):
            owners['appleMusic',aid].add(slug)
    for slug,(url,names) in plans.items():
        e = cache.get(slug)
        if not fresh(e,url,names):
            continue
        r = registry['artists'][slug]
        profiles = {p:u for p,u in e.get('profiles',{}).items() if p not in r['links'] and safe_url(p,u)}
        if 'appleMusic' in profiles and r.get('anchors',{}).get('apple') not in (None,link_key('appleMusic',profiles['appleMusic'])[-1]):
            profiles.pop('appleMusic')
        for p,u in profiles.items():
            owners[link_key(p,u)].add(slug)
        proposed[slug]=(url,profiles)
    stats=Counter()
    for slug,(site,profiles) in proposed.items():
        for p,u in profiles.items():
            if owners[link_key(p,u)] != {slug}:
                stats['shared_rejected'] += 1
                continue
            out['artists'][slug]['links'][p] = entry_link(
                u,'Verified official website structured profiles',
                [site,'Explicit artist-specific structured identity relationship (JSON-LD sameAs or rel=me with exact artist title) on independently reviewed website'])
            stats['added_'+p]+=1
    return out,dict(stats)
