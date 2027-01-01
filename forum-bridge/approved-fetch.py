"""Network access is disabled unless both ProBoards permissions are recorded.
No crawling, opening-message analysis or historical backfill. Never store raw HTML."""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import importlib.util
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit, urljoin
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError

HOST = "electriceye.freeforums.net"
ROOT = "https://" + HOST
FEED = ROOT + "/rss/public"
MAX_BODY = 2_000_000
UA = "ElectricEyeForumBridge/1.0 (+https://www.electriceyerock.com/p/contact-us.html)"
THREAD = re.compile(r"/thread/([1-9][0-9]{0,15})(?:/[a-z0-9-]+)?/?\Z", re.I)


def require_authorization():
    if os.environ.get("EE_FORUM_BRIDGE_MODE") != "live-rss-and-public-thread-metadata" or not os.environ.get("EE_FORUM_AUTHORIZATION_REFERENCE", "").strip():
        raise PermissionError("Disabled: record explicit ProBoards authorization for both RSS and public thread metadata.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url, accept):
    require_authorization()
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != HOST or u.query or u.fragment or (url != FEED and not THREAD.fullmatch(u.path)):
        raise ValueError("Unexpected endpoint")
    req = Request(url, headers={"Accept": accept, "User-Agent": UA})
    # No login, cookies, redirect, repeated retry, proxy fallback or bypass.
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Response too large")
        return raw


class ThreadMetadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.boards = set()
        self.has_message = False
        self.title = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        nav = a.get("id") == "navigation-tree" or "nav-tree" in classes
        self.stack.append((tag, nav))
        if "message" in classes:
            self.has_message = True
        if tag == "a" and any(n for _, n in self.stack):
            u = urlsplit(urljoin(ROOT, a.get("href") or ""))
            m = re.match(r"/board/([1-9][0-9]*)(?:/|$)", u.path)
            if u.hostname == HOST and m:
                self.boards.add(int(m[1]))
        if tag in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}:
            self.stack.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == "title":
            self.title.append(data)


def verify_html(raw, expected):
    parser = ThreadMetadata()
    parser.feed(raw.decode("utf-8", errors="replace"))
    title = "".join(parser.title).strip()
    if not title.endswith(" | Electric Eye"):
        return None
    title = title[:-len(" | Electric Eye")].strip()
    # Do not infer identity or board from text in replies, advertisements or links in messages.
    if title != expected["title"] or not parser.has_message or len(parser.boards) != 1:
        return None
    board = next(iter(parser.boards))
    return board if board in {4, 11} else None


def parse_feed(raw):
    spec = importlib.util.spec_from_file_location("ee_rss", Path(__file__).with_name("preview-rss.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = module.parse_rss(raw)
    if len(rows) > 100:
        raise ValueError("Unexpected feed size")
    return rows


def verify_queue(queue):
    require_authorization()
    if not isinstance(queue, list) or len(queue) > 4:
        raise ValueError("Verification limit exceeded")
    results = []
    for i, row in enumerate(queue):
        u = urlsplit(row["url"])
        m = THREAD.fullmatch(u.path)
        if u.scheme != "https" or u.netloc != HOST or not m or m[1] != row["threadId"] or u.query or u.fragment:
            raise ValueError("Invalid thread")
        # Respect a conservative minimum interval. Stop on 403/429 or any transient error.
        time.sleep(10)
        try:
            raw = get(row["url"], "text/html")
            board = verify_html(raw, row)
        except HTTPError as exc:
            if exc.code in {404, 410}:
                board = None
            else:
                raise
        if board is None:
            results.append({"threadId":row["threadId"],"status":"not-public-music"})
        else:
            results.append({"threadId":row["threadId"],"url":row["url"],"title":row["title"],
                            "status":"public-board-verified","boardId":board,
                            "verifiedAt":datetime.now(timezone.utc).isoformat()})
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["feed", "verify"])
    p.add_argument("output", type=Path)
    p.add_argument("--plan", type=Path)
    args = p.parse_args()
    require_authorization()
    if args.mode == "feed":
        result = parse_feed(get(FEED, "application/rss+xml, application/xml, text/xml"))
    else:
        if not args.plan:
            p.error("verify requires --plan")
        result = verify_queue(json.loads(args.plan.read_text())["queue"])
    args.output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
