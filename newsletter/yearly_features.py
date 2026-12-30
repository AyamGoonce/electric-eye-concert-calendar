"""Annual-only editorial features based on explicit Blogger labels."""
import re
from functools import lru_cache

from concert_calendar.content_index import (
    GENRE_TAXONOMY,
    normalize_content_identity,
)


def is_album_of_year(title, labels, year):
    """Recognize the annual awards series, not unrelated Best of posts."""
    return ("best of" in {normalize_content_identity(label) for label in labels}
            and bool(re.search(r"\bAlbum of " + re.escape(str(year)) + r"\s*:", title, re.I)))


@lru_cache(maxsize=1)
def _browse_label_map():
    """Map exact taxonomy names/aliases to their editorial browse families.

    Use the same taxonomy data as the site index, including its hybrid-family
    overlaps. Do not infer genres from artist names or free text.
    """
    taxonomy = GENRE_TAXONOMY
    records = {record["name"]: record for record in taxonomy["genres"]}
    groups = taxonomy["browse_groups"]
    overlaps = taxonomy.get("browse_overlaps", {})
    ignored = {
        normalize_content_identity(term)
        for key in ("review_terms", "ignored_terms")
        for term in taxonomy.get(key, [])
    }
    lookup = {}
    for name, record in records.items():
        chain = {name}
        parent = record.get("parent")
        while parent:
            if parent in chain or parent not in records:
                raise ValueError(f"Invalid annual genre taxonomy parent: {parent}")
            chain.add(parent)
            parent = records[parent].get("parent")
        families = {group for group, roots in groups.items()
                    if chain.intersection(set(roots) | set(overlaps.get(group, [])))}
        for alias in [name, *(record.get("aliases") or [])]:
            normalized = normalize_content_identity(alias)
            if normalized and normalized not in ignored:
                lookup.setdefault(normalized, set()).update(families)
    return lookup


def article_browse_genres(title, labels):
    """Return all explicitly evidenced browse families for one article."""
    lookup = _browse_label_map()
    # Exact headliner-label homonyms (e.g. Jungle) are not genre evidence.
    headliner = normalize_content_identity(title.split(" @ ", 1)[0]) if " @ " in title else ""
    groups = set()
    for label in labels:
        key = normalize_content_identity(label)
        if key and key != headliner:
            groups.update(lookup.get(key, ()))
    return sorted(groups, key=str.casefold)
