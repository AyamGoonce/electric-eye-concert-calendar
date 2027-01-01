# Automatic concert genre discovery (2027-01-01)

## What changes

The six-hour/manual production build now examines the **fresh candidate**
inventory before state/source-state and calendar export, not just yesterday's
published blanks. The independently reviewed 442 exact-event decisions remain
unchanged. This is additive and a genuinely new event may be classified without
a new hand-authored event record. It is not a guarantee of 94% on every future
inventory: some new names have no sufficiently reliable evidence.

Precedence is existing source/manual/editorial evidence, the established
research cache, verified prior-event continuity, exact reviewed event
evidence, then automatic discovery. The new pass only examines events still
blank with no raw genre/evidence. An unresolved source conflict, ambiguous
or programme-only title, festival, unsupported bill, changed artist identity,
or missing state is **not** a candidate for guessing. All distinct separately
billed headliners, co-headliners and openers must be verified before an
artist-level union can classify a multi-artist show. The pass never changes
bill, date, venue, ticket state, image, raw genre/evidence, ID or first-seen;
state synchronization is restricted to the matching genre field.

### Evidence that is now reusable or rediscovered automatically

1. Official structured labels on the exact performance. La Boule Noire's
   already-fetched WordPress event-card `tag-*` genre classifications are
   retained as event/date/venue/URL-bound evidence, without adding HTTP
   requests or overwriting existing raw genres. Supersonic's date/title-
   verified per-act time heading and immediate genre/label/country field,
   and New Morning's date/venue/all-performer JSON-LD plus dedicated per-
   formation style tags, are read from their existing official detail
   routes only for still-blank candidates. No arbitrary prose, influences,
   global filters, venue-as-genre assumptions or incomplete bills. This
   implementation explicitly recognizes the observed source label variants,
   not speculative text classifiers. Both detail routes were checked against
   their permissive robots policies. A source tag conflict with a protected
   artist mapping is withheld.
2. Exact reviewed artist mappings and previously reviewed artist-scope facts
   with a separate primary artist/label/booking source or paired verified CC0
   artist/master evidence. Distinctive exact spelling, all reviewed genre sets
   agree, no title/tour/tribute programme, no ambiguous/hidden index identity,
   and no isolated album/track-only genre tags. A deliberate reviewed artist
   multi-genre fact is different from conflicting votes. Separate performances
   with identical single-bucket facts from independent official sources may
   also support a reusable identity. Unevidenced one-word names are not
   promoted from an event record. In this reviewed snapshot, 24 artist names
   meet the strict reuse criteria and 4 additional same-run source consensuses
   were found.
3. Identity-anchored Wikidata structured P136 genres (CC0), using exact,
   direct-subject Electric Eye index entries and independently verified typed
   MBID/Apple ID/official website anchors from its published artist registry.
   Require a reciprocal matching active claim, exact canonical name, genuine
   musical entity/occupation, no competing identifier, and one unambiguous
   broad genre bucket. No exact-name-only external lookup. If the same verified
   MBID has exact-name, artist-scoped owner-reviewed genre facts in the **main**
   album repository's `data/owned_artist_genres.json`, those may be used first.
   Never import the album repository's release-scoped or unanchored fallback
   rows, pending preview branch, protected media, or proprietary API data.
4. Future artists outside the editorial index can also qualify via the
   optional monthly CC0 MusicBrainz-core identity crosswalk. The existing
   verified core archive already downloaded for the monthly artist-link
   workflow is reused after its normal independent artist registry
   publication; no second dump download, new token, or service. The
   crosswalk builder only reads CC0 artist/alias, active typed artist-to-
   Wikidata relationships and exact URLs. It prunes unrelated link rows
   while streaming, using the existing artist-URL link IDs or known typed
   relation IDs; the last successful actual import confirmed this table order
   (run 53012898381). It tests *all* canonical/alias name
   and QID owners in the full snapshot, admits only globally unique distinctive
   canonical names with one-to-one active typed IDs, and retains only a small
   compressed factual name/MBID/QID index with archive and asset digests.
   A live Wikidata entity must independently reciprocate its exact MBID and
   name; a conflicting existing registry identity blocks it. This cache is
   optional and stale/corrupt/missing snapshots cannot block publication.
   The cache expires at 45 days and the snapshot is included in lookup
   fingerprints. The monthly crosswalk generation has not yet been executed
   against the actual complete archive; its table extraction, global name,
   alias and QID conflict rejection, hash and staleness guards and an
   unindexed future artist were tested with synthetic fixtures.

The current New Morning/Supersonic schemas genuinely expose exact structured
genre facts. Inspection of the AEG listing HTML, Le Trianon listings and
detail, Le Pop-Up listing, Le Dôme and the Zénith generic catalogue categories
did not establish an equivalent safe artist/bill-specific genre field on
those samples. Do not convert a venue-wide filter, generic “Variété” label
or programme prose into an artist genre just for coverage.

## Execution and persistence

- Production workflow `update-calendar.yml` sets
  `EE_AUTO_GENRE_DISCOVERY=1`; local/offline/test invocations still evaluate
  deterministic local facts but do not require live lookups.
- At most 30 requests and a 75-second optional discovery budget per normal build
  (an outstanding short request may complete just after the deadline),
  of which at most 12 request attempts are allocated to exact official
  programmes before the indexed-artist pass. Host pacing is 2 seconds for
  venue detail and 1.2 seconds for the structured provider, short timeouts,
  at most one retry on transport/5xx, host backoff on rate limits or repeated
  outage, response-size limits, no redirects and no unbounded crawl. Cached
  hits are checked ahead of giving up; new identity/event fingerprints have
  priority over already queried names.
- Positive and genuine negative results persist separately in the existing
  Actions cache service; exact event bill/date/URL fingerprints and artist
  anchor/snapshot fingerprints prevent reuse across changed identities.
  Negative programme results expire in one day and artist results in three;
  artist positives 30 days, programme positives seven days. Transient errors
  never become permanent negatives. A previously valid positive for the
  same fingerprint may remain usable during a transient outage for at most
  90 days. The album owner table refreshes daily. No downloaded prose, raw
  provider pages, or data asset is committed.
- The existing monthly core import verifies the archive checksum before the
  optional crosswalk step, which has its own 60-minute limit and continues on
  error **after** the existing artist registry is published. Only a successful
  complete, checksum-verified compact cache is saved. The normal concert
  build restores it read-only and verifies both manifest and file digest.
- The automation report records coverage, method counts, requests, source
  cache status, positive/negative/deferred diagnostics and bounded unresolved
  event IDs/reasons. The existing release audit checks method provenance and
  accounting. The watch/guard and Pages publication procedure are unchanged.
- No MusicBrainz or Apple Web API calls are added. MusicBrainz's core dump is
  CC0; its supplementary tags (including genre associations) are noncommercial,
  and live commercial API use has separate terms. The new lookup uses only
  [MusicBrainz CC0 core facts](https://musicbrainz.org/doc/MusicBrainz_Database)
  and [Wikidata CC0 structured data](https://www.wikidata.org/wiki/Wikidata:Licensing).
  Existing legacy research workflows were not widened by this change.

## Verified isolated rehearsal

Replayed the digest-verified production generation
`calendar-data.0fc179daa5057d45.js` (SHA-256
`0fc179daa5057d45f6178cccf0ffab4d8076192bf262192514e28c4ac804de41`,
2,156 events / 2,025 populated, 93.92%). 1,971 exact serialized public/source-
state matches were exercised; 185 unmatched/retained-only rows were untouched,
including 17 blank rows. All 2,025 existing classifications and all 442 reviewed
additions remained byte-for-byte unchanged, with zero non-genre or raw-evidence
changes. Of 114 exact available blanks, 50 were eligible and 64 were raw
conflicts/opaque bills; no additional reliable classification was made without
the yet-unbuilt monthly core crosswalk (one registry request, 2.08 seconds).
The published coverage is not inflated by this structural work.

A deliberately **novel** replay of all 442 reviewed bill appearances, with
new date, distinct IDs, no old event URL or old raw evidence, yielded 18
additive artist-derived classifications (zero before this pass). It did not
reuse exact-event evidence (0.05 seconds, no HTTP). The 24 reviewed artist
seeds are *identities*, not event counts; the replay is an intentionally strict
held-out cohort, not a forecast of the whole new schedule.

A separate nonpublishing hold-out of 12 real official source pages (six
Supersonic, six New Morning) yielded **9/12** independently rediscovered genre
sets matching the existing reviewed sets: Supersonic 6/6 and New Morning
3/6. One conflicting protected mapping and two missing/unavailable structured
labels remained blank. 13 requests, 25.91 seconds. No actual current published
row was cleared during this exercise.

The actual `concert_calendar.automation.build` entry point also ran on a
101-event test fixture, including a novel Ina Forsman event with no raw genre.
The rendered public row newly received Jazz/Blues + R&B/Soul/Funk; state,
source-state, renderer and release-audit validations succeeded with all 101
classifications and no provenance defects. Separate fixtures exercise accurate
new artist/MBID crosswalk, cross-calendar artist scope, source contract, cache,
failure, changed bill, raw conflict, date, and collision safeguards.

Use `python -m scripts.preview_automatic_genres PROOF/calendar-current.js`
(or the optional `--network` bounded factual probe) on a local digest-matching
public proof snapshot. It never writes publication assets.

**Rollout:** isolated source branch/hosted regression first; nonforce source
promotion only if the production branch still contains the exact tested
base (otherwise revalidate on fresh HEAD). Existing guarded publication only,
no direct Pages edits. Independently confirm the next current live asset
hash, retained existing genres, automatic method report and any new IDs.
Verify the monthly core-cache generation in the next normal authorized
import; do not claim initial full-catalogue coverage before it succeeds.
