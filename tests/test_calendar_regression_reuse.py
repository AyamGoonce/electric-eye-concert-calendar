import unittest
from unittest.mock import Mock
from scripts.calendar_regression_reuse import validation_mode, REGISTRY, BRANCH

REPO = "example/calendar"
HEAD = "1" * 40
PARENT = "2" * 40


def run(sha, **overrides):
    return {"head_sha": sha, "head_branch": BRANCH, "status": "completed",
            "conclusion": "success", "event": "push", **overrides}


def api_for(*, push=(), published=(), files=None, parents=None):
    if files is None:
        files = [{"filename": REGISTRY, "status": "modified"}]
    if parents is None:
        parents = [{"sha": PARENT}]
    def api(path):
        if "/commits/" in path:
            return {"sha": HEAD, "parents": parents, "files": files}
        sha = path.split("head_sha=")[1].split("&")[0]
        rows = push if "/test-calendar-on-push.yml/" in path else published
        return {"workflow_runs": [r for r in rows if r["head_sha"] == sha]}
    return api


class RegressionReuseTests(unittest.TestCase):
    def mode(self, api, branch=BRANCH):
        return validation_mode(REPO, HEAD, branch, api)

    def test_exact_push_and_production_success(self):
        self.assertEqual(self.mode(api_for(push=[run(HEAD)])), "exact")
        self.assertEqual(self.mode(api_for(published=[run(HEAD, event="schedule")])), "exact")

    def test_registry_only_requires_validated_parent(self):
        self.assertEqual(self.mode(api_for(push=[run(PARENT)])), "registry-only")
        self.assertEqual(self.mode(api_for(published=[run(PARENT, event="workflow_dispatch")])), "registry-only")
        self.assertEqual(self.mode(api_for()), "full")

    def test_code_changes_or_merge_require_full_tests(self):
        parent_success = [run(PARENT)]
        for files in [
            [{"filename": "concert_calendar/automation.py", "status": "modified"}],
            [{"filename": REGISTRY, "status": "modified"}, {"filename": "code.py", "status": "modified"}],
            [{"filename": REGISTRY, "status": "added"}],
            [{"filename": REGISTRY, "status": "renamed", "previous_filename": "old.json"}],
        ]:
            self.assertEqual(self.mode(api_for(push=parent_success, files=files)), "full")
        self.assertEqual(self.mode(api_for(push=parent_success,
            parents=[{"sha": PARENT},{"sha":"3"*40}])), "full")

    def test_invalid_prior_verdict_requires_full_tests(self):
        self.assertEqual(self.mode(api_for(push=[run(HEAD, conclusion="failure")])), "full")
        self.assertEqual(self.mode(api_for(published=[run(HEAD, status="in_progress")])), "full")
        self.assertEqual(self.mode(api_for(push=[run(HEAD, event="pull_request")])), "full")
        self.assertEqual(self.mode(api_for(published=[run(HEAD, head_branch="other")])), "full")
        self.assertEqual(self.mode(api_for(push=[run(HEAD)]), branch="other"), "full")

    def test_api_errors_or_malformed_evidence_require_full_tests(self):
        self.assertEqual(self.mode(Mock(side_effect=OSError("unavailable"))), "full")
        self.assertEqual(self.mode(Mock(return_value={})), "full")


if __name__ == "__main__":
    unittest.main()
