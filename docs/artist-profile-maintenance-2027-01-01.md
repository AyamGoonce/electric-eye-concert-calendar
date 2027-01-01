# Artist-profile maintenance — 2027-01-01
Base live registry independently parsed: 936 artists, 869 linked, 347 complete,
3,035 links. The new reviewed batch (source commit df6817ad475ad74deca885a3ded9d653a843db11)
contains 16 independently corroborated missing slots for Myrkur, Vintage Trouble,
Loading Data and Thomas Guerlet; local reviewed preview accepted 16, rejected zero,
no existing URL altered. Hosted run 53143264450 must complete before calling this live.

New maintenance workflow is **preview on push**, explicit manual publish only until
first hosted preview reviewed. Separate artist-registry publication lock; never edits
calendar, Blogger, or Pages assets or fetches MusicBrainz API/scrapes. Restores
the existing typed audit artifact (not the dump); if neither artifact nor cache
available skip typed lookup. Its inventory is bounded to the prior audit, so it
does not cover all future index entries. Exact Wikidata identifier and verified
P856 website lookup (existing resolvers) is bounded to 60 IDs and 24 sites per
run, with persistent 30-day positive / 7-day negative cache. Previously reviewed
typed candidates are not rerun without new independent identity anchors.
No existing URL or independent anchor changes; no newly shared URL/identity.
SHA-pinned source registry, revalidation under lock, immutable public bytes and
Apple display affiliate tracking preserved. Structural quality report includes
shared profiles/IDs, flagged conflicts and unresolved/partial inventory;
it does not claim that external sites have been live-checked.

Local cache-only replay of live registry passed with zero changes: 373 exact-ID
eligible artists, 228 verified-site candidates, zero existing normalized ownership
collisions, two existing flagged conflict records. The two source selection groups
overlap. 31 local regression tests passed (including 7 new tests). Next: inspect
first hosted preview, reject any previously deferred/contaminated candidates,
then enable recurring maintenance under the same lock only after validation.
Remaining work: direct official-page outbound discovery with explicit identity
proof and permitted access; Discogs exact release candidate integration; unresolved
identity graph review; fresh link health/ownership checks.

## First hosted verification and ownership hardening
- Reviewed batch 53143264450 succeeded. Recounted immutable live registry:
  873/936 linked, 349 complete, 3,051 URLs. All 16 proposals present, none
  overwritten or lost. Current reviewed batch includes four exact Apple IDs.
- Preview run 53143610802 succeeded (artifact 18401844849): 60 identifier lookups,
  24 exact official URL lookups, 1 candidate (Bones / TeamSESH Facebook). The
  candidate is **rejected** because the overnight audit had explicitly deferred
  the collective account. No maintenance write happened.
- Added durable per-slot review holds for documented mixed Apple catalogues,
  collective accounts and insufficiently owned channels/sites. Single-provider
  proposals are now audit/review candidates only; automatic publication requires
  exact agreement between Wikidata and cached typed relationships, or direct
  artist-specific structured sameAs on the independently verified unique root
  artist website. Conflicts or globally shared URLs remain queued.
- Official website metadata discovery reads only public, permitted typed
  JSON-LD, no social platform requests/crawling, no redirects, no private
  network destinations (DNS pinned with verified TLS), bounded response and
  request budget, robots checked, persistent cache. No website text retained.
- 38 local tests passed, including ownership/hold, robots and private-network
  guards. Second hosted preview must be inspected before unattended publication.

## Recurring enablement
- Second hosted preview 53144138566 passed: 0 automatic additions, 3 proposals
  queued (Bones/TeamSESH hold and two Johnny Depp single-provider proposals).
  No existing link changed. 12 official website attempts, 10 readable and
  no qualifying structured profiles. This is intentionally conservative.
- Recurring maintenance runs after each successful normal artist-link update
  (nominally four daily). Pushes to maintenance code remain preview-only.
  Manual dispatch can optionally publish. Publication verifies current source
  index and registry commits, original digest, exact additions manifest and
  additive ownership rules under the exclusive lock. Unreadable/HTML robots
  responses now defer, rather than being interpreted as permission.
- Remaining conflicts flagged in pre-existing metadata: AC/DC website and
  Facebook (Wikidata disagreement), Obscura YouTube (typed audit disagreement).
  No normalized shared-profile or shared-identity collision was reported.
  Do not overwrite any existing verified URL without a new independent review.
