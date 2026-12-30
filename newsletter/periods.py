"""Reporting periods for Electric Eye newsletters."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")


def reporting_period(frequency: str, *, now: datetime | None = None, year: int | None = None) -> dict:
    """Return the previous completed period, or a requested yearly preview."""
    current = (now or datetime.now(PARIS)).astimezone(PARIS).date()

    if year is not None and frequency != "yearly":
        raise ValueError("Year selection is only supported for yearly editions")
    if frequency == "yearly":
        selected = current.year - 1 if year is None else year
        if not 1 <= selected <= min(current.year, 9998):
            raise ValueError("Invalid or future newsletter year")
        start = date(selected, 1, 1)
        end = date(selected + 1, 1, 1)
        identifier = f"{selected:04d}"

    elif frequency == "weekly":
        current_monday = current - timedelta(days=current.weekday())
        start = current_monday - timedelta(days=7)
        end = current_monday
        identifier = f"{start.isocalendar().year}-W{start.isocalendar().week:02d}"

    elif frequency == "monthly":
        end = current.replace(day=1)
        start = (end - timedelta(days=1)).replace(day=1)
        identifier = start.strftime("%Y-%m")

    else:
        raise ValueError(f"Unsupported newsletter frequency: {frequency}")

    return {
        "frequency": frequency,
        "identifier": identifier,
        "start": start.isoformat(),
        "end_exclusive": end.isoformat(),
    }
