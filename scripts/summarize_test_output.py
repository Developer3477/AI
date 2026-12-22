#!/usr/bin/env python3
"""Emit compact GitHub check annotations from unittest output logs.

Designed for CI failure diagnosis when the full log/artifact is not directly
available. The complete logs remain uploaded separately.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Iterable

TRACEBACK_START = "Traceback (most recent call last):"
FAILURE_LINE = re.compile(r"^(?:ERROR|FAIL):\s+(.+?)\s*$")
VERBOSE_FAILURE = re.compile(r"^(\S+)\s+\.\.\.\s+(?:ERROR|FAIL)(?:\s|$)")
SUMMARY_LINE = re.compile(r"^(?:Ran \d+ tests?.*|FAILED(?:\s*\(.*\))?|OK(?:\s*\(.*\))?|(?:PASS|FAIL): full suite\b.*)$")


def _read_log(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").splitlines()
    except OSError as exc:
        return [f"Unable to read {path.name}: {type(exc).__name__}: {exc}"]


def _tracebacks(lines: list[str]) -> Iterable[list[str]]:
    current: list[str] | None = None
    for line in lines:
        if line.startswith(TRACEBACK_START):
            if current:
                yield current
            current = [line]
        elif current is not None:
            if line.startswith(("=" * 10, "-" * 10)):
                yield current
                current = None
            else:
                current.append(line)
    if current:
        yield current


def _safe_excerpt(block: list[str], limit: int = 1100) -> str:
    """Keep the traceback header, final frames, and exception, with common secrets redacted."""
    nonblank = [line.strip() for line in block if line.strip()]
    if len(nonblank) > 5:
        excerpt = " | ".join(nonblank[:2] + ["…"] + nonblank[-3:])
    else:
        excerpt = " | ".join(nonblank)
    excerpt = re.sub(
        r"(?i)\b(api[_ -]?key|bearer|token|password|secret|recovery[_ -]?code|master[_ -]?key)\b\s*([:=])\s*[^\s,;]+",
        r"\1\2[REDACTED]", excerpt,
    )
    excerpt = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}", "Bearer [REDACTED]", excerpt)
    if len(excerpt) > limit:
        excerpt = excerpt[: limit - 16] + " …[truncated]"
    return excerpt


def summarize(paths: list[Path]) -> tuple[list[str], list[str], list[str]]:
    failures: list[str] = []
    summaries: list[str] = []
    tracebacks: list[tuple[str, str, str]] = []
    seen_tb: set[str] = set()

    for path in paths:
        lines = _read_log(path)
        label = path.name
        for line in lines:
            match = FAILURE_LINE.match(line)
            verbose = VERBOSE_FAILURE.match(line)
            if match:
                failures.append(f"{label}: {match.group(1)}")
            elif verbose:
                failures.append(f"{label}: {verbose.group(1)} ({line.rsplit('...', 1)[-1].strip()})")
            if SUMMARY_LINE.match(line.strip()):
                summaries.append(f"{label}: {line.strip()}")

        for block in _tracebacks(lines):
            normalized = "\n".join(line.rstrip() for line in block).strip()
            digest = hashlib.sha256(normalized.encode("utf-8", errors="replace")).hexdigest()
            if digest in seen_tb:
                continue
            seen_tb.add(digest)
            tracebacks.append((label, digest[:12], _safe_excerpt(block)))

    # Preserve first-seen order while suppressing duplicate test names/summaries.
    failures = list(dict.fromkeys(failures))
    summaries = list(dict.fromkeys(summaries))
    traceback_lines = [f"{label} [{digest}]: {excerpt}" for label, digest, excerpt in tracebacks[:5]]
    return failures, summaries, traceback_lines


def _command_escape(message: str) -> str:
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def main(argv: list[str]) -> int:
    paths = [Path(arg) for arg in argv[1:]]
    if not paths:
        print("Usage: summarize_test_output.py <log> [<log> ...]", file=sys.stderr)
        return 2

    failures, summaries, tracebacks = summarize(paths)
    has_failed_summary = any(
        line.startswith(("FAILED", "FAIL: full suite"))
        for path in paths
        for line in _read_log(path)
    )
    if not failures and not tracebacks and not has_failed_summary:
        # Keep a compact success/final-summary annotation as well; it confirms
        # that the summary step actually read the captured outputs.
        message = " | ".join(summaries[-4:]) or "No unittest failure or traceback markers found in captured logs."
        print(f"::notice title=Windows test output summary::{_command_escape(message)}")
    else:
        tests = " | ".join(failures[:15]) or "No unittest failure names parsed; inspect the annotated tracebacks."
        if len(failures) > 15:
            tests += f" | … {len(failures) - 15} additional failure entries"
        message = " | ".join(summaries[-6:]) or "No final unittest summary line found."
        print(f"::error title=Windows failing tests::{_command_escape(tests)}")
        print(f"::error title=Windows unittest summaries::{_command_escape(message)}")
        for index, traceback in enumerate(tracebacks, 1):
            print(f"::error title=Windows traceback {index}::{_command_escape(traceback)}")
        if not tracebacks:
            print("::error title=Windows traceback summary::No traceback blocks found in captured logs.")

    summary_path = Path(__import__("os").environ.get("GITHUB_STEP_SUMMARY", ""))
    if str(summary_path) not in ("", "."):
        with summary_path.open("a", encoding="utf-8") as stream:
            stream.write("## Windows unittest output summary\n\n")
            stream.write("### Failure entries\n")
            stream.write("\n".join(f"- `{item}`" for item in failures) or "- None parsed.\n")
            stream.write("\n### Final summaries\n")
            stream.write("\n".join(f"- {item}" for item in summaries) or "- No summary line found.\n")
            stream.write("\n### First five distinct traceback excerpts\n")
            stream.write("\n".join(f"- `{item}`" for item in tracebacks) or "- None parsed.\n")
            stream.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
