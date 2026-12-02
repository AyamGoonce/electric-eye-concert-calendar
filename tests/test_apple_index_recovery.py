"""Index-verified rescue must not confuse editorial headlines with artists."""
import json
import unittest
from unittest.mock import patch

from scripts.apple_index_recovery import find_index_artist, generate_artist_payload, load_artist_terms


class AppleArtistIndexRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.terms = {
            "The Smashing Pumpkins": "the-smashing-pumpkins",
            "Smashing Pumpkins": "smashing-pumpkins",
            "The Cult": "the-cult",
        }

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

    def test_album_recovery_requires_exact_apple_artist(self):
        post = {"id": "123", "title": "Despite All Their Rage: The Smashing Pumpkins"}
        rows = {"results": [
            {
                "wrapperType": "collection", "artistName": "The Smashing Pumpkins",
                "collectionId": i, "collectionName": "Album " + str(i),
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


if __name__ == "__main__":
    unittest.main()
