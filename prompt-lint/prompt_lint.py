#!/usr/bin/env python3
"""PromptLint: mechanical checks for prompt and system-prompt files.

Checks only what can be checked without judging meaning:

  placeholder   leftover TODO / FIXME / TBD markers, [insert ...] style
                bracket placeholders, <your ...> angle placeholders,
                {{ template }} variables, and lorem ipsum filler.
  structure     the same Markdown section header used twice, and
                sections with a header and no content under them.
  missing-file  file paths the prompt points at that do not exist on
                disk: backtick-quoted paths and local Markdown links,
                resolved relative to the prompt file's own folder.

Fenced code blocks are treated as examples and skipped: prompts often
quote placeholder syntax on purpose inside them.

PromptLint does not check for contradictions, conflicting instructions,
or undefined terms. No regex can judge what a sentence means, and a
linter that guesses at meaning cries wolf. Those calls stay human.

Usage: python3 prompt_lint.py FILE_OR_DIR [FILE_OR_DIR ...]
       python3 prompt_lint.py --paste   (or pass - as the only argument)

Paste mode lints prompt text read from stdin: placeholder and
structure checks run as usual, but file references cannot be
resolved without a file or folder, so they are counted and reported
as skipped instead of becoming missing-file findings.

Exit code: 1 when any finding is reported, 0 when clean, 2 on bad input.
"""

import os
import re
import sys

MARKER_RE = re.compile(r"\b(TODO|FIXME|TBD)\b")
BRACKET_VERB_RE = re.compile(
    r"\[\s*(insert|add|your|enter|describe|specify|replace|name)\b[^\]]*\]",
    re.IGNORECASE,
)
BRACKET_CAPS_RE = re.compile(r"\[\s*[A-Z][A-Z0-9 _\-]{1,40}\s*\]")
ANGLE_RE = re.compile(
    r"<\s*(insert|your|enter|describe|specify|replace)\b[^>]*>", re.IGNORECASE
)
TEMPLATE_RE = re.compile(r"\{\{[^{}]+\}\}")
LOREM_RE = re.compile(r"lorem ipsum", re.IGNORECASE)
HEADER_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
MDLINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

PATH_EXTS = (
    ".md", ".txt", ".py", ".js", ".ts", ".json", ".yaml", ".yml",
    ".toml", ".csv", ".sh", ".html", ".xml", ".ini", ".cfg",
)


def looks_like_path(token):
    """Conservative: only tokens that clearly name a file on disk."""
    token = token.strip()
    if not token or " " in token or "://" in token:
        return False
    if any(ch in token for ch in "*?<>|\"'"):
        return False
    if token.startswith(("~", "$", "#")):
        return False
    if "/" in token:
        return token.lower().endswith(PATH_EXTS) or "." in token.rsplit("/", 1)[-1]
    return token.lower().endswith(PATH_EXTS)


def lint_file(path):
    """Return a list of (line_no, rule, detail) findings for one file."""
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    base_dir = os.path.dirname(os.path.abspath(path))
    findings, _skipped_refs = lint_lines(lines, base_dir)
    return findings


def lint_text(text):
    """Lint pasted text. Returns (findings, skipped_ref_count).

    Paste mode has no folder to resolve file references against, so
    references are counted and reported as skipped by the caller
    instead of becoming missing-file findings.
    """
    return lint_lines(text.splitlines(), None)


def lint_lines(lines, base_dir):
    """Core scan. base_dir None means paste mode: skip file checks."""
    findings = []
    skipped_refs = 0

    in_fence = False
    headers = []  # (line_no, level, normalized_text, raw_text)
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        m = HEADER_RE.match(line)
        if m:
            headers.append((i, len(m.group(1)), m.group(2).strip().lower(), m.group(2).strip()))

        for match in MARKER_RE.finditer(line):
            findings.append((i, "placeholder", "leftover marker %r" % match.group(1)))
        for match in BRACKET_VERB_RE.finditer(line):
            findings.append((i, "placeholder", "bracket placeholder %r" % match.group(0)))
        for match in BRACKET_CAPS_RE.finditer(line):
            # Skip Markdown link text like [README] followed by '('.
            if line[match.end():match.end() + 1] == "(":
                continue
            findings.append((i, "placeholder", "bracket placeholder %r" % match.group(0)))
        for match in ANGLE_RE.finditer(line):
            findings.append((i, "placeholder", "angle placeholder %r" % match.group(0)))
        for match in TEMPLATE_RE.finditer(line):
            findings.append((i, "placeholder",
                             "template variable %r (flagged in case it is never filled at runtime)"
                             % match.group(0)))
        if LOREM_RE.search(line):
            findings.append((i, "placeholder", "lorem ipsum filler text"))

        refs = [t for t in BACKTICK_RE.findall(line) if looks_like_path(t)]
        for match in MDLINK_RE.finditer(line):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if looks_like_path(target):
                refs.append(target)
        if base_dir is None:
            skipped_refs += len(refs)
        else:
            for ref in refs:
                candidate = ref if os.path.isabs(ref) else os.path.join(base_dir, ref)
                if not os.path.exists(candidate):
                    findings.append((i, "missing-file",
                                     "references %r, not found next to this file" % ref))

    # Structure: duplicated headers.
    seen = {}
    for line_no, level, norm, raw in headers:
        if norm in seen:
            findings.append((line_no, "structure",
                             "section header %r duplicates line %d" % (raw, seen[norm])))
        else:
            seen[norm] = line_no

    # Structure: empty sections. A section is empty when the next header of
    # the same or higher level (or end of file) arrives with no content
    # lines in between.
    header_lines = {h[0] for h in headers}
    for idx, (line_no, level, norm, raw) in enumerate(headers):
        end = len(lines) + 1
        for other in headers[idx + 1:]:
            if other[1] <= level:
                end = other[0]
                break
        has_content = any(
            lines[n - 1].strip() and n not in header_lines
            for n in range(line_no + 1, end)
        )
        if not has_content:
            findings.append((line_no, "structure",
                             "section %r has no content" % raw))

    findings.sort(key=lambda f: (f[0], f[1]))
    return findings, skipped_refs


def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for name in sorted(names):
                    if name.lower().endswith((".md", ".txt")):
                        files.append(os.path.join(root, name))
        else:
            print("error: no such file or directory: %s" % p, file=sys.stderr)
            return None
    return files


def run_paste():
    """Paste mode: lint prompt text read from stdin.

    Placeholder and structure checks run exactly as in file mode.
    File references cannot be resolved (there is no file and no
    folder), so they are reported as a skipped count, never as
    missing-file findings.
    """
    text = sys.stdin.read()
    findings, skipped_refs = lint_text(text)
    if findings:
        print("pasted text: %d finding(s)" % len(findings))
        for line_no, rule, detail in findings:
            print("  line %-4d [%-12s] %s" % (line_no, rule, detail))
    if skipped_refs:
        print("Skipped: %d file reference(s) not checked in paste mode "
              "(no folder to resolve them against)" % skipped_refs)
    print("Summary: 1 pasted text checked, %d with findings, %d total findings"
          % (1 if findings else 0, len(findings)))
    return 1 if findings else 0


def main(argv):
    if argv and (argv[0] == "--paste" or argv == ["-"]):
        return run_paste()
    if not argv or argv[0] in ("-h", "--help"):
        print("Exit code: 1 when any finding is reported, 0 when clean, 2 on bad input.")
        print("usage: python3 prompt_lint.py FILE_OR_DIR [FILE_OR_DIR ...]")
        print("       python3 prompt_lint.py --paste  (lint prompt text from stdin)")
        return 0 if argv else 2
    files = collect_files(argv)
    if files is None:
        return 2

    total = 0
    dirty = 0
    for path in files:
        findings = lint_file(path)
        if findings:
            dirty += 1
            total += len(findings)
            print("%s: %d finding(s)" % (path, len(findings)))
            for line_no, rule, detail in findings:
                print("  line %-4d [%-12s] %s" % (line_no, rule, detail))
    print("Summary: %d file(s) checked, %d with findings, %d total findings"
          % (len(files), dirty, total))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
