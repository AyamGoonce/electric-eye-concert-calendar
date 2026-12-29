"""Protect calendar publication without blocking independent Apple publishers.

Only exact files owned by the Apple exporters and dashboard may advance the
publication baseline. All other changes (including the calendar's shared
content index, pointers, routes and state) remain fail-closed. Pushes are
ordinary fast-forward pushes; a race is retried only for disjoint changes.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import time
from pathlib import Path


APPLE_FILES = {
    # The independent Apple dashboard workflow publishes these two files only.
    "proof/apple-progress.json",
    "proof/apple-progress.html",
    "proof/apple-payload-manifest.json",
    "proof/apple-recovery-queue.json",
    "proof/apple-cross-media-queue.json",
    "proof/apple-publication-status.csv",
    "proof/storefronts/manifest.json",
    "proof/storefronts/queue.json.gz",
}
APPLE_PAYLOAD = re.compile(r"proof/apple-payload-[0-9]+\.js\Z")
STOREFRONT_PAYLOAD = re.compile(r"proof/storefronts/(?:us|gb|ca|de|au)/[0-9]+\.js\Z")


def is_independent_apple_path(path: str) -> bool:
    return path in APPLE_FILES or bool(APPLE_PAYLOAD.fullmatch(path) or STOREFRONT_PAYLOAD.fullmatch(path))


def git(repo, *args, check=True):
    return subprocess.run(
        ["git","-C",str(repo),*args], check=check, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def rev(repo, ref="HEAD"):
    return git(repo,"rev-parse","--verify",ref).stdout.decode().strip()


def changed_paths(repo, base, head):
    raw=git(repo,"diff","--name-only","--no-renames","-z",base,head,"--").stdout
    return [p.decode("utf-8","surrogateescape") for p in raw.split(b"\0") if p]


def assert_compatible(repo, base, head):
    base,head=rev(repo,base),rev(repo,head)
    if base==head:
        return
    if git(repo,"merge-base","--is-ancestor",base,head,check=False).returncode:
        raise RuntimeError("Pages history diverged from the calendar baseline.")
    paths=changed_paths(repo,base,head)
    conflicts=[p for p in paths if not is_independent_apple_path(p)]
    if conflicts:
        raise RuntimeError("Calendar publication baseline changed: "+", ".join(conflicts[:20]))
    print(f"Calendar baseline unchanged; accepted {len(paths)} independent Apple path changes.")


def refresh_workspace(repo, baseline):
    """Refresh the existing baseline checkout, accepting only Apple changes."""
    repo=Path(repo)
    if git(repo,"status","--porcelain").stdout.strip():
        raise RuntimeError("Publication workspace has uncommitted changes.")
    if rev(repo)!=rev(repo,baseline):
        raise RuntimeError("Publication workspace is not at the recorded baseline.")
    git(repo,"fetch","origin","refs/heads/gh-pages")
    remote_head=rev(repo,"FETCH_HEAD")
    assert_compatible(repo,baseline,remote_head)
    git(repo,"merge","--ff-only",remote_head)
    assert_compatible(repo,baseline,"HEAD")
    if git(repo,"status","--porcelain").stdout.strip():
        raise RuntimeError("Refreshed publication workspace has uncommitted changes.")


def guarded_push(repo, attempts=4, retry_delay=3):
    """Push one local calendar commit, rebasing only over Apple-only changes."""
    repo=Path(repo)
    if git(repo,"status","--porcelain").stdout.strip():
        raise RuntimeError("Publication workspace has uncommitted changes.")
    for attempt in range(attempts):
        head,parent=rev(repo),rev(repo,"HEAD^")
        if any(is_independent_apple_path(p) for p in changed_paths(repo,parent,head)):
            raise RuntimeError("Calendar commit attempted to modify Apple-owned publication files.")
        remote=git(repo,"fetch","origin","refs/heads/gh-pages",check=False)
        if remote.returncode:
            raise RuntimeError("Unable to refresh Pages head: "+remote.stderr.decode(errors="replace"))
        remote_head=rev(repo,"FETCH_HEAD")
        assert_compatible(repo,parent,remote_head)
        if remote_head!=parent:
            rebased=git(repo,"rebase","--onto",remote_head,parent,check=False)
            if rebased.returncode:
                git(repo,"rebase","--abort",check=False)
                raise RuntimeError("Disjoint publication rebase failed: "+rebased.stderr.decode(errors="replace"))
        pushed=git(repo,"push","origin","HEAD:refs/heads/gh-pages",check=False)
        if pushed.returncode==0:
            print("Published calendar commit "+rev(repo))
            return
        print("Pages push did not complete: "+pushed.stderr.decode(errors="replace").strip())
        # A connection may fail after the server accepted the push. Detect
        # exact ancestry before retrying instead of duplicating a publication.
        fetched=git(repo,"fetch","origin","refs/heads/gh-pages",check=False)
        if fetched.returncode==0 and git(repo,"merge-base","--is-ancestor",rev(repo),"FETCH_HEAD",check=False).returncode==0:
            assert_compatible(repo,rev(repo),"FETCH_HEAD")
            print("Calendar commit is already on Pages.")
            return
        if attempt+1<attempts:
            time.sleep(retry_delay)
    raise RuntimeError("Unable to publish calendar after bounded fast-forward retries.")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("check","refresh","push"))
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--baseline")
    args=parser.parse_args()
    if args.action in ("check","refresh"):
        if not args.baseline:
            parser.error("--baseline is required for "+args.action)
        if args.action=="refresh":
            refresh_workspace(args.repo,args.baseline)
        else:
            assert_compatible(args.repo,args.baseline,"HEAD")
    else:
        guarded_push(args.repo)


if __name__=="__main__":
    main()
