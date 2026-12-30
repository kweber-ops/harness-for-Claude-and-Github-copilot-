#!/usr/bin/env python3
"""Refuse to let credentials into the repository. Run before a commit and in CI.

    python3 check_secrets.py            # files staged for commit (use as a pre-commit hook)
    python3 check_secrets.py --all      # every tracked file (use in CI)
    python3 check_secrets.py PATH ...   # the given files

It looks for the shapes of real keys (Anthropic, AWS, GitHub, generic private-key blocks), not for
the word "key", so it stays quiet on documentation. A hit prints the file, the line and the kind
of key, never the key itself, and the exit code is 1.

A line containing `secret-scan: allow` is skipped: use it for fake values in tests and fixtures.
Standard library only.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS = (
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9]{2,12}-[A-Za-z0-9_-]{20,}")),
    ("AWS access key ID", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("AWS secret access key", re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*['\"]?[A-Za-z0-9/+=]{40}\b")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |)PRIVATE KEY-----")),
    ("Azure/Foundry or generic API key assignment", re.compile(r"(?i)\b(api[_-]?key|foundry_api_key|bearer_token)\s*[=:]\s*['\"][A-Za-z0-9_\-]{32,}['\"]")),
)
ALLOW_MARK = "secret-scan: allow"
MAX_BYTES = 2_000_000


def tracked(staged_only: bool) -> list[Path]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged_only else ["git", "ls-files"]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return [Path(line) for line in out.splitlines() if line.strip()]


def scan(path: Path) -> list[tuple[int, str]]:
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            return []
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    hits = []
    for number, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARK in line:
            continue
        for kind, pattern in PATTERNS:
            if pattern.search(line):
                hits.append((number, kind))
    return hits


def main(argv: list[str]) -> int:
    if argv and argv[0] not in ("--all",):
        files = [Path(arg) for arg in argv]
    else:
        files = tracked(staged_only=not argv)
    found = 0
    for path in files:
        for number, kind in scan(path):
            found += 1
            print(f"{path}:{number}: looks like a {kind}")
    if found:
        print(f"\n{found} possible credential(s). Remove them, and revoke any real key that was written to disk.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
