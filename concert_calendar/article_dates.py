"""Keep the editorial concert date separate from Blogger's publication date."""
from __future__ import annotations

from datetime import date
import re
import unicodedata

_ENGLISH = "january february march april may june july august september october november december".split()
_FRENCH = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
_MONTHS = {name: i for names in (_ENGLISH, _FRENCH) for i, name in enumerate(names, 1)}
_MONTH = "(?:" + "|".join(_MONTHS) + ")"
_DAY = r"\d{1,2}(?:st|nd|rd|th|er|e)?"
_YEAR = r"(?:19|20)\d{2}"
# Date must be the trailing editorial date, optionally followed by a show
# qualifier. Also recognize historical French day-first titles and a comma
# after the month. Never infer a date from a URL, photo or publication time.
_MONTH_FIRST = re.compile(rf"\b(?P<month>{_MONTH})\s*,?\s*(?P<day>{_DAY})[,.\s]+(?P<year>{_YEAR})\b")
_DAY_FIRST = re.compile(rf"\b(?P<day>{_DAY})\s+(?P<month>{_MONTH})[,.\s]+(?P<year>{_YEAR})\b")
_SUFFIX = re.compile(r"\s*(?:\([^()]*\)\s*)?$")


def concert_date_from_title(title: str) -> str | None:
    """Return a single valid, explicitly written date or no event date."""
    normalized = "".join(
        ch for ch in unicodedata.normalize("NFKD", title or "").casefold()
        if not unicodedata.combining(ch)
    )
    matches = [match for pattern in (_MONTH_FIRST, _DAY_FIRST)
               for match in pattern.finditer(normalized)]
    if len(matches) != 1 or not _SUFFIX.fullmatch(normalized[matches[0].end():]):
        return None
    match = matches[0]
    try:
        return date(int(match["year"]), _MONTHS[match["month"]],
                    int(re.match(r"\d+", match["day"]).group())).isoformat()
    except (ValueError, KeyError):
        return None
