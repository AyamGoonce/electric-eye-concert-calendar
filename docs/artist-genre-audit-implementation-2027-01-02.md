# Owner-reviewed artist genre audit — 2027-01-02

Baseline: gh-pages commit 3cdf09ba4e3826095798b996bec53dd78d255408,
content asset electric-eye-content.b5ed3b7918c0c6b1.js and genre asset
genre-data.50e742d0b78ad9f2.js.

## Source and safeguards

- 182 owner decisions (160 Remove, 22 Keep) are stored by exact canonical slug
  and verified artist identity. Removal wins over direct inputs and inherited
  membership; Keep is protected. No Blogger article labels are changed.
- Separate strict ancestry from browsing overlap. Black Metal still belongs
  to Metal; it does not require Heavy Metal. Five approved parent links are
  detached, without removing independent direct assignments.
- Prevent new cross-artist editorial leakage and name-only provider enrichment.
  New provider data require exact typed identity anchors; evidence includes
  raw terms, provider IDs, retrieval time and release support where applicable.
  Bounded optional provider requests are not a publication dependency.
- Historical continuity is deliberately scoped to audited slug, article URLs,
  and unchanged identity anchors. It does **not** certify old provider
  responses whose original entity IDs were unavailable. New ambiguous
  editorial bundles and metadata conflicts go to diagnostics, not silent
  reassignment. Review outliers are diagnostics, not automatic deletion.
- Preserve explicit event-specific programme evidence; apply artist decisions
  only to artist fallback. No indiscriminate artist career or project merging.
- Missing or conflicting new metadata remains unresolved rather than guessed.
  A temporarily unavailable verified identity registry can defer newly
  enriched associations until a trusted anchor is available again.

## Baseline candidate check

935 baseline artists; 936 candidate artists (Axl Rose visibility already
changed on the working branch). No baseline artist lost. 3,371 -> 3,224
memberships; all 160 removals absent and all 22 keeps present.
Four additional inherited parent memberships disappear: Jay Bellerose/Rock,
Morten Harket/Rock, Ron Mael/Pop, The Tubes/Pop. Seventeen evidence-backed
memberships added; independently supported Abbey Blackwell/Folk and Black
Lips/Country retained. Chuck Garric and Jay Bellerose have no safe replacement
artist genre yet. 40 editorial diagnostics (7 shared bundles, 6 ambiguous
labels, 27 flat multi-artist labels), not automatic removals.
The 73 Heavy Metal removals retain Metal when an independent Metal subgenre
supports it, unless Metal itself was removed by the owner.

52 focused tests passed locally; full repository CI and guarded index rebuild
are required before publication. Local snapshot comparison did not call live
metadata providers or change production. The review decision and continuity
JSON files are source policy, not generated production assets.

## Resume

Validate the PR's complete regression suite, resolve failures without weakening
checks, merge on the latest working branch without overwriting concurrent work,
then verify the guarded index refresh and live published pointer. Do not treat
a staged local candidate as a successful production publication. A normal
calendar build consumes the same fallback safeguards.
