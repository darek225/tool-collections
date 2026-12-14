#!/usr/bin/env python3
"""NameDrift: find likely name inconsistencies in a manuscript.

Reads a single text/markdown file, or a folder of chapter files
(.md/.txt), and reports pairs of capitalized words at edit distance 1
(plus the variant classes below) where BOTH forms appear at least
--min times.

Variant classes checked:
  - edit distance 1: one insertion, deletion, or substitution
    (Levenshtein distance exactly 1). This already covers most
    doubled-letter differences (e.g. Maren / Marren) and most
    single-letter case differences.
  - pure case difference: forms that are identical when lowercased
    but differ in capitalization (e.g. Maren / MAREN). This class is
    checked separately because several case changes at once can put
    two forms at edit distance greater than 1.
  - doubled-letter difference: reported as its own label when the
    single edit is the insertion or deletion of a letter that is the
    same as a neighbouring letter. This is a subset of edit
    distance 1, labelled separately because it is a common typo.
  - doubled-letter plus one edit: forms that come within edit
    distance 1 after collapsing one doubled letter in the longer
    form (e.g. Maren / Marrin: collapsing the doubled r in Marrin
    gives Marin, one substitution from Maren). These pairs sit at
    raw edit distance 2, so they are labelled separately and are not
    counted as plain edit-distance-1 pairs.

Tokenization: a candidate is a word of length >= 3 whose first letter
is an uppercase letter (pattern: letters, optionally with an internal
apostrophe). Sentence-initial words are counted like any other
capitalized word; they are a known noise source and are controlled
only by --min and --ignore.

Performance: candidate words are grouped by length and only pairs
whose lengths differ by at most 1 are compared, so book-length input
stays fast.

Standard library only.
"""

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")


def levenshtein(a, b):
    """Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 1:
        # Callers only ask about distance 1, and a length gap above 1
        # guarantees a distance above 1.
        return abs(len(a) - len(b))
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(
                previous[j] + 1,          # deletion
                current[j - 1] + 1,       # insertion
                previous[j - 1] + (0 if ca == cb else 1),  # substitution
            ))
        previous = current
    return previous[len(b)]


def is_doubled_letter_pair(a, b):
    """True if a and b differ by one inserted/deleted doubled letter."""
    if len(a) == len(b):
        return False
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    # Find the first differing position.
    i = 0
    while i < len(shorter) and longer[i] == shorter[i]:
        i += 1
    if longer[:i] + longer[i + 1:] != shorter:
        return False
    inserted = longer[i]
    # The inserted letter repeats a neighbour in the longer string.
    prev_same = i > 0 and longer[i - 1] == inserted
    next_same = i + 1 < len(longer) and longer[i + 1] == inserted
    return prev_same or next_same


def collapsed_doubled_variants(form):
    """Forms made by deleting one letter of a doubled pair in form."""
    variants = set()
    for i in range(1, len(form)):
        if form[i] == form[i - 1]:
            variants.add(form[:i] + form[i + 1:])
    return variants


def classify(a, b):
    """Return the variant label for a candidate pair, or None."""
    if a.lower() == b.lower():
        return "case difference"
    if levenshtein(a, b) == 1:
        if is_doubled_letter_pair(a, b):
            return "doubled-letter difference (edit distance 1)"
        return "edit distance 1"
    # Doubled-letter plus one edit: collapse a doubled letter in the
    # longer form; if what remains is one edit from the other form,
    # the pair is a candidate under its own label.
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    if len(longer) != len(shorter) + 1:
        return None
    for variant in collapsed_doubled_variants(longer):
        if levenshtein(variant, shorter) == 1:
            return ("doubled-letter difference plus one edit "
                    "(edit distance 1 after collapsing the doubled letter)")
    return None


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


def find_pairs(occurrences, minimum, ignored):
    """Find candidate pairs among forms meeting the minimum count."""
    forms = sorted(
        form for form, occ in occurrences.items()
        if len(occ) >= minimum and form not in ignored
    )
    by_length = defaultdict(list)
    for form in forms:
        by_length[len(form)].append(form)

    pairs = []
    seen = set()
    for length, group in by_length.items():
        # Compare within this length and against length + 1 only.
        others = group + by_length.get(length + 1, [])
        for form in group:
            for other in others:
                if form >= other:
                    continue
                key = (form, other)
                if key in seen:
                    continue
                seen.add(key)
                label = classify(form, other)
                if label is not None:
                    pairs.append((form, other, label))
    pairs.sort(key=lambda p: (p[0], p[1]))
    return pairs


def format_locations(occurrences_list):
    """Group line numbers by chapter, preserving first-seen order."""
    by_chapter = {}
    order = []
    for chapter, lineno in occurrences_list:
        if chapter not in by_chapter:
            by_chapter[chapter] = []
            order.append(chapter)
        if lineno not in by_chapter[chapter]:
            by_chapter[chapter].append(lineno)
    lines = []
    for chapter in order:
        nums = ", ".join(str(n) for n in by_chapter[chapter])
        lines.append(f"    {chapter}: line(s) {nums}")
    return lines


def build_report(input_label, minimum, occurrences, pairs):
    out = []
    out.append("NameDrift report")
    out.append(f"Input: {input_label}")
    out.append(f"Minimum occurrences per form: {minimum}")
    out.append(f"Candidate pairs found: {len(pairs)}")
    out.append("")
    if not pairs:
        out.append("No candidate pairs found.")
    for idx, (a, b, label) in enumerate(pairs, start=1):
        out.append(f"Pair {idx}: {a} / {b} [{label}]")
        for form in (a, b):
            occ = occurrences[form]
            out.append(f"  {form}: {len(occ)} occurrence(s)")
            out.extend(format_locations(occ))
        if idx < len(pairs):
            out.append("")
    return "\n".join(out) + "\n"


def parse_ignore(values):
    ignored = set()
    for value in values or []:
        for part in value.split(","):
            part = part.strip()
            if part:
                ignored.add(part)
    return ignored


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Find likely name inconsistencies in a manuscript.")
    parser.add_argument("input",
                        help="a manuscript file, or a folder of chapter "
                             "files (.md/.txt)")
    parser.add_argument("--min", type=int, default=2, dest="minimum",
                        help="minimum occurrences for BOTH forms of a pair "
                             "to be reported (default: 2)")
    parser.add_argument("--ignore", action="append", default=[],
                        metavar="FORM",
                        help="a form to exclude; repeatable, and a single "
                             "value may be a comma-separated list")
    args = parser.parse_args(argv)

    if args.minimum < 1:
        parser.error("--min must be at least 1")

    files = collect_files(args.input)
    if not files:
        print(f"error: no manuscript files found at: {args.input}",
              file=sys.stderr)
        return 1

    occurrences = scan(files)
    ignored = parse_ignore(args.ignore)
    pairs = find_pairs(occurrences, args.minimum, ignored)
    sys.stdout.write(build_report(args.input, args.minimum,
                                  occurrences, pairs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
