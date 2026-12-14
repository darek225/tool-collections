#!/usr/bin/env python3
"""SecretSweep: read-only scanner for secret-shaped strings.

Walks a folder tree, reads text files, and reports lines that match the
shape of a known kind of secret: cloud keys, tokens, private key blocks,
high-entropy assigned values, and .env files that git is not ignoring.
Only the file path, line number, rule name, and at most the first 4
characters of a match are ever printed. Full matched values are never
printed, logged, or written anywhere. Nothing in the scanned tree is
written, modified, or deleted. The tool only reads.

Findings are shapes to check, not verdicts. Pattern matching has false
positives, and a flagged line still needs a human to look at it.

Usage:
    python3 secret_sweep.py <path> [--top N]

Exit code 0 on a completed scan (findings are not a failure), nonzero
only on a usage error (missing path, bad flag).
"""

import argparse
import fnmatch
import math
import os
import re
import sys

MAX_BYTES = 2 * 1024 * 1024

AWS_RE = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
GITHUB_RE = re.compile(
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}\b")
SLACK_RE = re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")
ASSIGN_RE = re.compile(
    r"(?i)\b([A-Za-z0-9_.\-]*(?:key|secret|token|password|passwd)"
    r"[A-Za-z0-9_.\-]*)\s*[:=]\s*[\"']([^\"'\n]+)[\"']")

ENV_EXEMPT = {".env.example", ".env.sample", ".env.template"}
TOKEN_RULES = (
    ("aws-access-key", AWS_RE),
    ("github-token", GITHUB_RE),
    ("slack-token", SLACK_RE),
)


def entropy(text):
    """Shannon entropy of a string, in bits per character."""
    if not text:
        return 0.0
    counts = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(text))
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def load_gitignore(root):
    """Read the project root .gitignore into a list of (negated, pattern)."""
    patterns = []
    path = os.path.join(root, ".gitignore")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return patterns
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:].strip()
        if line:
            patterns.append((negated, line))
    return patterns


def pattern_matches(pattern, rel_posix, basename):
    """Reasonable gitignore match for one pattern against a relative path."""
    pat = pattern.lstrip("/")
    parts = rel_posix.split("/")
    if pat.endswith("/"):
        dirpat = pat[:-1]
        if "/" in dirpat:
            return (fnmatch.fnmatch(rel_posix, dirpat + "/*")
                    or fnmatch.fnmatch(rel_posix, dirpat))
        return any(fnmatch.fnmatch(part, dirpat) for part in parts[:-1]) \
            or any(fnmatch.fnmatch(part, dirpat) for part in parts)
    if "/" in pat:
        return fnmatch.fnmatch(rel_posix, pat) \
            or fnmatch.fnmatch(rel_posix, pat + "/*")
    if any(fnmatch.fnmatch(part, pat) for part in parts):
        return True
    return fnmatch.fnmatch(basename, pat)


def is_ignored(patterns, rel_posix, basename):
    """Last matching pattern wins, so negations can re-include a file."""
    ignored = False
    for negated, pattern in patterns:
        if pattern_matches(pattern, rel_posix, basename):
            ignored = not negated
    return ignored


def is_env_file(basename):
    if basename in ENV_EXEMPT:
        return False
    return basename == ".env" or basename.startswith(".env.")


def scan_line(line):
    """Return a list of (rule, preview) for one line. Preview is at most
    the first 4 characters of the matched value, or None when nothing of
    the value may be shown."""
    found = []
    for rule, regex in TOKEN_RULES:
        for match in regex.finditer(line):
            found.append((rule, match.group(0)[:4]))
    if "PRIVATE KEY-----" in line:
        found.append(("private-key-block", None))
    for match in ASSIGN_RE.finditer(line):
        value = match.group(2)
        if len(value) >= 16 and entropy(value) >= 4.0:
            found.append(("generic-secret-assignment", value[:4]))
    return found


def scan(root):
    """Return (findings, stats).

    findings: list of dicts {path, line, rule, preview}, path relative to
    root, sorted by path then line then rule.
    stats: counters for files scanned, binary, large, and unreadable.
    """
    patterns = load_gitignore(root)
    findings = []
    stats = {"scanned": 0, "binary": 0, "large": 0, "unreadable": 0}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        if ".git" in dirnames:
            dirnames.remove(".git")
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            rel_posix = rel.replace(os.sep, "/")

            if is_env_file(name) and not is_ignored(patterns, rel_posix, name):
                findings.append({"path": rel, "line": 1,
                                 "rule": "env-not-ignored", "preview": None})

            try:
                size = os.path.getsize(path)
            except OSError:
                stats["unreadable"] += 1
                continue
            if size > MAX_BYTES:
                stats["large"] += 1
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                stats["unreadable"] += 1
                continue
            if b"\x00" in data:
                stats["binary"] += 1
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                stats["binary"] += 1
                continue
            stats["scanned"] += 1
            for lineno, line in enumerate(text.splitlines(), 1):
                for rule, preview in scan_line(line):
                    findings.append({"path": rel, "line": lineno,
                                     "rule": rule, "preview": preview})

    findings.sort(key=lambda f: (f["path"], f["line"], f["rule"]))
    return findings, stats


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scan a tree for secret-shaped strings (read-only).")
    parser.add_argument("path", help="folder tree to scan")
    parser.add_argument("--top", type=int, default=0,
                        help="show only the first N findings (default: all)")
    args = parser.parse_args(argv)

    root = args.path
    if not os.path.isdir(root):
        print("error: %s is not a folder" % root, file=sys.stderr)
        return 1
    if args.top < 0:
        print("error: --top must be 0 or more", file=sys.stderr)
        return 1

    findings, stats = scan(root)
    shown = findings[:args.top] if args.top > 0 else findings

    print("SecretSweep report for %s" % os.path.abspath(root))
    print("Read-only scan: nothing was written, modified, or deleted.")
    print("Findings are shapes to check, not verdicts. A flagged line "
          "needs a human to look at it before anything is done about it.")
    print("Values are redacted: at most the first 4 characters are shown, "
          "and private key blocks show nothing.")
    print("Files scanned: %d (binary skipped %d, over 2 MB skipped %d, "
          "unreadable %d)"
          % (stats["scanned"], stats["binary"], stats["large"],
             stats["unreadable"]))
    print("")
    if not findings:
        print("No secret-shaped findings.")
    for f in shown:
        suffix = " (%s...)" % f["preview"] if f["preview"] else ""
        print("%s:%d: %s%s" % (f["path"], f["line"], f["rule"], suffix))
    if len(shown) < len(findings):
        print("... and %d more findings (use --top 0 to see all)"
              % (len(findings) - len(shown)))
    print("")
    print("Total: %d findings." % len(findings))
    print("Shapes to check, not verdicts. SecretSweep only reports; "
          "rotating or removing a real secret is your call, by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
