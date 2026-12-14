#!/usr/bin/env python3
"""CastList: build a cast list from a manuscript.

Reads a single text/markdown file, or a folder of chapter files
(.md/.txt), and reports every extracted name that appears at least
--min times, with total mentions, per-chapter counts, and its first
appearance. A second section, VANISHES, lists names with only 1 or 2
mentions whose last appearance falls in the first half of the book,
computed independently of --min.

Extraction is heuristic and is copied from NameDrift (batch33):
a candidate is a word of length >= 3 whose first letter is an
uppercase letter (pattern: letters, optionally with an internal
apostrophe). Places and capitalized common words can appear, and
sentence-initial words are counted like any other capitalized word.
The sheet is a reference to prune, never a verdict.

First-half rule:
  - Folder input: chapters are taken in collect_files order. When
    there are n >= 2 chapters, the first half is the chapters at
    positions 1..floor(n/2). A name vanishes if its last appearance
    is in one of those chapters and it appears in no later chapter.
  - Single-file input: the first half is the first
    floor(total_lines/2) lines. A name vanishes if its last
    appearance is on one of those lines.

Standard library only.
"""

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")


def collect_files(path):
    """Return the list of manuscript files for a file or folder input."""
    p = Path(path)
    if p.is_file():
        return [p]
    if p.is_dir():
        files = [f for f in p.iterdir()
                 if f.is_file() and f.suffix.lower() in (".md", ".txt")]
        # Natural-ish sort: numeric prefix first when present.
        def sort_key(f):
            m = re.match(r"(\d+)", f.name)
            return (int(m.group(1)) if m else 10 ** 9, f.name.lower())
        return sorted(files, key=sort_key)
    return []


def scan(files):
    """Scan files. Returns {form: [(chapter_name, line_number), ...]}."""
    occurrences = defaultdict(list)
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in WORD_RE.finditer(line):
                word = match.group(0)
                if len(word) >= 3 and word[0].isupper():
                    occurrences[word].append((f.name, lineno))
    return occurrences


def chapter_counts(occ_list):
    """Per-chapter counts for one name, in first-seen chapter order."""
    counts = {}
    order = []
    for chapter, _lineno in occ_list:
        if chapter not in counts:
            counts[chapter] = 0
            order.append(chapter)
        counts[chapter] += 1
    return [(chapter, counts[chapter]) for chapter in order]


def sorted_names(occurrences, names):
    """Sort by mentions descending, ties by name ascending."""
    return sorted(names, key=lambda name: (-len(occurrences[name]), name))


def format_entry(index, name, occ_list):
    chapters = "; ".join(
        f"{chapter}: {count}" for chapter, count in chapter_counts(occ_list))
    first_chapter, first_line = occ_list[0]
    last_chapter, last_line = occ_list[-1]
    return [
        f"{index}. {name}: {len(occ_list)} mention(s)",
        f"   chapters: {chapters}",
        f"   first appearance: {first_chapter} line {first_line}",
        f"   last appearance: {last_chapter} line {last_line}",
    ]


def find_vanishes(occurrences, files, single_file, total_lines):
    """Names with 1 or 2 mentions whose last appearance is early."""
    if single_file:
        cutoff = total_lines // 2

        def in_first_half(occ_list):
            return occ_list[-1][1] <= cutoff
    else:
        if len(files) < 2:
            return []
        first_half = {f.name for f in files[:len(files) // 2]}

        def in_first_half(occ_list):
            return occ_list[-1][0] in first_half

    names = [name for name, occ in occurrences.items()
             if len(occ) in (1, 2) and in_first_half(occ)]
    return sorted_names(occurrences, names)


def build_report(input_label, minimum, occurrences, files,
                 single_file, total_lines):
    out = []
    out.append("CastList report")
    out.append(f"Input: {input_label}")
    out.append(f"Minimum mentions for cast list: {minimum}")
    out.append(f"Files scanned: {len(files)}")
    out.append(f"Distinct names found: {len(occurrences)}")
    out.append("Extraction is heuristic: candidates are capitalized "
               "words (length 3 or more, first letter uppercase). "
               "Places and capitalized common words can appear. "
               "The sheet is a reference to prune, never a verdict.")
    out.append("First-half rule: for folder input, chapters are taken "
               "in collect_files order and the first half is the "
               "chapters at positions 1..floor(n/2) when n >= 2; "
               "for single-file input, the first half is the first "
               "floor(total_lines/2) lines.")
    out.append("")

    cast = sorted_names(
        occurrences,
        [name for name, occ in occurrences.items()
         if len(occ) >= minimum])
    out.append(f"CAST LIST (mentions >= {minimum})")
    out.append(f"Names in cast list: {len(cast)}")
    if not cast:
        out.append("No names meet the minimum.")
    for idx, name in enumerate(cast, start=1):
        out.extend(format_entry(idx, name, occurrences[name]))
    out.append("")

    vanishes = find_vanishes(occurrences, files, single_file, total_lines)
    out.append("VANISHES (1 or 2 mentions, last appearance in the "
               "first half)")
    out.append(f"Names in vanishes: {len(vanishes)}")
    if not vanishes:
        out.append("No vanishing names found.")
    for idx, name in enumerate(vanishes, start=1):
        out.extend(format_entry(idx, name, occurrences[name]))
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a cast list from a manuscript.")
    parser.add_argument("input",
                        help="a manuscript file, or a folder of chapter "
                             "files (.md/.txt)")
    parser.add_argument("--min", type=int, default=3, dest="minimum",
                        help="minimum mentions for a name to appear in "
                             "the cast list (default: 3)")
    args = parser.parse_args(argv)

    if args.minimum < 1:
        parser.error("--min must be at least 1")

    files = collect_files(args.input)
    if not files:
        print(f"error: no manuscript files found at: {args.input}",
              file=sys.stderr)
        return 1

    single_file = Path(args.input).is_file()
    total_lines = 0
    if single_file:
        text = files[0].read_text(encoding="utf-8", errors="replace")
        total_lines = len(text.splitlines())

    occurrences = scan(files)
    sys.stdout.write(build_report(args.input, args.minimum,
                                  occurrences, files,
                                  single_file, total_lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
