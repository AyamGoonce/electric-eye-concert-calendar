"""Conservative support billing from an official event's own text blocks.

Keep artist names intact (including ampersands and commas). Do not infer a
support role from a neutral multi-artist title or from unrelated mentions.
"""
import re
import unicodedata


LABEL = r"(?:premi[èe]res?\s+parties?|1(?:ère|ere|re|er|e)\s+partie|support(?: acts?)?|opening acts?|special guests?|invit[ée]s? sp[ée]ci(?:al|aux|ale|ales))"
LABEL_RE = re.compile(r"^\s*(?:en\s+)?" + LABEL + r"\s*[:：–—-]\s*(.+?)\s*$", re.I)
WITH_RE = re.compile(r"\b(?:avec|with)\s+((?:(?!\b(?:avec|with)\b)[^.!?;]){1,100}?)\s+en premi[èe]re partie\b", re.I)
HISTORICAL_RE = re.compile(r"\b(?:a jou[ée]|ont jou[ée]|a tourn[ée]|ont tourn[ée]|auparavant|previously|a partag[ée]|ont partag[ée]|avait|avaient)\b", re.I)
# French promoter copy sometimes introduces the guest using an editorial
# descriptor. Require the explicit special-guest role, an appositive, and a
# relative-clause boundary; never extract arbitrary capitalised prose.
GUEST_RE = re.compile(
    r"(?i:\brejoints? par des invit[ée]s d[’']exception)\s*,\s+"
    r"(?i:(?:les poids lourds|le groupe|le duo|le trio|le quatuor)\s+[a-zà-öø-ÿ-]+)\s+"
    r"([A-ZÀ-ÖØ-Þ][^,.!?;]{0,80}?)\s*,\s+(?i:qui\b)"
)
PLACEHOLDER_RE = re.compile(
    r"\b(?:tba|tbc|à annoncer|a annoncer|à venir|to be announced|"
    r"non annonc[ée]|surprise|plus d.infos|information|billetterie|"
    r"annul[ée]|cancelled|announced soon|guest[s]? to be|"
    r"selon les dates|depending on the date|dates? uniquement|seulement|uniquement)\b", re.I
)


def _clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def _key(value):
    return "".join(
        c for c in unicodedata.normalize("NFKD", _clean(value).casefold())
        if not unicodedata.combining(c)
    )


def extract_support_from_blocks(blocks, headliner):
    """Return unique named acts, preserving explicit order and spelling."""
    result = []
    seen = {_key(headliner)}
    for block in blocks:
        text = _clean(block)
        match = LABEL_RE.match(text)
        if match:
            candidates = re.split(r"\s+\+\s+|\s*;\s*", match.group(1))
        else:
            match = GUEST_RE.search(text)
            if not match:
                match = WITH_RE.search(text)
                if match and HISTORICAL_RE.search(text[max(0, text.rfind('.', 0, match.start()) + 1):match.start()]):
                    match = None
            if not match:
                continue
            candidates = re.split(r"\s+\+\s+", match.group(1))
        for candidate in candidates:
            name = _clean(candidate).strip(" .:;")
            key = _key(name)
            if (
                not key or key in seen or len(name) > 85
                or len(name.split()) > 10 or PLACEHOLDER_RE.search(name)
                or re.search(r"[!?|]|https?://|\b20\d{2}\b", name)
                or not any(c.isalpha() for c in name)
            ):
                continue
            seen.add(key)
            result.append(name)
    return result


def support_from_soup(soup, headliner):
    """Consume only bounded textual blocks, not flattened whole-page prose."""
    blocks = [
        node.get_text(" ", strip=True)
        for node in soup.select("p, li, h2, h3, h4, dt, dd")
        if not node.select_one("p, li, h2, h3, h4, dt, dd")
        and not node.find_parent(["nav", "footer", "header", "aside"])
    ]
    return extract_support_from_blocks(blocks, headliner)
