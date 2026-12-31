# Independent calendar lineup research

The source of truth remains the venue/promoter pipeline. The daily
`Research Electric Eye Calendar Lineups` job runs at 04:32 UTC (and on demand)
against the hash-verified published inventory. It examines already-populated
lineups as well as headliner-only rows. It never writes to Pages.

## Activate external research

Ticketmaster Discovery Feed is an optional additional source, not a new
event inventory. Confirm with Ticketmaster that the intended commercial
calendar use, publication of factual lineup credits, and short-lived GitHub
workflow artifacts are authorized. Do **not** enter an API key in source code,
a commit, or a chat. Set repository Actions secret `TICKETMASTER_API_KEY` and
repository Actions variable `LINEUP_TICKETMASTER_APPROVED=true` only after
authorization. Documentation: https://developer.ticketmaster.com/products-and-docs/apis/discovery-feed/

Without authorization the job audits the calendar and reports
`provider_not_enabled`; it makes no external provider request. A configured
job downloads a single bounded French JSON feed snapshot rather than calling
an API per concert. Raw provider payloads are not written to disk or retained.
The evidence/report artifact expires after two days. Run the research workflow once and inspect the resulting artifact with real
provider data. Only then set the separate repository Actions variable
`LINEUP_PUBLICATION_ENABLED=true`. The production workflow restores the
latest successful evidence only when **both** variables are enabled and
only applies it if it is at most 36 hours old. Removing approval disables
both retrieval and publication of provider-based additions; removing the
publication flag leaves research in read-only mode.

## Matching and roles

- Exact date, canonical venue, city and canonical artist identity; conflicting
  times, ambiguous duplicate performances, cancelled or postponed records are
  rejected. No fuzzy matches.
- Every provider artist has a separate structured attraction ID. Genuine names
  containing punctuation stay intact. The neutral roster is not a support bill.
- A labeled opening-act credit must also match a separately structured
  attraction. Only those explicit, non-conflicting roles are eligible for
  automatic supplementation. Unclassified extra artists go to the review
  report, not into a co-headliner or opener slot.
- Existing source roles, festivals, authoritative billings and event IDs
  remain unchanged. Review of unclassified or conflicting cases uses the
  existing date/venue-scoped registry `calendar_artist_billings.json`.
- GDP agenda cards also recognize explicit support labels within their own
  markup. No additional requests to GDP are introduced.
- New evidence never creates calendar events and never changes ticket links,
  dates, promoters, headliners or source attribution. Primary-source
  changes not covered by the provider record block application.
- The same known support remains eligible on subsequent runs while explicitly
  confirmed by the current feed; a stale, missing or disabled feed does not
  indefinitely keep old unverified additions.
- The regular production build performs a local evidence lookup only.
  Existing build-time individual artist linking runs after this phase.

## Validation

`python -m unittest tests.test_lineup_research tests.test_official_support_billing`

Local audit with no provider key:
`python -m concert_calendar.lineup_research --published-pointer pages/proof/calendar-current.js --output output/lineup-research.json`

The integration PR triggers a full live production build with read-only
permissions and no publication. The Ticketmaster connection itself must be
validated with a real authorized key before enabling its production mode.
