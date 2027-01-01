"""Convert a supplied public RSS XML file to minimal thread metadata, offline only."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def parse_rss(raw):
    if len(raw) > 2_000_000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Unsafe or oversized RSS input')
    root = ET.fromstring(raw)
    if root.tag != 'rss' or root.find('channel') is None:
        raise ValueError('Expected RSS 2.0 channel')
    return [{'title': item.findtext('title', ''), 'url': item.findtext('link', '')}
            for item in root.findall('channel/item')]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rss_file', type=Path)
    args = parser.parse_args()
    print(json.dumps(parse_rss(args.rss_file.read_bytes()), ensure_ascii=False))
