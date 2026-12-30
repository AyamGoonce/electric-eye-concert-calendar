"""Generate and optionally publish an Electric Eye newsletter edition."""

import argparse
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from concert_calendar.content_index import fetch_entries
from newsletter.calendar_feed import fetch_calendar
from newsletter.github_publish import (
    publish_edition,
    update_latest_manifest,
    update_latest_javascript,
)
from newsletter.archive_publish import publish_archive
from newsletter.landing_pages import publish_landing_pages
from newsletter.periods import reporting_period
from newsletter.render import render_newsletter
from newsletter.snapshot import build_snapshot

PARIS = ZoneInfo("Europe/Paris")


def is_publication_day(frequency, today):
    """Allow scheduled publication only on the correct Paris calendar day."""
    if frequency == "weekly":
        return today.weekday() == 0
    if frequency == "monthly":
        return today.day == 1
    if frequency == "yearly":
        return today.month == 1 and today.day == 1
    raise ValueError(f"Unsupported newsletter frequency: {frequency}")


def generate(frequency, *, now=None, year=None):
    """Generate an edition using the existing verified source readers."""
    current = (now or datetime.now(PARIS)).astimezone(PARIS)
    period = reporting_period(frequency, now=current, year=year)

    entries = fetch_entries()
    events, calendar_manifest = ([], {}) if frequency == "yearly" else fetch_calendar()

    snapshot = build_snapshot(
        entries,
        events,
        period,
        current.date().isoformat(),
    )
    html = render_newsletter(snapshot)

    if not isinstance(html, str) or not html.strip():
        raise ValueError("Newsletter renderer returned empty HTML")

    if frequency == "yearly":
        from bs4 import BeautifulSoup
        from collections import Counter
        document = BeautifulSoup(html, "html.parser")
        expected = Counter(article["url"] for items in snapshot["articles"].values() for article in items)
        rendered = Counter(link["href"] for link in document.select(".ee-article h3 a[href]"))
        if rendered != expected or any(count != 1 for count in expected.values()):
            raise ValueError("Annual HTML article coverage or uniqueness validation failed")

    return snapshot, html, calendar_manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--frequency",
        choices=("weekly", "monthly", "yearly"),
        required=True,
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish to GitHub; omitted by default for safety",
    )
    parser.add_argument(
        "--scheduled",
        action="store_true",
        help="Skip unless today is the correct publication day in Paris",
    )
    parser.add_argument("--year", type=int, help="Year to generate (yearly only)")
    parser.add_argument("--regenerate", action="store_true", help="Replace a published yearly edition")
    parser.add_argument("--output", type=Path, help="Save the HTML preview locally")
    args = parser.parse_args()
    if args.year is not None and args.frequency != "yearly":
        parser.error("--year requires yearly")
    if args.regenerate and (args.frequency != "yearly" or not args.publish or args.scheduled):
        parser.error("--regenerate requires manual yearly publication")
    if args.scheduled and args.year is not None:
        parser.error("Scheduled editions select the reporting period automatically")

    now = datetime.now(PARIS)

    if args.scheduled and not is_publication_day(
        args.frequency, now.date()
    ):
        print("Not a publication day in Europe/Paris; skipping.")
        return

    if args.frequency == "yearly" and args.publish and args.year is not None and args.year >= now.year:
        parser.error("The current or future year may only be previewed")
    snapshot, html, calendar_manifest = generate(
        args.frequency, now=now, year=args.year
    )

    print(
        f"Generated {args.frequency} edition "
        f"{snapshot['identifier']}"
    )
    print(f"Articles and concerts: {snapshot['counts']}")
    print(f"HTML size: {len(html.encode('utf-8'))} bytes")

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
    if not args.publish:
        print("DRY RUN: no files published.")
        return

    if args.frequency == "yearly":
        result = publish_edition(snapshot, html, regenerate=args.regenerate)
        print(f"Annual edition publication: {result['action']}")
        archive_result = publish_archive()
        print(f"Annual archive: {archive_result['counts']['yearly']} editions")
        # Never pass annual editions to the weekly/monthly Zoho approval handoff.
        return

    result = publish_edition(snapshot, html)
    print(f"Edition publication: {result['action']}")

    manifest_result = update_latest_manifest(snapshot)
    print(f"Latest manifest: {manifest_result['action']}")

    javascript_result = update_latest_javascript(
        manifest_result["manifest"]
    )
    print(f"Blogger latest.js: {javascript_result['action']}")

    page_results = publish_landing_pages()
    for frequency, result in page_results.items():
        print(f"{frequency.title()} landing page: {result['action']}")

    archive_result = publish_archive()
    print(
        "Newsletter archives: "
        f"{archive_result['counts']['weekly']} weekly, "
        f"{archive_result['counts']['monthly']} monthly; "
        f"index {archive_result['data']['action']}, "
        f"page {archive_result['page']['action']}"
    )

    # Expose an edition only after the complete publication succeeds.
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"frequency={snapshot['frequency']}\n")
            output.write(f"identifier={snapshot['identifier']}\n")


if __name__ == "__main__":
    main()
