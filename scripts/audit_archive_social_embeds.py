"""Read-only inventory of social references in original Electric Eye articles.
References are NOT verified identity anchors. No social network requests or writes.
"""
import argparse
from collections import Counter, defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from artist_external_links import editorial_direct_articles, normalized, safe_url
from artist_archive_apple import direct_article
from audit_archive_apple_embeds import posts

VIDEO = re.compile(r"[A-Za-z0-9_-]{11}\Z")
IG_POST = re.compile(r"[A-Za-z0-9_-]{3,80}\Z")


def reference(raw, depth=0):
    """Return (platform, candidate kind, canonical URL); never infer ownership."""
    if not isinstance(raw, str) or len(raw) > 2000 or depth > 1:
        return None
    try:
        u = urlsplit(raw)
        if u.scheme != "https" or u.username or u.password or u.port:
            return None
        host = u.hostname or ""
        path = u.path.rstrip("/")
        bits = path.split("/")[1:]
        query = parse_qs(u.query)
    except ValueError:
        return None
    if host in {"www.facebook.com", "facebook.com", "m.facebook.com"}:
        if path in {"/plugins/post.php", "/plugins/video.php", "/plugins/page.php"}:
            values = query.get("href", [])
            return reference(values[0], depth+1) if len(values) == 1 else None
        if len(bits) >= 3 and bits[1] in {"posts", "videos", "reels"}:
            owner = "https://www.facebook.com/" + bits[0]
            if safe_url("facebook", owner):
                return ("facebook", "post_owner_hint", owner)
        if path in {"/permalink.php", "/story.php"} and len(query.get("id", [])) == 1:
            owner = "https://www.facebook.com/" + query["id"][0]
            if safe_url("facebook", owner):
                return ("facebook", "post_owner_hint", owner)
        if len(bits) == 1:
            link = "https://www.facebook.com" + path
            if safe_url("facebook", link):
                return ("facebook", "profile_reference", link)
        return None
    if host in {"www.instagram.com", "instagram.com"}:
        if len(bits) >= 2 and bits[0] in {"p", "reel", "tv"} and IG_POST.fullmatch(bits[1]):
            return ("instagram", "post_needs_owner", "https://www.instagram.com/" + "/".join(bits[:2]) + "/")
        link = "https://www.instagram.com" + path + "/"
        if safe_url("instagram", link):
            return ("instagram", "profile_reference", link)
        return None
    if host in {"www.youtube.com", "youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com", "youtu.be"}:
        video = None
        if host == "youtu.be" and len(bits) == 1:
            video = bits[0]
        elif path == "/watch" and len(query.get("v", [])) == 1:
            video = query["v"][0]
        elif len(bits) == 2 and bits[0] in {"embed", "shorts", "live"}:
            video = bits[1]
        if video and VIDEO.fullmatch(video):
            return ("youtube", "video_needs_channel", "https://www.youtube.com/watch?v=" + video)
        link = "https://www.youtube.com" + path
        if host in {"www.youtube.com", "youtube.com"} and safe_url("youtube", link):
            return ("youtube", "profile_reference", link)
    return None


class SocialParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = set()

    def handle_starttag(self, tag, attrs):
        if tag not in {"a", "iframe", "blockquote", "div"}:
            return
        attrs = dict(attrs)
        for key in ("href", "src", "data-href", "data-instgrm-permalink"):
            item = reference(attrs.get(key))
            if item:
                self.refs.add(item)


def extract(raw):
    parser = SocialParser()
    parser.feed(raw)
    parser.close()
    return sorted(parser.refs)


def audit(registry, authored, entries):
    by_pid = defaultdict(list)
    for slug, (name, articles) in authored.items():
        rec = registry.get(slug)
        if not rec or rec["name"] != name or rec.get("links"):
            continue
        for pid, article in articles.items():
            row = {"slug": slug, "name": name, "postId": pid,
                   "articleUrl": article["u"], "title": article["t"]}
            if direct_article(row, authored):
                by_pid[pid].append(row)
    rows = []
    stats = Counter()
    seen = set()
    for pid, entry in entries:
        stats["archive_entries"] += 1
        if pid not in by_pid:
            continue
        stats["matching_archive_articles"] += 1
        seen.add(pid)
        title = entry.get("title", {}).get("$t", "")
        from apple_index_recovery import catalogue_name_key
        labels = {catalogue_name_key(x.get("term", "")) for x in entry.get("category", [])}
        raw = (entry.get("content") or {}).get("$t", "")
        refs = extract(raw)
        for row in by_pid[pid]:
            if normalized(title) != normalized(row["title"]) or catalogue_name_key(row["name"]) not in labels:
                stats["stale_title_or_label"] += 1
                continue
            if refs:
                rows.append(dict(row, refs=[dict(platform=p, kind=k, url=u) for p,k,u in refs],
                                 candidateOnly=True))
    stats["unresolved_with_direct_articles"] = len({r["slug"] for v in by_pid.values() for r in v})
    stats["direct_articles_missing_from_feed"] = len(set(by_pid) - seen)
    stats["artists_with_social_references"] = len({r["slug"] for r in rows})
    stats["articles_with_social_references"] = len({r["postId"] for r in rows})
    for platform in ("facebook", "instagram", "youtube"):
        stats[platform + "_artists"] = len({r["slug"] for r in rows if any(v["platform"] == platform for v in r["refs"])})
    for row in rows:
        for v in row["refs"]:
            stats[v["platform"] + "_" + v["kind"]] += 1
    return rows, dict(stats)


def main():
    p = argparse.ArgumentParser()
    for arg in ("proof", "registry", "output"):
        p.add_argument("--" + arg, required=True, type=Path)
    args = p.parse_args()
    registry = json.loads(args.registry.read_text())["artists"]
    authored = editorial_direct_articles(args.proof)
    if not authored:
        raise ValueError("Missing authenticated editorial index")
    rows, stats = audit(registry, authored, posts())
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "social-candidates.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (args.output / "social-stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))
    print("Candidate references only; no account owner verified and no registry changed.")


if __name__ == "__main__":
    main()
