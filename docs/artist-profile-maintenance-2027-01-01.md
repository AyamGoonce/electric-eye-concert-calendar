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
