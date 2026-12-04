#!/usr/bin/env python3
"""Validate the repository-local Buddy release governance contract (stdlib only)."""
import json
import os
import sys
from pathlib import Path

POLICY = Path(".buddy/release-policy.json")
REQUIRED = {
    "schema_version", "repository", "default_branch", "buddyeco_contract",
    "evidence", "permissions", "automation"
}

def fail(message: str) -> None:
    print(f"Buddy release contract: FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)

if not POLICY.is_file():
    fail(f"missing {POLICY}")
try:
    data = json.loads(POLICY.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    fail(f"policy is not valid JSON ({type(exc).__name__})")

missing = REQUIRED - data.keys()
if missing:
    fail("missing top-level keys: " + ", ".join(sorted(missing)))
expected_repo = os.environ.get("BUDDY_POLICY_REPOSITORY")
if not expected_repo or data["repository"] != expected_repo:
    fail("repository identity does not match workflow expectation")
if data["default_branch"] != "main":
    fail("default_branch must be main")

contract = data["buddyeco_contract"]
if contract.get("repository") != "KrugercoinHF/BuddyEco" or contract.get("version") != "1.2.0":
    fail("BuddyEco canonical contract reference is invalid")

evidence = data["evidence"]
if evidence.get("minimum_distinct_approvals") != 2:
    fail("release evidence must require two distinct approvals")
if evidence.get("maximum_age_hours") != 24:
    fail("release evidence freshness must be 24 hours")
if evidence.get("candidate_sha_required") is not True:
    fail("evidence must be bound to the exact candidate SHA")
checks = evidence.get("required_checks")
if not isinstance(checks, list) or "Buddy release contract" not in checks:
    fail("required_checks must include the Buddy release contract check")
if not all(isinstance(item, str) and item.strip() for item in checks):
    fail("required_checks must contain non-empty strings")

permissions = data["permissions"]
if permissions.get("github_token") != "read-only":
    fail("GitHub token permission model must remain read-only")
if permissions.get("contents") != "read":
    fail("contents permission must be read-only")

automation = data["automation"]
for key in ("auto_merge", "production_deploy", "approval_gateway_activation"):
    if automation.get(key) is not False:
        fail(f"{key} must remain disabled by this integration")

print(
    "Buddy release contract: PASS "
    f"| repository={data['repository']} "
    f"| policy={data['schema_version']} "
    f"| checks={len(checks)} "
    "| approvals=2 | freshness=24h"
)
