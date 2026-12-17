#!/usr/bin/env python3
"""Run exactly one required Playwright E2E and fail on skips or missing collection."""
from __future__ import annotations

import importlib
import os
import sys
import unittest
from pathlib import Path

EXPECTED = (
    "tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::"
    "test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke"
)
MODULE = "test_owner_auth_playwright"
CLASS = "OwnerAuthBrowserE2E"
METHOD = "test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke"


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] != EXPECTED:
        print(f"Usage: {Path(sys.argv[0]).name} {EXPECTED}", file=sys.stderr)
        return 2
    if os.environ.get("GATEWAY_E2E") != "1":
        print("FAIL: GATEWAY_E2E=1 is required for the browser E2E", file=sys.stderr)
        return 2

    repo_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo_root))
    sys.path.insert(1, str(repo_root / "tests" / "security"))
    print(f"Running required browser E2E: {EXPECTED}", flush=True)
    try:
        module = importlib.import_module(MODULE)
        test_class = getattr(module, CLASS)
        test_method = getattr(test_class, METHOD)
        if not issubclass(test_class, unittest.TestCase) or not callable(test_method):
            raise TypeError("expected unittest TestCase and callable test method")
        suite = unittest.TestSuite([test_class(METHOD)])
    except Exception as exc:
        print(f"FAIL: browser test was not collected: {EXPECTED}: {exc}", file=sys.stderr)
        return 1

    collected = suite.countTestCases()
    if collected != 1:
        print(f"FAIL: expected exactly 1 collected test, got {collected}: {EXPECTED}", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.testsRun != 1:
        print(f"FAIL: expected 1 test execution, got {result.testsRun}: {EXPECTED}", file=sys.stderr)
        return 1
    if result.skipped:
        reasons = "; ".join(reason for _, reason in result.skipped)
        print(f"FAIL: browser E2E was skipped: {reasons}", file=sys.stderr)
        return 1
    if result.failures or result.errors:
        print(f"FAIL: browser E2E did not pass: {EXPECTED}", file=sys.stderr)
        return 1
    pass_line = f"PASS: {EXPECTED} (1 collected, 1 run, 0 skipped)"
    print(pass_line, flush=True)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # Surface the exact proof as a GitHub check annotation, which is retrievable via API.
        print(f"::notice title=Playwright browser E2E::{pass_line}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
