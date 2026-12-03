"""Advisory Phase 4 publication quality monitoring.

Quality heuristics are never gates: the existing validation and hosted
verification workflows remain the only publication/rollback authorities.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
import json
from pathlib import Path


def _count(report: dict, *keys: str) -> int:
    current = report
    for key in keys:
        current = current.get(key, {}) if isinstance(current, dict) else {}
    return int(current) if isinstance(current, (int, float)) else 0


def exported_genre_metrics(events: list[dict]) -> dict:
    """Measure serialized public rows rather than intermediate inventory."""
    from concert_calendar.deduplication import normalize_artist_component

    venues = defaultdict(Counter)
    promoters = defaultdict(Counter)
    identities = defaultdict(Counter)
    categories = Counter()
    for event in events:
        populated = int(bool(event.get("x")))
        identity = normalize_artist_component(event.get("h") or "") or "Unknown"
        buckets = [venues[event.get("v") or "Unknown"], identities[identity]]
        buckets.extend(promoters[name] for name in set(event.get("p") or ["Unknown"]))
        for bucket in buckets:
            bucket["total"] += 1
            bucket["populated"] += populated
        categories.update(set(event.get("x") or []))

    def rows(groups):
        return [
            {"name": name, "total": counts["total"],
             "populated": counts["populated"],
             "blank": counts["total"] - counts["populated"],
             "coverage_percentage": round(100 * counts["populated"] / counts["total"], 2)}
            for name, counts in sorted(groups.items(),
                key=lambda pair: (-(pair[1]["total"] - pair[1]["populated"]), pair[0]))
        ]

    total = len(events)
    populated = sum(bool(event.get("x")) for event in events)
    fully_classified = sum(c["populated"] == c["total"] for c in identities.values())
    any_classified = sum(c["populated"] > 0 for c in identities.values())
    return {
        "total": total, "populated": populated, "blank": total - populated,
        "coverage_percentage": round(100 * populated / total, 2) if total else 0,
        "coverage_by_venue": rows(venues),
        "coverage_by_promoter": rows(promoters),
        "coverage_by_artist_identity": rows(identities),
        "category_event_counts": dict(sorted(categories.items())),
        "headliner_identities": len(identities),
        "headliner_identities_fully_classified": fully_classified,
        "headliner_identities_partly_classified": any_classified - fully_classified,
        "headliner_identities_unclassified": len(identities) - any_classified,
    }


def build_monitoring_report(report: dict) -> dict:
    """Summarize a single candidate against its same-ID published baseline.

    Counts from individual examples are capped in the release audit; never
    interpret those example lengths as complete population counts.
    """
    quality = report.get("reconciliation_quality") or {}
    acceptance = report.get("genre_acceptance") or {}
    pipeline_genre = report.get("genre_report") or {}
    exported_genre = report.get("published_genre_report")
    genre = exported_genre if isinstance(exported_genre, dict) else pipeline_genre
    comparable = _count(acceptance, "baseline_comparable_ids")
    blank = _count(genre, "blank")
    total = _count(genre, "total")
    loss_examples = acceptance.get("genre_losses_on_retained_ids") or []
    billing_examples = acceptance.get("billing_changes_on_retained_ids") or []
    provenance_examples = acceptance.get("provenance_defects") or []
    flat = _count(quality, "possible_flat_bill", "count")
    titles = _count(quality, "possible_programme_as_artist", "count")
    alerts = []

    def add(code, severity, detail):
        alerts.append({"code": code, "severity": severity, "detail": detail})

    if provenance_examples:
        add("genre_provenance", "investigate",
            f"{len(provenance_examples)} genre classification provenance examples need inspection")
    if comparable >= 100 and len(loss_examples) >= max(5, int(comparable * 0.01)):
        add("genre_loss", "investigate",
            f"{len(loss_examples)} retained event IDs lost their previously published genre")
    elif loss_examples:
        add("genre_loss", "review",
            f"{len(loss_examples)} retained event IDs lost their previously published genre")
    if comparable >= 100 and len(billing_examples) >= max(10, int(comparable * 0.02)):
        add("billing_churn", "investigate",
            f"{len(billing_examples)} retained event IDs changed performer billings")
    elif billing_examples:
        add("billing_churn", "review",
            f"{len(billing_examples)} retained event IDs changed performer billings")
    if flat >= 100:
        add("flat_bill_review_queue", "review",
            f"{flat} possible flattened bills; these are candidates, not confirmed errors")
    if titles >= 50:
        add("programme_title_review_queue", "review",
            f"{titles} possible programme-title identities; these are candidates, not confirmed errors")
    if total and blank * 2 > total:
        add("low_genre_coverage", "investigate",
            f"{blank}/{total} events have no verified genre")

    return {
        "status": "investigate" if any(a["severity"] == "investigate" for a in alerts)
                  else ("review" if alerts else "normal"),
        "published_at": report.get("published_at"),
        "event_count": report.get("event_count"),
        "source_revision": report.get("source_revision"),
        "metrics": {
            "genre_populated": _count(genre, "populated"),
            "genre_blank": blank,
            "genre_coverage_percentage": genre.get("coverage_percentage"),
            "genre_conflicts": _count(pipeline_genre, "conflict_count"),
            "genre_metrics_scope": "exported_candidate" if isinstance(exported_genre, dict) else "pipeline_fallback",
            "classifications_needed_for_85_percent": max(0, math.ceil(total * 85 / 100) - _count(genre, "populated")),
            "classifications_needed_for_95_percent": max(0, math.ceil(total * 95 / 100) - _count(genre, "populated")),
            "headliner_identities": genre.get("headliner_identities"),
            "headliner_identities_fully_classified": genre.get("headliner_identities_fully_classified"),
            "headliner_identities_partly_classified": genre.get("headliner_identities_partly_classified"),
            "headliner_identities_unclassified": genre.get("headliner_identities_unclassified"),
            "blank_reasons": acceptance.get("blank_reasons") or {},
            "provenance_defect_examples": len(provenance_examples),
            "comparable_prior_event_ids": comparable,
            "genre_loss_examples": len(loss_examples),
            "billing_change_examples": len(billing_examples),
            "possible_flat_bills": flat,
            "possible_programme_title_identities": titles,
            "new_event_ids": _count(acceptance, "candidate_only_ids"),
            "missing_prior_event_ids": _count(acceptance, "baseline_only_ids"),
        },
        "coverage_breakdowns": {
            "venues": genre.get("coverage_by_venue") or [],
            "promoters": genre.get("coverage_by_promoter") or [],
            "headliner_identities": genre.get("coverage_by_artist_identity") or [],
            "public_categories": genre.get("category_event_counts") or {},
            "pipeline_methods": pipeline_genre.get("coverage_by_method") or {},
        },
        "alerts": alerts,
        "examples": {
            "genre_losses": loss_examples[:20],
            "billing_changes": billing_examples[:20],
            "provenance_defects": provenance_examples[:20],
        },
        "note": (
            "Advisory monitoring only. Example lists are capped by the release "
            "audit and may not represent complete counts. Heuristics do not "
            "automatically classify or reject concerts."
        ),
    }


def markdown_summary(monitor: dict) -> str:
    m = monitor["metrics"]
    output = [
        "## Phase 4 — release quality monitoring",
        "",
        f"- Monitoring status: **{monitor['status']}** (advisory)",
        f"- Concerts: {monitor['event_count']}",
        f"- Genres: {m['genre_populated']} populated, {m['genre_blank']} blank ({m['genre_coverage_percentage']}% coverage)",
        f"- Coverage scope: {m['genre_metrics_scope']}",
        f"- Additional classifications at current inventory: {m['classifications_needed_for_85_percent']} for 85%; {m['classifications_needed_for_95_percent']} for 95%",
        f"- Retained IDs compared: {m['comparable_prior_event_ids']}",
        f"- Genre loss examples: {m['genre_loss_examples']}",
        f"- Billing change examples: {m['billing_change_examples']}",
        f"- Genre provenance defects: {m['provenance_defect_examples']}",
        f"- Review queue: {m['possible_flat_bills']} flat bills; {m['possible_programme_title_identities']} programme-title candidates",
        "",
    ]
    breakdowns = monitor.get("coverage_breakdowns") or {}
    if m.get("headliner_identities") is not None:
        output.extend([
            f"- Headliner billing identities: {m['headliner_identities_fully_classified']} fully classified, "
            f"{m['headliner_identities_partly_classified']} partly classified, "
            f"{m['headliner_identities_unclassified']} unclassified",
            "",
        ])
    for key, heading in (("venues", "Venues"), ("promoters", "Promoters"),
                         ("headliner_identities", "Headliner billings")):
        rows = [row for row in breakdowns.get(key, []) if row["blank"]][:10]
        if rows:
            output.extend([f"### {heading} with most unclassified events", "",
                           "| Name | Blank | Total | Coverage |",
                           "| --- | ---: | ---: | ---: |"])
            for row in rows:
                name = str(row["name"]).replace("|", "&#124;").replace("\n", " ")
                output.append(f"| {name} | {row['blank']} | {row['total']} | {row['coverage_percentage']}% |")
            output.append("")
    if monitor["alerts"]:
        output.append("### Follow-up alerts")
        output.extend(
            f"- **{row['severity']} / {row['code']}** — {row['detail']}"
            for row in monitor["alerts"]
        )
    else:
        output.append("No threshold alerts in this publication.")
    output.append("")
    output.append("Monitoring does not override publication or rollback safeguards.")
    return "\n".join(output) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Non-blocking calendar release audit")
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--json-output", required=True, type=Path)
    parser.add_argument("--markdown-output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = json.loads(args.report.read_text(encoding="utf-8"))
    monitoring = build_monitoring_report(report)
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(monitoring, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.markdown_output.write_text(markdown_summary(monitoring), encoding="utf-8")
    print(f"QUALITY MONITOR | status={monitoring['status']} alerts={len(monitoring['alerts'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
