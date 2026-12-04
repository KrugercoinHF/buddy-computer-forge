#!/usr/bin/env python3
"""Resolve live, read-only GitHub release evidence for this repository."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

API = "https://api.github.com"


class EvidenceError(RuntimeError):
    pass


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def api_get(path: str, token: str):
    request = Request(
        API + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Buddy-ReadOnly-Release-Evidence",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise EvidenceError(f"GitHub API request failed ({type(exc).__name__})") from exc


def pages(path: str, token: str):
    collected = []
    for page in range(1, 11):
        separator = "&" if "?" in path else "?"
        result = api_get(f"{path}{separator}per_page=100&page={page}", token)
        if not isinstance(result, list):
            raise EvidenceError("GitHub returned malformed paginated evidence")
        collected.extend(result)
        if len(result) < 100:
            return collected
    raise EvidenceError("GitHub evidence pagination exceeded the safety limit")


def run_id_from_check(check: dict) -> str | None:
    url = str(check.get("details_url") or check.get("html_url") or "")
    match = re.search(r"/actions/runs/(\d+)(?:/job/\d+)?(?:[/?#]|$)", url)
    return match.group(1) if match else None


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    expected_repository = os.environ.get("BUDDY_POLICY_REPOSITORY", "").strip()
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    candidate = os.environ.get("BUDDY_CANDIDATE_SHA", "").strip().lower()
    pr_number = os.environ.get("BUDDY_PULL_REQUEST_NUMBER", "").strip()
    if not repository or repository != expected_repository:
        raise EvidenceError("workflow repository does not match the repository-specific policy")
    if not token:
        raise EvidenceError("read-only GITHUB_TOKEN is unavailable")
    if not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise EvidenceError("candidate SHA must be a full 40-character commit SHA")
    if not pr_number.isdigit() or int(pr_number) < 1:
        raise EvidenceError("pull request number must be a positive integer")

    with open(".buddy/release-policy.json", encoding="utf-8") as handle:
        policy = json.load(handle)
    evidence = policy.get("evidence", {})
    required_checks = evidence.get("required_checks")
    check_apps = evidence.get("check_apps")
    check_groups = evidence.get("check_groups")
    freshness_hours = evidence.get("maximum_age_hours", 24)
    minimum_approvals = evidence.get("minimum_distinct_approvals", 2)
    if not isinstance(required_checks, list) or not required_checks:
        raise EvidenceError("policy has no required CI checks")
    if not isinstance(check_apps, dict) or set(check_apps) != set(required_checks):
        raise EvidenceError("policy check-app mapping does not match required checks")
    if not isinstance(check_groups, list) or not check_groups:
        raise EvidenceError("policy has no trusted check groups")
    grouped = [name for group in check_groups for name in group]
    if sorted(grouped) != sorted(required_checks) or len(grouped) != len(set(grouped)):
        raise EvidenceError("policy check groups must cover every required check exactly once")

    repo_path = quote(repository, safe="/")
    pr = api_get(f"/repos/{repo_path}/pulls/{int(pr_number)}", token)
    author = str((pr.get("user") or {}).get("login") or "").lower()
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    if (
        pr.get("state") != "open"
        or str(head.get("sha", "")).lower() != candidate
        or (base.get("repo") or {}).get("full_name") != repository
        or (head.get("repo") or {}).get("full_name") != repository
        or pr.get("number") != int(pr_number)
        or not author
    ):
        raise EvidenceError("PR must be open, same-repository, and bound to the exact candidate SHA")

    check_payload = api_get(f"/repos/{repo_path}/commits/{candidate}/check-runs?per_page=100", token)
    check_runs = check_payload.get("check_runs") if isinstance(check_payload, dict) else None
    if not isinstance(check_runs, list):
        raise EvidenceError("GitHub returned malformed check-run evidence")
    if int(check_payload.get("total_count", len(check_runs))) > len(check_runs):
        raise EvidenceError("check-run pagination is incomplete")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=int(freshness_hours))
    check_results = []
    for group in check_groups:
        expected = set(group)
        candidates = [
            item for item in check_runs
            if isinstance(item, dict)
            and str(item.get("head_sha", "")).lower() == candidate
            and item.get("name") in expected
            and (item.get("app") or {}).get("slug") == check_apps.get(item.get("name"))
        ]
        group_runs = {}
        for item in candidates:
            rid = run_id_from_check(item) or f"single:{item.get('id')}"
            group_runs.setdefault(rid, {}).setdefault(item.get("name"), []).append(item)

        complete_groups = []
        for rid, names in group_runs.items():
            if set(names) != expected:
                continue
            selected = {}
            valid = True
            for name in expected:
                latest = sorted(names[name], key=lambda item: str(item.get("completed_at") or item.get("started_at") or ""), reverse=True)[0]
                completed = parse_time(latest.get("completed_at"))
                if latest.get("status") != "completed" or latest.get("conclusion") != "success":
                    valid = False
                if completed is None or not (cutoff <= completed <= now):
                    valid = False
                selected[name] = {
                    "name": name,
                    "status": latest.get("conclusion") or latest.get("status"),
                    "check_run_id": str(latest.get("id") or ""),
                    "commit_sha": str(latest.get("head_sha") or "").lower(),
                    "completed_at": latest.get("completed_at"),
                    "app": (latest.get("app") or {}).get("slug"),
                    "url": latest.get("html_url") or latest.get("details_url") or "",
                }
            complete_groups.append((valid, selected))
        passing = [record for valid, record in complete_groups if valid]
        if not passing:
            check_results.append({"group": sorted(expected), "status": "missing_failed_or_stale"})
        else:
            check_results.extend(passing[0][name] for name in sorted(expected))

    review_payload = pages(f"/repos/{repo_path}/pulls/{int(pr_number)}/reviews", token)
    latest_by_reviewer = {}
    for review in review_payload:
        if not isinstance(review, dict) or not review.get("submitted_at"):
            continue
        user = review.get("user") or {}
        login = str(user.get("login") or "").lower()
        if not login or login == author or user.get("type") == "Bot" or login.endswith("[bot]"):
            continue
        previous = latest_by_reviewer.get(login)
        if previous is None or str(review["submitted_at"]) > str(previous["submitted_at"]):
            latest_by_reviewer[login] = review

    approvals = []
    for login, review in sorted(latest_by_reviewer.items()):
        submitted = parse_time(review.get("submitted_at"))
        if (
            review.get("state") == "APPROVED"
            and str(review.get("commit_id") or "").lower() == candidate
            and submitted is not None
            and cutoff <= submitted <= now
        ):
            approvals.append({
                "reviewer": login,
                "review_id": str(review.get("id") or ""),
                "commit_sha": str(review.get("commit_id") or "").lower(),
                "submitted_at": review.get("submitted_at"),
                "url": review.get("html_url") or "",
            })

    check_names_passed = {item.get("name") for item in check_results if item.get("status") == "success"}
    checks_complete = check_names_passed == set(required_checks) and len(check_results) == len(required_checks)
    reviews_complete = len({item["reviewer"] for item in approvals}) >= int(minimum_approvals)
    report = {
        "schema_version": "1.0",
        "repository": repository,
        "pull_request": int(pr_number),
        "candidate_sha": candidate,
        "policy_version": policy.get("schema_version"),
        "resolved_at": now.isoformat(),
        "maximum_age_hours": int(freshness_hours),
        "required_checks": check_results,
        "approved_reviews": approvals,
        "distinct_approval_count": len({item["reviewer"] for item in approvals}),
        "checks_complete": checks_complete,
        "reviews_complete": reviews_complete,
        "evidence_complete": checks_complete and reviews_complete,
        "verdict": "REVIEW_READY" if checks_complete and reviews_complete else "HOLD",
        "authority": "advisory_only; no merge, deployment, or production authorization",
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["evidence_complete"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (EvidenceError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"Buddy evidence resolution: NOT_VERIFIED ({exc})", file=sys.stderr)
        raise SystemExit(2)
