# Electric Eye Forum Bridge — isolated preview

## Scope and safeguards

This module cannot create, amend or delete artist identities. It only consumes the already published `gh-pages:proof/artist-index.json` (confirmed schema 1 with `artists`, `canonicalName`, `slug`, `aliases`, `alternateSpellings`, `ambiguityClass`, `hideFromArtistIndex`). Only visible canonical slugs are eligible; alias ownership collisions, hidden identities, unknown names, substrings and raw URLs are rejected. No fuzzy matching, member expansion, external music requests, or forum-user data processing. Context rules are deliberately strict for short/common names and unreviewed aliases. False negatives are acceptable.

## Stage 1 — ProBoards post links

`bridge.js` is the pure matcher and DOM adapter. `proboards-bootstrap.js` uses the real published index as asynchronous external **data**, not external executable code. ProBoards board-specific JavaScript can contain both files inline, in this order; do not load remote JS. The canonical route `/artist/<slug>/` is used by existing Electric Eye artist frontend code and tests. The bootstrap restricts execution to actual thread pages in music boards 11 and 4, excludes nested quotes, signatures, links, embeds and controls, and fails without altering the page when the index cannot load. Existing posts are never modified in the database. It never requests ProBoards pages programmatically. The current source asset is ~1.3 MB; browser caching applies, but before production consider a compact projection that is generated automatically from the same authoritative index.

Deployment is not authorized by merely committing these files. Back up the existing ProBoards footer, test in a staging board / controlled browser session, confirm CORS and responsive DOM, compare link placement and remove the code to roll back. The script is intentionally not installed yet. Cross-node artist phrases and lower-case ambiguous names may be skipped. Use exact canonical matches only; expand reviewed context rules based on tests, not coverage targets. Avoid any effect on advertisements.

## Stage 2 — artist page native forum search

The preview branch adds an optional native-search link to the artist page renderer, controlled by explicitly verified GET search parameters; default is disabled. Verify the form submission and a public guest search for a known artist before setting the config. Only an existing artist record may display it; do not add artists for calendar-only fallback names or forum discussion. The link opens the native ProBoards search, not an automated collection request.

## Stage 3 — offline RSS preview only

`preview-rss.py` reads a supplied XML file and discards all fields except titles and links. `preview-threads.js` uses the same canonical matcher on the title metadata and returns deduplicated, HTTPS-normalized thread candidates marked `candidate-board-unverified`. This is a preview, NOT publishable data. The observed public feed lacks board identifiers and opening messages; no thread requests or automated polling, no persistence/publication, no historical scraping until permission and a verified public-board filter are established. Never store usernames or messages. Reassess visibility, deletion and stale associations before enabling production.

```sh
node --test forum-bridge/bridge.test.js
python3 forum-bridge/preview-rss.py supplied-feed.xml > /tmp/ee-forum-thread-metadata.json
node forum-bridge/preview-threads.js supplied-artist-index.json /tmp/ee-forum-thread-metadata.json
```

No existing workflows are changed. This prototype is isolated from calendar, newsletter, and artist profile publication. Keep the final registry independently owned, opt-in and fail closed; obtain written guidance for automatic feed polling and persistence first.
