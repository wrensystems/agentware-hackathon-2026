#!/usr/bin/env python3
"""Refuse to let credentials into the repository.

Usage:
    python scripts/secret_guard.py            # scan files git would commit (tracked + staged + untracked-not-ignored)
    python scripts/secret_guard.py --staged   # scan only staged content (used by the pre-commit hook)
    python scripts/secret_guard.py PATH ...   # scan specific files or directories (e.g. traces/)

Exit status 1 if anything credential-shaped is found. Stdlib only, so it runs before dependencies are installed.
The patterns are generic credential shapes; nothing here is specific to any test fixture.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("Anthropic-style key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("Keenable key", re.compile(r"\bkeen_[A-Za-z0-9]{16,}")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("Bearer credential", re.compile(r"(?i)authorization['\"]?\s*[:=]\s*['\"]?bearer\s+[A-Za-z0-9_\-\.]{24,}")),
    (
        "Assigned secret",
        re.compile(
            r"(?im)^\s*(?:export\s+)?[A-Z0-9_]*(?:API_KEY|SECRET|TOKEN|PASSWORD)[A-Z0-9_]*\s*=\s*['\"]?"
            r"(?!\$|<|your|xxx|changeme|example|placeholder|\{)[A-Za-z0-9_\-\./+]{16,}"
        ),
    ),
]

FORBIDDEN_NAMES = re.compile(r"(^|/)\.env(\.(?!example$)[^/]+)?$")
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".zip", ".mp4", ".ico", ".woff", ".woff2", ".pdf"}
# Hostile fixtures deliberately contain fake credential-shaped strings; they are data, reviewed, and fictional.
ALLOW_PREFIXES = ("tests/trap-pack/official/",)


def _git(*args: str) -> list[str]:
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout
    return [line for line in out.splitlines() if line.strip()]


def candidate_files(argv: list[str]) -> list[Path]:
    if "--staged" in argv:
        return [Path(p) for p in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR")]
    explicit = [a for a in argv if not a.startswith("--")]
    if explicit:
        files: list[Path] = []
        for item in explicit:
            p = Path(item)
            files.extend(q for q in p.rglob("*") if q.is_file()) if p.is_dir() else files.append(p)
        return files
    names = set(_git("ls-files")) | set(_git("ls-files", "--others", "--exclude-standard"))
    return [Path(n) for n in sorted(names)]


def scan(paths: list[Path]) -> list[str]:
    findings: list[str] = []
    for path in paths:
        posix = path.as_posix()
        if FORBIDDEN_NAMES.search(posix):
            findings.append(f"{posix}: environment file must never be committed")
            continue
        if path.suffix.lower() in SKIP_SUFFIXES or posix.startswith(ALLOW_PREFIXES) or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "secret-guard: allow" in line:
                continue
            for label, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append(f"{posix}:{lineno}: {label}")
    return findings


def main(argv: list[str]) -> int:
    findings = scan(candidate_files(argv))
    if findings:
        print("secret-guard: BLOCKED — credential-shaped content found:", file=sys.stderr)
        for f in findings:
            print(f"  {f}", file=sys.stderr)
        print("Remove it (or, for a reviewed false positive, append `secret-guard: allow` to the line).", file=sys.stderr)
        return 1
    print("secret-guard: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
