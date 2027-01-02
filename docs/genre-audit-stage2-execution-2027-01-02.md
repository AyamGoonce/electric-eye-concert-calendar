# Stage 2 taxonomy implementation — 2027-01-02

Owner decisions: `docs/genre-audit-stage2-owner-decisions-2027-01-02.json`.
Complete candidate disposition and membership diff: `docs/genre-audit-stage2-execution-ledger-2027-01-02.json`.
The original 182 stage 1 decisions remain unchanged. The new rules are in the separate `stage2` section of `concert_calendar/genre_review_decisions.json`.

## Verified local candidate
Pinned source f86093bebee72e3f38d8b03d2a3b9d3dc58a6329 and published gh-pages 3bc8cd4bb0a56fe2812935ee238b7c7b0083b4aa. The refreshed archive had the same genre memberships as the earlier pinned f19219e013c03ac9283345432b640dd90d3f392a, and includes the concurrent performance-coverage safeguards.

- 942 content artists, 931 public genre artist records, 1,710 articles.
- 3,227 → 3,358 memberships (156 added, 25 removed, net +131), across 112 artists. Direct assignments 3,081 → 3,195. Public genre pages 274 → 280. Artist entry set unchanged in offline replay.
- All 37 A decisions enforced (19 remove, 3 article-only, 15 keep); C04 four artist-level exclusions preserve editorial labels. The additional Electronic loss from Jamie Saft is an inherited-only consequence of Drum and Bass removal. The remaining two removed memberships are taxonomy migration names.
- B08 Alien Weaponry Thrash Metal; B15 Down Southern Rock; B06 Wolfgang Van Halen Alternative Rock verified. C08 The Smashing Pumpkins Art Rock, Hard Rock, Shoegaze plus defining Grunge and Indie Rock; C03 MIKE/Earl retain separation from Rap. Explicitly declined additions not forced.
- GNR Hard Rock / Classic Rock / Rock recovered from eight titled band reviews; Springsteen Rock / Heartland Rock / Rock and Roll from two dated reviews. No transfer to Axl or the E Street Band. Previously published Springsteen Contemporary Folk and Crowded House Pop Rock preserved even when more specific assignments suppress the broad-only provider fallback. Genesis Art Rock corroborated independently, not inferred from Steve Hackett.
- D01 Chicago Blues Festival already excluded, event and article data retained. D02 Roger Dean retained without genres, permanently protected from musical genre inference. D03 existing owner-reviewed canonical Kid Congo and retired Pink Monkey Birds redirect preserved.
- Rap and Hip-Hop strict classifications separated, same broad browsing/calendar bucket. Traditional Heavy Metal merges into Heavy Metal. Powerviolence canonical spelling replaces Power Violence. Jazz Manouche search and route alias to Gypsy Jazz. Neo-Soul immediate parent Soul. Italo Disco strict parent retained, Disco now also has a dedicated browse family. Old genre URLs redirect without duplicate canonical pages. Parent and child memberships displayed equally.
- Five authorized and verified new categories: Latin Jazz, Celtic Rock, Honky-Tonk, Neoclassical Metal, Cowpunk. Contemporary Country and Post-Punk Revival not added as separate categories. Existing categories retained as instructed.
- Principal-subject automation is intentionally restricted to exact reviewed billing, canonical identity, all other explicit credits being reviewed companions, and two distinct concordant concert-review URLs. Performance-only relationships, support acts, co-headliners, playlists and flat ambiguous labels remain excluded. Career-scope corrections require surviving editorial subject URLs and independent evidence. Existing article classifications are untouched except canonical taxonomy-name migration on Attic and Nails articles. Blogger labels untouched.

## Candidate dispositions
441 exact triage pairs reconciled: 132 independently supported corrections, 6 principal-subject recoveries, 41 specific owner decisions, 36 explicit skips, 12 identity resolutions, 11 already present, 203 held for insufficient or unfinished independent career-level verification. The ledger contains each remaining candidate (including consulted source where available); ambiguity is not a request to add it. No speculative candidate import; some source results described other projects or only an influence or isolated recording. Owner decisions override broader search suggestions.

## Validation
Local focused tests: original and new genre review, genre index including performance-only safeguard, genre browsing, phase-3 editorial and reviewed mappings. Offline full dataset replay with pinned public content, public genre evidence and artist-profile registry; no new external provider calls. Local environment lacks full dependency/repository checkout so the complete GitHub regression suite is required before merge. GitHub index refresh and hosted verification are required before declaring the update published. No Blogger modification.

## Publication verification — 2027-01-02 16:03 CET

- Merged PR #85, source merge commit `2499723d2463a82f52f0453191ffb4bcdfee56da`.
- Full GitHub regression suite (1,884 Python tests plus JavaScript tests) succeeded before merge: https://github.com/AyamGoonce/electric-eye-concert-calendar/actions/runs/53313312511. Post-merge suite succeeded: https://github.com/AyamGoonce/electric-eye-concert-calendar/actions/runs/53313920408.
- Index refresh and hosted verification succeeded: https://github.com/AyamGoonce/electric-eye-concert-calendar/actions/runs/53313920398. The calendar was confirmed unchanged; rollback was skipped. Published gh-pages commit `53b97bf84990335e609b31982467a76a87197db4`; manifest `genre-data.82d07ad08514e55a.js` (SHA-256 `82d07ad08514e55a925776943040829deed9360457a59e4770966ba8c42679a4`).
- Independently compared every canonical artist membership and direct assignment in the promoted data with the offline replay; exact match, including 931 artists, 3,358 memberships, 3,195 direct assignments, and 280 canonical genre pages. The sorted membership fingerprint is `fe1efeef9cc3709d2ecf4e04bff121102f92eef600602061d2deb03c2f1657fb`; direct-assignment fingerprint `0e19c6fd1db277028fb23f02ddf4047516a0328fe4eb2025b92145e23c7b64c5`.
- Verified all five new category pages and the three legacy route redirects on the promoted branch. The candidate ledger records the pre-publication replay and all 203 held cases; no held case was speculatively changed. No Blogger labels were modified.
