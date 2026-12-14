#!/usr/bin/env python3
"""ChapterOrder: check the numbering of a folder of chapter files.

Input is a folder of chapter files, as produced by ChapterSplit
(batch30), whose names follow the convention NN-slug.md: a leading
number, a hyphen, then a slug, for example 00-preface.md and
01-the-gate-at-dawn.md.

The tool lists the chapters in order and reports problems in the
sequence: gaps (numbers missing between the lowest and highest
numbered files), duplicates (the same number on two or more
files), unnumbered files, and title/filename mismatches (the
number in a file's first H1 heading disagrees with the number in
its filename).

Numbering rules: a file's number is the integer value of the
leading digits at the start of its filename. Zero padding is
ignored, so 1, 01 and 001 are all the number 1. Files are sorted
by (number, filename), so ties are broken by name. Files with no
leading digits are unnumbered. Only regular files whose names end
in .md or .txt (case-insensitive) are considered; everything else
in the folder is ignored.

The tool judges filenames and H1 numbers only, never prose
contents. A deliberately unnumbered interlude is a finding for
the writer to dismiss, not an error the tool can judge.

Usage:
    python3 chapter_order.py CHAPTER_FOLDER

Exit codes: 0 when no problems are found, 1 when problems are
found, 2 on usage or IO errors (a one-line error to stderr,
never a traceback).

Stdlib only. See README.md for the full rules and an example.
"""

import argparse
import re
import sys
from pathlib import Path

EXTENSIONS = (".md", ".txt")

LEADING_NUMBER_RE = re.compile(r"^(\d+)")
H1_CHAPTER_RE = re.compile(r"^chapter\s+(\d+)\b", re.IGNORECASE)
H1_NUMBER_RE = re.compile(r"^(\d+)(?:[.:]\s|\s|$)")


def filename_number(name):
    """Integer value of the leading digits of a filename, or None."""
    m = LEADING_NUMBER_RE.match(name)
    if not m:
        return None
    return int(m.group(1))


def title_number(path):
    """Number carried by the file's first H1 line, or None.

    The first H1 line is the first line starting with '# '.
    Patterns recognised: '# 3. Title', '# 3 Title', '# 3',
    '# Chapter 3: Title' and '# Chapter 3'. An H1 with no number
    returns None, which is normal and never a finding on its own.
    A file that cannot be decoded as UTF-8 is treated as having
    no H1 number; its filename is still judged.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        if line.startswith("# "):
            rest = line[2:].strip()
            m = H1_CHAPTER_RE.match(rest)
            if m:
                return int(m.group(1))
            m = H1_NUMBER_RE.match(rest)
            if m:
                return int(m.group(1))
            return None
    return None


def scan_folder(folder):
    """Return (numbered, unnumbered) entries for a folder.

    numbered is a list of dicts with keys number, name and
    title_number, sorted by (number, name). unnumbered is a list
    of filenames, sorted by name.
    """
    numbered = []
    unnumbered = []
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in EXTENSIONS:
            continue
        number = filename_number(entry.name)
        if number is None:
            unnumbered.append(entry.name)
        else:
            numbered.append({
                "number": number,
                "name": entry.name,
                "title_number": title_number(entry),
            })
    numbered.sort(key=lambda e: (e["number"], e["name"]))
    unnumbered.sort()
    return numbered, unnumbered


def find_problems(numbered, unnumbered):
    """Return (gaps, duplicates, mismatches).

    gaps is a sorted list of missing integers between the min and
    max numbered values. duplicates is a list of (number, names)
    for numbers used by two or more files. mismatches is a list
    of (name, filename_number, title_number).
    """
    gaps = []
    duplicates = []
    mismatches = []
    if numbered:
        present = sorted({e["number"] for e in numbered})
        present_set = set(present)
        gaps = [n for n in range(present[0], present[-1] + 1)
                if n not in present_set]
        by_number = {}
        for e in numbered:
            by_number.setdefault(e["number"], []).append(e["name"])
        for number in sorted(by_number):
            names = sorted(by_number[number])
            if len(names) >= 2:
                duplicates.append((number, names))
    for e in numbered:
        if (e["title_number"] is not None
                and e["title_number"] != e["number"]):
            mismatches.append(
                (e["name"], e["number"], e["title_number"]))
    mismatches.sort()
    return gaps, duplicates, mismatches


def build_report(folder_arg, numbered, unnumbered,
                 gaps, duplicates, mismatches):
    lines = []
    lines.append("ChapterOrder Report")
    lines.append("===================")
    lines.append("Folder: " + folder_arg)
    lines.append("Files considered: regular files ending in .md or "
                 ".txt (case-insensitive); all other files ignored.")
    lines.append("Numbering rules: a file's number is the leading "
                 "digits at the start of its filename; zero padding "
                 "is ignored (1, 01 and 001 are all 1); files are "
                 "sorted by (number, filename), so ties are broken "
                 "by name; files with no leading digits are "
                 "unnumbered.")
    lines.append("")
    lines.append("Ordered chapters:")
    if numbered:
        for e in numbered:
            lines.append("%d: %s" % (e["number"], e["name"]))
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("Unnumbered files:")
    if unnumbered:
        for name in unnumbered:
            lines.append("- " + name)
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("PROBLEMS")
    lines.append("--------")
    has_problems = bool(gaps or duplicates or unnumbered or mismatches)
    if not has_problems:
        lines.append("sequence complete: %d chapters, no gaps, "
                     "no duplicates" % len(numbered))
    else:
        if gaps:
            lines.append("gaps: missing number(s): "
                         + ", ".join(str(n) for n in gaps))
        if duplicates:
            for number, names in duplicates:
                lines.append("duplicate number %d: %s"
                             % (number, ", ".join(names)))
        if unnumbered:
            for name in unnumbered:
                lines.append("unnumbered: " + name)
        if mismatches:
            for name, file_num, title_num in mismatches:
                lines.append("title/filename mismatch: %s "
                             "(filename number %d, title number %d)"
                             % (name, file_num, title_num))
    return "\n".join(lines) + "\n", has_problems


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="chapter_order.py",
        description="ChapterOrder: check the numbering of a "
        "folder of chapter files (.md and .txt).")
    parser.add_argument("folder", help="the chapter folder to check")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.exists():
        print("error: folder not found: %s" % args.folder,
              file=sys.stderr)
        return 2
    if not folder.is_dir():
        print("error: not a folder: %s" % args.folder, file=sys.stderr)
        return 2
    try:
        numbered, unnumbered = scan_folder(folder)
    except OSError as exc:
        print("error: cannot read folder: %s (%s)"
              % (args.folder, exc.strerror or exc), file=sys.stderr)
        return 2

    gaps, duplicates, mismatches = find_problems(numbered, unnumbered)
    report, has_problems = build_report(
        args.folder, numbered, unnumbered,
        gaps, duplicates, mismatches)
    sys.stdout.write(report)
    return 1 if has_problems else 0


if __name__ == "__main__":
    sys.exit(main())
