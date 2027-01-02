# Verified performance coverage and gallery recovery

The editorial artist index is the sole source of profiles. Existing artists
gain performances only from a named, sourced membership interval or an
explicitly reviewed show-specific performer. Exact event date (`ed`), not
publication date, controls interval membership. Undated relationships/aliases,
calendar-only names, and a band's indirect article associations are not proof.
Concert-specific exclusions take precedence. No attempt is made to identify
individual faces in multi-artist live photo galleries.

- `da`: direct editorial subject article indices (unchanged).
- `ar`: public browsing union, used by artist pages, search, counts, SEO.
- `ra`: additional verified-performance-only indices; these are not direct
  credits, automatic hero candidates, or genre attribution evidence.
- `ga`: eligible concert gallery indices (even where no sample yet exists).
- `article.a`, identity articleIds/articleUrls and legacy attribution CSV:
  original editorial associations. identity.articleCount is the public union
  count; editorialArticleCount and relatedPerformanceArticleIds distinguish
  the two sets. Calendar and canonical artist URLs stay intact.

The registry uses conservative documented intervals; unresolved or variable
lineups need review rather than guessed links. Axl Rose's reviewed Marseille
2016 AC/DC credit remains specific. Slash/Duff exclude the 2012 Guns N' Roses
review. Adrian Belew gains BEAT, Crimson ProjeKct and Celebrating David Bowie
without acquiring the 2016–18 King Crimson concerts. Charlie Watts excludes
2022 Stones coverage. Drink The Sea's rotating cast is scoped to the musicians
actually described on stage by Electric Eye's review, not every collaborator.

Manual portrait decisions (including explicit no-image decisions) are locked
by default. A future owner-approved `renew_on_direct_review: true` can allow
a strictly newer, exact-name direct concert review with matching photographic
filename evidence. It never uses inherited or ambiguous multi-artist coverage;
no existing overrides were opted into renewal. A name match is not facial
recognition and the registry remains the final authority.

Gallery recovery reuses revision-validated samples, processes the full pending
pool up to 240 exact post requests per refresh after bulk feeds, then attempts
the canonical public post body when needed. The fallback rejects wrong
canonical URLs, missing/ambiguous article bodies, external images and
decorative/undersized images. Verified empty articles are cached; failures
remain pending, with future refreshes retrying. It never downloads image bytes.
The existing renderer retains latest performance/publication priority,
round-robin daily rotation and lazy loading.

Dry run against the published 43dae8253419f660 content asset (942 artists,
1,710 articles): 116 additional performance/article pairs for 41 artists;
no direct credit changes, no existing portrait changes, no stale overrides.
The baseline has 718/933 concert reviews with samples; 215 without. Real
network recovery counts are reported by the production build; fixtures cannot
verify Blogger availability. No generated production assets are committed.

Publication uses the existing single-deployment index refresh and rollback
guard, not a calendar scrape. Normal future builds reuse unchanged feed
samples. A shared Pages publication lock remains necessary for concurrent
calendar/index workflows. Genre-audit decisions and portrait overrides are
not modified by this batch.
