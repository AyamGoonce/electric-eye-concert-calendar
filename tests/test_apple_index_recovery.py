"""Index-verified rescue must not confuse editorial headlines with artists."""
import json
import unittest
from unittest.mock import patch

from scripts.apple_index_recovery import find_index_artist, generate_artist_payload, load_artist_terms, repair_reviewed_ready, repair_indexed_festivals, REVIEWED_FESTIVAL_POSTS


class AppleArtistIndexRecoveryTests(unittest.TestCase):
    def test_eastwood_exclusive_theme_replaces_stale_genre_cards_and_seeds_missing(self):
        from scripts.apple_index_recovery import reviewed_theme_payloads
        pid = "4660191043949614347"
        bad = {"postId": pid, "subject": {"primaryArtists": ["Film"]},
               "identity": {"level": "MEDIUM"},
               "categories": [{"category": "LISTEN", "items": [{"creator": "AC/DC"}]},
                              {"category": "WATCH", "items": [{"creator": "Unrelated"}]}]}
        for best in ({pid: (None, bad)}, {}):
            payload = reviewed_theme_payloads(best, {}, exclusive_only=True,
                                              fetch=lambda url: "", now=1000)[pid]
            self.assertEqual(payload["subject"]["primaryArtists"], ["Clint Eastwood", "Ennio Morricone"])
            self.assertEqual(payload["identity"]["level"], "THEME_VERIFIED")
            groups = {g["category"]: g["items"] for g in payload["categories"]}
            self.assertEqual([i["stableId"] for i in groups["LISTEN"]], ["497511569", "436174436", "486088021"])
            self.assertEqual(len(groups["WATCH"]), 3)
            self.assertTrue(all(i["creator"] == "Ennio Morricone" for i in groups["LISTEN"]))

    def test_unverified_film_label_cannot_trigger_generic_rock_fallback(self):
        from scripts.apple_index_recovery import filter_structural_genre_fallback
        card = {"creator": "AC/DC", "relevanceTier": "CONTENT_GENRE_FALLBACK"}
        bad = {"subject": {"primaryArtists": ["Film"]}, "identity": {"level": "MEDIUM"},
               "categories": [{"category": "LISTEN", "items": [card]}]}
        self.assertEqual(filter_structural_genre_fallback(bad)["categories"], [])
        real = dict(bad, identity={"level": "HIGH", "artistId": "123"})
        self.assertIs(filter_structural_genre_fallback(real), real)
        named = dict(bad, subject={"primaryArtists": ["Ennio Morricone"]})
        self.assertIs(filter_structural_genre_fallback(named), named)

    def setUp(self):
        self.terms = {
            "The Smashing Pumpkins": "the-smashing-pumpkins",
            "Smashing Pumpkins": "smashing-pumpkins",
            "The Cult": "the-cult",
        }

    def test_static_exporter_runs_repertoire_stage_once_after_cache_initialization(self):
        import importlib
        import os
        import sys
        import tempfile
        from contextlib import ExitStack
        from pathlib import Path
        from scripts import apple_index_recovery, apple_read_pilot
        with patch.dict(sys.modules, {"apple_index_recovery": apple_index_recovery,
                                      "apple_read_pilot": apple_read_pilot}):
            exporter=importlib.import_module("scripts.export_apple_payloads")
        pid="123"
        original={"postId":pid,"subject":{"primaryArtists":["Example Band"]},
                  "categories":[{"category":"LISTEN","items":[{"title":"Album","url":"https://music.apple.com/fr/album/11"}]}]}
        record={"postId":pid,"rowNumber":2,"generatedAt":"2026-01-01","payloadCell":json.dumps(original)}
        page={"kind":"APPLE_STATIC_PAYLOAD_EXPORT","records":[record],"complete":True}
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            cwd=os.getcwd()
            stack.callback(os.chdir,cwd)
            os.chdir(tmp)
            proof=Path("archive-site/proof")
            proof.mkdir(parents=True)
            (proof/"apple-cross-media-queue.json").write_text(json.dumps({"queries":{"sentinel":{}}}))
            (proof/"electric-eye-content-current.js").write_text('Object.freeze({"data":"electric-eye-content.abc.js"})')
            (proof/"electric-eye-content.abc.js").write_text('Object.freeze({"artists":{},"articles":[]})')
            stack.enter_context(patch.object(exporter,"OUTPUT_DIR",proof))
            stack.enter_context(patch.object(exporter,"fetch_json",return_value=page))
            for name in ("recover_missing","repair_reviewed_ready","repair_indexed_festivals","recover_archive",
                         "repair_reviewed_articles","recover_playlist_tracklists","corroborate_index_identities",
                         "reconcile_editorial_subjects","enrich_direct_catalogues","enrich_cross_media",
                         "reviewed_theme_payloads","enrich_film_graph","enrich_genre_music","enrich_genre_artist_films",
                         "enrich_film_subjects","enrich_apple_tv_catalogues","enrich_direct_music_videos","recover_linked_releases","enrich_read_pilot"):
                stack.enter_context(patch.object(exporter,name,return_value={}))
            stack.enter_context(patch.object(exporter,"fetch_playlist_posts",return_value=[]))
            label_stage=stack.enter_context(patch.object(exporter,"refresh_theme_labels",return_value={}))
            stage=stack.enter_context(patch.object(exporter,"enrich_repertoire_catalogues",return_value={}))
            self.assertEqual(exporter.main(),0)
            stage.assert_called_once()
            label_stage.assert_called_once()
            self.assertIn("sentinel",stage.call_args.args[1])
            self.assertTrue((proof/f"apple-payload-{pid}.js").exists())

    def test_public_index_with_trailing_event_script_is_parsed(self):
        javascript = (
            'window.ElectricEyeArtistLookup=Object.freeze('
            '{"terms":{"The Smashing Pumpkins":"the-smashing-pumpkins"}});\\n'
            "document.dispatchEvent(new CustomEvent('ee:artist-lookup-ready'));"
        )
        self.assertEqual(
            load_artist_terms(lambda _: javascript),
            {"The Smashing Pumpkins": "the-smashing-pumpkins"},
        )

    def test_backdated_headline_recognizes_artist_not_lead_in(self):
        post = {
            "title": "Despite All Their Rage: The Smashing Pumpkins",
            "labels": ["The Smashing Pumpkins", "Concert Review"],
        }
        self.assertEqual(find_index_artist(post, self.terms), "The Smashing Pumpkins")

    def test_unlabeled_title_does_not_create_false_artist_identity(self):
        post = {"title": "Despite All Their Rage: The Smashing Pumpkins", "labels": ["Music"]}
        self.assertIsNone(find_index_artist(post, self.terms))

    def test_overlapping_artists_are_exact_title_matches(self):
        post = {"title": "A Look at The Culture of Rock", "labels": ["The Cult"]}
        self.assertIsNone(find_index_artist(post, self.terms))

    def test_recent_repair_replaces_unverified_ready_only_with_exact_label(self):
        from scripts.apple_index_recovery import recover_missing
        posts = [{"id": pid, "title": "School Is Back in Session for Madonna",
                  "labels": labels} for pid, labels in [
                      ("1", ["Madonna", "News"]), ("2", ["Madonna"]),
                      ("3", ["News"]), ("4", ["Madonna"])]]
        wrong = {"subject": {"primaryArtists": ["School Is"]},
                 "identity": {"level": "HIGH", "artistId": None},
                 "categories": [{"category": "LISTEN", "items": [{"creator": "Billy Paul"}]}]}
        healthy = dict(wrong, subject={"primaryArtists": ["Madonna"]},
                       identity={"level": "HIGH", "artistId": "20044"})
        mixed = dict(wrong, subject={"primaryArtists": ["Madonna", "Kaytranada"]})
        best = {pid: (None, payload) for pid, payload in
                [("1", wrong), ("2", healthy), ("3", wrong), ("4", mixed)]}
        rows = {"results": [{"wrapperType": "collection", "artistId": 20044,
                "artistName": "Madonna", "collectionId": i, "collectionName": str(i),
                "collectionViewUrl": "https://music.apple.com/fr/album/" + str(i),
                "artworkUrl100": "https://example.com/100x100bb.jpg"} for i in range(1, 4)]}
        with patch("scripts.apple_index_recovery.load_artist_terms", return_value={"Madonna": "madonna"}), \
             patch("scripts.apple_index_recovery.recent_posts", return_value=posts):
            corrected = recover_missing(best, fetch=lambda _: json.dumps(rows))
        self.assertEqual(set(corrected), {"1"})
        self.assertEqual(corrected["1"]["subject"]["primaryArtists"], ["Madonna"])
        self.assertEqual(corrected["1"]["identity"]["artistId"], "20044")
        self.assertEqual({i["creator"] for i in corrected["1"]["categories"][0]["items"]}, {"Madonna"})

    def test_album_recovery_requires_exact_apple_artist(self):
        post = {"id": "123", "title": "Despite All Their Rage: The Smashing Pumpkins"}
        rows = {"results": [
            {
                "wrapperType": "collection", "artistName": "The Smashing Pumpkins",
                "artistId": 1234, "collectionId": i, "collectionName": "Album " + str(i),
                "collectionViewUrl": "https://music.apple.com/fr/album/" + str(i),
                "artworkUrl100": "https://example.com/100x100bb.jpg",
            }
            for i in range(1, 4)
        ] + [{
            "wrapperType": "collection", "artistName": "The Smashing Pumpkin Tribute",
            "collectionId": 99, "collectionName": "Tribute",
            "collectionViewUrl": "https://music.apple.com/fr/album/99",
            "artworkUrl100": "https://example.com/100x100bb.jpg",
        }]}
        result = generate_artist_payload(post, "The Smashing Pumpkins", lambda _: json.dumps(rows))
        self.assertEqual(result["postId"], "123")
        self.assertEqual(len(result["categories"][0]["items"]), 3)
        self.assertEqual(result["subject"]["primaryArtists"], ["The Smashing Pumpkins"])

    def test_same_name_ids_are_not_combined(self):
        def row(i, artist_id):
            return {"wrapperType": "collection", "artistName": "Wargasm",
                    "artistId": artist_id, "collectionId": i, "collectionName": str(i),
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + str(i),
                    "artworkUrl100": "https://example.com/100x100bb.jpg"}
        rows = {"results": [row(i, 1476730259) for i in range(1, 4)] +
                           [row(4, 999)]}
        def fetch(url):
            self.assertIn("id=1476730259", url)
            return json.dumps(rows)
        result = generate_artist_payload({"id": "123", "title": "Wargasm"}, "Wargasm", fetch)
        self.assertEqual(result["identity"]["artistId"], "1476730259")
        self.assertEqual(len(result["categories"][0]["items"]), 3)
        wrong = dict(result, postId="456", identity={"artistId": "999"})
        best = {"123": (("", 1), result), "456": (("", 2), wrong)}
        repaired = repair_reviewed_ready(best, fetch=lambda _: self.fail("history should win"))
        self.assertEqual(set(repaired), {"456"})
        self.assertEqual(repaired["456"]["postId"], "456")
        self.assertEqual(repaired["456"]["identity"]["artistId"], "1476730259")

    def test_unreviewed_same_name_is_ambiguous(self):
        rows = {"results": [
            {"wrapperType": "collection", "artistName": "Example Band",
             "artistId": i % 2 + 1, "collectionId": i, "collectionName": str(i),
             "collectionViewUrl": "https://music.apple.com/fr/album/" + str(i),
             "artworkUrl100": "https://example.com/100x100bb.jpg"}
            for i in range(1, 5)]}
        self.assertIsNone(generate_artist_payload({"id": "123", "title": "Example Band"}, "Example Band", lambda _: json.dumps(rows)))

    def test_indexed_festival_repair_uses_post_associations(self):
        ids = [p for p in REVIEWED_FESTIVAL_POSTS if p not in {"2449100182166302159", "6171744279621653866"}]
        interview = "6171744279621653866"
        joint = "2449100182166302159"
        index = {"artists": [
            {"canonicalName": name, "articleIds": [pid], "articleUrls": [REVIEWED_FESTIVAL_POSTS[pid]]}
            for pid, names in [(ids[0], ["Chicago Blues Festival", "Selwyn Birchwood", "Carly Harvey"]),
                               (ids[1], ["Chicago Blues Festival", "Zac Harmon", "Lady Adrena", "Kingston Livingston"]), (joint, ["The Darts", "Killer Kin"])]
            for name in names]}
        from urllib.parse import urlparse, parse_qs
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps(index)
            params = parse_qs(urlparse(url).query)
            pinned_names = {"1146114068": "The Darts (U.S.)", "40582828": "Morbid Angel", "1532401153": "I Am Morbid"}
            pinned = (params.get("id") or [None])[0]
            name = pinned_names[pinned] if pinned else params["term"][0]
            self.assertNotEqual(name, "Chicago Blues Festival")
            return json.dumps({"results": [{"wrapperType": "collection", "artistName": name,
                "artistId": int(pinned) if pinned else 123, "collectionId": 456, "collectionName": "Record",
                "collectionViewUrl": "https://music.apple.com/fr/album/456",
                "artworkUrl100": "https://example.com/100x100bb.jpg"}]})
        old = {"subject": {"primaryArtists": ["Paris"]}, "categories": [{"category": "WATCH", "items": [{"creator": "Charli xcx"}]}]}
        repaired = repair_indexed_festivals({ids[0]: (("", 1), old)}, fetch=fetch)
        self.assertEqual(set(repaired), set(ids) | {joint, interview})
        self.assertEqual(repaired[interview]["subject"]["people"], ["David Vincent"])
        self.assertEqual({i["creator"] for i in repaired[interview]["categories"][0]["items"]}, {"Morbid Angel", "Terrorizer", "Vltimas", "I Am Morbid"})
        self.assertEqual({i["creator"] for i in repaired[joint]["categories"][0]["items"]}, {"The Darts (U.S.)", "Killer Kin"})
        self.assertEqual(set(repaired[ids[0]]["subject"]["primaryArtists"]), {"Selwyn Birchwood", "Carly Harvey"})
        self.assertEqual({i["creator"] for i in repaired[ids[1]]["categories"][0]["items"]}, {"Zac Harmon", "Lady Adrena", "Kingston Livingston"})
        self.assertEqual(repair_indexed_festivals({pid: (("", 1), p) for pid, p in repaired.items()}, fetch=fetch), {})

    def test_reviewed_articles_replace_wrong_ready_and_reuse_catalogues(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS, REVIEWED_ARTIST_IDS
        from urllib.parse import urlparse, parse_qs
        names = {"466941":"Joe Satriani","465118":"Steve Vai","809772445": "Royal Blood", "1462415733": "Mimi Barks", "571069809": "Uncle Acid & The Deadbeats", "20044": "Madonna", "490131": "Crowded House", "3184277": "Sex Pistols", "5046417": "The Wildhearts", "530308904": "Ginger Wildheart", "1297652829": "Steve Hill", "40582828": "Morbid Angel", "1535861417": "Dendana", "1808201361": "Lilya", "1097913773": "Ryadh", "1585357533": "Hicham", "20546591": "The Varukers", "3202725": "W.A.S.P.", "117832": "Ugly Kid Joe", "160726770": "Médéric Collignon", "275836340": "Christophe Monniot", "6771920479": "Wax'In"}
        calls = []
        def fetch(url):
            aid = parse_qs(urlparse(url).query)["id"][0]
            calls.append(aid)
            if aid in {"160726770", "275836340", "6771920479"}:
                releases = {
                    "160726770": [("6775425315", "Hip Hop tout sAmplement"), ("1781941036", "ARSIS THESIS")],
                    "275836340": [("1853815319", "HYPERSENSITIVITY")],
                    "6771920479": [("6771956364", "Wax'In 2 - Live")],
                }
                return json.dumps({"results": [
                    {"wrapperType": "collection", "artistId": aid, "artistName": names[aid],
                     "collectionId": ident, "collectionName": title,
                     "collectionViewUrl": "https://music.apple.com/fr/album/" + ident,
                     "artworkUrl100": "https://example.com/100x100bb.jpg"}
                    for ident, title in releases[aid]
                ]})
            if aid in {"466941","465118"}:
                releases=[("6804731236","SatchVai: The Sea Of Emotion","Joe Satriani & Steve Vai"),
                          ("6790394334","SatchVai: The Sea of Emotion","Joe Satriani & Steve Vai"),
                          ("4669411","Surfing with the Alien","Joe Satriani")] if aid=="466941" else [("4651181","Passion and Warfare","Steve Vai")]
                return json.dumps({"results":[{"wrapperType":"collection","artistId":aid,"artistName":name,
                    "collectionId":ident,"collectionName":title,"collectionViewUrl":"https://music.apple.com/fr/album/"+ident,
                    "artworkUrl100":"https://example.com/100x100bb.jpg"} for ident,title,name in releases]})
            if aid == "809772445":
                return json.dumps({"results":[{"wrapperType":"collection","artistId":aid,"artistName":names[aid],
                    "collectionId":ident,"collectionName":title,"collectionViewUrl":"https://music.apple.com/fr/album/"+ident,
                    "artworkUrl100":"https://example.com/100x100bb.jpg"} for ident,title in [
                    ("6800026500","Dead Company"),("900459268","Royal Blood"),("1687698518","Back To The Water Below"),
                    ("1547968624","Typhoons"),("1759342172","Royal Blood (10th Anniversary Edition)")] ]})
            if aid == "1462415733":
                return json.dumps({"results":[{"wrapperType":"collection","artistId":aid,"artistName":names[aid],
                    "collectionId":ident,"collectionName":title,"collectionViewUrl":"https://music.apple.com/fr/album/"+ident,
                    "artworkUrl100":"https://example.com/100x100bb.jpg"} for ident,title in [
                    ("1770019002","THIS IS DOOM TRAP"),("1655190665","DEADGIRL"),
                    ("1510991914","Enter the Void"),("6790761750","Dreamstate of Fear")] ]})
            if aid == "117832":
                return json.dumps({"results": [
                    {"wrapperType": "collection", "artistId": aid, "artistName": names[aid],
                     "collectionId": ident, "collectionName": title,
                     "collectionViewUrl": "https://music.apple.com/fr/album/" + ident,
                     "artworkUrl100": "https://example.com/100x100bb.jpg"}
                    for ident, title in [("1440912426", "America's Least Wanted"), ("1871710808", "Rad Wings of Destiny")]
                ]})
            albums = ["Altars of Madness", "Blessed Are the Sick", "Covenant", "Domination", "Heretic"] if aid == "40582828" else ["Verified Album"]
            return json.dumps({"results": [{"wrapperType": "collection", "artistId": aid, "artistName": names[aid], "collectionId": aid + str(i), "collectionName": album, "collectionViewUrl": "https://music.apple.com/fr/album/" + aid + str(i), "artworkUrl100": "https://example.com/100x100bb.jpg"} for i, album in enumerate(albums)] + [{"wrapperType": "collection", "artistId": "999", "artistName": names[aid], "collectionId": 999, "collectionName": "Wrong same-name artist", "collectionViewUrl": "https://music.apple.com/fr/album/999", "artworkUrl100": "https://example.com/100x100bb.jpg"}]})
        wrong_pid = "4676265132935819652"
        wrong = {"postId": wrong_pid, "subject": {"primaryArtists": ["Kris Barras Band"]}, "categories": [{"category": "LISTEN", "items": [{"creator": "Kris Barras Band", "appleArtistId": "985349425"}]}]}
        result = repair_reviewed_articles({wrong_pid: (("", 1), wrong)}, fetch=fetch)
        self.assertEqual(set(result), set(REVIEWED_ARTICLE_REPAIRS))
        self.assertTrue(all(result.values()))
        self.assertEqual(set(calls), set(names))
        self.assertEqual(len(calls), len(names))
        self.assertEqual(REVIEWED_ARTIST_IDS["wildhearts"], "5046417")
        self.assertEqual(REVIEWED_ARTIST_IDS["uncle acid and the deadbeats"], "571069809")
        self.assertEqual(REVIEWED_ARTIST_IDS["uncle acid the deadbeats"], "571069809")
        for pid in ("4142856482248036021", "4243243810146613459", "95078631046937549"):
            self.assertEqual(result[pid]["subject"]["primaryArtists"], ["Uncle Acid and the Deadbeats"])
            self.assertEqual({i["appleArtistId"] for i in result[pid]["categories"][0]["items"]}, {"571069809"})
        for pid,first in (("1917154051994941750","6800026500"),("1388763038165282254","6800026500"),("341795797691608547","900459268")):
            rows=result[pid]["categories"][0]["items"]
            self.assertEqual({i["appleArtistId"] for i in rows},{"809772445"})
            self.assertTrue(rows[0]["canonicalAppleUrl"].endswith(first),rows[0])
        self.assertEqual(calls.count("571069809"), 1)
        self.assertEqual({i["appleArtistId"] for i in result[wrong_pid]["categories"][0]["items"]}, {"5046417", "530308904"})
        dendana = result["8423756175365702035"]
        self.assertEqual(dendana["subject"]["primaryArtists"], ["Dendana", "Lilya", "Ryadh", "Hicham"])
        self.assertEqual([i["appleArtistId"] for i in dendana["categories"][0]["items"]], ["1535861417", "1808201361", "1097913773", "1585357533"])
        morbid = result["669326903085124859"]
        self.assertEqual(morbid["subject"]["primaryArtists"], ["I Am Morbid"])
        self.assertEqual(morbid["identity"]["subjectArtistIds"], {"I Am Morbid": "1532401153"})
        self.assertEqual({i["title"] for i in morbid["categories"][0]["items"]}, {"Altars of Madness", "Blessed Are the Sick", "Covenant", "Domination"})
        self.assertTrue(all(i["recommendationProvenance"] == "RELATIONSHIP_BACKFILL" for i in morbid["categories"][0]["items"]))
        self.assertEqual(repair_reviewed_articles({p: (("", 1), v) for p, v in result.items()}, fetch=lambda _: self.fail("Valid payload should be retained")), {})
        self.assertEqual(repair_reviewed_articles({wrong_pid: (("", 1), wrong)}, previous=result, fetch=lambda _: self.fail("Verified history should be retained")), result)

    def test_satchvai_uses_verified_existing_catalogues_and_balances_watch(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, rank_reviewed_collaboration, filter_structural_genre_fallback
        from unittest.mock import patch
        import scripts.apple_index_recovery as recovery
        ids={"Joe Satriani":"466941","Steve Vai":"465118"}
        def card(ident,name,cat="LISTEN",title=None):
            typ="album" if cat=="LISTEN" else "music-video"
            return {"title":title or ident,"creator":name,"appleArtistId":ids[name],
                    "stableId":ident,"category":cat,"mediaType":typ,"relevanceTier":"DIRECT",
                    "canonicalAppleUrl":f"https://music.apple.com/fr/{typ}/{ident}",
                    "artworkUrl":"https://is1-ssl.mzstatic.com/image/art.jpg"}
        joe=[card("11","Joe Satriani"),card("12","Joe Satriani")]
        vai=[card("21","Steve Vai"),card("22","Steve Vai")]
        joint=dict(card("6804731236","Joe Satriani",title="SatchVai: The Sea Of Emotion"),creator="Joe Satriani & Steve Vai")
        old_edition=dict(joint,stableId="6790394334",canonicalAppleUrl="https://music.apple.com/fr/album/6790394334")
        videos=[card("31","Joe Satriani","WATCH"),card("32","Joe Satriani","WATCH"),card("41","Steve Vai","WATCH"),card("42","Steve Vai","WATCH")]
        news="6762678792352595545"; review="9026119614484493666"; concert="3978641594581631474"
        source={"postId":news,"subject":{"primaryArtists":list(ids)},"identity":{"level":"HIGH","artistIds":ids},
                "categories":[{"category":"LISTEN","items":joe+vai+[joint,old_edition]},{"category":"WATCH","items":videos}]}
        records={pid:recovery.REVIEWED_ARTICLE_REPAIRS[pid] for pid in (news,review,concert)}
        with patch.object(recovery,"REVIEWED_ARTICLE_REPAIRS",records):
            results=repair_reviewed_articles({news:(None,source)},fetch=lambda _:self.fail("Reuse exact verified local catalogue"))
            self.assertEqual(set(results),{review,concert})
            for pid,payload in results.items():
                ranked=filter_structural_genre_fallback(rank_reviewed_collaboration(payload))
                self.assertEqual(ranked["categories"][0]["items"][0]["title"],"SatchVai: The Sea Of Emotion")
                self.assertEqual({i["appleArtistId"] for i in ranked["categories"][0]["items"][:4]},set(ids.values()))
                self.assertEqual([i["creator"] for i in ranked["categories"][1]["items"]],["Joe Satriani","Steve Vai"]*2)
            ranked=rank_reviewed_collaboration(source)
            self.assertEqual([i["creator"] for i in ranked["categories"][1]["items"]],["Joe Satriani","Steve Vai"]*2)
            self.assertEqual(rank_reviewed_collaboration(ranked),ranked)

    def test_biometrix_four_embedded_albums_and_shared_artist_credit(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS, public_linked_album
        from urllib.parse import urlparse, parse_qs

        pid = "1231161705796239091"
        record = REVIEWED_ARTICLE_REPAIRS[pid]
        self.assertEqual(record["primaryArtists"], ["Médéric Collignon", "Christophe Monniot", "Philippe Bussonnet"])
        release = "6775425315"
        art = "https://is1-ssl.mzstatic.com/image/thumb/100x100bb.jpg"
        html = '<script type="application/ld+json">' + json.dumps({
            "@type": "MusicAlbum", "name": "Hip Hop tout sAmplement",
            "url": "https://music.apple.com/fr/album/" + release, "image": art,
            "byArtist": [
                {"name": "Yvan Robillard", "url": "https://music.apple.com/fr/artist/yvan-robillard/999"},
                {"name": "Médéric Collignon", "url": "https://music.apple.com/fr/artist/mederic-collignon/160726770"},
                {"name": "Emmanuel Harang", "url": "https://music.apple.com/fr/artist/emmanuel-harang/998"},
            ],
        }) + '</script>'
        self.assertIsNone(public_linked_album(html, release, "fr"))
        self.assertIsNone(public_linked_album(html, release, "fr", expected_artist_id="123"))
        card = public_linked_album(html, release, "fr", expected_artist_id="160726770")
        self.assertEqual(card["appleArtistId"], "160726770")
        self.assertIn("Yvan Robillard", card["creator"])
        self.assertIn("Médéric Collignon", card["creator"])
        def album(aid, ident, title, name):
            return {"wrapperType": "collection", "artistId": aid, "artistName": name,
                    "collectionId": ident, "collectionName": title,
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + ident,
                    "artworkUrl100": art}

        def fetch(url):
            if "music.apple.com/fr/album/" in url:
                self.assertIn(release, url)
                return html
            ident = parse_qs(urlparse(url).query)["id"][0]
            rows = {
                "160726770": [album("160726770", "1101995090", "MoOvies", "Médéric Collignon"),
                              album("160726770", "1781941036", "ARSIS THESIS", "Médéric Collignon")],
                "275836340": [album("275836340", "1853815319", "HYPERSENSITIVITY", "Christophe Monniot")],
                "6771920479": [],
                "6771956364": [album("6771920479", "6771956364", "Wax'In 2 - Live", "Wax'In")],
                release: [],
            }
            return json.dumps({"results": rows[ident]})

        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS", {pid: record}):
            payload = repair_reviewed_articles({}, fetch=fetch)[pid]
            self.assertEqual(payload["subject"]["primaryArtists"], ["Médéric Collignon", "Christophe Monniot", "Wax'In"])
            items = payload["categories"][0]["items"]
            self.assertEqual([i["title"] for i in items[:4]],
                             ["Hip Hop tout sAmplement", "HYPERSENSITIVITY", "Wax'In 2 - Live", "ARSIS THESIS"])
            self.assertEqual({i["appleArtistId"] for i in items}, {"160726770", "275836340", "6771920479"})
            self.assertEqual(repair_reviewed_articles({}, previous={pid: payload},
                fetch=lambda _: self.fail("Verified history should be retained")), {pid: payload})

    def test_ugly_kid_joe_replaces_genre_fallback_and_prioritizes_linked_releases(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS
        from urllib.parse import urlparse, parse_qs

        pid = "4459046348694331439"
        record = REVIEWED_ARTICLE_REPAIRS[pid]
        wrong = {"postId": pid, "subject": {"primaryArtists": ["Ugly Kid Joe: America’s Least Wanted"]},
                 "identity": {"level": "HIGH", "artistId": None},
                 "categories": [{"category": "LISTEN", "items": [
                     {"creator": "AC/DC", "appleArtistId": "5040714", "relevanceTier": "GENRE_FALLBACK"}]}]}

        def album(ident, title, artist="117832"):
            return {"wrapperType": "collection", "artistId": artist, "artistName": "Ugly Kid Joe",
                    "collectionId": ident, "collectionName": title,
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + ident,
                    "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/100x100bb.jpg"}

        def fetch(url):
            ident = parse_qs(urlparse(url).query)["id"][0]
            if ident == "117832":
                return json.dumps({"results": [album("1268891338", "Stairway to Hell"),
                    album("1440912426", "America's Least Wanted"), album("999", "Wrong artist", "5040714")]})
            self.assertEqual(ident, "1871710808")
            return json.dumps({"results": [album(ident, "Wrong artist", "5040714"),
                album(ident, "Rad Wings of Destiny")]})

        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS", {pid: record}):
            payload = repair_reviewed_articles({pid: (None, wrong)}, fetch=fetch)[pid]
            self.assertEqual(payload["subject"]["primaryArtists"], ["Ugly Kid Joe"])
            self.assertEqual(payload["identity"]["artistIds"], {"Ugly Kid Joe": "117832"})
            items = payload["categories"][0]["items"]
            self.assertEqual([i["title"] for i in items],
                             ["America's Least Wanted", "Rad Wings of Destiny", "Stairway to Hell"])
            self.assertEqual({i["appleArtistId"] for i in items}, {"117832"})
            self.assertEqual(repair_reviewed_articles({}, previous={pid: payload},
                fetch=lambda _: self.fail("Verified history should be retained")), {pid: payload})

    def test_wasp_concerts_and_article_scoped_wafp_tribute(self):
        from scripts.apple_index_recovery import (
            IDENTITY_OVERRIDES, REVIEWED_ARTICLE_REPAIRS, REVIEWED_ARTIST_IDS,
            normalize, repair_reviewed_articles,
        )
        from urllib.parse import urlparse, parse_qs

        wasp = ["3469800381023921396", "7926973378583288561"]
        tribute = "2984808427202524265"
        pids = wasp + [tribute]
        records = {pid: REVIEWED_ARTICLE_REPAIRS[pid] for pid in pids}
        self.assertEqual(REVIEWED_ARTIST_IDS[normalize("W.A.S.P.")], "3202725")
        self.assertNotIn(normalize("W.A.F.P."), REVIEWED_ARTIST_IDS)
        self.assertEqual(records[tribute]["primaryArtists"], ["W.A.F.P."])
        self.assertEqual(records[tribute]["appleRecommendationRepair"]["recommendationArtists"], ["W.A.S.P."])
        self.assertNotIn("W.A.F.P.", IDENTITY_OVERRIDES["aliases"])
        lookups = []

        def fetch(url):
            lookups.append(parse_qs(urlparse(url).query)["id"][0])
            return json.dumps({"results": [
                {"wrapperType": "collection", "artistId": "3202725", "artistName": "W.A.S.P.",
                 "collectionId": "210337187", "collectionName": "W.A.S.P.",
                 "collectionViewUrl": "https://music.apple.com/fr/album/w-a-s-p/210337187",
                 "artworkUrl100": "https://example.com/100x100bb.jpg"},
                {"wrapperType": "collection", "artistId": "999", "artistName": "W.A.S.P.",
                 "collectionId": "999", "collectionName": "Unrelated catalogue",
                 "collectionViewUrl": "https://music.apple.com/fr/album/999",
                 "artworkUrl100": "https://example.com/100x100bb.jpg"},
            ]})

        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS", records):
            result = repair_reviewed_articles({}, fetch=fetch)
            self.assertEqual(set(result), set(pids))
            self.assertEqual(lookups, ["3202725"])
            for pid, payload in result.items():
                self.assertEqual(payload["subject"]["primaryArtists"], ["W.A.S.P."])
                self.assertEqual(payload["identity"]["artistIds"], {"W.A.S.P.": "3202725"})
                self.assertEqual(payload["url"], records[pid]["appleRecommendationRepair"]["url"])
                self.assertEqual({i["appleArtistId"] for g in payload["categories"] for i in g["items"]}, {"3202725"})
            self.assertEqual(repair_reviewed_articles({}, previous=result,
                fetch=lambda _: self.fail("Verified payloads should be retained")), result)

    def test_varukers_wrong_high_confidence_video_is_rebuilt_from_exact_artist(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS, REVIEWED_ARTIST_IDS
        from urllib.parse import urlparse, parse_qs

        pid = "5310330220034938391"
        record = REVIEWED_ARTICLE_REPAIRS[pid]
        wrong_video = {"creator": "Charli xcx", "appleArtistId": "432942256", "mediaType": "music-video"}
        wrong = {"postId": pid, "subject": {"primaryArtists": ["Varukers", "Mondial du Tatouage", "Paris"]},
                 "identity": {"level": "HIGH", "artistId": "432942256", "confidenceScore": 100},
                 "categories": [{"category": "WATCH", "items": [wrong_video]}]}
        def fetch(url):
            self.assertEqual(["20546591"], parse_qs(urlparse(url).query)["id"])
            return json.dumps({"results": [
                {"wrapperType": "collection", "artistId": "20546591", "artistName": "The Varukers",
                 "collectionId": "956381834", "collectionName": "Massacred Millions",
                 "collectionViewUrl": "https://music.apple.com/fr/album/massacred-millions/956381834",
                 "artworkUrl100": "https://example.com/100x100bb.jpg"},
                {"wrapperType": "collection", "artistId": "432942256", "artistName": "Charli xcx",
                 "collectionId": "999", "collectionName": "Unrelated",
                 "collectionViewUrl": "https://music.apple.com/fr/album/999",
                 "artworkUrl100": "https://example.com/100x100bb.jpg"},
            ]})

        self.assertEqual("20546591", REVIEWED_ARTIST_IDS["the varukers"])
        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS", {pid: record}):
            payload = repair_reviewed_articles({pid: (None, wrong)}, fetch=fetch)[pid]
            self.assertEqual(["Varukers"], payload["subject"]["primaryArtists"])
            self.assertEqual({"Varukers": "20546591"}, payload["identity"]["artistIds"])
            self.assertEqual(["LISTEN"], [g["category"] for g in payload["categories"]])
            self.assertEqual(["Massacred Millions"], [i["title"] for i in payload["categories"][0]["items"]])
            contaminated = dict(payload, categories=payload["categories"] + [{"category": "WATCH", "items": [wrong_video]}])
            self.assertEqual(payload, repair_reviewed_articles({pid: (None, contaminated)}, fetch=fetch)[pid])
            def unavailable(_):
                raise OSError("Temporary catalogue failure")
            self.assertIsNone(repair_reviewed_articles({pid: (None, wrong)}, fetch=unavailable)[pid])

    def test_dendana_embedded_release_fallback_and_transient_safety(self):
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS
        from urllib.parse import urlparse, parse_qs

        pid = "8423756175365702035"
        record = REVIEWED_ARTICLE_REPAIRS[pid]
        names = {"1535861417": "Dendana", "1808201361": "Lilya", "1097913773": "Ryadh", "1585357533": "Hicham"}

        def fetch(url):
            ident = parse_qs(urlparse(url).query)["id"][0]
            if ident == "1585357533":
                return json.dumps({"results": []})
            aid = "1585357533" if ident == "1849438745" else ident
            return json.dumps({"results": [{
                "wrapperType": "collection", "artistId": aid, "artistName": names[aid],
                "collectionId": ident, "collectionName": "Verified release",
                "collectionViewUrl": "https://music.apple.com/fr/album/" + ident,
                "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/100x100bb.jpg",
            }]})

        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS", {pid: record}):
            payload = repair_reviewed_articles({}, fetch=fetch)[pid]
            items = payload["categories"][0]["items"]
            self.assertEqual({i["appleArtistId"] for i in items}, set(names))
            self.assertEqual(items[-1]["stableId"], "1849438745")
            partial = dict(payload, categories=[{"category": "LISTEN", "items": items[:1]}])
            def unavailable(_):
                raise OSError("Temporary catalogue failure")
            self.assertEqual(repair_reviewed_articles({pid: (None, partial)}, fetch=unavailable), {})
            self.assertEqual(repair_reviewed_articles({}, previous={pid: partial}, fetch=unavailable), {pid: partial})

    def test_darts_aliases_use_us_id(self):
        from scripts.apple_index_recovery import REVIEWED_ARTIST_IDS, normalize
        for name in ("Darts", "The Darts", "Darts (US)", "The Darts (U.S.)"):
            self.assertEqual(REVIEWED_ARTIST_IDS[normalize(name)], "1146114068")

    def test_archive_recovery_preserves_ready_and_balances_playlist(self):
        from scripts.apple_index_recovery import recover_archive
        def artist(name, pid, url):
            return {"canonicalName": name, "articleIds": [pid], "articleUrls": [url]}
        index = {"artists": [
            artist("High Llamas", "8373703717852838003", "https://example.com/high-llamas"),
            artist("Artist One", "123", "https://example.com/fridays-playlist-test"),
            artist("Artist Two", "123", "https://example.com/fridays-playlist-test"),
            artist("Artist Three", "456", "https://example.com/ready")]}
        from urllib.parse import urlparse, parse_qs
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps(index)
            name = parse_qs(urlparse(url).query)["term"][0]
            aid = {"High Llamas": 10, "Artist One": 11, "Artist Two": 12}[name]
            return json.dumps({"results": [{"wrapperType": "collection",
                "artistName": "The High Llamas" if aid == 10 else name,
                "artistId": aid, "collectionId": aid * 100 + i,
                "collectionName": str(i), "collectionViewUrl": "https://example.com/" + str(aid * 100 + i),
                "artworkUrl100": "https://example.com/100x100bb.jpg"} for i in range(3)]})
        result = recover_archive({"456": (("", 1), {"categories": []})}, fetch=fetch)
        self.assertEqual(set(result), {"123", "8373703717852838003"})
        self.assertEqual([x["creator"] for x in result["123"]["categories"][0]["items"][:4]],
                         ["Artist One", "Artist Two", "Artist One", "Artist Two"])
        self.assertEqual(result["8373703717852838003"]["identity"]["artistIds"], {"High Llamas": "10"})

    def test_playlist_cited_names(self):
        from scripts.apple_index_recovery import playlist_cited_names
        artists = [{"canonicalName": n} for n in ("Seal", "The Who", "Elton John", "Live", "High Llamas", "Kiss")]
        post = {"title": "Friday's Playlist: Phil Spalding sessions",
                "labels": ["Phil Spalding", "Bass", "Playlist"],
                "content": "<p>He recorded with Seal and Elton John. The Who also appear.</p><p>live music and a kiss.</p><img alt='High Llamas'>"}
        names = playlist_cited_names(post, artists, ["Playlist"])
        self.assertEqual(set(names), {"Seal", "Elton John", "The Who", "Phil Spalding"})

    def test_common_noun_is_not_artist_and_reviewed_exclusion_wins(self):
        from scripts.apple_index_recovery import playlist_cited_names
        artists = [{"canonicalName": n} for n in ("Architects", "Herbie Hancock", "Madonna")]
        post = {"id": "123", "title": "Jazz/Funk Fusion",
                "content": "Expanded through architects like Herbie Hancock. Madonna recorded a song."}
        self.assertEqual(set(playlist_cited_names(post, artists)), {"Herbie Hancock", "Madonna"})
        post["content"] = "Architects recorded a new album."
        self.assertEqual(playlist_cited_names(post, artists), ["Architects"])
        post["id"] = "2073130613575012966"
        post["labels"] = ["Architects"]
        self.assertEqual(playlist_cited_names(post, artists), [])

    def test_reviewed_exclusion_cleans_retained_payload_by_name_and_id(self):
        from scripts.apple_index_recovery import filter_article_exclusions
        payload = {"postId": "2073130613575012966",
                   "subject": {"primaryArtists": ["Architects", "Herbie Hancock"]},
                   "identity": {"level": "INDEX_VERIFIED", "artistIds": {"Architects": "12", "Herbie Hancock": "34"}},
                   "categories": [{"category": "LISTEN", "items": [
                       {"creator": "Architects", "appleArtistId": "12"},
                       {"creator": "Alias", "appleArtistId": "12"},
                       {"creator": "Herbie Hancock", "appleArtistId": "34"}]}]}
        result = filter_article_exclusions(payload)
        self.assertEqual(result["subject"]["primaryArtists"], ["Herbie Hancock"])
        self.assertEqual(result["identity"]["artistIds"], {"Herbie Hancock": "34"})
        self.assertEqual(result["categories"][0]["items"], [{"creator": "Herbie Hancock", "appleArtistId": "34"}])
        self.assertEqual(filter_article_exclusions(dict(payload, postId="other"))["categories"], payload["categories"])

    def test_unindexed_playlist_names_from_musical_context(self):
        from scripts.apple_index_recovery import playlist_cited_names
        post = {"id": "123", "title": "Jazz/Funk Fusion",
                "content": "<p>Defined in the work of Miles Davis and expanded through "
                           "architects like Herbie Hancock, Donald Byrd and Roy Ayers.</p>"
                           "<p>New York was influential.</p><img alt='Other Artist'>"}
        names = playlist_cited_names(post, [{"canonicalName": "Herbie Hancock"},
                                            {"canonicalName": "Architects"}])
        self.assertEqual(set(names), {"Miles Davis", "Herbie Hancock", "Donald Byrd", "Roy Ayers"})

    def test_reviewed_playlist_expands_retained_single_artist_and_balances(self):
        from scripts.apple_index_recovery import recover_archive
        from urllib.parse import urlparse, parse_qs
        pid = "2073130613575012966"
        url = "https://example.com/fridays-playlist-jazzfunk-fusion"
        artists = {"51639": "Herbie Hancock", "44984": "Miles Davis",
                   "44684": "Donald Byrd", "1373769335": "Roy Ayers"}
        def row(aid, n):
            return {"wrapperType": "collection", "artistName": artists[aid], "artistId": aid,
                    "collectionId": aid + str(n), "collectionName": "Album " + str(n),
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + aid + str(n),
                    "artworkUrl100": "https://example.com/100x100bb.jpg"}
        old_items = [{"creator": "Herbie Hancock", "appleArtistId": "51639",
                      "title": "Old album " + str(i), "url": "https://example.com/" + str(i),
                      "relevanceTier": "DIRECT"} for i in range(12)]
        old = {"postId": pid, "url": url, "subject": {"primaryArtists": ["Herbie Hancock"]},
               "identity": {"level": "INDEX_VERIFIED", "artistIds": {"Herbie Hancock": "51639"}},
               "categories": [{"category": "LISTEN", "items": old_items}]}
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps({"artists": [{"canonicalName": "Herbie Hancock", "articleIds": [pid],
                                                 "articleUrls": [old["url"]]}]})
            aid = parse_qs(urlparse(url).query)["id"][0]
            return json.dumps({"results": [row(aid, i) for i in range(8)]})
        result = recover_archive({pid: (None, old)}, fetch=fetch, playlist_posts=[])
        payload = result[pid]
        self.assertEqual(set(payload["subject"]["primaryArtists"]), set(artists.values()))
        items = payload["categories"][0]["items"]
        self.assertEqual(len(items), 36)
        self.assertEqual({i["creator"] for i in items[:4]}, set(artists.values()))
        self.assertEqual(set(payload["identity"]["artistIds"].values()), set(artists))

    def test_unindexed_playlist_artist_requires_catalogue_validation(self):
        from scripts.apple_index_recovery import recover_archive
        from urllib.parse import urlparse, parse_qs
        article = {"id": "123", "url": "https://example.com/fridays-playlist-funk",
                   "title": "Funk", "content": "Artists like Sample Singer and Unknown Musician."}
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps({"artists": []})
            name = parse_qs(urlparse(url).query)["term"][0]
            return json.dumps({"results": [] if name == "Unknown Musician" else [{
                "wrapperType": "collection", "artistName": name, "artistId": 10,
                "collectionId": 20, "collectionName": "Album",
                "collectionViewUrl": "https://music.apple.com/fr/album/20",
                "artworkUrl100": "https://example.com/100x100bb.jpg"}]})
        result = recover_archive({}, fetch=fetch, playlist_posts=[article])
        self.assertEqual(result["123"]["subject"]["primaryArtists"], ["Sample Singer"])

    @staticmethod
    def _playlist_html(pid, *, count=3):
        def link(kind, identifier, title):
            return {"title": title, "segue": {"destination": {"contentDescriptor": {
                "kind": kind, "identifiers": {"storeAdamID": identifier},
                "url": "https://music.apple.com/fr/" + kind + "/example/" + identifier}}}}
        rows = []
        for n, (artist, aid, album, album_id) in enumerate([
                ("One Artist", "11", "First Album", "21"),
                ("One Artist", "11", "First Album", "21"),
                ("Second Artist", "12", "Second Album", "22")]):
            rows.append({"title": "Track " + str(n), "artistName": artist,
                         "contentDescriptor": {"kind": "song", "identifiers": {"storeAdamID": str(31+n)}},
                         "subtitleLinks": [link("artist", aid, artist)],
                         "tertiaryLinks": [link("album", album_id, album)],
                         "artwork": {"dictionary": {"url": "https://is1-ssl.mzstatic.com/image/{w}x{h}bb.{f}"}}})
        doc = {"data": [{"intent": {"contentDescriptor": {"kind": "playlist",
                    "identifiers": {"storeAdamID": pid}}},
                    "data": {"sections": [{"itemKind": "containerDetailHeaderLockup", "items": [{"trackCount": count}]},
                                         {"itemKind": "trackLockup", "items": rows}]}}]}
        return '<script id="serialized-server-data" type="application/json">' + json.dumps(doc) + '</script>'

    def test_playlist_tracklist_validates_id_count_and_source(self):
        from scripts.apple_index_recovery import parse_public_playlist_tracks, playlist_ids_from_html
        pid = "pl.u-test"
        html = ('<iframe src="https://embed.music.apple.com/fr/playlist/example/' + pid + '?at=abc"></iframe>'
                '<a href="https://evil.example/playlist/pl.u-fake">Fake</a>'
                '<a href="https://music.apple.com/fr/playlist/example/' + pid + '">Duplicate</a>')
        self.assertEqual(playlist_ids_from_html(html), [pid])
        tracks = parse_public_playlist_tracks(self._playlist_html(pid), pid)
        self.assertEqual(len(tracks), 3)
        self.assertEqual(tracks[0]["albumTitle"], "First Album")
        self.assertEqual(tracks[0]["artists"], [{"name": "One Artist", "id": "11"}])
        self.assertIn("600x600bb.jpg", tracks[0]["artworkUrl"])
        with self.assertRaises(ValueError):
            parse_public_playlist_tracks(self._playlist_html(pid, count=10), pid)
        with self.assertRaises(ValueError):
            parse_public_playlist_tracks(self._playlist_html(pid), "pl.u-other")

    def test_playlist_tracklist_cache_album_dedup_watch_and_editorial_priority(self):
        from scripts.apple_index_recovery import recover_playlist_tracklists
        pid, ref = "123", "pl.u-test"
        article = {"id": pid, "title": "Playlist", "url": "https://example.com/fridays-playlist-one",
                   "content": '<iframe src="https://embed.music.apple.com/fr/playlist/example/' + ref + '"></iframe>'}
        theme = dict(article, id="5991223662652039773")
        old = {"postId": pid, "categories": [{"category": "WATCH", "items": [{"title": "Film"}]}]}
        state, calls = {}, []
        def fetch(ref):
            calls.append(ref)
            return self._playlist_html(ref)
        result = recover_playlist_tracklists({pid: (None, old)}, [article, theme], state, fetch=fetch, now=10)
        self.assertEqual(set(result), {pid, theme["id"]})
        items = result[pid]["categories"][0]["items"]
        self.assertEqual([i["title"] for i in items], ["First Album", "Second Album"])
        self.assertEqual(result[pid]["categories"][1], old["categories"][0])
        self.assertEqual(result[pid]["identity"]["source"], "PLAYLIST_TRACKLIST")
        self.assertEqual(result[pid]["identity"]["artistIds"], {"One Artist": "11", "Second Artist": "12"})
        self.assertEqual(calls, [ref])
        # Feed outage: same cached tracklist and no repeated lookup.
        again = recover_playlist_tracklists({pid: (None, old)}, [], state, fetch=fetch, now=20)
        self.assertEqual(again[pid], result[pid])
        self.assertEqual(calls, [ref])
        def fail(ref):
            raise OSError("Temporary failure")
        stale = recover_playlist_tracklists({pid: (None, old)}, [article], state, fetch=fail, now=31*86400)
        self.assertEqual(stale[pid], result[pid])
        self.assertEqual(state["playlists"][ref]["status"], "temporary_failure")

    def test_playlist_editorial_focus_is_additive_and_only_explicit(self):
        from scripts.apple_index_recovery import annotate_playlist_focus, rank_playlist_focus, playlist_focus_ids
        from scripts.apple_read_pilot import read_subjects
        from scripts.apple_storefronts import editorial_subject_fingerprint
        p={"postId":"123","subject":{"title":"Friday's Playlist: A tribute","primaryArtists":["Cover Band","Original Writer"],"playlistArtists":["Cover Band"]},
           "identity":{"level":"HIGH","source":"PLAYLIST_TRACKLIST","artistIds":{"Cover Band":"11","Original Writer":"22"}},
           "categories":[{"category":"LISTEN","items":[
               {"title":"Cover","creator":"Cover Band","appleArtistId":"11"},
               {"title":"Original Album","creator":"Original Writer","appleArtistId":"22"}]},
               {"category":"WATCH","items":[{"title":"Another film","creator":"Cover Band","discoverySource":"VERIFIED_FILM_GRAPH"},
               {"title":"Writer film","creator":"Original Writer","discoverySource":"VERIFIED_FILM_GRAPH"}]}]}
        source={"id":"123","content":"<p>This Friday's Playlist pays tribute to <a>Original Writer</a>, a celebrated artist.</p>"}
        state={}
        revised=annotate_playlist_focus({"123":(None,p)},[source],state)["123"]
        self.assertEqual(playlist_focus_ids(revised),{"Original Writer":"22"})
        self.assertEqual(editorial_subject_fingerprint(revised),editorial_subject_fingerprint(p))
        self.assertEqual(revised["identity"],p["identity"])
        self.assertEqual(revised["subject"]["playlistArtists"],p["subject"]["playlistArtists"])
        out=rank_playlist_focus(revised)
        self.assertEqual([[i["title"] for i in g["items"]] for g in out["categories"]],[["Original Album","Cover"],["Writer film","Another film"]])
        self.assertEqual({name:priority for name,_,priority in read_subjects(revised)},{"Original Writer":-1,"Cover Band":0})
        self.assertEqual(annotate_playlist_focus({"123":(None,p)},[],state)["123"],revised)
        generic={"id":"123","content":"<p>This playlist includes songs written by Original Writer and many others. Cover Band plays them.</p>"}
        self.assertEqual(annotate_playlist_focus({"123":(None,revised)},[generic],state)["123"],p)
        self.assertEqual(annotate_playlist_focus({"123":(None,p)},[generic],state),{})

    def test_archive_recovery_preserves_verified_tracklist(self):
        from scripts.apple_index_recovery import recover_archive
        pid = "123"
        old = {"identity": {"source": "PLAYLIST_TRACKLIST"}, "categories": []}
        index = {"artists": [{"canonicalName": "Unrelated Artist", "articleIds": [pid],
                              "articleUrls": ["https://example.com/fridays-playlist-one"]}]}
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps(index)
            self.fail("Tracklist should not trigger artist recovery")
        self.assertEqual(recover_archive({pid: (None, old)}, fetch=fetch), {})

    def test_persistent_archive_queue_advances_past_unresolved(self):
        from scripts.apple_index_recovery import recover_archive
        index = {"artists": [
            {"canonicalName": "Unknown Artist", "articleIds": ["123"], "articleUrls": ["https://example.com/2026/fridays-playlist-one"]},
            {"canonicalName": "Known Artist", "articleIds": ["456"], "articleUrls": ["https://example.com/2025/fridays-playlist-two"]}]}
        from urllib.parse import urlparse, parse_qs
        calls = []
        def fetch(url):
            if "artist-index.json" in url:
                return json.dumps(index)
            name = parse_qs(urlparse(url).query)["term"][0]
            calls.append(name)
            return json.dumps({"results": [] if name == "Unknown Artist" else [
                {"wrapperType": "collection", "artistName": name, "artistId": 10,
                 "collectionId": 20, "collectionName": "Album",
                 "collectionViewUrl": "https://music.apple.com/fr/album/20",
                 "artworkUrl100": "https://example.com/100x100bb.jpg"}]})
        queue = {}
        self.assertEqual(recover_archive({}, fetch=fetch, max_lookups=1, queue=queue, now=1000), {})
        self.assertEqual(calls, ["Unknown Artist"])
        result = recover_archive({}, fetch=fetch, max_lookups=1, queue=queue, now=1900)
        self.assertEqual(set(result), {"456"})
        self.assertEqual(calls, ["Unknown Artist", "Known Artist"])
        result = recover_archive({}, fetch=fetch, max_lookups=1, queue=queue, now=2800)
        self.assertEqual(set(result), {"456"})
        self.assertEqual(calls, ["Unknown Artist", "Known Artist"])

    def test_reviewed_theme_replaces_unrelated_listen_and_includes_bundles(self):
        from scripts.apple_index_recovery import reviewed_theme_payloads
        pid = "5991223662652039773"
        old = {"postId": pid, "subject": {"title": "With Great Power", "primaryArtists": ["Black Sabbath"]},
               "categories": [{"category": "LISTEN", "items": [{"title": "13", "creator": "Black Sabbath"}]}]}
        state = {}
        def fetch(url):
            return '<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/thumb/test/600x900.jpg">'
        payload = reviewed_theme_payloads({pid: (("old", 1), old)}, state, fetch=fetch, now=1000)[pid]
        groups = {g["category"]: g["items"] for g in payload["categories"]}
        self.assertEqual(payload["subject"]["primaryArtists"], [])
        self.assertEqual(len(groups["LISTEN"]), 3)
        self.assertEqual(len(groups["WATCH"]), 9)
        self.assertEqual(sum(i["mediaType"] == "Movie Bundle" for i in groups["WATCH"]), 3)
        self.assertTrue(all(i["artworkUrl"] for i in groups["WATCH"]))
        self.assertTrue(all("at=1010lScn" in i["url"] for items in groups.values() for i in items))
        self.assertFalse(any(i.get("creator") == "Black Sabbath" for i in groups["LISTEN"]))

    def test_reviewed_theme_merges_verified_playlist_and_music_genre(self):
        from scripts.apple_index_recovery import reviewed_theme_payloads, playlist_tracklist_payload
        pid = "5991223662652039773"
        article = {"id": pid, "title": "With Great Power", "url": "https://example.com/playlist"}
        tracks = [{"albumId": "123", "albumTitle": "Featured album", "trackTitle": "Featured song",
                   "credit": "Valid Artist", "artists": [{"name": "Valid Artist", "id": "456"}],
                   "albumUrl": "https://music.apple.com/fr/album/featured/123",
                   "artworkUrl": "https://is1-ssl.mzstatic.com/image/600x600bb.jpg"}]
        payload = playlist_tracklist_payload(article, tracks, {})
        films = reviewed_theme_payloads({pid: (None, payload)}, {}, fetch=lambda url:
                    '<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/600x900.jpg">')[pid]
        groups = {g["category"]: g["items"] for g in films["categories"]}
        self.assertEqual(len(groups["LISTEN"]), 4)
        self.assertEqual(groups["LISTEN"][-1]["title"], "Featured album")
        self.assertEqual(len(groups["WATCH"]), 9)
        self.assertEqual(films["identity"]["artistIds"], {"Valid Artist": "456"})

    def test_film_graph_verifies_french_product_combines_credit_and_caches(self):
        from scripts.apple_index_recovery import enrich_film_graph
        tv = "umc.cmc.1234567890123456789012"
        other = "umc.cmc.2222222222222222222222"
        music = {"category": "LISTEN", "items": [{"title": "Album"}]}
        old = {"subject": {"primaryArtists": ["Artist"]}, "identity": {"level": "HIGH", "artistId": "12"},
               "categories": [music]}
        calls = []
        def graph(url):
            calls.append(url)
            return json.dumps({"results": {"bindings": [
                {"key": {"value": "12"}, "tv": {"value": tv}, "role": {"value": "Film composer"}},
                {"key": {"value": "12"}, "tv": {"value": tv}, "role": {"value": "Cast credit"}},
                {"key": {"value": "12"}, "tv": {"value": other}, "role": {"value": "Performance"}},
                {"key": {"value": "999"}, "tv": {"value": tv}, "role": {"value": "Film subject"}}]}})
        def film(url):
            if other in url:
                return '<meta property="og:title" content="Unverified">'
            return '<meta property="og:title" content="A Film - Apple TV"><meta property="og:image" content="https://is1-ssl.mzstatic.com/image/600x900.jpg">'
        state = {}
        result = enrich_film_graph({"1": (None, old)}, state, graph_fetch=graph, film_fetch=film, now=10)
        self.assertEqual(result["1"]["categories"][0], music)
        cards = result["1"]["categories"][1]["items"]
        self.assertEqual(len(cards), 1)
        self.assertIn("Film composer", cards[0]["relevanceReason"])
        self.assertIn("Cast credit", cards[0]["relevanceReason"])
        self.assertTrue(cards[0]["artworkUrl"])
        enrich_film_graph({"1": (None, old)}, state, graph_fetch=graph, film_fetch=film, now=20)
        self.assertEqual(len(calls), 1)

    def test_genre_evidence_supplements_music_without_claiming_artist_identity(self):
        from scripts.apple_index_recovery import enrich_genre_music, playlist_genres
        self.assertIn("jazz", playlist_genres({"title": "Jazz/Funk Fusion", "labels": ["Jazz"]}))
        source = {"subject": {"genres": ["jazz"]}, "categories": [{"category": "LISTEN", "items": [
            {"title": "Jazz Album", "creator": "A Jazz Artist", "stableId": "42", "recommendationProvenance": "PLAYLIST_TRACKLIST"}]}]}
        target = {"title": "Jazz", "categories": [{"category":"LISTEN","items":[{"title":"Existing"}]}]}
        result = enrich_genre_music({"1": (None, source), "2": (None, target)})
        self.assertEqual([i["title"] for i in result["2"]["categories"][0]["items"]], ["Existing", "Jazz Album"])
        self.assertEqual(result["2"]["categories"][0]["items"][-1]["recommendationProvenance"], "GENRE_LISTEN")

    def test_historical_ready_requires_exact_published_label_and_reuses_repair(self):
        from scripts.apple_index_recovery import historical_ready_repairs
        old = {"title": "School Is Back in Session for Madonna", "subject": {"primaryArtists": ["School Is"]},
               "identity": {"level": "HIGH", "artistId": None}, "categories": []}
        posts = {pid: {"id": pid, "url": "https://www.electriceyerock.com/2020/01/" + pid + ".html", "names": ["Madonna"]} for pid in ("1", "2")}
        best = {pid: (None, old) for pid in posts}
        def fetch(url):
            if url.endswith("/1.html"):
                return '<span class="ee-schema-label" data-label="Madonna"></span>'
            if url.endswith("/2.html"):
                return '<a data-label="Madonna">Madonna</a>'
            self.assertIn("id=20044", url)
            return json.dumps({"results": [{"wrapperType": "collection", "artistId": "20044", "artistName": "Madonna",
                "collectionId": 99, "collectionName": "Album", "collectionViewUrl": "https://music.apple.com/fr/album/99",
                "artworkUrl100": "https://example.com/art.jpg"}]})
        state = {}
        repaired = historical_ready_repairs(best, posts, state, fetch=fetch, now=10)
        self.assertEqual(set(repaired), {"1"})
        self.assertEqual(repaired["1"]["subject"]["primaryArtists"], ["Madonna"])
        self.assertEqual(historical_ready_repairs(best, posts, state, fetch=lambda _: self.fail("cache should win"), now=20), repaired)

    def test_direct_catalogue_expansion_is_uncapped_and_shared_across_archive(self):
        from scripts.apple_index_recovery import enrich_direct_catalogues
        def row(i, aid="20044", artist="Madonna"):
            return {"wrapperType": "collection", "artistId": aid, "artistName": artist,
                    "collectionId": 1000+i, "collectionName": "Album " + str(i),
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + str(1000+i),
                    "artworkUrl100": "https://example.com/art.jpg"}
        old = {"subject": {"primaryArtists": ["Madonna"]}, "identity": {"level": "HIGH", "artistId": "20044"},
               "categories": [{"category": "WATCH", "items": [{"title": "Madame X"}]}]}
        invalid = dict(old, subject={"primaryArtists": ["School Is"]}, identity={"level": "HIGH"})
        best = {"1": (None, old), "2": (None, old), "3": (None, invalid)}
        calls = []
        def fetch(url):
            calls.append(url)
            self.assertIn("id=20044", url)
            return json.dumps({"results": [row(i) for i in range(80)] + [row(100, "999", "Other")]})
        state = {}
        result = enrich_direct_catalogues(best, state, fetch=fetch, now=10)
        self.assertEqual(set(result), {"1", "2"})
        self.assertEqual(len(result["1"]["categories"][0]["items"]), 80)
        self.assertEqual(result["1"]["categories"][1], old["categories"][0])
        self.assertEqual(len(calls), 1)
        self.assertEqual(enrich_direct_catalogues(best, state, fetch=lambda _: self.fail("cache should win"), now=20), result)

    def test_sparse_catalogue_priority_and_verified_search_fallback(self):
        from scripts.apple_index_recovery import enrich_direct_catalogues
        def row(i, aid, artist):
            return {"wrapperType": "collection", "artistId": aid, "artistName": artist,
                    "collectionId": i, "collectionName": "Release " + str(i),
                    "collectionViewUrl": "https://music.apple.com/fr/album/" + str(i),
                    "artworkUrl100": "https://example.com/art.jpg"}
        def article(name, aid, url=""):
            return (None, {"url": url, "subject": {"primaryArtists": [name]},
                           "identity": {"level": "HIGH", "artistId": aid}, "categories": []})
        best = {"1": article("First In Queue", "100", "z"),
                "2": article("Another Artist", "200", "y")}
        for i in range(3, 10):
            best[str(i)] = article("Example Band", "300", "a")
        calls = []
        def fetch(url):
            calls.append(url)
            if "id=300" in url:
                return json.dumps({"results": [row(301, "300", "Example Band")]})
            if "term=Example+Band" in url:
                return json.dumps({"results": [row(301, "300", "Example Band"),
                    row(302, "300", "Example Band"), row(303, "300", "Example Band"),
                    row(304, "999", "Example Band"), row(305, "300", "Unrelated Artist")]})
            self.assertIn("id=100", url)
            return json.dumps({"results": [row(i, "100", "First In Queue") for i in range(101, 104)]})
        state = {"catalogue|300": {"retryAt": 999999, "items": []}}
        repaired = enrich_direct_catalogues(best, state, fetch=fetch, now=10, max_lookups=2)
        self.assertIn("id=300", calls[0])
        self.assertIn("term=Example+Band", calls[1])
        self.assertIn("id=100", calls[2])
        self.assertEqual(len(calls), 3)
        self.assertEqual(set(repaired), {"1", *map(str, range(3, 10))})
        self.assertEqual([i["title"] for i in repaired["3"]["categories"][0]["items"]],
                         ["Release 301", "Release 302", "Release 303"])
        self.assertEqual(state["catalogue|300"]["lookupVersion"], 2)

    def test_direct_music_videos_discovered_shared_and_ordered_before_genre(self):
        from scripts.apple_index_recovery import enrich_direct_music_videos
        def row(i, aid="1234", name="Example Band", kind="music-video"):
            return {"kind": kind, "artistId": aid, "artistName": name,
                    "trackId": i, "trackName": "Video " + str(i),
                    "trackViewUrl": "https://music.apple.com/fr/music-video/video/" + str(i),
                    "artworkUrl100": "https://example.com/100x100bb.jpg"}
        peer = {"title": "Related film", "mediaType": "Film", "relevanceTier": "CLOSELY_RELATED",
                "discoverySource": "GENRE_ARTIST_FILM"}
        direct_film = {"title": "Own concert", "mediaType": "Film", "relevanceTier": "DIRECT"}
        old = {"subject": {"primaryArtists": ["Example Band"]},
               "identity": {"level": "HIGH", "artistId": "1234"},
               "categories": [{"category": "WATCH", "items": [peer, direct_film]}]}
        best = {"1": (None, old), "2": (None, old),
                "3": (None, dict(old, identity={"level": "LOW", "artistId": "1234"}))}
        calls = []
        def fetch(url):
            calls.append(url)
            self.assertIn("entity=musicVideo", url)
            self.assertIn("country=fr", url)
            return json.dumps({"results": [row(100), row(100), row(101), row(102, "4321"),
                                          row(103, name="Wrong Band"), row(104, kind="song")]})
        state = {}
        result = enrich_direct_music_videos(best, state, fetch=fetch, now=10)
        self.assertEqual(set(result), {"1", "2"})
        self.assertEqual(len(calls), 1)
        for payload in result.values():
            cards = payload["categories"][0]["items"]
            self.assertEqual([i["title"] for i in cards],
                             ["Own concert", "Video 100", "Video 101", "Related film"])
            self.assertEqual(cards[1]["appleArtistId"], "1234")
            self.assertEqual(cards[1]["relevanceTier"], "DIRECT")
        self.assertEqual(enrich_direct_music_videos(best, state, fetch=lambda _: self.fail("cache"),
                                                   now=20), result)
        self.assertEqual(enrich_direct_music_videos({k:(None,v) for k,v in result.items()},
                                                   state, now=20, max_lookups=0), {})

    def test_direct_music_video_existing_reordered_even_without_new_results(self):
        from scripts.apple_index_recovery import enrich_direct_music_videos
        genre = {"title": "Genre film", "mediaType": "Film", "relevanceTier": "DIRECT",
                 "discoverySource": "GENRE_ARTIST_FILM"}
        own = {"title": "Own video", "mediaType": "music-video", "creator": "Example Band",
               "appleArtistId": "1234", "relevanceTier": "CLOSELY_RELATED"}
        old = {"subject": {"primaryArtists": ["Example Band"]},
               "identity": {"level": "HIGH", "artistId": "1234"},
               "categories": [{"category": "WATCH", "items": [genre, own]}]}
        result = enrich_direct_music_videos({"1": (None, old)}, {}, now=10, max_lookups=0)
        self.assertEqual(result["1"]["categories"][0]["items"], [own, genre])

    def test_related_film_only_one_shared_member_and_substantive_role(self):
        from scripts.apple_index_recovery import discover_related_artists, enrich_film_graph, filter_structural_genre_fallback
        old = {"subject": {"primaryArtists": ["Primal Fear"]},
               "identity": {"level": "HIGH", "artistId": "1450453039"}, "categories": []}
        best = {"1": (None, old)}
        edges = discover_related_artists(best, {}, fetch=None, now=10)["1"]
        self.assertNotIn("Helloween", {e["name"] for e in edges})
        edge = next(e for e in edges if e["name"] == "Gamma Ray")
        self.assertEqual(edge["path"], ["Primal Fear", "Ralf Scheepers", "Gamma Ray"])
        tv = "umc.cmc.1234567890123456789012"
        other = "umc.cmc.2222222222222222222222"
        def graph(url):
            return json.dumps({"results":{"bindings":[
                {"key":{"value":str(edge["id"])},"tv":{"value":tv},"role":{"value":"Performance"}},
                {"key":{"value":str(edge["id"])},"tv":{"value":other},"role":{"value":"Soundtrack performer"}}]}})
        def film(url):
            return '<meta property="og:title" content="Gamma Ray Film - Apple TV"><meta property="og:image" content="https://is1-ssl.mzstatic.com/image/600x900.jpg">'
        result = enrich_film_graph(best, {}, graph_fetch=graph, film_fetch=film, now=10)
        self.assertEqual(result["1"]["subject"], old["subject"])
        cards = result["1"]["categories"][0]["items"]
        self.assertEqual([i["stableId"] for i in cards], [tv])
        self.assertEqual(cards[0]["relationshipDepth"],1)
        self.assertEqual(filter_structural_genre_fallback(result["1"])["categories"][0]["items"],cards)

    def test_watch_final_gate_falls_back_to_genre_and_removes_long_relationships(self):
        from scripts.apple_index_recovery import filter_structural_genre_fallback
        p={"subject":{"primaryArtists":["Pythies"],"genres":["grunge"]},
           "identity":{"level":"HIGH","artistId":"1234"},"categories":[]}
        peer={"title":"Pearl Jam Twenty","creator":"Pearl Jam","discoverySource":"GENRE_ARTIST_FILM","relevanceScore":68}
        far={"title":"Metallica film","creator":"Metallica","discoverySource":"RELATED_ARTIST_FILM",
             "relationshipContext":"Pythies → A → B → C → Metallica — Metallica — Performance"}
        soundtrack={"title":"Film with one song","creator":"Pythies","discoverySource":"VERIFIED_FILM_GRAPH",
                    "relevanceReason":"Pythies — Soundtrack performer","relevanceTier":"DIRECT"}
        p["categories"]=[{"category":"WATCH","items":[far,soundtrack,peer]}]
        self.assertEqual(filter_structural_genre_fallback(p)["categories"][0]["items"],[peer,soundtrack])
        direct={"title":"Own video","creator":"Pythies","relevanceTier":"DIRECT","mediaType":"music-video"}
        p["categories"][0]["items"].append(direct)
        self.assertEqual(filter_structural_genre_fallback(p)["categories"][0]["items"],[direct,soundtrack])

    def test_film_merge_has_no_36_card_ceiling_and_bad_subject_is_not_queried(self):
        from scripts.apple_index_recovery import enrich_cross_media
        def row(i):
            return {"kind":"feature-movie","trackName":"Film " + str(i), "artistName":"Director",
                    "longDescription":"A documentary about Madonna", "trackId":1000+i,
                    "trackViewUrl":"https://itunes.apple.com/fr/movie/test/id" + str(1000+i),
                    "artworkUrl100":"https://example.com/art.jpg"}
        valid = {"subject":{"primaryArtists":["Madonna"]}, "identity":{"level":"HIGH","artistId":"20044"}, "categories":[]}
        invalid = {"subject":{"primaryArtists":["School Is"]}, "identity":{"level":"HIGH","artistId":None}, "categories":[]}
        def fetch(url):
            self.assertNotIn("School+Is",url)
            return json.dumps({"results":[row(i) for i in range(60)]})
        result = enrich_cross_media({"1":(None,valid),"2":(None,invalid)}, {}, fetch=fetch, now=10)
        self.assertNotIn("2",result)
        self.assertGreaterEqual(len(result["1"]["categories"][0]["items"]),60)

    def test_genre_film_transfers_automatic_graph_credit_between_indexed_artists(self):
        from scripts.apple_index_recovery import enrich_genre_artist_films
        def article(pid, slug, name, labels):
            return {"pi": pid, "a": [slug], "t": name + " live", "l": [name] + labels}
        articles = [article("1", "saxon", "Saxon", ["New Wave of British Heavy Metal", "Metal", "Heavy Metal"]),
                    article("2", "maiden", "Iron Maiden", ["NWOBHM", "Heavy Metal", "Rock"]),
                    article("3", "other", "Other Band", ["Death Metal", "Metal"]),
                    article("4", "rap", "Rap Band", ["Rap"]),
                    article("5", "trap", "Trap Band", ["Trap"])]
        index = {"articles": articles, "artists": {a["a"][0]: {"n": a["l"][0], "da": [i]} for i,a in enumerate(articles)}}
        def payload(name, aid, watch=[]):
            return {"subject":{"primaryArtists":[name]}, "identity":{"level":"HIGH","artistId":aid},
                    "categories":[{"category":"LISTEN","items":[{"title":"Existing"}]}] + ([{"category":"WATCH","items":watch}] if watch else [])}
        def film(tv,title):
            return {"stableId":tv, "category":"WATCH", "title":title,"mediaType":"Film",
                    "canonicalAppleUrl":"https://tv.apple.com/fr/movie/test/"+tv,
                    "url":"https://tv.apple.com/fr/movie/test/"+tv,
                    "artworkUrl":"https://is1-ssl.mzstatic.com/image/art.jpg"}
        direct = dict(film("umc.cmc.1111111111111111111111","Saxon Video"), mediaType="music-video")
        tv = "umc.cmc.2222222222222222222222"
        unrelated = "umc.cmc.3333333333333333333333"
        no_art = "umc.cmc.4444444444444444444444"
        best = {"1":(None,payload("Saxon","101",[direct])),
                "2":(None,payload("Iron Maiden","102")), "3":(None,payload("Other Band","103")),
                "4":(None,payload("Rap Band","104")), "5":(None,payload("Trap Band","105"))}
        state = {"filmgraph|102":{"films":{tv:["Performance"],unrelated:["Cast credit"],no_art:["Film subject"]}},
                 "filmcard|"+tv:{"card":film(tv,"Iron Maiden Concert")},
                 "filmcard|"+unrelated:{"card":film(unrelated,"Unrelated acting film")},
                 "filmcard|"+no_art:{"card":dict(film(no_art,"No image"),artworkUrl="")}}
        result = enrich_genre_artist_films(best,state,index,profile_fetch=None,now=10)
        self.assertEqual(set(result),{"1"})
        cards = result["1"]["categories"][-1]["items"]
        self.assertEqual([i["title"] for i in cards],["Saxon Video","Iron Maiden Concert"])
        self.assertIn("NWOBHM",cards[1]["relationshipContext"])
        self.assertEqual(cards[1]["discoverySource"],"GENRE_ARTIST_FILM")
        self.assertEqual(result["1"]["subject"],best["1"][1]["subject"])
        self.assertEqual(result["1"]["identity"],best["1"][1]["identity"])
        # Repeated runs neither duplicate nor recursively propagate peer films.
        best["1"] = (None,result["1"])
        self.assertEqual(enrich_genre_artist_films(best,state,index,profile_fetch=None,now=20),{})
        own_film = dict(film("umc.cmc.5555555555555555555555", "Saxon: Live"), creator="Saxon")
        best["1"][1]["categories"][-1]["items"].append(own_film)
        corrected = enrich_genre_artist_films(best,state,index,profile_fetch=None,now=21)
        self.assertEqual([i["title"] for i in corrected["1"]["categories"][-1]["items"]],
                         ["Saxon: Live", "Saxon Video"])
        self.assertEqual([i["title"] for i in state["watch-genre-fallback|1"]["items"]],["Iron Maiden Concert"])


    def test_broad_genre_not_enough_and_stale_peer_is_removed(self):
        from scripts.apple_index_recovery import enrich_genre_artist_films
        def article(pid, slug, name):
            return {"pi":pid, "a":[slug], "t":name+" live", "l":[name,"Hard Rock"]}
        articles=[article("1","band","Band One"),article("2","maiden","Iron Maiden")]
        articles[1]["l"].append("NWOBHM")
        index={"articles":articles,"artists":{a["a"][0]:{"n":a["l"][0],"da":[i]}
                   for i,a in enumerate(articles)}}
        card={"category":"WATCH","mediaType":"Film","title":"Iron Maiden Film",
              "url":"https://tv.apple.com/fr/movie/test/umc.cmc.1234567890123456789012",
              "artworkUrl":"https://is1-ssl.mzstatic.com/image/art.jpg"}
        peer=dict(card,discoverySource="GENRE_ARTIST_FILM")
        def payload(name, aid, categories):
            return {"subject":{"primaryArtists":[name]},"identity":{"level":"HIGH","artistId":aid},
                    "categories":categories}
        best={"1":(None,payload("Band One","1",[{"category":"WATCH","items":[peer]}])),
              "2":(None,payload("Iron Maiden","2",[]))}
        state={"filmgraph|2":{"films":{"umc.cmc.1234567890123456789012":["Film subject"]}},
               "filmcard|umc.cmc.1234567890123456789012":{"card":card}}
        result=enrich_genre_artist_films(best,state,index,profile_fetch=None,now=10)
        self.assertEqual(result["1"]["categories"],[])
        best["1"]=(None,result["1"])
        self.assertNotIn("1",enrich_genre_artist_films(best,state,index,profile_fetch=None,now=20))

    def test_editorial_genre_overrides_secondary_external_genre(self):
        from scripts.apple_index_recovery import enrich_genre_artist_films
        labels=[("1","acdc","AC/DC",["Hard Rock","Rock"]),
                ("2","clapton","Eric Clapton",["Blues Rock","Classic Rock","Blues"]),
                ("3","hard","Hard Rock Band",["Hard Rock","Rock"]),
                ("4","maiden","Iron Maiden",["Hard Rock","Heavy Metal","NWOBHM"])]
        articles=[{"pi":pid,"a":[slug],"t":name+" live","l":[name]+genres}
                  for pid,slug,name,genres in labels]
        index={"articles":articles,"artists":{a["a"][0]:{"n":a["l"][0],"da":[i]}
                   for i,a in enumerate(articles)}}
        tv="umc.cmc.1234567890123456789012"
        card={"category":"WATCH","mediaType":"Film","title":"AC/DC: Concert",
              "url":"https://tv.apple.com/fr/movie/test/"+tv,
              "artworkUrl":"https://is1-ssl.mzstatic.com/image/art.jpg"}
        peer=dict(card,discoverySource="GENRE_ARTIST_FILM")
        best={pid:(None,{"subject":{"primaryArtists":[name]},"identity":{"level":"HIGH","artistId":pid},
                         "categories":[{"category":"WATCH","items":[peer]}] if pid=="2" else []})
              for pid,_,name,_ in labels}
        state={"filmgraph|1":{"films":{tv:["Film subject"]}},
               "filmcard|"+tv:{"card":card},
               "genreprofile|1":{"genres":["hard rock","blues rock"],"retryAt":999},
               "genreprofile|3":{"genres":["hard rock","blues rock"],"retryAt":999}}
        result=enrich_genre_artist_films(best,state,index,profile_fetch=None,now=10)
        self.assertEqual(result["2"]["categories"],[])
        self.assertEqual(result["3"]["categories"][-1]["items"][0]["creator"],"AC/DC")
        self.assertNotIn("4",result)
        self.assertIn("Hard Rock",result["3"]["categories"][-1]["items"][0]["relationshipContext"])

    def test_corroborated_medium_identity_preserves_existing_media_and_rejects_conflicts(self):
        from scripts.apple_index_recovery import corroborate_index_identities, verified_artist_ids
        name="Example Actor"
        title=name+" @ Bataclan"
        def album(number, aid="1234"):
            return {"title":"Album "+str(number), "creator":name, "appleArtistId":aid,
                    "mediaType":"Album", "relevanceTier":"DIRECT",
                    "canonicalAppleUrl":"https://music.apple.com/fr/album/album/"+str(number)}
        old={"subject":{"title":title,"primaryArtists":[name]},
             "identity":{"level":"MEDIUM","artistId":"1234"},
             "categories":[{"category":"LISTEN","items":[album(100),album(101)]}]}
        index={"articles":[{"pi":"1","a":["actor"],"t":title,"l":[name,"Americana"]}],
               "artists":{"actor":{"n":name,"da":[0],"identity":{"ambiguityClass":"distinctive"}}}}
        best={"1":(None,old)}
        result=corroborate_index_identities(best,index)
        self.assertEqual(verified_artist_ids(result["1"]),{name:"1234"})
        self.assertEqual(result["1"]["categories"],old["categories"])
        self.assertEqual(old["identity"]["level"],"MEDIUM")
        self.assertEqual(corroborate_index_identities({"1":(None,dict(old,categories=[
            {"category":"LISTEN","items":[album(100),album(100)]}]))},index),{})
        conflict=dict(old,identity={"level":"HIGH","artistId":"4321"},
                      categories=[{"category":"LISTEN","items":[album(200,"4321")]}])
        self.assertEqual(corroborate_index_identities(dict(best,**{"2":(None,conflict)}),index),{})
        index["artists"]["actor"]["identity"]["ambiguityClass"]="ambiguous"
        self.assertEqual(corroborate_index_identities(best,index),{})

    def test_exact_editorial_subject_reconciliation_uses_playlist_identity_and_drops_wrong_namesake(self):
        from scripts.apple_index_recovery import reconcile_editorial_subjects, verified_artist_ids
        from urllib.parse import urlsplit, parse_qs
        name="The Example Effect"
        alt="Example Effect"
        def card(n,aid,i,provenance=None,tier="DIRECT"):
            return {"title":"Album "+str(i),"creator":n,"appleArtistId":aid,"mediaType":"Album",
                    "relevanceTier":tier,"recommendationProvenance":provenance,
                    "canonicalAppleUrl":"https://music.apple.com/fr/album/"+str(i),
                    "artworkUrl":"https://example.com/art.jpg"}
        def article(pid, headline, names, ids, items):
            return (None,{"postId":pid,"subject":{"title":headline,"primaryArtists":names},
                          "identity":ids,"categories":[{"category":"LISTEN","items":items}]})
        titles=[name+" releases new single",name+" @ Paris",name+" and Other Band announce tour"]
        best={
            "1":article("1",titles[0],[name],{"level":"MEDIUM","artistId":None},
                         [card("Unrelated Metal","999",400,"GENRE_NEIGHBOR","CONTENT_GENRE_FALLBACK")]),
            "2":article("2",titles[1],[alt],{"level":"HIGH","artistId":"222"},[card(alt,"222",201)]),
            "3":article("3",titles[2],["Other Band"],{"level":"HIGH","artistId":"333"},[card("Other Band","333",301)]),
            "4":article("4","Friday's Playlist: Metal",[name],{"level":"INDEX_VERIFIED","source":"PLAYLIST_TRACKLIST","artistIds":{name:"111"}},
                         [card(name,"111",101,"PLAYLIST_TRACKLIST")])}
        index={"articles":[{"pi":str(i+1),"t":t,"y":"news" if i!=1 else "concert_review",
                            "a":["effect"]+(["other"] if i==2 else []),"l":[name]+(["Other Band"] if i==2 else [])}
                           for i,t in enumerate(titles)],
               "artists":{"effect":{"n":name,"da":[0,1,2],"identity":{"ambiguityClass":"distinctive"}},
                          "other":{"n":"Other Band","da":[2],"identity":{"ambiguityClass":"distinctive"}}}}
        calls=[]
        def fetch(url):
            calls.append(url)
            self.assertEqual(parse_qs(urlsplit(url).query)["id"],["111"])
            def row(i,artist,aid):
                return {"wrapperType":"collection","artistName":artist,"artistId":aid,"collectionId":i,
                    "collectionName":"Release "+str(i),"collectionViewUrl":"https://music.apple.com/fr/album/"+str(i),
                    "artworkUrl100":"https://example.com/art.jpg"}
            return json.dumps({"results":[row(i,name,"111") for i in [102,103,104]]+[row(201,alt,"222")]})
        state={}
        repairs=reconcile_editorial_subjects(best,index,state,fetch=fetch,now=10)
        self.assertEqual(set(repairs),{"1","2","3"})
        self.assertEqual(len(calls),1)
        for pid in ("1","2"):
            self.assertEqual(verified_artist_ids(repairs[pid]),{name:"111"})
            self.assertEqual({i["creator"] for i in repairs[pid]["categories"][0]["items"]},{name})
        self.assertEqual(verified_artist_ids(repairs["3"]),{name:"111","Other Band":"333"})
        self.assertEqual(repairs["3"]["categories"][0]["items"][0]["creator"],name)
        self.assertEqual({i["creator"] for i in repairs["3"]["categories"][0]["items"]},{name,"Other Band"})
        self.assertEqual(reconcile_editorial_subjects(best,index,state,fetch=lambda _:self.fail("cache should win"),now=20),repairs)
        # Exact same spelling with a competing ID must not be resolved by a guess.
        conflict=article("5","Another article",[name],{"level":"HIGH","artistId":"444"},[card(name,"444",401)])
        self.assertEqual(reconcile_editorial_subjects(dict(best,**{"5":conflict}),index,{},fetch=lambda _:self.fail("ambiguous"),now=10),{})

    def test_editorial_reconciliation_removes_unmapped_legacy_artist_catalogue(self):
        from scripts.apple_index_recovery import reconcile_editorial_subjects, verified_artist_ids
        from urllib.parse import urlsplit, parse_qs
        name="Example Performer"
        title=name+" @ Nouveau Casino"
        def card(creator,aid,ident,media="Album"):
            return {"title":creator+" Release","creator":creator,"appleArtistId":aid,"mediaType":media,
                    "relevanceTier":"DIRECT","artworkUrl":"https://example.com/art.jpg",
                    "canonicalAppleUrl":"https://music.apple.com/fr/"+("album" if media=="Album" else "music-video")+"/"+ident}
        old={"postId":"1","subject":{"title":title,"primaryArtists":[name,"Wrong Band"]},
             "identity":{"level":"HIGH","artistId":"222"},
             "categories":[{"category":"LISTEN","items":[card("Wrong Band","222","33")]},
                           {"category":"WATCH","items":[card("Wrong Band","222","34","music-video")]}]}
        idx={"articles":[{"pi":"1","t":title,"y":"concert_review","a":["example"],"l":[name,"Wrong Band"]}],
             "artists":{"example":{"n":name,"da":[0],"identity":{"appleIdentityConfidence":"HIGH","appleArtistId":"111"}}}}
        def fetch(url):
            self.assertEqual(parse_qs(urlsplit(url).query)["id"],["111"])
            return json.dumps({"results":[{"wrapperType":"collection","artistName":name,"artistId":"111","collectionId":i,
                    "collectionName":"Release "+str(i),"collectionViewUrl":"https://music.apple.com/fr/album/"+str(i),
                    "artworkUrl100":"https://example.com/100x100bb.jpg"} for i in (101,102,103)]})
        revised=reconcile_editorial_subjects({"1":(None,old)},idx,{},fetch=fetch,now=1)["1"]
        self.assertEqual(verified_artist_ids(revised),{name:"111"})
        self.assertEqual([g["category"] for g in revised["categories"]],["LISTEN"])
        self.assertEqual({i["appleArtistId"] for i in revised["categories"][0]["items"]},{"111"})

    def test_mimi_barks_review_rejects_both_wargasm_catalogues(self):
        from unittest.mock import patch
        from scripts.apple_index_recovery import repair_reviewed_articles, REVIEWED_ARTICLE_REPAIRS, verified_artist_ids
        from urllib.parse import urlsplit, parse_qs
        pid="3964454616000733615"
        record=REVIEWED_ARTICLE_REPAIRS[pid]
        wrong={"postId":pid,"subject":{"primaryArtists":["Mimi Barks","Wargasm"]},
               "identity":{"level":"HIGH","artistId":"22575637"},
               "categories":[{"category":"LISTEN","items":[{"creator":"Wargasm","appleArtistId":"22575637"}]}]}
        ids=record["appleRecommendationRepair"]["preferredReleaseIds"]["Mimi Barks"]
        def fetch(url):
            self.assertEqual(parse_qs(urlsplit(url).query)["id"],["1462415733"])
            def row(ident,name,aid):
                return {"wrapperType":"collection","artistId":aid,"artistName":name,"collectionId":ident,
                        "collectionName":"Release "+ident,"collectionViewUrl":"https://music.apple.com/fr/album/"+ident,
                        "artworkUrl100":"https://example.com/100x100bb.jpg"}
            return json.dumps({"results":[row(i,"Mimi Barks","1462415733") for i in ids]+[
                row("123","Wargasm","22575637"),row("456","WARGASM (UK)","1476730259")]})
        with patch("scripts.apple_index_recovery.REVIEWED_ARTICLE_REPAIRS",{pid:record}):
            revised=repair_reviewed_articles({pid:(None,wrong)},fetch=fetch)[pid]
            self.assertEqual(verified_artist_ids(revised),{"Mimi Barks":"1462415733"})
            self.assertEqual(revised["subject"]["primaryArtists"],["Mimi Barks"])
            self.assertEqual({i["appleArtistId"] for i in revised["categories"][0]["items"]},{"1462415733"})
            self.assertEqual(repair_reviewed_articles({pid:(None,wrong)},fetch=lambda _: (_ for _ in ()).throw(OSError("temporary"))),{pid:None})

    def test_repertoire_project_identity_survives_title_variant_and_outranks_genre(self):
        from scripts.apple_index_recovery import reconcile_editorial_subjects, enrich_repertoire_catalogues, verified_artist_ids
        url="https://example.test/beat-review"
        old={"postId":"1","subject":{"title":"BEAT @ Olympia","primaryArtists":["Beat"]},
             "identity":{"level":"HIGH","artistId":"627204"},"categories":[{"category":"WATCH","items":[
                 {"title":"Genre film","creator":"Deep Purple","discoverySource":"GENRE_ARTIST_FILM","mediaType":"Film"}]}]}
        source={"postId":"2","subject":{"primaryArtists":["King Crimson"]},"identity":{"level":"HIGH","artistId":"627204"},
                "categories":[{"category":"LISTEN","items":[{"title":"Discipline","creator":"King Crimson","appleArtistId":"627204",
                  "relevanceTier":"DIRECT","mediaType":"Album","canonicalAppleUrl":"https://music.apple.com/fr/album/123",
                  "artworkUrl":"https://example.test/art.jpg"}]},{"category":"WATCH","items":[
                  {"title":"Indiscipline","creator":"King Crimson","appleArtistId":"627204","relevanceTier":"DIRECT",
                   "mediaType":"music-video","canonicalAppleUrl":"https://music.apple.com/fr/music-video/124","artworkUrl":"https://example.test/art.jpg"}]}]}
        index={"articles":[{"pi":"1","u":url,"t":"BEAT @ L'Olympia","y":"concert_review","a":["beat"],"l":["Beat"]}],
               "artists":{"beat":{"n":"BEAT","da":[0],"identity":{"ambiguityClass":"common_word"}}}}
        best={"1":(None,old),"2":(None,source)}
        def fetch(_):
            return json.dumps({"results":[{"wrapperType":"collection","artistName":"BEAT","artistId":"1807481577",
                          "collectionId":1819759822,"collectionName":"Live","collectionViewUrl":"https://music.apple.com/fr/album/live/1819759822",
                          "artworkUrl100":"https://example.test/art.jpg"}]})
        repaired=reconcile_editorial_subjects(best,index,{},fetch=fetch,now=1)["1"]
        self.assertEqual(verified_artist_ids(repaired),{"BEAT":"1807481577"})
        best["1"]=(None,repaired)
        result=enrich_repertoire_catalogues(best,{})["1"]
        self.assertEqual(result["identity"]["repertoireArtistIds"],{"King Crimson":"627204"})
        listen=next(g["items"] for g in result["categories"] if g["category"]=="LISTEN")
        self.assertEqual([i["creator"] for i in listen],["BEAT","King Crimson"])
        self.assertEqual(listen[1]["relevanceTier"],"CLOSELY_RELATED")
        watch=next(g["items"] for g in result["categories"] if g["category"]=="WATCH")
        self.assertEqual([i["creator"] for i in watch],["King Crimson"])
        self.assertEqual(watch[0]["discoverySource"],"REPERTOIRE_ARTIST")
        self.assertEqual(enrich_repertoire_catalogues({"1":(None,result),"2":(None,source)},{}),{})

    def test_iommi_keeps_own_catalogue_and_adds_sabbath_films(self):
        from scripts.apple_index_recovery import enrich_repertoire_catalogues
        def article(pid,name,aid,groups):
            return {"postId":pid,"subject":{"primaryArtists":[name]},"identity":{"level":"HIGH","artistIds":{name:aid}},
                    "categories":[{"category":cat,"items":items} for cat,items in groups.items()]}
        def album(name,aid,ident,title):
            return {"stableId":ident,"category":"LISTEN","title":title,"creator":name,"appleArtistId":aid,
                    "relevanceTier":"DIRECT","mediaType":"Album","canonicalAppleUrl":"https://music.apple.com/fr/album/"+ident,
                    "artworkUrl":"https://example.test/a.jpg"}
        own=album("Tony Iommi","462585","1","Fused")
        band=album("Black Sabbath","165907","2","Paranoid")
        film={"stableId":"umc.cmc.6edyapdrqmyo7cxyvomh81cpa","title":"Black Sabbath - Paranoid","creator":"Black Sabbath",
              "relevanceTier":"DIRECT","category":"WATCH","mediaType":"Film","discoverySource":"REVIEWED_APPLE_TV",
              "relevanceReason":"Concert documentary — Black Sabbath","canonicalAppleUrl":"https://tv.apple.com/fr/movie/black-sabbath-paranoid/umc.cmc.6edyapdrqmyo7cxyvomh81cpa",
              "artworkUrl":"https://example.test/a.jpg"}
        a=article("1","Tony Iommi","462585",{"LISTEN":[own]})
        b=article("2","Black Sabbath","165907",{"LISTEN":[band],"WATCH":[film]})
        p=enrich_repertoire_catalogues({"1":(None,a),"2":(None,b)},{})["1"]
        self.assertEqual(p["identity"]["repertoireArtistIds"],{"Black Sabbath":"165907"})
        self.assertEqual([x["title"] for x in p["categories"][0]["items"]],["Fused","Paranoid"])
        self.assertEqual(p["categories"][1]["items"][0]["discoverySource"],"REPERTOIRE_ARTIST")

    def test_unpinned_catalogue_does_not_remove_definite_article(self):
        def row(i,name,aid):
            return {"wrapperType":"collection","artistName":name,"artistId":aid,"collectionId":i,
                "collectionName":str(i),"collectionViewUrl":"https://music.apple.com/fr/album/"+str(i),
                "artworkUrl100":"https://example.com/art.jpg"}
        data={"results":[row(i,"Example Effect","222") for i in range(1,4)]}
        self.assertIsNone(generate_artist_payload({"id":"1","title":"The Example Effect"},"The Example Effect",lambda _:json.dumps(data)))
        data["results"] += [row(i,"The Example Effect","111") for i in range(4,7)]
        result=generate_artist_payload({"id":"1","title":"The Example Effect"},"The Example Effect",lambda _:json.dumps(data))
        self.assertEqual(result["identity"]["artistId"],"111")

    def test_missing_apple_crosswalk_resolves_actor_through_birth_date_and_film_credits(self):
        from scripts.apple_index_recovery import enrich_apple_tv_catalogues
        import urllib.parse
        name="Example Actor"
        person="umc.cpc.1234567890123456789012"
        seed="umc.cmc.1234567890123456789012"
        movie="umc.cmc.2345678901234567890123"
        wrong="umc.cmc.3456789012345678901234"
        link='<a href="/fr/person/example-actor/'+person+'">Example Actor</a>'
        art='<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg">'
        def graph(url):
            query=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["query"][0]
            if "wdt:P569" in query:
                self.assertIn("YEAR(?born) = 1960",query)
                self.assertIn("MONTH(?born) = 8",query)
                self.assertIn("DAY(?born) = 7",query)
                rows=[{"person":{"value":"http://www.wikidata.org/entity/Q123"}}]
            elif "wd:Q123" in query:
                rows=[{"tv":{"value":seed}}]
            else:
                self.assertIn("wdt:P2850",query)
                rows=[]
            return json.dumps({"results":{"bindings":rows}})
        def film(url):
            if "music.apple.com" in url:
                return '<meta property="og:title" content="Example Actor - Apple Music"><span>BORN</span><span>August 7, 1960</span>'
            if url.endswith("/"+person):
                return '<meta property="og:title" content="Films et séries avec Example Actor – Apple TV">'+''.join(
                    '<a href="/fr/movie/film/'+tv+'">Film</a>' for tv in (seed,movie,wrong))
            if url.endswith("/"+seed):
                return '<meta property="og:title" content="Seed film - Apple TV">'+art+link
            if url.endswith("/"+movie):
                return '<meta property="og:title" content="Other film - Apple TV">'+art+link
            if url.endswith("/"+wrong):
                return '<meta property="og:title" content="Unrelated film - Apple TV">'+art
            self.fail(url)
        genre={"title":"Genre suggestion","mediaType":"Film","relevanceScore":68,
               "discoverySource":"GENRE_ARTIST_FILM"}
        payload={"subject":{"primaryArtists":[name]},"identity":{"level":"INDEX_VERIFIED","artistId":"1234",
                 "verificationSource":"CONTENT_INDEX_CATALOGUE"},
                 "categories":[{"category":"WATCH","items":[genre]}]}
        state={}
        result=enrich_apple_tv_catalogues({"1":(None,payload)},state,graph_fetch=graph,film_fetch=film,now=10)
        cards=result["1"]["categories"][-1]["items"]
        self.assertEqual([x["title"] for x in cards],["Seed film","Other film","Genre suggestion"])
        self.assertEqual(state["tvidentity|1234"]["personQid"],"Q123")
        self.assertEqual(state["tvperson|1234"]["person"],person)
        self.assertIsNone(state["tvcredit|1234|"+wrong]["card"])

    def test_snapshot_cross_catalogue_discovery_requires_reciprocal_music_id(self):
        from scripts.apple_index_recovery import enrich_apple_tv_catalogues, apple_snapshot_person
        name="Example Actor"
        person="umc.cpc.1234567890123456789012"
        movie="umc.cmc.1234567890123456789012"
        music='<a href="https://music.apple.com/us/artist/example-actor/1234">Apple Music</a>'
        tv='<a href="https://tv.apple.com/us/person/'+person+'">Apple TV</a>'
        snapshot='<title>Example Actor - Movies, TV Shows, Music, and Podcasts - Apple Snapshot</title><h1>Example Actor</h1>'+music+tv
        def fetch(url):
            if "music.apple.com" in url:
                return '<title>Example Actor - Apple Music</title><a href="https://snapshot.apple.com/us/person/5678">Example Actor on Apple</a>'
            if "snapshot.apple.com" in url:
                return snapshot
            if url.endswith("/"+person):
                return '<meta property="og:title" content="Films et séries avec Example Actor – Apple TV"><a href="/fr/movie/film/'+movie+'">Film</a>'
            if url.endswith("/"+movie):
                return '<meta property="og:title" content="French film - Apple TV"><meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg"><a href="/fr/person/example-actor/'+person+'">Example Actor</a>'
            self.fail(url)
        def empty_graph(url):
            self.assertIn("P2850",url)
            return json.dumps({"results":{"bindings":[]}})
        best={"1":(None,{"subject":{"primaryArtists":[name]},"identity":{"level":"HIGH","artistId":"1234"},"categories":[]})}
        state={}
        result=enrich_apple_tv_catalogues(best,state,graph_fetch=empty_graph,film_fetch=fetch,now=10)
        self.assertEqual(result["1"]["categories"][0]["items"][0]["title"],"French film")
        self.assertEqual(state["tvidentity|1234"]["source"],"APPLE_SNAPSHOT")
        self.assertEqual(state["tvidentity|1234"]["person"],person)
        self.assertIsNone(apple_snapshot_person("5678","9999",name,fetch=lambda _:snapshot))
        self.assertIsNone(apple_snapshot_person("5678","1234",name,fetch=lambda _:snapshot+
          '<a href="https://tv.apple.com/us/person/umc.cpc.2345678901234567890123">Other</a>'))
        self.assertIsNone(apple_snapshot_person("5678","1234","Wrong Actor",fetch=lambda _:snapshot))

    def test_birth_crosswalk_rejects_ambiguous_humans_conflicting_ids_and_wrong_artist_page(self):
        from scripts.apple_index_recovery import query_birth_identity, apple_artist_birthdate
        def row(q,aid=None):
            data={"person":{"value":"http://www.wikidata.org/entity/"+q}}
            if aid:
                data["apple"]={"value":aid}
            return data
        def lookup(rows):
            return lambda _:json.dumps({"results":{"bindings":rows}})
        self.assertIsNone(query_birth_identity("Example Actor","1","1960-08-07",fetch=lookup([row("Q1"),row("Q2")])))
        self.assertIsNone(query_birth_identity("Example Actor","1","1960-08-07",fetch=lookup([row("Q1","2")])))
        self.assertEqual(query_birth_identity("Example Actor","1","1960-08-07",fetch=lookup([row("Q1","1")])),"Q1")
        self.assertIsNone(apple_artist_birthdate("1","Example Actor",fetch=lambda _:
             '<meta property="og:title" content="Different Person - Apple Music">BORN August 7, 1960'))
        self.assertIsNone(apple_artist_birthdate("1","Example Actor",fetch=lambda _:
             '<meta property="og:title" content="Example Actor - Apple Music">BORN 1960'))

    def test_apple_tv_discovers_catalogue_from_organic_verified_credit(self):
        from scripts.apple_index_recovery import enrich_apple_tv_catalogues
        person="umc.cpc.54b2e0xotdcfnoy4h9tz8rqhc"
        seed="umc.cmc.57x7tgjvpjeesswjdj7tcfz11"
        movie="umc.cmc.1w7xc7qzk8qnkwxegc84obng3"
        unrelated="umc.cmc.1111111111111111111111"
        link='<a href="/fr/person/eric-clapton/'+person+'">Eric Clapton</a>'
        art='<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg">'
        def graph(url):
            return json.dumps({"results":{"bindings":[{"key":{"value":"123853"},"artist":{"value":"http://www.wikidata.org/entity/Q48187"}}]}})
        def film(url):
            if url.endswith("/"+person):
                return '<meta property="og:title" content="Films avec Eric Clapton - Apple TV">' + ''.join('<a href="/fr/movie/film/'+tv+'">Film</a>' for tv in (movie,unrelated))
            if url.endswith("/"+seed):
                return link
            if url.endswith("/"+movie):
                return '<meta property="og:title" content="Eric Clapton: Planes, Trains and Eric - Apple TV">'+art+link
            if url.endswith("/"+unrelated):
                return '<meta property="og:title" content="Unrelated film - Apple TV">'+art
            self.fail(url)
        seed_card={"category":"WATCH","mediaType":"Film","title":"Existing verified film","creator":"Eric Clapton",
                   "discoverySource":"VERIFIED_FILM_GRAPH","canonicalAppleUrl":"https://tv.apple.com/fr/movie/"+seed,
                   "relationshipContext":"Eric Clapton — Performance"}
        best={"1":(None,{"subject":{"primaryArtists":["Eric Clapton"]},"identity":{"level":"HIGH","artistId":"123853"},
                    "categories":[{"category":"WATCH","items":[seed_card]}]})}
        state={}
        result=enrich_apple_tv_catalogues(best,state,graph_fetch=graph,film_fetch=film,now=10)
        cards=result["1"]["categories"][-1]["items"]
        self.assertEqual(cards[0]["title"],"Eric Clapton: Planes, Trains and Eric")
        self.assertEqual(cards[0]["discoverySource"],"VERIFIED_APPLE_TV_CREDIT")
        self.assertEqual(cards[0]["relevanceTier"],"DIRECT")
        self.assertNotIn("Unrelated film",[c["title"] for c in cards])
        self.assertEqual(state["tvperson|123853"]["person"],person)
        self.assertIsNone(state["tvcredit|123853|"+unrelated]["card"])
        best["1"]=(None,result["1"])
        self.assertEqual(enrich_apple_tv_catalogues(best,state,graph_fetch=lambda _:self.fail("Unexpected lookup"),
                         film_fetch=lambda _:self.fail("Unexpected fetch"),now=20),{})

    def test_acdc_short_name_requires_title_and_musical_context(self):
        from scripts.apple_index_recovery import cross_media_item, reviewed_tv_items
        row={"kind":"feature-movie","trackName":"AC/DC: Live at Donington",
             "artistName":"David Mallet","trackId":123,
             "trackViewUrl":"https://itunes.apple.com/fr/movie/id123",
             "longDescription":"AC/DC in concert at Donington.",
             "artworkUrl100":"https://is1-ssl.mzstatic.com/image/a.jpg"}
        self.assertIsNotNone(cross_media_item(row,"AC/DC","movie"))
        self.assertIsNone(cross_media_item(dict(row,trackName="Another film"),"AC/DC","movie"))
        self.assertIsNone(cross_media_item(dict(row,longDescription="AC/DC electricity."),"AC/DC","movie"))
        self.assertIsNone(cross_media_item(dict(row,trackName="Yes",longDescription="Yes in concert."),"Yes","movie"))
        cards=reviewed_tv_items("AC/DC",state={},fetch=lambda _: '<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg">',now=10)
        self.assertEqual(len(cards),3)
        self.assertTrue(all(c["artworkUrl"] for c in cards))

    def test_genre_profiles_use_exact_id_and_conservative_evidence(self):
        from scripts.apple_index_recovery import query_genre_profiles, enrich_genre_artist_films
        def row(aid,q,genre):
            return {"key":{"value":aid},"artist":{"value":"http://www.wikidata.org/entity/"+q},"genreLabel":{"value":genre}}
        rows=[row("12","Q12","power metal"),row("13","Q13","jazz"),row("13","Q14","rock"),
              row("999","Q99","power metal")]
        self.assertEqual(query_genre_profiles(["12","13"],fetch=lambda _:json.dumps({"results":{"bindings":rows}})),{"12":["power metal"]})
        # A co-billing cannot make an artist inherit the genre of the headliner.
        a={"pi":"1","a":["one","two"],"t":"Band One with Band Two","l":["Band One","Band Two","Power Metal"]}
        index={"articles":[a],"artists":{"one":{"n":"Band One","da":[0]},"two":{"n":"Band Two","da":[0]}}}
        best={"1":(None,{"subject":{"primaryArtists":["Band One"]},"identity":{"level":"HIGH","artistId":"12"},"categories":[]}),
              "2":(None,{"subject":{"primaryArtists":["Band Two"]},"identity":{"level":"HIGH","artistId":"13"},"categories":[]})}
        state={}
        enrich_genre_artist_films(best,state,index,profile_fetch=lambda _:json.dumps({"results":{"bindings":rows}}),now=10)
        self.assertEqual(state["genreprofile|12"]["genres"],["power metal"])
        self.assertEqual(state["genreprofile|13"]["genres"],[])

    def test_madonna_reviewed_concert_films_have_artwork(self):
        from scripts.apple_index_recovery import reviewed_tv_items
        state = {}
        cards = reviewed_tv_items("Madonna", state=state, fetch=lambda url: '<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/thumb/test/600x900.jpg">', now=1000)
        self.assertIn("Madame X", [i["title"] for i in cards])
        self.assertIn("Rebel Heart Tour", [i["title"] for i in cards])
        self.assertTrue(all(i["artworkUrl"] for i in cards))

    def test_cross_media_reviewed_film_and_affiliate(self):
        from scripts.apple_index_recovery import cross_media_item, affiliate_link
        from urllib.parse import urlparse, parse_qs
        row = {"kind": "feature-movie", "trackName": "The Man Who Fell to Earth",
               "artistName": "Nicolas Roeg", "trackId": 123,
               "trackViewUrl": "https://itunes.apple.com/fr/movie/test/id123?at=wrong&uo=4"}
        item = cross_media_item(row, "David Bowie", "movie",
                                ("The Man Who Fell to Earth", "Nicolas Roeg", "Acting role"))
        self.assertEqual(item["mediaType"], "Film")
        self.assertEqual(parse_qs(urlparse(item["url"]).query)["at"], ["1010lScn"])
        self.assertIsNone(cross_media_item(dict(row, artistName="Different Director"), "David Bowie", "movie",
                                ("The Man Who Fell to Earth", "Nicolas Roeg", "Acting role")))
        self.assertIsNone(affiliate_link("https://books.apple.com/fr/book/test/id123", "READ"))
        self.assertIsNone(affiliate_link("https://music.apple.com.evil.example/test", "LISTEN"))

    def test_cross_media_cached_film_preserves_existing_music(self):
        from scripts.apple_index_recovery import enrich_cross_media
        row = {"kind": "feature-movie", "trackName": "Labyrinth",
               "artistName": "Jim Henson", "trackId": 123,
               "trackViewUrl": "https://itunes.apple.com/fr/movie/test/id123", "artworkUrl100": "https://example.com/art.jpg"}
        from urllib.parse import urlparse, parse_qs
        calls = []
        def fetch(url):
            term = parse_qs(urlparse(url).query)["term"][0]
            calls.append(term)
            return json.dumps({"results": [row] if term == "Labyrinth" else []})
        music = {"category": "LISTEN", "items": [{"title": "Low"}]}
        best = {"1": (("", 1), {"subject": {"primaryArtists": ["David Bowie"]},
                "identity": {"level": "HIGH", "artistId": "551695"}, "categories": [music]})}
        state = {}
        result = enrich_cross_media(best, state, fetch=fetch, now=1000)
        self.assertEqual(result["1"]["categories"][0], music)
        self.assertEqual(result["1"]["categories"][1]["items"][0]["title"], "Labyrinth")
        count = len(calls)
        result = enrich_cross_media(best, state, fetch=fetch, now=1900)
        self.assertEqual(len(calls), count)
        self.assertEqual(result["1"]["categories"][1]["items"][0]["title"], "Labyrinth")




import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs

from scripts.apple_index_recovery import (
    enrich_film_subjects, synopsis_is_film_subject, query_artist_wiki_pages,
    cross_media_item,
)

TV="umc.cmc.6owwtik57zo2swi3k764k4fdb"
OTHER="umc.cmc.1111111111111111111111"
SYNOPSIS="Dans la Norvège des années 1990, Euronymous fonde le groupe Mayhem et devient une figure du black metal."


def article(name, aid):
    return {"subject":{"primaryArtists":[name]}, "identity":{"level":"HIGH","artistId":aid},
            "categories":[{"category":"LISTEN","items":[{"title":"Existing album"}]}]}


def binding(key,artist,page):
    return {k:{"value":v} for k,v in (("key",key),("artist",artist),("page",page))}


def metadata(title,synopsis):
    return f'<meta property="og:title" content="{title} - Apple TV"><meta property="og:description" content="{synopsis}"><meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg">'


class FilmSubjectTests(unittest.TestCase):
    def test_exact_identity_backlink_catalogue_and_synopsis_without_seed(self):
        requests=[]
        def fetch(url):
            requests.append(url)
            host=urlsplit(url).hostname
            if host=="query.wikidata.org":
                return json.dumps({"results":{"bindings":[
                    binding("48820563","http://www.wikidata.org/entity/Q485116","https://en.wikipedia.org/wiki/Mayhem_(band)")]}})
            if host=="en.wikipedia.org":
                self.assertIn('linksto:"Mayhem (band)"',parse_qs(urlsplit(url).query)["gsrsearch"][0])
                return json.dumps({"query":{"pages":[{"pageprops":{"wikibase_item":"Q30765956"}},
                    {"pageprops":{"wikibase_item":"Q123"}}]}})
            if host=="www.wikidata.org":
                def entity(tv):
                    return {"claims":{"P9586":[{"mainsnak":{"datavalue":{"value":tv}}}]}}
                return json.dumps({"entities":{"Q30765956":entity(TV),"Q123":entity(OTHER)}})
            if host=="tv.apple.com":
                if url.endswith(TV):
                    return metadata("Lords of Chaos",SYNOPSIS)
                return metadata("Unrelated Mayhem","A story of chaos and mayhem in a city.")
            self.fail(url)
        state={}
        best={"1":(None,article("Mayhem","48820563")),"2":(None,article("Mayhem","9876"))}
        with patch("scripts.apple_index_recovery.REVIEWED_FILM_SUBJECT_SEEDS",{}):
            result=enrich_film_subjects(best,state,fetch=fetch,film_fetch=fetch,now=10,max_lookups=10)
            self.assertEqual(set(result),{"1"})
            cards=result["1"]["categories"][-1]["items"]
            self.assertEqual([c["title"] for c in cards],["Lords of Chaos"])
            self.assertEqual(cards[0]["relevanceTier"],"DIRECT")
            self.assertEqual(cards[0]["discoverySource"],"VERIFIED_FILM_SUBJECT")
            self.assertTrue(cards[0]["artworkUrl"])
            self.assertIn("at=1010lScn",cards[0]["url"])
            best["1"]=(None,result["1"])
            before=len(requests)
            self.assertEqual(enrich_film_subjects(best,state,fetch=fetch,film_fetch=fetch,now=20,max_lookups=10),{})
            self.assertEqual(len(requests),before)

    def test_identity_conflict_fails_closed(self):
        records=[binding("10","Q1","https://en.wikipedia.org/wiki/A"),
                 binding("10","Q2","https://en.wikipedia.org/wiki/B")]
        self.assertEqual(query_artist_wiki_pages(["10"],fetch=lambda _:json.dumps({"results":{"bindings":records}})),{})

    def test_subject_language_and_incidental_mention(self):
        self.assertTrue(synopsis_is_film_subject("Mayhem",SYNOPSIS))
        self.assertTrue(synopsis_is_film_subject("Joy Division","The story of Joy Division and its music."))
        self.assertTrue(synopsis_is_film_subject("The Runaways","A biopic about The Runaways."))
        self.assertTrue(synopsis_is_film_subject("King Crimson","What began as a documentary about the cult rock band King Crimson changed direction."))
        self.assertTrue(synopsis_is_film_subject("King Crimson","What began as a movie about the notorious rock group King Crimson became a music documentary."))
        self.assertFalse(synopsis_is_film_subject("King Crimson","The soundtrack of the film includes music by King Crimson."))

        self.assertFalse(synopsis_is_film_subject("Mayhem","The soundtrack includes a track by Mayhem."))
        self.assertFalse(synopsis_is_film_subject("Mayhem","A concert takes place amid mayhem."))
        row={"kind":"feature-movie","trackName":"Lords of Chaos","trackId":123,
             "artistName":"Jonas Åkerlund","trackViewUrl":"https://itunes.apple.com/fr/movie/id123",
             "longDescription":SYNOPSIS,"artworkUrl100":"https://is1-ssl.mzstatic.com/image/art.jpg"}
        self.assertEqual(cross_media_item(row,"Mayhem","movie")["relevanceTier"],"DIRECT")
        self.assertIsNone(cross_media_item(dict(row,longDescription="A story of mayhem in the city."),"Mayhem","movie"))

    def test_verified_seed_is_id_specific(self):
        best={"1":(None,article("Mayhem","48820563")),"2":(None,article("Mayhem","42"))}
        result=enrich_film_subjects(best,{},max_lookups=0,max_films=0,now=10,
            film_fetch=lambda _:metadata("Lords of Chaos",SYNOPSIS))
        self.assertEqual(set(result),{"1"})
        self.assertEqual(result["1"]["categories"][-1]["items"][0]["title"],"Lords of Chaos")




class AppleReadPilotTests(unittest.TestCase):
    def row(self, entity="ebook", **kwargs):
        path = "book" if entity == "ebook" else "audiobook"
        identifier = 398508333 if entity == "ebook" else 1439871413
        return dict({"kind": entity, "trackId": identifier, "trackName": "Life",
                     "artistName": "Keith Richards",
                     "description": "As a member of the Rolling Stones, Keith Richards created rock and roll music.",
                     "genres": ["Music"], "trackViewUrl": f"https://books.apple.com/fr/{path}/life/id{identifier}?uo=4",
                     "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/example/100x100bb.jpg"}, **kwargs)

    def test_book_languages_local_then_english_and_filter_legacy(self):
        from scripts.apple_read_pilot import book_card, rank_read_cards, read_language_allowed, enforce_read_tracking
        def card(ident,lang,title):
            return book_card(self.row(trackId=ident,language=lang,trackName=title,
                trackViewUrl=f"https://books.apple.com/fr/book/life/id{ident}"),"Keith Richards","artist","ebook")
        fr=card(1,"fr","Ma vie")
        en=card(2,"en","Life")
        self.assertIsNone(card(3,"it","La mia vita"))
        self.assertIsNone(card(4,"pt","Minha vida"))
        self.assertEqual([i["stableId"] for i in rank_read_cards([(0,en),(0,fr)])],["1","2"])
        old=dict(en,title="Chiedilo al Dr. Ozzy"); old.pop("language")
        self.assertFalse(read_language_allowed(old,"fr"))
        old2=dict(old,title="Eu sou Ozzy")
        self.assertFalse(read_language_allowed(old2,"fr"))
        self.assertEqual(enforce_read_tracking({"categories":[{"category":"READ","items":[en,fr,old,old2]}]})["categories"][0]["items"],[en,fr])
        self.assertFalse(read_language_allowed(fr,"us"))
        self.assertTrue(read_language_allowed(fr,"ca"))

    def test_hungarian_verified_editions_override_cached_english(self):
        from scripts.apple_read_pilot import (book_card, book_language_evidence, read_language_allowed,
                                               rank_read_cards, enforce_read_tracking, enrich_read_pilot, read_key)
        good=book_card(self.row(trackId=401058782,trackName="I Am Ozzy",artistName="Ozzy Osbourne",
                                trackViewUrl="https://books.apple.com/fr/book/i-am-ozzy/id401058782"),
                       "Ozzy Osbourne","artist","ebook")
        wrong=[]
        from scripts.apple_read_pilot import toolbox_book_link
        for ident,title in (("1578759881","Bízz bennem, a nevem dr. Ozzy"),("6807838929","Utolsó kenet")):
            url="https://books.apple.com/fr/book/test/id"+ident
            cached=dict(good,stableId=ident,title=title,language="en",languageSource="catalogue",
                        url=toolbox_book_link(url,ident),canonicalAppleUrl=url)
            wrong.append(cached)
            self.assertEqual(book_language_evidence(cached),("hu","reviewed_product"))
            self.assertFalse(read_language_allowed(cached,"fr"))
            self.assertFalse(read_language_allowed(cached,"gb"))
            self.assertIsNone(book_card(self.row(trackId=ident,trackName=title,artistName="Ozzy Osbourne",
                language="en",trackViewUrl=url),"Ozzy Osbourne","artist","ebook"))
        payload={"postId":"8651833606385881831","subject":{"primaryArtists":["Ozzy Osbourne"]},
                 "identity":{"level":"HIGH","artistIds":{"Ozzy Osbourne":"121724"}},
                 "categories":[{"category":"READ","items":[good,*wrong]}]}
        self.assertEqual(enforce_read_tracking(payload)["categories"][0]["items"],[good])
        self.assertEqual(rank_read_cards([(0,i) for i in [*wrong,good]]),[good])
        key=read_key("Ozzy Osbourne","artist","ebook")
        state={key:{"items":[good,*wrong],"languageVersion":1,"retryAt":99999}, read_key("Ozzy Osbourne","artist","audiobook"):{"items":[],"languageVersion":2,"retryAt":99999}}
        # Cache-only publication must clean the cards even when no requests run.
        result=enrich_read_pilot({payload["postId"]:(None,payload)},state,now=1,max_lookups=0)
        self.assertEqual(result[payload["postId"]]["categories"][0]["items"],[good])
        calls=[]
        def fetch(url):
            calls.append(url)
            raise OSError("Temporary outage")
        result=enrich_read_pilot({payload["postId"]:(None,payload)},state,now=2,max_lookups=1,fetch=fetch)
        self.assertEqual(len(calls),1)
        self.assertIn("entity=ebook",calls[0])
        self.assertEqual(result[payload["postId"]]["categories"][0]["items"],[good])

    def test_language_provenance_and_hungarian_detection(self):
        from scripts.apple_read_pilot import book_language_evidence
        self.assertEqual(book_language_evidence({"language":"Hungarian"}),("hu","catalogue"))
        self.assertEqual(book_language_evidence({"languageCode":"hun"}),("hu","catalogue"))
        self.assertEqual(book_language_evidence({"title":"English title","description":
            "Az egy zenekar, amely az évek során több mint egy könyvet írt. Black Sabbath and the rock band."}),
            ("hu","heuristic"))
        self.assertEqual(book_language_evidence({"description":"Black Sabbath rock album a a a a a a"}),(None,None))
        self.assertEqual(book_language_evidence({"language":"en","title":"A study of Ernő Rubik"}),("en","catalogue"))
        self.assertEqual(book_language_evidence({"stableId":"123","readPilotVersion":2,
            "title":"Bízz bennem, a nevem dr. Ozzy","language":"en"}),("hu","heuristic"))

    def test_iommi_verified_book_product_fallback(self):
        from scripts.apple_read_pilot import reviewed_iommi_book
        art='<meta property="og:image" content="https://is1-ssl.mzstatic.com/image/art.jpg">'
        def fetch(url):
            self.assertIn("/fr/book/iron-man/id1210908047",url)
            return art+"Tony Iommi"
        self.assertEqual(reviewed_iommi_book("ebook",fetch)["stableId"],"1210908047")
        self.assertIsNone(reviewed_iommi_book("ebook",lambda _:art+"Unrelated author"))

    def test_exact_observed_toolbox_urls(self):
        from scripts.apple_read_pilot import toolbox_book_link, is_pilot_link
        for entity in ("ebook", "audiobook"):
            row = self.row(entity)
            identifier = row["trackId"]
            expected = row["trackViewUrl"].split("?")[0] + f"?itscg=30200&itsct=books_box_link&mttnsubad={identifier}&campaign_id=books_box&at=1010lScn&ct=ee-read-pilot"
            self.assertEqual(toolbox_book_link(row["trackViewUrl"], identifier), expected)
            self.assertTrue(is_pilot_link(expected))
            self.assertFalse(is_pilot_link(row["trackViewUrl"]))
            self.assertFalse(is_pilot_link(expected.replace("1010lScn", "wrong")))
        self.assertIsNone(toolbox_book_link("https://books.apple.com/us/book/life/id398508333", 398508333))
        self.assertIsNone(toolbox_book_link("https://books.apple.com.evil.test/fr/book/life/id398508333", 398508333))
        self.assertIsNone(toolbox_book_link(self.row()["trackViewUrl"], 555))

    def test_relevance_and_metadata(self):
        from scripts.apple_read_pilot import book_card
        self.assertEqual(book_card(self.row(), "Keith Richards", "artist", "ebook")["relevanceScore"], 118)
        self.assertEqual(book_card(self.row(), "The Rolling Stones", "artist", "ebook"), None)
        self.assertIsNone(book_card(self.row(description="A travel guide", genres=["Travel"]), "Keith Richards", "artist", "ebook"))
        self.assertIsNone(book_card(self.row(artistName="John David Keith Richards"), "Keith Richards", "artist", "ebook"))
        self.assertIsNone(book_card(self.row(artistName="Madonna Gauding"), "Madonna", "artist", "ebook"))
        self.assertIsNone(book_card(self.row(trackName="Inshallah Madonna", artistName="Other Author", description="A fictional novel set to music, Madonna is a character.", genres=["Fiction"]), "Madonna", "artist", "ebook"))
        memoir = book_card(self.row(description="A memoir of Keith Richards and his rock music."), "Keith Richards", "artist", "ebook")
        score = book_card(self.row(trackName="Keith Richards Songbook"), "Keith Richards", "artist", "ebook")
        self.assertGreater(memoir["relevanceScore"], score["relevanceScore"])
        self.assertIsNone(book_card(self.row(artworkUrl100=""), "Keith Richards", "artist", "ebook"))
        self.assertIsNone(book_card(self.row(), "Keith Richards", "artist", "audiobook"))
        biography = self.row(trackName="Madonna", artistName="Mary Gabriel", description="Madonna was a singer and pop artist.", genres=["Biography"])
        self.assertEqual(book_card(biography, "Madonna", "artist", "ebook")["relevanceScore"], 117)
        jazz = self.row(trackName="The History of Jazz", artistName="Ted Gioia", description="A history of jazz music and recordings.", genres=["Music"])
        self.assertEqual(book_card(jazz, "jazz", "genre", "ebook")["relevanceTier"], "CONTEXTUAL")
        self.assertIsNone(book_card(dict(jazz, genres=["Fiction"]), "jazz", "genre", "ebook"))

    def test_pilot_scope_additive_cache_and_tracking_gate(self):
        from scripts.apple_read_pilot import enrich_read_pilot, enforce_read_tracking
        from urllib.parse import parse_qs, urlsplit
        music = {"category":"LISTEN","items":[{"stableId":"123","title":"Album"}]}
        watch = {"category":"WATCH","items":[{"stableId":"456","title":"Film"}]}
        legacy = {"category":"READ","items":[{"url":"https://books.apple.com/fr/book/legacy/id123?uo=4"}]}
        original = {"categories":[music, watch, legacy]}
        best = {"4762478676979091786":(None,original), "other":(None,original)}
        state, calls = {}, []
        def fetch(url):
            q = parse_qs(urlsplit(url).query)
            calls.append(q)
            entity = q["entity"][0]
            return json.dumps({"results":[self.row(entity)]})
        result = enrich_read_pilot(best,state,fetch=fetch,now=10)
        self.assertEqual(set(result), {"4762478676979091786"})
        groups = result["4762478676979091786"]["categories"]
        self.assertEqual(groups[:2], [music,watch])
        self.assertEqual(len(groups[2]["items"]), 2)
        self.assertEqual(len(calls), 4)
        result2 = enrich_read_pilot(best,state,fetch=lambda _:self.fail("cache missed"),now=20)
        self.assertEqual(result2, result)
        self.assertEqual(enforce_read_tracking(original)["categories"], [music,watch])
        self.assertEqual(enforce_read_tracking(result["4762478676979091786"]), result["4762478676979091786"])

    def test_sitewide_read_repertoire_genre_and_shared_budget(self):
        from scripts.apple_read_pilot import enrich_read_pilot, is_pilot_link
        from urllib.parse import parse_qs, urlsplit
        def article(pid, project, source=None):
            p={"postId":pid,"subject":{"primaryArtists":[project],"genres":["Progressive Rock"]},
               "identity":{"level":"HIGH","artistIds":{project:"111"}},"categories":[]}
            if source:
                p["identity"]["repertoireArtistIds"]={source:"222"}
            return p
        best={"1":(None,article("1","Example Project","Example Band")),
              "2":(None,article("2","Another Project","Example Band")),
              "3":(None,article("3","Unrelated Act"))}
        calls=[]
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            calls.append(q)
            entity=q["entity"][0]; term=q["term"][0]
            if term=="Example Band":
                r=self.row(entity,trackName="Example Band: A History",artistName="Music Author",
                           description="A history of the rock group Example Band.")
            elif term=="Progressive Rock music":
                r=self.row(entity,trackName="Rock progressif",artistName="Music Critic",
                           description="Une histoire de la musique et du rock progressif.")
            else: return json.dumps({"results":[]})
            return json.dumps({"results":[r]})
        state={}
        first=enrich_read_pilot(best,state,fetch=fetch,now=10,max_lookups=2)
        self.assertEqual(len(calls),2)
        self.assertEqual({q["term"][0] for q in calls},{"Example Band"})
        self.assertEqual(set(first),{"1","2"})
        for p in first.values():
            self.assertTrue(all(c["discoverySource"]=="REPERTOIRE_ARTIST" and is_pilot_link(c["url"]) for c in p["categories"][0]["items"]))
        second=enrich_read_pilot(best,state,fetch=fetch,now=20,max_lookups=20)
        self.assertIn("3",second)
        self.assertEqual(second["3"]["categories"][0]["items"][0]["relevanceTier"], "CONTEXTUAL")

    def test_book_member_memoir_and_short_name_precision(self):
        from scripts.apple_read_pilot import book_card
        r=self.row(trackName="Lucky Man",artistName="Greg Lake",
                   genres=["Biographies & Memoirs"],
                   description="Greg Lake formed King Crimson. The band pioneered progressive rock.")
        self.assertIsNotNone(book_card(r,"King Crimson","artist","ebook"))
        self.assertIsNone(book_card(dict(r,description="He liked listening to King Crimson rock music."),
                                    "King Crimson","artist","ebook"))
        self.assertIsNone(book_card(dict(r,trackName="The Beat",description="The beat is the pulse of music."),
                                    "Beat","artist","ebook"))

class EditorialReleaseTests(unittest.TestCase):
    def test_one_release_with_exact_embedded_album_and_artist_label(self):
        from scripts.apple_index_recovery import recover_linked_releases
        from urllib.parse import parse_qs,urlsplit
        post={"id":"123","title":"Example Band @ Venue","url":"https://www.electriceyerock.com/test",
              "labels":["Example Band","Concert Review","Glam Metal"],"content":'<iframe src="https://embed.music.apple.com/us/album/ep/1234"></iframe><a href="https://music.apple.com/us/album/other/5678">another artist</a>'}
        def fetch(url):
            q=parse_qs(urlsplit(url).query);ident=q["id"][0];country=q["country"][0]
            row={"wrapperType":"collection","collectionType":"Album","artistId":111,"artistName":"Example Band" if ident=="1234" else "Different Artist",
                 "collectionId":int(ident),"collectionName":"Debut EP","collectionViewUrl":f"https://music.apple.com/{country}/album/ep/{ident}","artworkUrl100":"https://is1-ssl.mzstatic.com/image/example.jpg"}
            return json.dumps({"results":[row]})
        p=recover_linked_releases({}, {},posts=[post],fetch=fetch,now=10)["123"]
        self.assertEqual(p["identity"]["artistIds"],{"Example Band":"111"})
        self.assertEqual([x["stableId"] for x in p["categories"][0]["items"]],["1234"])
        self.assertIn("at=1010lScn",p["categories"][0]["items"][0]["url"])
        self.assertIn("glam metal",p["subject"]["genres"])

    def test_other_country_evidence_does_not_create_french_card(self):
        from scripts.apple_index_recovery import recover_linked_releases
        from urllib.parse import parse_qs,urlsplit
        post={"id":"321","title":"Example Band @ Venue","labels":["Example Band"],"url":"https://www.electriceyerock.com/test","content":'<iframe src="https://embed.music.apple.com/us/album/ep/1234"></iframe>'}
        def fetch(url):
            q=parse_qs(urlsplit(url).query)
            if q["country"]==["fr"]: return '{"results":[]}'
            return json.dumps({"results":[{"wrapperType":"collection","artistId":111,"artistName":"Example Band","collectionId":1234,"collectionName":"EP","collectionViewUrl":"https://music.apple.com/us/album/ep/1234","artworkUrl100":"https://is1-ssl.mzstatic.com/image/example.jpg"}]})
        p=recover_linked_releases({}, {},posts=[post],fetch=fetch,now=10)["321"]
        self.assertEqual(p["identity"]["linkedAlbumIds"],{"1234":"111"})
        self.assertEqual(p["categories"],[])


if __name__ == "__main__":
    unittest.main()
