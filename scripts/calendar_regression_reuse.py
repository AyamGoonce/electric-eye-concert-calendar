"""Determine whether already-validated calendar code must be tested again.

A previous successful calendar publication proves its required regression gates
passed. For a single-file registry modification only, identical code may
reuse its parent's verdict; the workflow still validates all registry records,
runs focused manual tests, and performs the complete production build/gates.
All missing, malformed, or unavailable evidence fails closed to full testing.
"""
from __future__ import annotations

import json
import os
import re
import subprocess

BRANCH = "supersonic-scraper"
REGISTRY = "concert_calendar/manual_events.json"
SHA = re.compile(r"[0-9a-f]{40}\Z")


def gh_api(path):
    result = subprocess.run(
        ["gh", "api", path], check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
    )
    return json.loads(result.stdout)


def validated(repo, sha, api):
    for workflow, extra in (
        ("test-calendar-on-push.yml", "&event=push"),
        ("update-calendar.yml", ""),
    ):
        result = api(
            f"repos/{repo}/actions/workflows/{workflow}/runs"
            f"?head_sha={sha}&status=success&branch={BRANCH}&per_page=20{extra}"
        )
        for run in result["workflow_runs"]:
            if (run.get("head_sha") == sha and run.get("head_branch") == BRANCH
                    and run.get("status") == "completed" and run.get("conclusion") == "success"
                    and (workflow != "test-calendar-on-push.yml" or run.get("event") == "push")):
                return True
    return False


def registry_parent(repo, sha, api):
    result = api(f"repos/{repo}/commits/{sha}")
    parents, files = result["parents"], result["files"]
    if (result.get("sha") != sha or len(parents) != 1 or len(files) != 1
            or files[0].get("filename") != REGISTRY
            or files[0].get("status") != "modified"
            or files[0].get("previous_filename") is not None):
        return None
    parent = parents[0]["sha"]
    return parent if isinstance(parent, str) and SHA.fullmatch(parent) else None


def validation_mode(repo, sha, branch, api=gh_api):
    if branch != BRANCH or not isinstance(sha, str) or not SHA.fullmatch(sha):
        return "full"
    try:
        if validated(repo, sha, api):
            return "exact"
        parent = registry_parent(repo, sha, api)
        if parent and validated(repo, parent, api):
            return "registry-only"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        print(f"Regression evidence unavailable ({type(error).__name__}); running full tests.")
    return "full"


def main():
    mode = validation_mode(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"],
                           os.environ["GITHUB_REF_NAME"])
    print(f"Required regression validation: {mode}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"mode={mode}\n")


if __name__ == "__main__":
    main()
