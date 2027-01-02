# Live Photography: concert-date eligibility

Artist portraits, article associations and live photography have different
eligibility rules. `ar` is the established article association, `da` the
direct editorial subject, `hc` the reviewed portrait candidates. The new
`ga` is the authoritative list of eligible concert review article IDs.

- A direct concert-review subject is eligible as before.
- A member inherits a **band's direct concert coverage** only if the
  article has a confirmed performance date (`ed`) within a sourced membership
  period. Neither the article publication date (`pd`), the display-date
  fallback (`d`), an undated member link nor textual mentions suffice.
- Multiple intervals support members who left and returned. Bounds are
  inclusive; use conservative full-date bounds when a source only gives a
  year. Null end means ongoing membership and requires maintenance if the
  artist leaves. Never infer guest appearances from a regular membership.
- For a verified show-specific performance, optionally add
  `galleryPerformers` to that Blogger post ID in the existing
  `articleOverrides` registry, with its supporting evidence.
  `galleryExcludedPerformers` or existing `excludedArtists` always wins.
- Every artist and band must already have an editorial identity; no gallery
  data creates a profile. No change to article coverage, hero/thumbnail
  overrides, calendar links, external profiles, relationships or genres.
- Inherited coverage is a concert-level association, **not face recognition**.
  Images retain their actual concert review labels and source links. Not
  every frame in a band review necessarily depicts every member.
- Body-photo sampling, original URL validation, daily rotation, newest-show
  priority, pagination and the 48-frame cap stay in effect. An eligible
  concert with no extracted photos cannot yet appear visually.

The registry `concert_calendar/artist_membership_periods.json` contains
sourced, conservative date windows. Add only exact canonical identities and
documented dates, using verified artist identifiers where researching metadata.
No new live external API is a publication dependency. Future articles are
matched automatically; new lineups and uncertain dates require evidence before
automatic inheritance. A future maintenance process may import verified
dated relationships, but this implementation does not crawl membership
sources automatically.

Initial regression case: Guns N' Roses Paris 2012 qualifies for Axl Rose,
not Slash or Duff McKagan. The 2016 reunion and later reviewed shows qualify
for all three. Axl's explicitly reviewed Marseille AC/DC performance stays
eligible without inheriting other AC/DC shows.
