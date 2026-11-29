#!/usr/bin/env python3
"""Fail if any tracked file contains personal data.

Checks every file `git ls-files` reports (or the paths given as arguments) for:
  1. any @gmail.com address;
  2. any line of the untracked pii_denylist.txt (case-insensitive, whole word), if present;
  3. any non-empty line of the untracked profile.local.md (verbatim), if present.

Runs as a pre-commit hook (.githooks/pre-commit) and in CI. Matches are reported by
file and line number only, so the check itself never prints the sensitive text.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com", re.IGNORECASE)
MIN_PROFILE_LINE_CHARS = 4


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_denylist_patterns(terms: list[str]) -> list[re.Pattern[str]]:
    return [re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.IGNORECASE) for t in terms]


def scan_text(
    path: str,
    text: str,
    denylist: list[re.Pattern[str]],
    profile_lines: list[str],
) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if GMAIL_RE.search(line):
            findings.append(Finding(path, lineno, "gmail-address"))
        if any(p.search(line) for p in denylist):
            findings.append(Finding(path, lineno, "denylist"))
        if any(pl in line for pl in profile_lines):
            findings.append(Finding(path, lineno, "profile-line"))
    return findings


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    return [p for p in out.split("\0") if p]


def scan_paths(
    root: Path, paths: list[str], denylist_file: Path, profile_file: Path
) -> list[Finding]:
    denylist = build_denylist_patterns(read_lines(denylist_file))
    profile_lines = [
        line for line in read_lines(profile_file) if len(line) >= MIN_PROFILE_LINE_CHARS
    ]
    findings: list[Finding] = []
    for rel in paths:
        file = root / rel
        if not file.is_file():
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary
        findings.extend(scan_text(rel, text, denylist, profile_lines))
    return findings


def main(argv: list[str]) -> int:
    paths = argv or tracked_files(ROOT)
    findings = scan_paths(ROOT, paths, ROOT / "pii_denylist.txt", ROOT / "profile.local.md")
    if findings:
        for f in findings:
            print(f"PII: {f.path}:{f.line} [{f.rule}]", file=sys.stderr)
        print(f"check_no_pii: {len(findings)} finding(s). Commit blocked.", file=sys.stderr)
        return 1
    print(f"check_no_pii: {len(paths)} file(s) clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
