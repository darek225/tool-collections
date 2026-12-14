#!/usr/bin/env python3
"""Skill Doctor: scan a directory of agent skills and report problems.

A skill is a folder containing a SKILL.md file. Checks performed:

  - missing or invalid YAML frontmatter (required keys: name, description)
  - frontmatter name not matching the folder name
  - relative file links in SKILL.md that point at missing files
  - empty body sections (a heading with no content before the next
    heading or the end of the file)

Standard library only. Frontmatter is parsed with a minimal parser for
the simple ``key: value`` lines found between the ``---`` delimiters,
so no third-party YAML package is needed.

Usage:
    python3 skill_doctor.py [SKILLS_ROOT]

Exit code is 1 when any issue is found, 0 when every skill passes,
and 2 for a usage error such as a missing root directory.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.parse
from pathlib import Path

REQUIRED_KEYS = ("name", "description")

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^(#{1,6})\s+\S")
KEY_VALUE_RE = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*)$")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "tel:", "data:", "#")


def parse_frontmatter(text):
    """Return (metadata dict, body text, error string or None).

    The frontmatter block must open with a ``---`` line at the very
    start of the file and close with a second ``---`` (or ``...``) line.
    Only flat ``key: value`` lines are understood; quoted values are
    unquoted. Anything else makes the block invalid.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, "missing YAML frontmatter (file does not start with '---')"

    closing = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            closing = i
            break
    if closing is None:
        return {}, text, "invalid YAML frontmatter (no closing '---' line)"

    metadata = {}
    for lineno, raw in enumerate(lines[1:closing], start=2):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if raw[:1] in (" ", "\t"):
            # Indented continuation or nested value: not supported by the
            # minimal parser, and not needed for the required flat keys.
            continue
        match = KEY_VALUE_RE.match(line)
        if not match:
            return {}, text, (
                "invalid YAML frontmatter (line %d is not a 'key: value' line: %r)"
                % (lineno, raw)
            )
        key, value = match.group(1), match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        metadata[key] = value

    body = "\n".join(lines[closing + 1:])
    return metadata, body, None


def strip_code_fences(body):
    """Return body lines with fenced code block contents removed.

    Links and headings inside code samples are examples, not real
    structure, so they should not be checked.
    """
    kept = []
    in_fence = False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(line)
    return kept


def check_links(skill_dir, body_lines):
    issues = []
    for line in body_lines:
        for match in LINK_RE.finditer(line):
            target = match.group(1).strip()
            # A link may carry an optional title: (path "title")
            if " " in target and not target.startswith("<"):
                target = target.split()[0]
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            if not target or target.startswith(EXTERNAL_PREFIXES):
                continue
            if target.startswith(("/", "~")):
                # Absolute or home-relative paths are not relative file
                # links inside the skill folder.
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            decoded = urllib.parse.unquote(path_part)
            if not (skill_dir / decoded).exists():
                issues.append("broken relative link: %s" % target)
    return issues


def check_empty_sections(body_lines):
    issues = []
    heading = None
    has_content = False

    def flush():
        if heading is not None and not has_content:
            issues.append("empty section: %s" % heading)

    for line in body_lines:
        if HEADING_RE.match(line):
            flush()
            heading = line.strip()
            has_content = False
        elif line.strip():
            has_content = True
    flush()
    return issues


def check_skill(skill_md):
    """Return a list of issue strings for one SKILL.md (empty = pass)."""
    skill_dir = skill_md.parent
    try:
        # utf-8-sig decodes plain UTF-8 the same way and also strips a
        # leading byte order mark, which some editors save into files.
        text = skill_md.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        return ["unreadable SKILL.md: %s" % exc]

    issues = []
    metadata, body, error = parse_frontmatter(text)
    if error:
        issues.append(error)
    else:
        for key in REQUIRED_KEYS:
            if not metadata.get(key):
                issues.append("missing required frontmatter key: %s" % key)
        name = metadata.get("name")
        if name and name != skill_dir.name:
            issues.append(
                "frontmatter name '%s' does not match folder name '%s'"
                % (name, skill_dir.name)
            )

    body_lines = strip_code_fences(body)
    issues.extend(check_links(skill_dir, body_lines))
    issues.extend(check_empty_sections(body_lines))
    return issues


def find_skills(root):
    """Find every SKILL.md under root, sorted by path.

    Raises OSError if a directory under root cannot be read, instead
    of silently skipping the skills it may contain.
    """
    if (root / "SKILL.md").is_file():
        return [root / "SKILL.md"]

    def on_walk_error(exc):
        raise exc

    found = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=on_walk_error):
        dirnames.sort()
        if "SKILL.md" in filenames:
            found.append(Path(dirpath) / "SKILL.md")
    return sorted(found)


def default_root():
    custom = Path.home() / "workspace" / "custom-skills"
    return custom if custom.is_dir() else Path.cwd()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scan a directory of agent skills and report problems."
    )
    parser.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=None,
        help="skills root directory (default: ~/workspace/custom-skills "
        "if it exists, otherwise the current directory)",
    )
    args = parser.parse_args(argv)
    root = (args.root or default_root()).expanduser()

    if not root.exists():
        print("error: path does not exist: %s" % root, file=sys.stderr)
        return 2
    if not root.is_dir():
        print("error: not a directory: %s" % root, file=sys.stderr)
        return 2

    try:
        skills = find_skills(root)
    except OSError as exc:
        print("error: cannot scan directory: %s" % exc, file=sys.stderr)
        return 2

    print("Skill Doctor: %s" % root)
    if not skills:
        print("No skills found (no SKILL.md files under this directory).")
        print()
        print("Summary: 0 skills checked, 0 passed, 0 with issues, 0 total issues")
        return 0

    passed = 0
    failing = 0
    total_issues = 0
    for skill_md in skills:
        folder = skill_md.parent
        try:
            label = str(folder.relative_to(root))
        except ValueError:
            label = str(folder)
        if label == ".":
            label = folder.name
        issues = check_skill(skill_md)
        if issues:
            failing += 1
            total_issues += len(issues)
            print("[FAIL] %s" % label)
            for issue in issues:
                print("  - %s" % issue)
        else:
            passed += 1
            print("[PASS] %s" % label)

    print()
    print(
        "Summary: %d skills checked, %d passed, %d with issues, %d total issues"
        % (len(skills), passed, failing, total_issues)
    )
    return 1 if failing else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        # The reader at the other end of a pipe (for example `head`)
        # closed stdout early. Point stdout at /dev/null so the exit
        # flush cannot raise again, and exit without a traceback.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        sys.exit(1)
