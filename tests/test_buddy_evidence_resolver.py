"""Offline regression tests for the read-only Buddy GitHub evidence resolver."""
from __future__ import annotations
import contextlib, importlib.util, io, json, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "resolve_buddy_release_evidence.py"
SPEC = importlib.util.spec_from_file_location("buddy_evidence_resolver", SCRIPT)
resolver = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(resolver)
SHA = "a" * 40
NOW = datetime.now(timezone.utc)

def check(name, age_hours=1, run_id=123):
    return {"id": run_id * 10 + len(name), "name": name, "head_sha": SHA,
            "status": "completed", "conclusion": "success",
            "completed_at": (NOW - timedelta(hours=age_hours)).isoformat(),
            "details_url": f"https://github.com/acme/app/actions/runs/{run_id}/job/99",
            "html_url": f"https://github.com/acme/app/runs/{run_id}",
            "app": {"slug": "github-actions"}}

def review(login, sha=SHA, state="APPROVED", age_hours=1):
    return {"id": len(login) * 100, "user": {"login": login, "type": "User"},
            "state": state, "commit_id": sha,
            "submitted_at": (NOW - timedelta(hours=age_hours)).isoformat(),
            "html_url": f"https://github.com/acme/app/pull/7#review-{len(login) * 100}"}

class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.temp.name)
        Path(".buddy").mkdir()
        policy = {"schema_version": "1.0.0", "evidence": {
            "required_checks": ["Build A", "Build B"],
            "check_apps": {"Build A": "github-actions", "Build B": "github-actions"},
            "check_groups": [["Build A", "Build B"]],
            "maximum_age_hours": 24, "minimum_distinct_approvals": 2}}
        Path(".buddy/release-policy.json").write_text(json.dumps(policy), encoding="utf-8")
        self.pr = {"number": 7, "state": "open", "user": {"login": "author"},
                   "head": {"sha": SHA, "repo": {"full_name": "acme/app"}},
                   "base": {"ref": "main", "repo": {"full_name": "acme/app"}}}
        self.checks = [check("Build A"), check("Build B")]
        self.reviews = [review("reviewer-one"), review("reviewer-two")]
        self.env = patch.dict(os.environ, {"GITHUB_REPOSITORY": "acme/app",
            "BUDDY_POLICY_REPOSITORY": "acme/app", "GITHUB_TOKEN": "test-token",
            "BUDDY_CANDIDATE_SHA": SHA, "BUDDY_PULL_REQUEST_NUMBER": "7"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.old_cwd)
        self.temp.cleanup()

    def run_resolver(self):
        def api_get(path, token):
            if path.endswith("/pulls/7"): return self.pr
            if "/check-runs?" in path: return {"total_count": len(self.checks), "check_runs": self.checks}
            raise AssertionError(f"Unexpected API path: {path}")
        output = io.StringIO()
        with patch.object(resolver, "api_get", side_effect=api_get), \
             patch.object(resolver, "pages", return_value=self.reviews), \
             contextlib.redirect_stdout(output):
            code = resolver.main()
        return code, json.loads(output.getvalue())

    def test_exact_sha_checks_and_two_distinct_approvals_pass(self):
        code, report = self.run_resolver()
        self.assertEqual(code, 0)
        self.assertEqual(report["verdict"], "REVIEW_READY")
        self.assertTrue(report["evidence_complete"])
        self.assertEqual(report["distinct_approval_count"], 2)

    def test_missing_required_check_fails_closed(self):
        self.checks = [check("Build A")]
        code, report = self.run_resolver()
        self.assertEqual(code, 1)
        self.assertEqual(report["verdict"], "HOLD")
        self.assertFalse(report["checks_complete"])

    def test_stale_check_fails_closed(self):
        self.checks = [check("Build A", age_hours=25), check("Build B")]
        code, report = self.run_resolver()
        self.assertEqual(code, 1)
        self.assertFalse(report["checks_complete"])

    def test_author_and_duplicate_reviewer_do_not_count_as_two(self):
        self.reviews = [review("author"), review("reviewer-one"),
                        review("reviewer-one", state="COMMENTED")]
        code, report = self.run_resolver()
        self.assertEqual(code, 1)
        self.assertFalse(report["reviews_complete"])

    def test_approval_for_old_sha_does_not_count(self):
        self.reviews = [review("reviewer-one", sha="b" * 40), review("reviewer-two")]
        code, report = self.run_resolver()
        self.assertEqual(code, 1)
        self.assertFalse(report["reviews_complete"])

    def test_wrong_candidate_sha_is_rejected(self):
        self.pr["head"]["sha"] = "c" * 40
        with patch.object(resolver, "api_get", return_value=self.pr):
            with self.assertRaises(resolver.EvidenceError):
                resolver.main()

if __name__ == "__main__":
    unittest.main()
