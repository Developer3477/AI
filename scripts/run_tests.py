#!/usr/bin/env python3
"""Cross-platform full test entrypoint; requires the explicit browser E2E to run."""
from __future__ import annotations

import io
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


def _emit_windows_annotations(
    first_run_log: Path, run_output: str, summary_path: str | None
) -> None:
    from scripts.summarize_test_output import emit_annotations, read_text

    entries: list[tuple[str, str]] = []
    if first_run_log.is_file():
        entries.append((first_run_log.name, read_text(first_run_log)))
    entries.append(("windows-entrypoint-output.log", run_output))
    emit_annotations(entries, summary_path)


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
        message = (
            f"FAIL: expected exactly one explicit browser E2E in suite; found {len(browser_cases)}"
        )
        print(message, file=sys.stderr)
        if os.name == "nt" and os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
            _emit_windows_annotations(
                ROOT / "windows-unittest-output.log",
                message,
                os.environ.get("GITHUB_STEP_SUMMARY"),
            )
        return 1

    output_stream = io.StringIO()
    result = unittest.TextTestRunner(verbosity=2, stream=output_stream).run(suite)
    run_output = output_stream.getvalue()
    sys.stderr.write(run_output)
    sys.stderr.flush()

    if os.name == "nt" and os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
        _emit_windows_annotations(
            ROOT / "windows-unittest-output.log",
            run_output,
            os.environ.get("GITHUB_STEP_SUMMARY"),
        )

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
