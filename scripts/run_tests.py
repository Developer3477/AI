#!/usr/bin/env python3
"""Cross-platform full test entrypoint; requires the explicit browser E2E to run."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
E2E_SUFFIX = (
    "OwnerAuthBrowserE2E.test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke"
)


def _cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _cases(item)
        else:
            yield item


def main() -> int:
    sys.path.insert(0, str(ROOT))
    os.environ["GATEWAY_E2E"] = "1"
    tests_dir = ROOT / "tests"
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(tests_dir), top_level_dir=str(tests_dir)
    )
    cases = list(_cases(suite))
    browser_cases = [case for case in cases if case.id().endswith(E2E_SUFFIX)]
    if len(browser_cases) != 1:
        print(
            f"FAIL: expected exactly one explicit browser E2E in suite; found {len(browser_cases)}",
            file=sys.stderr,
        )
        return 1

    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print(f"FAIL: full suite had {len(result.skipped)} skipped test(s)", file=sys.stderr)
        return 1
    if result.testsRun != len(cases):
        print(
            f"FAIL: expected {len(cases)} test executions; got {result.testsRun}",
            file=sys.stderr,
        )
        return 1
    if not result.wasSuccessful() or result.unexpectedSuccesses:
        print(
            f"FAIL: full suite ({result.testsRun} run, {len(result.failures)} failures, "
            f"{len(result.errors)} errors, {len(result.unexpectedSuccesses)} unexpected successes, "
            "0 skipped)",
            file=sys.stderr,
        )
        return 1
    print(f"PASS: full suite ({result.testsRun} run, 0 failures, 0 errors, 0 skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
