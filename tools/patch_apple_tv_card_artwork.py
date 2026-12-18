#!/usr/bin/env python3
"""Patch the current Blogger template without replacing unrelated customization."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET


def patch_theme(source: str) -> str:
    edits = [
        (
            'if(badgeKey&&item.artworkUrl)image.src=item.artworkUrl;',
            'if(item.artworkUrl){image.src=item.artworkUrl;image.addEventListener("error",function(){image.hidden=true;card.classList.add("ee-apple-text-only");});}',
        ),
        (
            'badge.addEventListener("error",function(){badge.hidden=true;image.hidden=true;card.classList.add("ee-apple-text-only");});',
            'badge.addEventListener("error",function(){badge.hidden=true;});',
        ),
        (
            'card.appendChild(copy);\n        var badge=window.EEAppleBadges.create(badgeKey);',
            'if(!badgeKey&&group.category==="WATCH"&&card.href.indexOf("https://tv.apple.com/")===0)copy.appendChild(el("span","ee-apple-card\x5f\x5fmeta","View on Apple TV"));\n        card.appendChild(copy);\n        var badge=window.EEAppleBadges.create(badgeKey);',
        ),
    ]
    for before, after in edits:
        if source.count(before) != 1:
            raise ValueError(f"Expected exactly one occurrence of: {before}")
        source = source.replace(before, after, 1)
    ET.fromstring(source)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Fresh Blogger theme backup")
    parser.add_argument("output", type=Path, help="New patched XML file")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve() or args.output.exists():
        parser.error("Choose a new output file; no theme backup will be overwritten.")
    content = patch_theme(args.input.read_text(encoding="utf-8"))
    args.output.write_text(content, encoding="utf-8")
    print(f"Validated and saved {args.output}")


if __name__ == "__main__":
    main()
