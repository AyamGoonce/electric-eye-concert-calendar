# Reviewed artist genre research — 2026-08-23

## Audit scope and method

The published 1,709-event baseline contained 1,266 blank genre rows. Five were
festival days and 1,261 non-festival rows represented 1,203 exact normalized
headliner identities. The inventory is unusually long-tailed: 1,172 identities
occur once, 25 occur twice, three occur three times, and one each occurs five,
six, and nineteen times. Several repeated identities are show, convention, or
series titles rather than artists.

The controlled audit queried 976 simple exact labels against Wikidata P136. It
never runs during production. Exact-label collisions, non-musical entities,
unknown styles, and evidence spanning multiple public buckets were rejected.
High-impact misses were then checked against official artist/promoter/venue
biographies and reputable editorial references. Existing authoritative event
genres remained higher priority throughout.

The dictionary grew from 36 to 142 records:

- 36 prior editorial reviews, migrated to structured provenance;
- 104 reviewed Wikidata structured-genre records;
- one official artist biography (Ysé);
- one reputable editorial biography (Alice on the Roof).

No researched record is fetched or refreshed by the six-hour workflow. The
complete raw inventory, mappings, provenance, unresolved identities, and build
coverage are included in `automation-report.json`, uploaded with every Actions
run.

## Conflict handling

No accepted research record conflicted with an existing artist mapping. Six
apparently unambiguous automated candidates were rejected during identity or
semantic review (`Tommy Barlow`, `LOST`, `Haunt Me`, `The Buoys`, `Catch Your
Breath`, and `Mark Lettieri`). The existing Hollywood Vampires event-source
conflict remains blank. A duplicate canonical mapping is a validation error;
new contradictory evidence must be recorded and reviewed rather than replacing
the old record by load order.

## Concise manual-review queue

These are the remaining highest-impact or clearest ambiguous identities. The
machine artifact contains the complete queue.

| Identity | Rows | Candidate buckets | Why unresolved |
|---|---:|---|---|
| Roméo & Juliette | 19 | — | Musical/show title; raw value is generic `Other`, not a stable artist identity. |
| Gildaa | 6 | French chanson; World / Latin; Jazz / Blues; R&B / Soul / Funk | Official venue biography explicitly spans chanson, baile funk, jazz and R&B. |
| Mardi Jazz! | 5 | Jazz / Blues | Recurring series title; not enough event-specific evidence to label every edition. |
| MaMA Music & Convention 2 | 3 | — | Convention/event product rather than one artist. |
| Alma Rechtman | 3 | Folk / Country; Jazz / Blues; R&B / Soul / Funk; World / Latin | Official promoter biography explicitly cites soul, jazz and folk; no dominant bucket. |
| Dov'è Liana | 2 | Pop; Rock / Indie / Punk; Electronic | No sufficiently authoritative single-bucket evidence located. |
| Saint Levant | 2 | Hip-hop / Rap; R&B / Soul / Funk; Pop | Wikidata and event metadata consistently span several buckets. |
| FFF | 2 | Rock / Indie / Punk; R&B / Soul / Funk | Event evidence is explicitly funk and rock. |
| Asaf Avidan | 2 | Folk / Country; Rock / Indie / Punk | Structured evidence includes both folk and indie rock. |
| Camille | 2 | Pop; French chanson | Source metadata supplies both pop and French variété. |
| Ben Harper | 2 | Folk / Country; Rock / Indie / Punk; Jazz / Blues | Career evidence spans folk, rock and blues without a safe event-specific default. |

Correct blank values remain preferable to assigning a commercially convenient
or first-listed category.

## 2027-01-01: reviewed exact-event billing completion

This maintenance batch is additive and uses the existing 16 public genre
buckets. It introduces `genre_reviewed_bills.json` and the final
`reviewed_event_bill` stage **after** explicit source classifications, existing
artist/manual mappings, editorial/research cache enrichment and prior-publication
continuity. It is not a new global artist-name resolver.

### Verified baseline and conservative projection

The immutable public calendar manifest was read from the production custom
domain, with all three SHA-256 digests verified:

| Asset | SHA-256 |
| --- | --- |
| calendar data | `3bd91d9e2183b4aae1b807a8d94038c55b982c0a85f1c0931ecf6107b3116c0c` |
| persistent event state | `0f3ecf6d280fe80b0827c668f5864f923e7adb9c647a7b73c224c09e5d85bd82` |
| source state | `44cc260fc8965b42aaa41ba96759ef353ce0c49ec6991bdc190257c610b6b8eb` |

Published 2026-12-31 23:41:06 UTC; 2,163 event rows, 1,590 populated, 573
blank (73.51% coverage). Initial audit found 656 unique billed labels in
blank rows, including opaque programmes and aliases. The final reviewed
projection has 442 distinct exact event IDs, 131 remaining blanks, 93.94%
coverage (20.43 percentage-point gain). 370 candidates have direct verified
source-state snapshots; 72 are retained/current public records without a
direct source-state hit. All candidates also have one exact persistent event
state entry and its genre is blank. The projection is not a publication result:
new source evidence, changed billing, retention or event availability may
reduce the actual accepted number on the next guarded production run.

### Provenance and safety

- Venue and organizer event pages, promoter announcements, artist/label
  catalogues and approved public ticket metadata establish specific dated
  bills, not mere name matches. Every recorded public billing component has
  a substantive factual evidence record. Independent corroboration is stored
  with the record where available. Festival-day genre inheritance is excluded.
- Six exact prior Electric Eye artist-profile anchors are carried as identity
  evidence (3OH!3, Pythies, Knives, Foreigner, Fantastic Negrito, Finn Forster).
  An artist identity link alone does not establish a genre.
- The official 2026-12-01 Discogs CC0 artist/master XML dumps were searched
  offline, not through the service API. A candidate-only pass identified 328
  exact-name groups, 2,598 artist IDs and 1,686 single-artist master records
  belonging to 346 candidate IDs. These are **not verified identities** by
  themselves. Only 18 event records retain specific independently corroborated
  artist/master IDs/release facts. Exact repertoire, member or artist-owned
  catalogue corroboration was required; ambiguous namesakes, unsupported
  profile matches and unreliable candidate records were deferred. No audio,
  copyrighted music, artwork or provider media was downloaded.
- The bill signature binds public event ID, date, city/venue, headliner,
  co-headliners, openers, start time, performance title and series. Exact
  repeated artist labels are deduplicated for genre derivation without
  changing billing roles. Composite public labels can contain separately
  verified artists in `components` with a union of their supported genres;
  an explicit show/repertoire may be scoped to `event_programme` rather than
  an artist identity. No opaque string is split into guessed artists.
- Existing categories and any manual mapping conflict block the new stage.
  Normally any raw source evidence also blocks the stage. Four separately
  reviewed exact standalone cases reconcile complementary source categories
  only when **every** mapped source category is explicitly supported by
  the independently verified repertoire/artist description, the original
  full raw evidence signature still matches, the set is exactly the reviewed
  set, and no existing reviewed artist mapping applies: Foreigner,
  Fantastic Negrito, Dominic Fike and Marshall Gilmour Webbs. Raw genre values
  and raw source evidence are never rewritten. The report keeps raw inventory
  and updates the resolved conflict accounting.
- The remaining blanks intentionally include manual/source disagreements
  (e.g. Paul Personne, Justin Nozuka), unnamed support, changed or conflicting
  dates/venues, ambiguous namesakes, weak or generic taxonomy, opaque
  programmes, non-concert listings and unverified artist/lineup components.
  Better evidence may be reviewed later; no forced completion.

The reviewed file is data-only. The ordinary guarded scheduled calendar build
is unchanged; no new API calls, live genre research, scheduling or publication
path is introduced. Genre-only state synchronization cannot change dates,
venue, public identity, artist roles, first-seen information, admission, ticket
URLs, free/sold-out or cancellation status, images, or artist links.

For a reproducible offline projection, download the existing public manifest,
its referenced immutable data asset and both verified state JSONs into one
directory, then run:

```bash
python scripts/preview_reviewed_genres.py --pointer /path/to/calendar-current.js
```

The preview checks manifest digests, exact event IDs and persistent records,
all available source-state evidence, current reviewed mappings, and current
bill signatures. It never writes state or publishes. Normal production
validation and release audit remain the publication authority.

See [Automatic pre-publication concert genre discovery](automatic-concert-genres-2027-01-01.md) for the January 1 recurring, fail-open discovery pass and verified isolated replay.
