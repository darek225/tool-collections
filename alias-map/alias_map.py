#!/usr/bin/env python3
"""AliasMap: verify a manuscript rename landed everywhere.

Usage:
    python3 alias_map.py <file-or-folder> --old "OldForm" --new "NewForm"
                           [--ignore-case]

The input is a single manuscript file, or a folder of chapter files
(.md/.txt) collected in name order by collect_files, copied verbatim
from NameDrift (batch33/name-drift).

After a rename, this tool counts the remaining occurrences of the old
form, per chapter, with the line numbers where it still appears, and
counts the new form per chapter for contrast, plus book totals for
both forms. If the old form's total is zero, the report prints
"rename complete" plainly.

Matching rule: whole-word token matching under the book set's counter
rule. Tokens are whitespace-separated tokens (see count_words, copied
verbatim from ChapterSplit, batch30/chapter-split). Punctuation is
not stripped from tokens, so a token with punctuation attached is a
different token: a sentence-final "Kellan." and a comma form
"Kellan," do not match the old form "Kellan". That rule is inherited
from the book set's counter, stated here plainly, not changed.
Matching is case-sensitive by default; --ignore-case compares tokens
and forms lowercased. Multiple occurrences on one line each count,
and a line is listed once in the line numbers for that chapter.

A counted occurrence is only reported, never judged: if the old form
is also a real word, or names a different character, its occurrences
are still counted as found and left to the writer's judgment.

Standard library only.
"""

import argparse
import re
import sys
from pathlib import Path


# --- Counting functions copied verbatim from ChapterSplit ---
# (batch30/chapter-split/chapter_split.py; do not edit lightly)

def strip_frontmatter(text):
    """Remove YAML frontmatter (--- ... ---) when it starts the file."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return text
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return "\n".join(lines[i + 1:])
    # No closing marker: treat the whole file as body, not frontmatter.
    return text

def strip_fenced_code_blocks(text):
    """Remove fenced code blocks (``` ... ```) entirely, line based."""
    kept = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(line)
    return "\n".join(kept)

def strip_markdown(text):
    """Apply the ChapterMeter Markdown stripping rules, in order."""
    text = strip_fenced_code_blocks(text)
    # Image syntax goes first so its alt text never survives as a link.
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    # Link syntax keeps only the visible text.
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # HTML tags.
    text = re.sub(r"<[^>]+>", " ", text)
    # Leading heading markers.
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]*", "", text)
    # Emphasis and inline code markers.
    text = text.replace("*", "").replace("_", "").replace("`", "")
    return text

def count_words(text):
    """A word is a whitespace-separated token with at least one alphanumeric."""
    return sum(1 for tok in text.split() if any(ch.isalnum() for ch in tok))

def count_body_words(body_text):
    """Word count of body text (frontmatter already removed)."""
    return count_words(strip_markdown(body_text))


# --- File collection copied verbatim from NameDrift ---
# (batch33/name-drift/name_drift.py; do not edit lightly)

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


# --- AliasMap counting and report ---

MATCHING_RULE = (
    "Matching rule: whole-word tokens are whitespace-separated "
    "tokens; punctuation is not stripped, so a token with attached "
    "punctuation does not match; multiple occurrences on one line "
    "each count"
)


def normalize(token, ignore_case):
    """The comparison form of one token."""
    return token.lower() if ignore_case else token


def count_forms_in_text(text, old, new, ignore_case):
    """Count old and new forms in one chapter text.

    Returns (old_count, old_line_numbers, new_count), where
    old_line_numbers lists each line with at least one old-form
    occurrence once, in order. Tokens are line.split() tokens,
    the same whitespace split count_words uses.
    """
    old_target = normalize(old, ignore_case)
    new_target = normalize(new, ignore_case)
    old_count = 0
    new_count = 0
    old_lines = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        line_old = 0
        for token in line.split():
            form = normalize(token, ignore_case)
            if form == old_target:
                old_count += 1
                line_old += 1
            if form == new_target:
                new_count += 1
        if line_old:
            old_lines.append(lineno)
    return old_count, old_lines, new_count


def build_report(input_label, old, new, ignore_case, chapters):
    """Build the report text.

    chapters is a list of (chapter_name, old_count, old_lines,
    new_count) in file order.
    """
    out = []
    out.append("AliasMap report")
    out.append(f"Input: {input_label}")
    out.append(f"Old form: {old}")
    out.append(f"New form: {new}")
    if ignore_case:
        out.append("Matching: case-insensitive (--ignore-case)")
    else:
        out.append("Matching: case-sensitive")
    out.append(MATCHING_RULE)
    out.append("")
    total_old = 0
    total_new = 0
    for name, old_count, old_lines, new_count in chapters:
        total_old += old_count
        total_new += new_count
        out.append(f"{name}:")
        if old_lines:
            nums = ", ".join(str(n) for n in old_lines)
            out.append(f"  {old}: {old_count} occurrence(s), "
                       f"line(s) {nums}")
        else:
            out.append(f"  {old}: {old_count} occurrence(s)")
        out.append(f"  {new}: {new_count} occurrence(s)")
    out.append("")
    out.append("Totals:")
    out.append(f"  {old}: {total_old} occurrence(s)")
    out.append(f"  {new}: {total_new} occurrence(s)")
    if total_old == 0:
        out.append("rename complete")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="alias_map.py",
        description="Count remaining occurrences of an old name form "
        "after a manuscript rename, per chapter with line numbers, "
        "and the new form's counts for contrast.")
    parser.add_argument("input", nargs="?", default=None,
                        help="a manuscript file, or a folder of chapter "
                             "files (.md/.txt)")
    parser.add_argument("--old", default=None, metavar="FORM",
                        help="the old name form to look for (required)")
    parser.add_argument("--new", default=None, metavar="FORM",
                        help="the new name form, counted for contrast "
                             "(required)")
    parser.add_argument("--ignore-case", action="store_true",
                        help="match case-insensitively (default: "
                             "case-sensitive)")
    args = parser.parse_args(argv)

    if args.input is None:
        print("error: no input path given", file=sys.stderr)
        return 2
    if not args.old or not args.new:
        print("error: --old and --new are both required",
              file=sys.stderr)
        return 2
    if len(args.old.split()) != 1 or len(args.new.split()) != 1:
        print("error: --old and --new must each be a single token",
              file=sys.stderr)
        return 2
    if not Path(args.input).exists():
        print(f"error: path not found: {args.input}", file=sys.stderr)
        return 2

    files = collect_files(args.input)
    if not files:
        print(f"error: no manuscript files found at: {args.input}",
              file=sys.stderr)
        return 2

    chapters = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"error: cannot decode as UTF-8: {f}",
                  file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"error: cannot read file: {f} "
                  f"({exc.strerror or exc})", file=sys.stderr)
            return 2
        old_count, old_lines, new_count = count_forms_in_text(
            text, args.old, args.new, args.ignore_case)
        chapters.append((f.name, old_count, old_lines, new_count))

    sys.stdout.write(build_report(args.input, args.old, args.new,
                                  args.ignore_case, chapters))
    return 0


if __name__ == "__main__":
    sys.exit(main())
