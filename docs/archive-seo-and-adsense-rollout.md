# Electric Eye archive metadata & opt-in AdSense
Prepared on an isolated source branch; the owner approved integration after
the preceding index workflow succeeded. Advertising remains disabled.

## Metadata
- All clean artist, genre and concert-coverage routes retain their current
  canonical URLs; generic routes without original coverage are not silently
  noindexed. Titles, descriptions, Open Graph/Twitter tags and a CollectionPage
  graph are rendered into HTML by the same generator.
- Breadcrumbs link to the public Search & Explore page. ItemList refers only
  to links shown in the static fallback, not to fictional new articles.
- Artist subject is MusicGroup when reviewed band membership is present,
  Person only if explicitly typed, and Thing otherwise. Official profiles
  require exact canonical identity and the existing verified/corroborated
  registry evidence. If that optional feed is unavailable, reviewed website
  and high-confidence Apple identity are retained; no Band fallback is copied.
- Social pictures follow the existing review/title priority as far as
  possible at build time. Known Blogger photos are upgraded; YouTube
  thumbnails are omitted rather than claiming an unverified high-res video
  image. Final rendered hero may differ after image validation.
- HTML fallback contains up to 12 original article links, up to 30 genre
  artist links, and available genre or concert navigation. It's visible with
  JavaScript off; successful renderer removes it so the live page is not
  duplicated.
- Sitemap is an independent generated asset at
  https://archive.electriceyerock.com/proof/archive-sitemap.xml once published.
  Submit its exact URL in the archive/domain Search Console property, since
  it resides beneath /proof/ and lists clean routes outside that directory.
  It includes the archive landing, article-backed artists/concerts and
  populated genres. No URL deletions or noindex instructions are introduced.
  The index refresh updates artist and genre routes and sitemap; concert
  route/landing metadata is promoted by the full calendar publisher.
- Schema.org types are semantic, not a promise of rich results. Validate
  representative pages in Rich Results Test and Search Console after approval.

## Advertising: disabled by default
`concert_calendar/archive_ads.json` contains no publisher or ad slot ID.
Even if the flag is manually changed, no code is emitted unless all three
confirmation flags are true, the approved artist slug is explicitly listed,
and it has at least three direct archive articles including a concert review.
No ads on genre, concert coverage, search, empty routes or preview/candidate
paths. On an eligible live HTTPS artist route, only one manual responsive
placement is created between editorial sections, after a functioning certified
TCF CMP reports readiness. Google handles the actual consent decision. The
renderer doesn't synthesize consent or bypass the ad provider.

Before enabling:
1. Check with GitHub Support that advertising on this editorial archive is
   within the GitHub Pages terms. A separate hosting plan may be needed.
2. Confirm electriceyerock.com is Ready in the same AdSense account, and the
   root ads.txt authorizes the correct publisher identifier.
3. Set up and verify the certified CMP on archive.electriceyerock.com (not
   only www). Its TCF API must be available independently of this guarded
   placement, including the applicable non-EEA path. Verify the actual consent
   flow with accepted, declined, and no-choice states in relevant regions.
4. Set up a manual responsive display slot in the existing account; make
   sure Auto ads is excluded or disabled on archive routes if the dashboard
   allows it, preventing accidental additional placements. Do not change
   Blogger's advertising setup.
5. Manually assess the first few rich, editorially curated artist pages
   against Google Publisher Policies (the article count is a floor, not a
   policy approval). Only add those slugs. Obtain explicit owner approval
   before enabling the flag and inserting real publisher/slot IDs.
6. Verify no script or request is produced on candidates, genre/event routes,
   or unapproved/empty artist pages. Don't click live ads to test them.

## Rollout
- Review this source branch; do not merge until the preceding index refresh
  has passed. Run the normal guarded index refresh after merging metadata
  with advertising disabled. Full calendar publication picks up remaining
  concert/landing metadata. Verify representative static sources, metadata,
  canonical links, and sitemap. Activate ads only in a separate reviewed
  change after the checklist above; rollback by setting enabled=false.

Google references:
- https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- https://support.google.com/adsense/answer/14223868
- https://support.google.com/adsense/answer/9785052
- https://support.google.com/adsense/answer/13554020
- https://support.google.com/publisherpolicies/answer/11112688
- https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features

## Live photography follow-up
- The previous gallery had no explicit latest-review exclusion, but missing
  cached body-photo samples left 210 reviews pending on the initial published
  snapshot (including the newest direct review of 186 artists).
- The bounded backfill prioritizes each artist's latest concert and most
  recently published live review. Previously empty results are retried under
  the improved extractor; existing samples expand gradually from six to
  twelve, without downloading image bytes.
- Legacy Blogger image URLs are supported. Same-post ID, URL and revision
  checks remain required; obvious decorative assets remain excluded.
- The gallery reserves up to three images for the newest performance and
  two for a distinct most recently published review. Remaining slots rotate
  daily (Europe/Paris), including older shows; the expanded gallery is capped
  at 48 images. Newly published/edited eligible reviews enter the same
  bounded extraction process automatically. A failed fetch preserves the
  last good samples, and the next refresh retries pending work.
