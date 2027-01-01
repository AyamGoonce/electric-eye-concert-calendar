"""Generate one locally installed ProBoards board footer, without external JS."""
from pathlib import Path
import argparse

BASE = Path(__file__).resolve().parent


def bundle():
    sources = [(BASE/name).read_text(encoding="utf-8") for name in ("bridge.js","proboards-bootstrap.js")]
    if any("</script" in source.lower() for source in sources):
        raise ValueError("Unsafe closing script tag")
    return ('<!-- Electric Eye Forum Bridge — remove this block to roll back -->\n'
            '<style>\n.ee-forum-artist-link { text-decoration: underline; text-underline-offset: 2px; }\n</style>\n'
            '<script>\n'+'\n'.join(sources)+'\n</script>\n'
            '<!-- End Electric Eye Forum Bridge -->\n')


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    args.output.write_text(bundle(),encoding="utf-8")
