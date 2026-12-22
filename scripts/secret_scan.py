#!/usr/bin/env python3
"""Small CI guard for accidentally committed high-confidence credentials."""
from __future__ import annotations
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{24,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:password|passwd|client_secret|api[_-]?secret)\s*[:=]\s*[\"'](?!\$\{|<|test)[^\"']{16,}[\"']"),
]


def main() -> int:
    files = subprocess.run(["git", "ls-files", "-z"], check=True, stdout=subprocess.PIPE).stdout.split(b"\0")
    findings: list[str] = []
    for raw in files:
        if not raw:
            continue
        path = Path(raw.decode())
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if any(pattern.search(line) for pattern in PATTERNS):
                findings.append(f"{path}:{line_no}: possible committed credential")
    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1
    print("Secret scan passed (high-confidence credential patterns).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
