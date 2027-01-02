# Stage 2 genre audit — implementation handoff

Status: preparation complete; verification and implementation pending. No production changes in stage 2. Owner authorized clear corrections automatically, defer unclear cases and report them. Preserve first audit's 182 decisions and AC/DC Blues Rock withdrawal.

## Inputs
- docs/genre-audit-stage2-filtered.json: 441 unique candidates, 348 prioritized additions, 44 scope deferrals, 37 removal reviews, 12 identity holds.
- docs/genre-audit-stage2-editorial-recovery.json: 104 candidate pairs, 129 article evidence records, 38 artists; 7 repeated evidence pairs.
- docs/genre-audit-stage2-batch-8-taxonomy.json: 274 published categories, 1433 direct parent-child pairs across 689 artists.
- docs/genre-audit-stage2-checkpoint-2027-01-02.json: baseline ledger and owner decisions.
- Published baseline gh-pages 6e85f7a894927b9d9fe16c23a963a23c136f80cf, 936 genre artist records, 3221 memberships; content manifest 947 artists, 1710 articles.

## Execution
1. Fetch latest source and live manifests; reconcile drift against pinned baseline. Read first audit implementation documentation and tests. Never overwrite concurrent changes.
2. Verify candidate identity and defining genre with authoritative artist/label sources or reliable independent references; record URL, scope, provenance, decision and rationale per pair. Existing article labels are evidence, not proof. Prioritize seven repeated editorial pairs (GNR, Springsteen, Genesis), then defining omissions. Do not bulk ingest unverified candidates. Defer ambiguous cases, including all questionable removals until supported.
3. Diagnose genre_index.py lines 377–509: single-associated-artist gate excludes all eight GNR reviews because Axl Rose is also associated. Introduce narrowly scoped principal-subject attribution only when identity, title and article relationship establish it; no automatic member inheritance, no playlist/festival/multi-headliner blanket attribution. Keep flat-label ambiguity guards. Use scoped evidence or corroboration where needed. Apply to future articles and test separately from historical recovery.
4. Review source taxonomy before adding categories; existing browse overlap already covers Pop Rock, Blues Rock, Folk Rock, Jazz Rap, Ska Punk etc. Preserve strict inheritance versus browse semantics. Do not delete parent labels merely because a child exists. Prefer aliases and cosmetic display improvements; avoid speculative primary/secondary ranking without evidence.
5. Apply verified decisions via identity-scoped registry or evidence pipeline consistent with existing genre_review.py. Preserve all owner Keep/Remove decisions including inherited exclusions; no AC/DC Blues Rock addition. Do not modify Blogger labels. Hold non-musical entities and possible duplicate identities for separate resolution.
6. Build on separate branch, run focused and full regression suite, compare all baseline artist memberships and article classifications, explain every unexpected change. Check calendar unchanged for index-only refresh. Commit resumable checkpoints. Merge only after gates pass under existing owner authorization for clear fixes; defer ambiguous structural changes if unsafe.
7. Monitor index refresh to completion and verify actual published manifests and artist pages. Report verified additions/removals, deferred cases, provenance, structural/cosmetic changes, counts and any failures.

## Required regression cases
- GNR: Hard Rock, Rock, Classic Rock recovered with no blanket transfer to Axl.
- Springsteen: Rock, Heartland Rock, Rock and Roll recovered; retain valid existing genres.
- Genesis Art Rock corroboration; check actual current state.
- Unrelated support act, co-headliner, festival, playlist, ambiguous homonym: no cross-artist leakage.
- Prior 182 decisions unchanged; Black Metal inherits Metal not Heavy Metal; Wino inherited Rock exclusion protected; AC/DC Blues Rock not added.
- Future single-artist and safely scoped principal-subject articles resolve; repeated refresh idempotent.
- No silent loss of existing valid artists or memberships; strict vs browse behavior unchanged except explicitly tested improvements.
- Verify taxonomy aliases and category availability; no duplicate or cyclic parent definitions.
- Report unresolved cases rather than forcing classifications.

## Limitations
Initial screening is not exhaustive independent verification. Counts are candidates, not confirmed errors. Principal-subject matching requires implementation and validation. No claim that all 348 additions will be accepted. External verification, tests, production publication remain pending.
