#!/usr/bin/env python3
"""Emit compact GitHub check annotations from unittest output.

Designed for CI failure diagnosis when the full log/artifact is unavailable.
Complete logs are preserved by the Windows workflow artifact upload.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path
from typing import Iterable

TRACEBACK_START = "Traceback (most recent call last):"
FAILURE_LINE = re.compile(r"^(?:ERROR|FAIL):\s+(.+?)\s*$")
VERBOSE_FAILURE = re.compile(r"^(\S+)(?:\s+\([^)]*\))?\s+\.\.\.\s+(?:ERROR|FAIL)(?:\s|$)")
VERBOSE_SKIP = re.compile(r"^(\S+)(?:\s+\([^)]*\))?\s+\.\.\.\s+skipped(?:\s+(.+))?$")
SUMMARY_LINE = re.compile(r"^(?:Ran \d+ tests?.*|FAILED(?:\s*\(.*\))?|OK(?:\s*\(.*\))?|(?:PASS|FAIL): full suite\b.*)$")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Unable to read {path.name}: {type(exc).__name__}: {exc}"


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
    """Keep traceback header, final frames, and exception; redact labeled secrets."""
    nonblank = [line.strip() for line in block if line.strip()]
    if len(nonblank) > 5:
        excerpt = " | ".join(nonblank[:2] + ["…"] + nonblank[-3:])
    else:
        excerpt = " | ".join(nonblank)
    excerpt = re.sub(
        r"(?i)([A-Z0-9_]*(?:API[_ -]?KEY|BEARER|TOKEN|PASSWORD|SECRET|RECOVERY[_ -]?CODE|MASTER[_ -]?KEY))\s*([:=])\s*[^\s,;]+",
        r"\1\2[REDACTED]", excerpt,
    )
    excerpt = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}", "Bearer [REDACTED]", excerpt)
    if len(excerpt) > limit:
        excerpt = excerpt[: limit - 16] + " …[truncated]"
    return excerpt


def summarize_entries(entries: list[tuple[str, str]]) -> tuple[list[str], list[str], list[str]]:
    failures: list[str] = []
    summaries: list[str] = []
    tracebacks: list[tuple[str, str, str]] = []
    seen_tb: set[str] = set()

    for label, text in entries:
        lines = text.replace("\r\n", "\n").splitlines()
        for line in lines:
            match = FAILURE_LINE.match(line)
            verbose = VERBOSE_FAILURE.match(line)
            skipped = VERBOSE_SKIP.match(line)
            if match:
                failures.append(f"{label}: {match.group(1)}")
            elif verbose:
                failures.append(f"{label}: {verbose.group(1)} ({line.rsplit('...', 1)[-1].strip()})")
            elif skipped:
                failures.append(f"{label}: {skipped.group(1)} skipped ({skipped.group(2) or 'reason not reported'})")
            if SUMMARY_LINE.match(line.strip()):
                summaries.append(f"{label}: {line.strip()}")

        for block in _tracebacks(lines):
            normalized = "\n".join(line.rstrip() for line in block).strip()
            digest = hashlib.sha256(normalized.encode("utf-8", errors="replace")).hexdigest()
            if digest in seen_tb:
                continue
            seen_tb.add(digest)
            tracebacks.append((label, digest[:12], _safe_excerpt(block)))

    failures = list(dict.fromkeys(failures))
    summaries = list(dict.fromkeys(summaries))
    traceback_lines = [f"{label} [{digest}]: {excerpt}" for label, digest, excerpt in tracebacks[:5]]
    return failures, summaries, traceback_lines


def _command_escape(message: str) -> str:
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def emit_annotations(entries: list[tuple[str, str]], summary_path: str | None = None) -> None:
    failures, summaries, tracebacks = summarize_entries(entries)
    has_failed_summary = any(
        line.startswith(("FAILED", "FAIL: full suite")) or line.startswith("OK (skipped")
        for _, text in entries
        for line in text.replace("\r\n", "\n").splitlines()
    )
    if not failures and not tracebacks and not has_failed_summary and summaries:
        message = " | ".join(summaries[-4:])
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

    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as stream:
            stream.write("## Windows unittest output summary\n\n")
            stream.write("### Failure entries\n")
            stream.write("\n".join(f"- `{item}`" for item in failures) or "- None parsed.\n")
            stream.write("\n### Final summaries\n")
            stream.write("\n".join(f"- {item}" for item in summaries) or "- No summary line found.\n")
            stream.write("\n### First five distinct traceback excerpts\n")
            stream.write("\n".join(f"- `{item}`" for item in tracebacks) or "- None parsed.\n")
            stream.write("\n")


def main(argv: list[str]) -> int:
    paths = [Path(arg) for arg in argv[1:]]
    if not paths:
        print("Usage: summarize_test_output.py <log> [<log> ...]", file=sys.stderr)
        return 2
    entries = [(path.name, read_text(path)) for path in paths]
    emit_annotations(entries, os.environ.get("GITHUB_STEP_SUMMARY"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
