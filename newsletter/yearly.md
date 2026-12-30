# Yearly newsletter (web edition)

The annual web edition uses the same Blogger feed, article extractor and HTML
renderer as the weekly/monthly editions. It includes all published posts in the
selected Paris calendar year, with the established editorial classification and
an Other articles section for otherwise unclassified posts. Within each section
articles are newest first. The annual web page includes a total, section counts,
category anchors and lazy-loaded thumbnails. Like the weekly and monthly
editions, each section initially displays up to eight cards in a responsive
grid and can be expanded to display every article or collapsed again. It omits
upcoming calendar events.

## From GitHub Actions

Open **Publish Electric Eye Newsletters** and choose **Run workflow** on
`supersonic-scraper`:

- frequency: `yearly`
- year: e.g. `2026` (blank selects the previous completed year)
- yearly_mode: `preview`, `publish`, or `regenerate`

Preview produces a downloadable HTML artifact without publishing anything. A
preview of the current year is allowed and explicitly labeled incomplete.
Publishing the current or a future year is rejected. Publish creates the edition
if missing; regenerate explicitly replaces the selected annual edition using
the current GitHub content SHA, preserving its URL. Weekly and monthly editions
remain create-only.

Automatic generation runs on January 1 at 06:47 and 08:07 Europe/Paris
(January CET), with a Paris-date guard and the second run serving as an
idempotent backup. Published editions are stored in the separate newsletter
repository at `yearly/YYYY.html` and appear in the existing newsletter archives.
The annual job does not update the weekly/monthly latest manifest, create Zoho
drafts, or send messages.

## Local preview

```bash
python -m newsletter.run --frequency yearly --year 2026 --output annual-preview/index.html
```

The runner validates that each expected article link appears exactly once in the
rendered HTML. The existing Blogger reader requires the complete feed, and any
empty annual result fails rather than publishing an empty edition.
