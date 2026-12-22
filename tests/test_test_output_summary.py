from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from scripts.run_tests import _emit_windows_annotations


ROOT = Path(__file__).resolve().parents[1]
SUMMARIZER = ROOT / "scripts" / "summarize_test_output.py"


class TestOutputSummaryTests(unittest.TestCase):
    def run_summary(self, text: str) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "windows-unittest-output.log"
            summary = Path(temp) / "summary.md"
            log.write_text(text, encoding="utf-8")
            env = os.environ.copy()
            env["GITHUB_STEP_SUMMARY"] = str(summary)
            result = subprocess.run(
                [sys.executable, str(SUMMARIZER), str(log)],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout, summary.read_text(encoding="utf-8")

    def test_failure_annotation_contains_name_summary_and_traceback_excerpt(self):
        text = """test_bad_path (tests.test_storage.StorageTests) ... ERROR

ERROR: test_bad_path (tests.test_storage.StorageTests)
----------------------------------------------------------------------
Traceback (most recent call last):
  File \"C:\\repo\\tests\\test_storage.py\", line 10, in test_bad_path
    raise OSError(\"path unavailable\")
OSError: path unavailable

----------------------------------------------------------------------
Ran 1 test in 0.01s

FAILED (errors=1)
"""
        output, summary = self.run_summary(text)
        self.assertIn("::error title=Windows failing tests::", output)
        self.assertIn("test_bad_path", output)
        self.assertIn("FAILED (errors=1)", output)
        self.assertIn("OSError: path unavailable", output)
        self.assertIn("First five distinct traceback excerpts", summary)

    def test_duplicate_tracebacks_are_collapsed_and_common_secret_labels_redacted(self):
        trace = """Traceback (most recent call last):
  File \"test.py\", line 1, in test
    raise RuntimeError(\"password=do-not-print-this\")
RuntimeError: password=do-not-print-this
"""
        output, _ = self.run_summary(trace + "\n" + trace)
        self.assertEqual(output.count("::error title=Windows traceback "), 1)
        self.assertIn("password=[REDACTED]", output)
        self.assertNotIn("do-not-print-this", output)

    def test_gateway_master_key_assignment_is_redacted(self):
        trace = """Traceback (most recent call last):
  File \"test.py\", line 1, in test
    raise RuntimeError(\"GATEWAY_MASTER_KEY=never-print-key-material\")
RuntimeError: GATEWAY_MASTER_KEY=never-print-key-material
"""
        output, _ = self.run_summary(trace)
        self.assertIn("GATEWAY_MASTER_KEY=[REDACTED]", output)
        self.assertNotIn("never-print-key-material", output)

    def test_windows_entrypoint_combines_exact_command_and_full_run_logs(self):
        with tempfile.TemporaryDirectory() as temp:
            first_log = Path(temp) / "windows-unittest-output.log"
            first_log.write_text(
                """test_first (tests.sample.Case) ... ERROR
ERROR: test_first (tests.sample.Case)
Traceback (most recent call last):
  File "first.py", line 1, in test_first
RuntimeError: first failure
Ran 1 test in 0.1s
FAILED (errors=1)
""",
                encoding="utf-8",
            )
            output = StringIO()
            with redirect_stdout(output):
                _emit_windows_annotations(
                    first_log,
                    """test_second (tests.sample.Case) ... FAIL
Ran 1 test in 0.1s
FAILED (failures=1)
""",
                    None,
                )
        annotations = output.getvalue()
        self.assertIn("test_first", annotations)
        self.assertIn("test_second", annotations)
        self.assertIn("first failure", annotations)
        self.assertIn("FAILED (failures=1)", annotations)

    def test_successful_suite_emits_summary_notice(self):
        output, _ = self.run_summary("Ran 12 tests in 1.0s\n\nOK\n")
        self.assertIn("::notice title=Windows test output summary::", output)
        self.assertIn("Ran 12 tests in 1.0s", output)

    def test_skip_is_a_failure_for_no_skip_policy(self):
        output, _ = self.run_summary(
            "test_browser (tests.browser.Tests) ... skipped 'browser disabled'\n"
            "Ran 1 test in 0.0s\n\nOK (skipped=1)\n"
        )
        self.assertIn("::error title=Windows failing tests::", output)
        self.assertIn("test_browser", output)
        self.assertIn("skipped=1", output)

    def test_only_first_five_distinct_tracebacks_are_annotated(self):
        traces = []
        for index in range(7):
            traces.append(
                f"Traceback (most recent call last):\n"
                f"  File \"test_{index}.py\", line 1, in test\n"
                f"RuntimeError: failure {index}\n"
            )
        output, _ = self.run_summary("\n".join(traces))
        self.assertEqual(output.count("::error title=Windows traceback "), 5)
        self.assertIn("RuntimeError: failure 4", output)
        self.assertNotIn("RuntimeError: failure 5", output)

    def test_failed_summary_without_traceback_still_emits_error_annotation(self):
        output, _ = self.run_summary("Ran 2 tests in 0.1s\n\nFAILED (unexpected successes=1)\n")
        self.assertIn("::error title=Windows unittest summaries::", output)
        self.assertIn("FAILED (unexpected successes=1)", output)

    def test_missing_final_summary_is_not_reported_as_success(self):
        output, _ = self.run_summary("test_stalled (tests.example.Tests) ... ok\n")
        self.assertIn("::error title=Windows unittest summaries::", output)
        self.assertIn("No final unittest summary line found.", output)


if __name__ == "__main__":
    unittest.main()
