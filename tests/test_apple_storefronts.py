import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from scripts.apple_storefronts import (Catalogue, build_overlay, local_product, regional_card, Deferred)
from scripts.apple_read_pilot import toolbox_book_link, is_pilot_link

ART="https://is1-ssl.mzstatic.com/image/thumb/Music/example/100x100bb.jpg"
def album(i, country="us", aid="20044", name="Madonna", currency="USD"):
    return {"wrapperType":"collection","collectionType":"Album","artistId":aid,"artistName":name,
            "collectionId":i,"collectionName":"Album "+str(i),"collectionViewUrl":f"https://music.apple.com/{country}/album/{i}",
            "artworkUrl100":ART,"collectionPrice":8.99,"currency":currency}
def video(i,country="us",aid="20044"):
    return {"kind":"music-video","artistId":aid,"artistName":"Madonna","trackId":i,"trackName":"Video",
            "trackViewUrl":f"https://music.apple.com/{country}/music-video/{i}","artworkUrl100":ART}
def book(i, name="Madonna", title="Madonna's Music",country="us",description="Madonna's pop music and career as a singer."):
    return {"kind":"ebook","trackId":i,"artistName":name,"trackName":title,"description":description,
            "genres":["Music"],"trackViewUrl":f"https://books.apple.com/{country}/book/test/id{i}","artworkUrl100":ART}
def payload():
    return {"postId":"5790701607339442535","subject":{"title":"School Is Back in Session for Madonna","primaryArtists":["Madonna"]},
            "identity":{"level":"HIGH","artistId":"20044"},"categories":[{"category":"LISTEN","items":[
                {"title":"French album","appleArtistId":"20044","canonicalAppleUrl":"https://music.apple.com/fr/album/11","category":"LISTEN","mediaType":"Album","relevanceTier":"DIRECT","price":{"value":15,"currency":"EUR"}}
            ]}]}
class StorefrontTests(unittest.TestCase):
    def test_reviewed_sabbath_films_require_local_verification(self):
        from scripts.apple_storefronts import cached_tv_watch, rank_watch
        ident="umc.cmc.6edyapdrqmyo7cxyvomh81cpa"
        p={"postId":"1","subject":{"primaryArtists":["Black Sabbath"]},
           "identity":{"level":"HIGH","artistIds":{"Black Sabbath":"165907"}},"categories":[]}
        card={"stableId":ident,"category":"WATCH","mediaType":"Film","title":"Black Sabbath - Paranoid",
              "canonicalAppleUrl":"https://tv.apple.com/us/movie/black-sabbath-paranoid/"+ident,
              "url":"https://tv.apple.com/us/movie/black-sabbath-paranoid/"+ident,"artworkUrl":ART}
        state={"us|tv|"+ident:{"value":card,"expires":20},"gb|tv|"+ident:{"value":card,"expires":20}}
        c=Catalogue(state,now=10,max_requests=0)
        rows=cached_tv_watch(p,"us",c)
        self.assertEqual([x["stableId"] for x in rows],[ident])
        self.assertEqual(rows[0]["relevanceTier"],"DIRECT")
        self.assertEqual(cached_tv_watch(p,"gb",c),[])
        related=dict(card,creator="Deep Purple",stableId="123",discoverySource="GENRE_ARTIST_FILM",relevanceTier="CONTEXTUAL")
        self.assertEqual([x["stableId"] for x in rank_watch(p,rows+[related])],[ident])
        iommi=dict(p,subject={"primaryArtists":["Tony Iommi"]},
                   identity={"level":"HIGH","artistIds":{"Tony Iommi":"462585"},"repertoireArtistIds":{"Black Sabbath":"165907"}})
        self.assertEqual(cached_tv_watch(iommi,"us",c)[0]["discoverySource"],"REPERTOIRE_ARTIST")

    def test_satchvai_local_overlay_balances_both_local_catalogues(self):
        def row(i,name,aid):
            return album(i,aid=aid,name=name)
        p={"postId":"9026119614484493666","subject":{"primaryArtists":["Joe Satriani","Steve Vai"]},
           "identity":{"level":"HIGH","artistIds":{"Joe Satriani":"466941","Steve Vai":"465118"}},"categories":[]}
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            if q.get("entity")==["album"]:
                aid=q.get("id",[""])[0]
                if aid=="466941": return [row(11,"Joe Satriani",aid),row(12,"Joe Satriani",aid),row(13,"Joe Satriani",aid)]
                if aid=="465118": return [row(21,"Steve Vai",aid),row(22,"Steve Vai",aid),row(23,"Steve Vai",aid)]
            return []
        cache=Catalogue({},fetch=fetch,now=10,max_requests=50)
        overlay=build_overlay(p,"us",cache)
        cards=overlay["categories"][0]["items"]
        self.assertEqual([x["creator"] for x in cards],["Joe Satriani","Steve Vai"]*3)
        self.assertTrue(all("/us/" in x["canonicalAppleUrl"] for x in cards))

    def test_retired_overlay_is_removed_even_without_job(self):
        import gzip
        from scripts.apple_storefronts import run, write_overlay
        pid="9187717512217792694"
        with tempfile.TemporaryDirectory() as d:
            proof=Path(d)
            old=dict(payload(),postId=pid)
            keep=dict(payload(),postId="123")
            for p in (old,keep):
                (proof/("apple-payload-"+p["postId"]+".js")).write_text("window.__EE_APPLE_STATIC_PAYLOAD__="+json.dumps(p)+";")
            target=proof/"storefronts"
            write_overlay(target/"us"/(pid+".js"),old)
            write_overlay(target/"gb"/(pid+".js"),old)
            write_overlay(target/"us/123.js",keep)
            state={"queries":{},"jobs":{"us|"+pid:{"fingerprint":"old"},"us|123":{"fingerprint":"keep"}}}
            (target/"queue.json.gz").write_bytes(gzip.compress(json.dumps(state).encode()))
            run(proof,max_requests=0,max_posts=0)
            self.assertFalse((target/"us"/(pid+".js")).exists())
            self.assertFalse((target/"gb"/(pid+".js")).exists())
            self.assertTrue((target/"us/123.js").exists())
            current=json.loads(gzip.decompress((target/"queue.json.gz").read_bytes()))
            self.assertNotIn("us|"+pid,current["jobs"])
            self.assertIn("us|123",current["jobs"])
    def test_focused_playlist_local_catalogue_and_partial_retention(self):
        from scripts.apple_storefronts import publish_cached_playlist_focus, write_overlay, editorial_subject_fingerprint
        p=payload()
        p["postId"]="123"
        p["subject"]={"title":"Friday's Playlist: Tribute","primaryArtists":["Cover Band","Madonna"],
                      "playlistArtists":["Cover Band"],"editorialPrimaryArtists":["Madonna"]}
        p["identity"]={"level":"HIGH","source":"PLAYLIST_TRACKLIST","artistIds":{"Cover Band":"77","Madonna":"20044"}}
        p["categories"]=[{"category":"LISTEN","items":[
            {"stableId":"12","title":"Cover album","creator":"Cover Band","appleArtistId":"77","mediaType":"Album","relevanceTier":"DIRECT","url":"https://music.apple.com/fr/album/12"},
            {"stableId":"11","title":"Subject album","creator":"Madonna","appleArtistId":"20044","mediaType":"Album","relevanceTier":"DIRECT","url":"https://music.apple.com/fr/album/11"}
        ]}]
        calls=[]
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            calls.append(q)
            if q.get("id")==["11,12"]: return [album(11),album(12,aid="77",name="Cover Band")]
            if q.get("entity")==["album"]: return [album(11),album(13),album(14)]
            return []
        cache=Catalogue({},fetch=fetch,now=1,max_requests=20)
        overlay=build_overlay(p,"us",cache)
        rows=overlay["categories"][0]["items"]
        self.assertEqual([r["creator"] for r in rows],["Madonna","Madonna","Madonna","Cover Band"])
        self.assertFalse(any(q.get("id")==["77"] or (q.get("term")==["Cover Band"] and q.get("media") in (["music"],["movie"])) for q in calls))
        previous=dict(overlay,subject=dict(overlay["subject"]))
        previous["subject"].pop("editorialPrimaryArtists")
        previous["categories"]=[{"category":"LISTEN","items":[rows[-1]]}]
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            path=target/"us"/"123.js"
            write_overlay(path,previous)
            jobs={"us|123":{"partialCount":1,"partialSubjectFingerprint":editorial_subject_fingerprint(previous)}}
            n=len(calls)
            self.assertEqual(publish_cached_playlist_focus({"123":p},jobs,cache,target,2,("us",)),1)
            raw=path.read_text().split("window.__eeAppleRegionalReceive(",1)[1]
            updated=json.JSONDecoder().raw_decode(raw)[0]
            self.assertEqual([r["creator"] for r in updated["categories"][0]["items"]],["Madonna","Madonna","Madonna","Cover Band"])
            self.assertEqual(len(calls),n)
            self.assertEqual(jobs["us|123"]["partialCount"],4)
            self.assertNotIn("fingerprint",jobs["us|123"])

    def test_strict_country_id_and_artwork(self):
        self.assertTrue(local_product("https://music.apple.com/us/album/11","us","11"))
        self.assertFalse(local_product("https://music.apple.com/fr/album/11","us","11"))
        self.assertFalse(local_product("https://music.apple.com.evil.example/us/album/11","us","11"))
        self.assertIsNone(regional_card(album(11,"fr"),"us","LISTEN","album"))
        self.assertIsNone(regional_card(dict(album(11),artworkUrl100="https://evil.example/x"),"us","LISTEN","album"))
        c=regional_card(album(11),"us","LISTEN","album")
        self.assertEqual(c["price"]["currency"],"USD")
        self.assertIn("at=1010lScn",c["url"])
        self.assertIn("app=music",c["url"])

    def test_shared_local_discovery_and_filtering(self):
        calls=[]
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            self.assertEqual(q["country"],["us"])
            calls.append(url)
            if q.get("id")==["11"]:
                return [album(11)]
            if q.get("entity")==["album"]:
                return [album(11),album(12),album(13),album(14,"fr"),album(15,aid="999"),album(16,name="Wrong Artist")]
            if q.get("entity")==["musicVideo"]:
                return [video(21)]
            if q.get("entity")==["ebook"]:
                return [book(31),book(32),book(33,name="Madonna Gauding",title="Meditation",description="A meditation guide with music."),book(34,country="fr")]
            return []
        cache=Catalogue({},fetch=fetch,now=10,max_requests=30)
        one=build_overlay(payload(),"us",cache)
        grouped={g["category"]:g["items"] for g in one["categories"]}
        self.assertEqual({i["stableId"] for i in grouped["LISTEN"]},{"11","12","13"})
        self.assertEqual(grouped["LISTEN"][0]["price"]["currency"],"USD")
        self.assertEqual([i["stableId"] for i in grouped["READ"]],["31"])
        self.assertTrue(is_pilot_link(grouped["READ"][0]["url"],"us"))
        self.assertEqual(grouped["WATCH"][0]["storefront"],"US")
        n=len(calls)
        two=build_overlay(payload(),"us",cache)
        self.assertEqual(one,two)
        self.assertEqual(n,len(calls))

    def test_no_blind_translation_and_no_books_outside_pilot(self):
        p=payload(); p["postId"]="123"
        p["identity"]={}
        cache=Catalogue({},fetch=lambda _:[],now=10)
        self.assertEqual(build_overlay(p,"gb",cache)["categories"],[])
        self.assertIsNone(toolbox_book_link("https://books.apple.com/us/book/life/id123",123))
        self.assertTrue(is_pilot_link(toolbox_book_link("https://books.apple.com/us/book/life/id123",123,"us"),"us"))

    def test_failure_does_not_finalize_empty_or_lose_cache(self):
        def fail(_): raise OSError("Temporary")
        c=Catalogue({},fetch=fail,now=10,max_requests=2)
        with self.assertRaises(Deferred): build_overlay(payload(),"us",c)
        self.assertEqual(c.state,{})
        self.assertEqual(c.remaining,1)

    def test_cross_article_seed_publishes_verified_partial_without_completing_full_job(self):
        from scripts.apple_storefronts import seed_regional_products, publish_cached_coverage
        p=payload()
        p["postId"]="1"
        p["categories"][0]["items"][0]["canonicalAppleUrl"]="https://music.apple.com/fr/album/11"
        q=json.loads(json.dumps(p))
        q["postId"]="2"
        q["categories"][0]["items"][0]["canonicalAppleUrl"]="https://music.apple.com/fr/album/12"
        payloads={"1":p,"2":q}
        calls=[]
        def fetch(url):
            params=parse_qs(urlsplit(url).query)
            calls.append(params)
            return [album(11),album(12),album(13,"fr")]
        cache=Catalogue({},fetch=fetch,now=10,max_requests=4)
        jobs={}
        self.assertEqual(seed_regional_products(payloads,jobs,cache,2,countries=("us",)),1)
        self.assertEqual(len(calls),1)
        self.assertEqual(set(calls[0]["id"][0].split(",")),{"11","12"})
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            self.assertEqual(publish_cached_coverage(payloads,jobs,cache,target,10,countries=("us",)),2)
            self.assertEqual(len(calls),1)
            for pid in payloads:
                raw=(target/"us"/(pid+".js")).read_text()
                overlay=json.JSONDecoder().raw_decode(raw.split("window.__eeAppleRegionalReceive(",1)[1])[0]
                self.assertEqual(overlay["regionalAvailability"],"CATALOGUE_VERIFIED_PARTIAL")
                self.assertEqual(overlay["categories"][0]["items"][0]["price"]["currency"],"USD")
                self.assertIn("at=1010lScn",overlay["categories"][0]["items"][0]["url"])
                self.assertNotIn("fingerprint",jobs["us|"+pid])
            self.assertEqual(publish_cached_coverage(payloads,jobs,cache,target,10,countries=("us",)),0)
            # Do not replace a fully published article with a partial version.
            jobs["us|1"]["fingerprint"]="complete"
            self.assertEqual(publish_cached_coverage(payloads,jobs,cache,target,10,countries=("us",)),0)

    def test_corrected_subject_is_seeded_even_if_prior_partial_has_many_cards(self):
        from scripts.apple_storefronts import seed_regional_products
        p=payload()
        p["postId"]="1"
        jobs={"us|1":{"partialCount":20,"partialSubjectFingerprint":"old-incorrect-subject"}}
        calls=[]
        def fetch(url):
            calls.append(parse_qs(urlsplit(url).query))
            return [album(11)]
        cache=Catalogue({},fetch=fetch,now=10,max_requests=4)
        self.assertEqual(seed_regional_products({"1":p},jobs,cache,2,countries=("us",)),1)
        self.assertEqual(calls[0]["id"],["11"])

    def test_repertoire_documentary_discovered_in_local_store_without_french_card(self):
        from scripts.apple_storefronts import seed_repertoire_films, publish_cached_coverage
        p={"postId":"123","subject":{"primaryArtists":["Example Project"]},
           "identity":{"level":"HIGH","artistIds":{"Example Project":"111"},
                       "repertoireArtistIds":{"Example Band":"222"}},"categories":[]}
        movie={"kind":"feature-movie","trackId":555,"trackName":"Example Band at 50","artistName":"Director",
               "trackViewUrl":"https://itunes.apple.com/us/movie/example-band/id555",
               "artworkUrl100":ART,"longDescription":"What began as a movie about the notorious rock group Example Band became a music documentary."}
        unrelated=dict(movie,trackId=556,trackName="Another film",trackViewUrl="https://itunes.apple.com/us/movie/other/id556",
                       longDescription="The soundtrack contains a track by Example Band.")
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            self.assertEqual(q.get("term"),["Example Band"])
            return [movie,unrelated]
        cache=Catalogue({},fetch=fetch,now=10,max_requests=4)
        self.assertEqual(seed_repertoire_films({"123":p},cache,2,countries=("us",)),1)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(publish_cached_coverage({"123":p},{},cache,Path(tmp),10,countries=("us",)),1)
            raw=(Path(tmp)/"us/123.js").read_text()
            overlay=json.JSONDecoder().raw_decode(raw.split("window.__eeAppleRegionalReceive(",1)[1])[0]
            watch=overlay["categories"][0]["items"]
            self.assertEqual([x["stableId"] for x in watch],["555"])
            self.assertEqual(watch[0]["discoverySource"],"REPERTOIRE_ARTIST")
            self.assertEqual(watch[0]["creator"],"Example Band")
            self.assertIn("at=1010lScn",watch[0]["url"])

    def test_regional_cached_hungarian_removed_even_without_new_search(self):
        from scripts.apple_storefronts import publish_completed_read, write_overlay, editorial_subject_fingerprint
        from scripts.apple_read_pilot import book_card
        p={"postId":"123","subject":{"primaryArtists":["Ozzy Osbourne"]},
           "identity":{"level":"HIGH","artistIds":{"Ozzy Osbourne":"121724"}},"categories":[]}
        good=book_card(book(401058782,name="Ozzy Osbourne",title="I Am Ozzy"),"Ozzy Osbourne","artist","ebook","us")
        bad=[]
        for ident,title in (("1578759881","Bízz bennem, a nevem dr. Ozzy"),("6807838929","Utolsó kenet")):
            url=f"https://books.apple.com/us/book/test/id{ident}"
            bad.append(dict(good,stableId=ident,title=title,language="en",url=toolbox_book_link(url,ident,"us"),canonicalAppleUrl=url))
        for job in ({"fingerprint":"complete","subjectFingerprint":editorial_subject_fingerprint(p)},{"partialCount":3}):
            with tempfile.TemporaryDirectory() as tmp:
                target=Path(tmp)
                path=target/"us/123.js"
                write_overlay(path,dict(p,categories=[{"category":"READ","items":[good,*bad]}]))
                cache=Catalogue({},now=10,max_requests=0)
                self.assertEqual(publish_completed_read({"123":p},{"us|123":job},cache,target,10,countries=("us",)),1)
                overlay=json.JSONDecoder().raw_decode(path.read_text().split("window.__eeAppleRegionalReceive(",1)[1])[0]
                self.assertEqual(overlay["categories"][0]["items"],[good])

    def test_sitewide_regional_repertoire_books_enrich_completed_overlay(self):
        from scripts.apple_storefronts import seed_regional_books, publish_completed_read, write_overlay, editorial_subject_fingerprint
        p={"postId":"123","subject":{"primaryArtists":["Example Project"]},
           "identity":{"level":"HIGH","artistIds":{"Example Project":"111"},
                       "repertoireArtistIds":{"Example Band":"222"}},"categories":[]}
        good=book(61,name="Author",title="Example Band",description="A history of the rock group Example Band.")
        wrong=book(62,name="Author",title="Example Band",country="fr",description="A history of the rock group Example Band.")
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            self.assertEqual(q["term"],["Example Band"])
            return [good,wrong] if q["entity"]==["ebook"] else []
        cache=Catalogue({},fetch=fetch,now=10,max_requests=2)
        self.assertEqual(seed_regional_books({"123":p},cache,2,countries=("us",)),2)
        jobs={"us|123":{"fingerprint":"complete","subjectFingerprint":editorial_subject_fingerprint(p)}}
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            path=target/"us/123.js"
            existing={"category":"WATCH","items":[{"title":"Existing movie"}]}
            write_overlay(path,dict(p,categories=[existing]))
            self.assertEqual(publish_completed_read({"123":p},jobs,cache,target,10,countries=("us",)),1)
            overlay=json.JSONDecoder().raw_decode(path.read_text().split("window.__eeAppleRegionalReceive(",1)[1])[0]
            self.assertEqual(overlay["categories"][0],existing)
            rows=overlay["categories"][1]["items"]
            self.assertEqual([x["stableId"] for x in rows],["61"])
            self.assertEqual(rows[0]["discoverySource"],"REPERTOIRE_ARTIST")
            self.assertTrue(is_pilot_link(rows[0]["url"],"us"))
            self.assertEqual(cache.remaining,0)
            self.assertEqual(publish_completed_read({"123":p},jobs,cache,target,10,countries=("us",)),0)

    def test_watch_queue_completes_shared_artist_and_fans_out_regional_only_products(self):
        from scripts.apple_storefronts import seed_artist_watch, publish_artist_watch, watch_coverage, write_overlay
        p=payload()
        p["postId"]="123"
        q=dict(p,postId="456")
        calls=[]
        def fetch(url):
            params=parse_qs(urlsplit(url).query)
            calls.append(params)
            if params.get("entity")==["musicVideo"]:
                if "id" in params:
                    return [video(21),video(22),video(23)]
                return [video(24),video(99,aid="999"),video(98,country="fr")]
            if params.get("term")==["Madonna concert"]:
                return [{"kind":"feature-movie","trackId":555,"trackName":"Madonna Live",
                         "artistName":"Director","trackViewUrl":"https://itunes.apple.com/us/movie/id555",
                         "artworkUrl100":ART,"longDescription":"Madonna performs live in concert."}]
            return []
        cache=Catalogue({},fetch=fetch,now=10,max_requests=20)
        payloads={"123":p,"456":q}
        self.assertEqual(seed_artist_watch(payloads,cache,10,countries=("us",)),4)
        self.assertEqual(len(calls),4)
        self.assertEqual(watch_coverage(p,"us",cache),(4,4))
        self.assertEqual(seed_artist_watch(payloads,cache,10,countries=("us",)),0)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            jobs={}
            for pid in payloads:
                old=dict(payloads[pid],storefront="US",categories=[{"category":"WATCH","items":[
                    {"stableId":"88","title":"Genre peer","creator":"Unrelated artist",
                     "url":"https://tv.apple.com/us/movie/id88","storefront":"US",
                     "discoverySource":"GENRE_ARTIST_FILM","relevanceTier":"CLOSELY_RELATED"}]}])
                write_overlay(target/"us"/(pid+".js"),old)
            changed,metrics=publish_artist_watch(payloads,jobs,cache,target,10,("us",))
            self.assertEqual(changed,2)
            self.assertEqual(metrics["us"]["complete"],2)
            self.assertEqual(metrics["us"]["regionalNewProducts"],10)
            for pid in payloads:
                raw=(target/"us"/(pid+".js")).read_text().split("window.__eeAppleRegionalReceive(",1)[1]
                updated=json.JSONDecoder().raw_decode(raw)[0]
                watch=next(g["items"] for g in updated["categories"] if g["category"]=="WATCH")
                self.assertEqual({i["stableId"] for i in watch},{"21","22","23","24","555"})
                self.assertNotIn("fingerprint",jobs["us|"+pid])
            self.assertEqual(len(calls),4)
            self.assertEqual(publish_artist_watch(payloads,jobs,cache,target,11,("us",))[0],0)

    def test_regional_tv_filmography_requires_local_reciprocal_subject_evidence(self):
        from scripts.apple_storefronts import seed_local_tv_catalogues, publish_artist_watch, TVMetadata
        p=payload()
        person="umc.cpc.1234567890123456789012"
        direct="umc.cmc.1234567890123456789012"
        unrelated="umc.cmc.2234567890123456789012"
        missing="umc.cmc.3234567890123456789012"
        parser=TVMetadata("us")
        parser.feed(f'<a href="/us/person/madonna/{person}">Madonna</a><a href="/fr/movie/other/{missing}">Other</a><a href="/us/movie/madonna/{direct}">Film</a>')
        self.assertEqual(parser.people,{person})
        self.assertEqual(parser.movies,{direct})
        def people(country,ident):
            self.assertEqual((country,ident),("us",person))
            return {"title":"Madonna","movies":[direct,unrelated,missing]}
        def film(country,ident):
            return {"stableId":ident,"category":"WATCH","mediaType":"Film",
                    "title":"Madonna Live" if ident!=unrelated else "Unrelated Drama",
                    "description":"An unrelated drama." if ident==unrelated else "Madonna performs live in concert.",
                    "canonicalAppleUrl":f"https://tv.apple.com/{country}/movie/{ident}",
                    "url":f"https://tv.apple.com/{country}/movie/{ident}",
                    "artworkUrl":ART,"storefront":country.upper(),
                    "tvPersonIds":[] if ident==missing else [person]}
        cache=Catalogue({},max_requests=10,now=10,people=people,tv=film)
        initial={p["postId"]:p}
        fr={"tvperson|20044":{"identityVersion":2,"person":person,"movies":[]}}
        self.assertEqual(seed_local_tv_catalogues(initial,cache,10,fr,countries=("us",)),1)
        self.assertEqual(seed_local_tv_catalogues(initial,cache,10,fr,countries=("us",)),3)
        self.assertEqual(seed_local_tv_catalogues(initial,cache,10,fr,countries=("us",)),0)
        with tempfile.TemporaryDirectory() as tmp:
            changed,metrics=publish_artist_watch(initial,{},cache,Path(tmp),10,("us",))
            self.assertEqual(changed,1)
            raw=(Path(tmp)/"us"/(p["postId"]+".js")).read_text().split("window.__eeAppleRegionalReceive(",1)[1]
            rows=next(g["items"] for g in json.JSONDecoder().raw_decode(raw)[0]["categories"] if g["category"]=="WATCH")
            self.assertEqual([r["stableId"] for r in rows],[direct])
            self.assertEqual(rows[0]["regionalDiscovery"],"APPLE_TV_FILMOGRAPHY")
            self.assertEqual(metrics["us"]["pending"],1)
            self.assertEqual(metrics["us"]["verifiedEmpty"],0)

    def test_watch_pending_is_not_verified_empty(self):
        from scripts.apple_storefronts import seed_artist_watch, publish_artist_watch
        p=payload()
        def fail(url):
            raise OSError("Temporary")
        c=Catalogue({},fetch=fail,now=10,max_requests=20)
        seed_artist_watch({p["postId"]:p},c,4,countries=("us",))
        with tempfile.TemporaryDirectory() as tmp:
            changed,metrics=publish_artist_watch({p["postId"]:p},{},c,Path(tmp),10,("us",))
            self.assertEqual(changed,0)
            self.assertEqual(metrics["us"]["pending"],1)
            self.assertEqual(metrics["us"]["verifiedEmpty"],0)
        self.assertEqual(seed_artist_watch({p["postId"]:p},c,4,countries=("us",)),0)

    def test_french_final_gate_removes_genre_only_films_from_named_artist(self):
        from scripts.apple_index_recovery import filter_structural_genre_fallback
        p=payload()
        p["categories"].append({"category":"WATCH","items":[
            {"title":"Genre-only film","discoverySource":"GENRE_ARTIST_FILM"},
            {"title":"Artist film","discoverySource":"VERIFIED_FILM_SUBJECT"}]})
        updated=filter_structural_genre_fallback(p)
        self.assertEqual(updated["categories"][-1]["items"],[{"title":"Artist film","discoverySource":"VERIFIED_FILM_SUBJECT"}])
        self.assertEqual(updated["categories"][0],p["categories"][0])

    def test_cached_genre_fallback_restored_to_completed_overlay(self):
        from scripts.apple_storefronts import publish_artist_watch, write_overlay, filter_watch_relevance
        p=payload()
        tv="umc.cmc.1234567890123456789012"
        peer={"title":"Genre documentary","creator":"Peer","discoverySource":"GENRE_ARTIST_FILM","relevanceScore":68,
              "mediaType":"Film","url":"https://tv.apple.com/fr/movie/"+tv}
        p["categories"].append({"category":"WATCH","items":[peer]})
        local=dict(peer,url="https://tv.apple.com/us/movie/"+tv,canonicalAppleUrl="https://tv.apple.com/us/movie/"+tv,storefront="US")
        prior=dict(p,storefront="US",categories=[p["categories"][0]])
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp);path=target/"us"/(p["postId"]+".js")
            write_overlay(path,prior)
            jobs={"us|"+p["postId"]:{"fingerprint":"complete"}}
            cache=Catalogue({"us|tv|"+tv:{"expires":100,"value":local}},now=10,max_requests=0)
            changed,_=publish_artist_watch({p["postId"]:p},jobs,cache,target,10,("us",))
            self.assertEqual(changed,1)
            updated=json.JSONDecoder().raw_decode(path.read_text().split("window.__eeAppleRegionalReceive(",1)[1])[0]
            self.assertEqual(updated["categories"][-1]["items"],[local])
            self.assertEqual(jobs["us|"+p["postId"]]["fingerprint"],"complete")
            self.assertEqual(cache.remaining,0)

    def test_regional_fallback_reserve_when_french_direct_film_unavailable(self):
        from scripts.apple_storefronts import publish_artist_watch, write_overlay
        p=payload()
        own="umc.cmc.1234567890123456789012"
        peer="umc.cmc.2234567890123456789012"
        direct={"title":"Madonna Concert","creator":"Madonna","discoverySource":"VERIFIED_FILM_SUBJECT",
                "mediaType":"Film","url":"https://tv.apple.com/fr/movie/"+own}
        fallback={"title":"Genre documentary","creator":"Peer","discoverySource":"GENRE_ARTIST_FILM",
                  "mediaType":"Film","url":"https://tv.apple.com/fr/movie/"+peer}
        p["categories"].append({"category":"WATCH","items":[direct]})
        p["_regionalGenreFallback"]=[fallback]
        local=dict(fallback,url="https://tv.apple.com/us/movie/"+peer,canonicalAppleUrl="https://tv.apple.com/us/movie/"+peer,storefront="US")
        cache=Catalogue({"us|tv|"+peer:{"expires":100,"value":local}},now=10,max_requests=0)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp);path=target/"us"/(p["postId"]+".js")
            prior=dict(p,storefront="US",categories=[p["categories"][0]])
            prior.pop("_regionalGenreFallback")
            write_overlay(path,prior)
            jobs={"us|"+p["postId"]:{"fingerprint":"complete"}}
            self.assertEqual(publish_artist_watch({p["postId"]:p},jobs,cache,target,10,("us",))[0],1)
            updated=json.JSONDecoder().raw_decode(path.read_text().split("window.__eeAppleRegionalReceive(",1)[1])[0]
            self.assertEqual(updated["categories"][-1]["items"],[local])
            self.assertNotIn("_regionalGenreFallback",updated)

    def test_regional_novel_direct_titles_rank_above_equal_score_french_titles(self):
        from scripts.apple_storefronts import rank_watch
        p=payload()
        shared={"canonicalAppleUrl":"https://music.apple.com/fr/music-video/21","relevanceTier":"DIRECT","relevanceScore":99}
        p["categories"].append({"category":"WATCH","items":[shared]})
        regional=dict(shared,canonicalAppleUrl="https://music.apple.com/us/music-video/22",regionalDiscovery="ARTIST_CATALOGUE")
        shared=dict(shared,canonicalAppleUrl="https://music.apple.com/us/music-video/21")
        self.assertEqual(rank_watch(p,[shared,regional]),[regional,shared])

    def test_browser_detection_and_payload_integrity(self):
        source=Path(__file__).resolve().parents[1]/"storefront/client.js"
        js="""const assert=require('assert');const a=require(process.argv[1]);
assert.equal(a.estimate('America/New_York',['fr-FR']),'us');
assert.equal(a.estimate('Europe/London',['en-US']),'gb');
assert.equal(a.estimate('Europe/Paris',['en-US']),'fr');
assert.equal(a.estimate('UTC',['en-CA']),'ca');
assert.equal(a.estimate('Asia/Tokyo',['en-US']),'jp');
assert.equal(a.estimate('UTC',['en']),'');
let p={postId:'123',storefrontVersion:1,storefront:'US',generatedAt:Date.now()/1000,categories:[{category:'LISTEN',items:[{storefront:'US',url:'https://geo.music.apple.com/us/album/1?at=1010lScn&app=music'}]}]};
assert(a.validOverlay(p,'us','123'));
assert(!a.validOverlay(p,'gb','123'));
assert(!a.validOverlay(p,'us','456'));
p.categories[0].items[0].url='https://geo.music.apple.com/fr/album/1?at=1010lScn';
assert(!a.validOverlay(p,'us','123'));
"""
        subprocess.run(["node","-e",js,str(source)],check=True)

if __name__=="__main__": unittest.main()

