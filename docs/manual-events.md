# Owner-submitted concerts

While signed in as the GitHub repository owner, open **Actions → Add or remove
a concert (owner only) → Run workflow** and leave the branch at
`supersonic-scraper`.

Choose Add/update, paste a public event URL, and submit. The workflow tries a
single ordinary request to the page only if artist, date, venue or city are
missing, or optional artwork extraction is explicitly requested. It reads a single unambiguous schema.org MusicEvent (or, with explicit
artist billing, Event) and never attempts to overcome a site challenge. No
browser login, private URL, secret, ticket purchaser data or private invitation
should be supplied. The repository and its Actions history are public; only
the owner can execute the form.

If the listing cannot be fetched or doesn't contain all necessary evidence,
the submission fails without modifying the registry. Run the form again,
entering Artist, Date (YYYY-MM-DD), Venue and City. A complete submission with a direct artwork URL (or no artwork request) never
needs to fetch the ticketing site, so it works even for Shotgun's blocked pages.
Include a five-digit postcode for a city not in the existing geography lookup.
Date/time are Europe/Paris local time. No guessed time is assigned. For a
multi-artist bill, enter the co-billed performers in Artist separated by
`|` (for example `Artist A | Artist B | Artist C`). They remain one concert
with separate artist identities and display with `+` between them.
A literal `+` in an artist name is not a manual separator, so legitimate
compound artist names stay intact. Optional support acts may also be separated
by `|`; enter only explicitly advertised support, not co-headliners.
Structured MusicEvent performer arrays are converted into the same co-billing.
When a previously flat manual bill is corrected, the former billing is retained
as event-state continuity evidence to preserve the published link and first-seen date. Genre is an optional confirmed source genre, passed to the
existing genre resolver. Unverified or missing genres stay blank.

For optional artwork, enter a stable public HTTPS image URL in Image URL only
if you have permission to display the promotional artwork. Enter `auto` to
explicitly authorize extracting a structured event image from the same listing;
this makes at most one ordinary listing request and does not retry blocked pages.
If optional extraction fails, the concert is still saved and existing artwork
is retained. Leave Image URL blank to preserve existing artwork or enter `-`
to clear it. The image is a low-priority fallback, never replacing existing
higher-priority official source artwork. The scheduled calendar reads only the
registry without requesting submitted links or downloading images. Use the same
event URL and date to correct existing details; leave optional fields blank to
preserve previously stored values and put `-` in postcode, time, support, genre or
image URL to clear them. For multiple concerts sharing one ticket URL, enter the
date explicitly. To change a date, remove the old URL/date first.

To remove a manually submitted concert, choose Remove and enter its original
URL, plus its date if multiple performances share that URL. This removes only
the manual record; other sources can still independently list the event.
Expired entries are ignored automatically. Historical registry contents remain
in Git history.

Successful changes write only `concert_calendar/manual_events.json` using an
optimistic blob-version check, then request the existing guarded calendar
refresh. If the refresh fails, the registry is still saved and will be read
during a later successful scheduled refresh. A successful submission is not
evidence of successful public calendar publication. Manual records are
normalized alongside other sources, with a low-priority source adapter,
ordinary regional eligibility, exact deduplication and existing validation.
No outside web visitor can submit an entry; the workflow additionally checks
the owner identity and branch before running.
