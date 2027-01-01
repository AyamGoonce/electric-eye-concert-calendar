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

## Annual editorial navigation and Blogger integration

The annual edition promotes posts explicitly tagged `Best of` whose headline
matches `Album of YYYY:` for the edition year into an Albums of the Year
section. Each article still appears exactly once. Weekly and monthly sections
are unchanged. Annual concert and album review sections have independent genre
filters derived from the existing taxonomy and article labels, with an
Uncategorized fallback and the usual eight-card initial limit. Category
navigation remains visible during scrolling.

The current Blogger page loader is maintained in
`newsletter/blogger-loader.html`. Copy its stylesheet, navigation, viewer and script into the newsletter
Blogger page's HTML editor (replace the existing newsletter viewer/script,
retaining any unrelated page content). It supports `?year=2026`, existing
`?week=2026-W52` and `?month=2026-12`, and the default latest weekly/monthly
manifest. The Weekly, Monthly and Yearly navigation uses `?edition=weekly`,
`?edition=monthly` and `?edition=yearly` to select the latest published issue
of that frequency. Yearly navigation resolves the newest valid year from the
archive index; it does not change the default weekly/monthly latest manifest.
Annual editions use a scrollable viewing area with a full-page link
so sticky navigation works inside an embedded document. Other editions keep
their existing auto-height behavior. The annual URL becomes available once the
corresponding year is published; the source commit does not edit Blogger itself.
