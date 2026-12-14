#!/usr/bin/env python3
"""DraftDelta: compare two drafts and report the change in numbers.

Usage:
    python3 draft_delta.py <old> <new> [--pattern GLOB] [--recursive]

Both arguments are files, or both are folders. The report is numbers
only: words before, after, and the delta, per file and in total,
plus files added and removed. It never prints a prose diff.

The word counting functions below are copied verbatim from
DraftGauge (batch23/draft-gauge/draft_gauge.py), so the two tools
always agree on what a word is. The smoke test proves the copy by
AST comparison against the original file.

Stdlib only. See README.md for the exact counting rules and the
report format.
"""

import argparse
import os
import re
import sys
from pathlib import Path

DEFAULT_PATTERN = "*.md"

TODO_RE = re.compile(r"\b(?:TODO|FIXME)\b", re.IGNORECASE)
HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+(.*))?$")


# ---------------------------------------------------------------------------
# Counting functions copied verbatim from DraftGauge (draft_gauge.py):
# strip_frontmatter, strip_fenced_code_blocks, strip_markdown,
# count_words, heading_levels, analyze_text, list_draft_files.
# Do not edit them here; change DraftGauge and re-copy, or the parity
# check in smoke_test.py will fail.
# ---------------------------------------------------------------------------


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


def heading_levels(body):
    """Heading levels in order, from fence-stripped body text."""
    levels = []
    for line in body.splitlines():
        m = HEADING_RE.match(line)
        if m:
            levels.append(len(m.group(1)))
    return levels


def analyze_text(text):
    """Analyze one draft's text. Returns a dict of counts and flags.

    Word counting mirrors ChapterMeter exactly: YAML frontmatter is
    excluded, fenced code blocks are removed, link syntax keeps its link
    text (the URL is not counted), images count zero, and a word is a
    token containing at least one alphanumeric character.
    """
    body = strip_frontmatter(text)
    prose = strip_fenced_code_blocks(body)

    words = count_words(strip_markdown(body))

    levels = heading_levels(prose)
    counts = {lvl: levels.count(lvl) for lvl in range(1, 7)}
    h1 = counts[1]
    h2 = counts[2]
    h3plus = sum(counts[lvl] for lvl in (3, 4, 5, 6))
    deepest = max(levels) if levels else 0

    flags = []
    if h1 == 0:
        flags.append("no H1")
    if h1 > 1:
        flags.append("multiple H1s")
    if any(nxt > prev + 1 for prev, nxt in zip(levels, levels[1:])):
        flags.append("skipped heading level")
    if TODO_RE.search(prose):
        flags.append("TODO marker")
    if words == 0:
        flags.append("zero words")

    return {
        "words": words,
        "h1": h1,
        "h2": h2,
        "h3plus": h3plus,
        "deepest": deepest,
        "flags": flags,
    }


def list_draft_files(folder, pattern, recursive):
    """Files matching the glob, sorted by relative path."""
    base = Path(folder)
    found = base.rglob(pattern) if recursive else base.glob(pattern)
    paths = [p for p in found if p.is_file()]
    return sorted(paths, key=lambda p: str(p.relative_to(base)))


# ---------------------------------------------------------------------------
# DraftDelta code proper.
# ---------------------------------------------------------------------------


def count_file_words(path):
    """Word count of one file under the shared counting rules."""
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    return analyze_text(text)["words"]


def fmt_delta(n):
    """A delta always carries its sign: +4, -3, +0."""
    return "%+d" % n


def folder_counts(folder, pattern, recursive):
    """Map relative path to word count for one folder.

    Returns (counts, skipped) where skipped is a list of
    (name, reason) for files that could not be read or decoded.
    """
    base = Path(folder)
    counts = {}
    skipped = []
    for path in list_draft_files(folder, pattern, recursive):
        name = str(path.relative_to(base))
        try:
            counts[name] = count_file_words(str(path))
        except UnicodeDecodeError:
            skipped.append((name, "cannot decode as UTF-8"))
        except OSError as exc:
            skipped.append((name, "cannot read file (%s)" % exc.strerror))
    return counts, skipped


def print_report(old_label, new_label, mode, pattern, recursive,
                 rows, added, removed, unchanged, total_before,
                 total_after):
    """Print the numeric report.

    rows is a list of (name, before, after) for matched files with a
    nonzero delta, sorted by name. added is a list of (name, words)
    for files only in new; removed is a list of (name, words) for
    files only in old. unchanged is the sorted list of matched file
    names with a zero delta: they never get table rows and are
    collapsed into the unchanged line at the end. total_before and
    total_after cover every file on each side (matched, added,
    removed, and unchanged), so the totals delta is the true change.
    """
    print("DraftDelta report")
    print("old: %s" % old_label)
    print("new: %s" % new_label)
    print("mode: %s" % mode)
    if mode == "folders":
        print("pattern: %s | recursive: %s" % (
            pattern, "yes" if recursive else "no"))
    print("honesty: DraftDelta counts change, never quality. A draft "
          "can grow by 400 words and get worse; these numbers only "
          "say how much changed.")
    print("counting rules: fenced code blocks removed; link text "
          "counts, URLs do not; images count zero; YAML frontmatter "
          "excluded; a word is a token containing at least one "
          "alphanumeric character")
    print()

    name_w = max([len("file"), len("totals")] +
                 [len(n) for n, _b, _a in rows])
    before_w = max([len("before"), len(str(total_before))] +
                   [len(str(b)) for _n, b, _a in rows])
    after_w = max([len("after"), len(str(total_after))] +
                  [len(str(a)) for _n, _b, a in rows])
    delta_w = max([len("delta"),
                   len(fmt_delta(total_after - total_before))] +
                  [len(fmt_delta(a - b)) for _n, b, a in rows])
    print("%-*s  %*s  %*s  %*s" % (
        name_w, "file", before_w, "before", after_w, "after",
        delta_w, "delta"))
    for name, before, after in rows:
        print("%-*s  %*d  %*d  %*s" % (
            name_w, name, before_w, before, after_w, after,
            delta_w, fmt_delta(after - before)))
    print("%-*s  %*d  %*d  %*s" % (
        name_w, "totals", before_w, total_before, after_w, total_after,
        delta_w, fmt_delta(total_after - total_before)))
    print()

    matched = len(rows) + len(unchanged)
    print("matched files: %d | added: %d | removed: %d | unchanged: %d" % (
        matched, len(added), len(removed), len(unchanged)))

    # Rows are in sorted name order and the comparisons are strict,
    # so on a tie the first file in sorted order wins.
    gainer = None
    shrinker = None
    for name, before, after in rows:
        d = after - before
        if d > 0 and (gainer is None or d > gainer[1]):
            gainer = (name, d)
        if d < 0 and (shrinker is None or d < shrinker[1]):
            shrinker = (name, d)
    if gainer is not None:
        print("biggest gainer: %s (%s words)" % (
            gainer[0], fmt_delta(gainer[1])))
    else:
        print("biggest gainer: none (no matched file grew)")
    if shrinker is not None:
        print("biggest shrinker: %s (%s words)" % (
            shrinker[0], fmt_delta(shrinker[1])))
    else:
        print("biggest shrinker: none (no matched file shrank)")

    if added:
        print("added files (%d):" % len(added))
        for name, words in added:
            print("  %s (%d words)" % (name, words))
    else:
        print("added files (0): none")
    if removed:
        print("removed files (%d):" % len(removed))
        for name, words in removed:
            print("  %s (was %d words)" % (name, words))
    else:
        print("removed files (0): none")

    if unchanged:
        print("unchanged files: %d (%s)" % (
            len(unchanged), ", ".join(unchanged)))
    else:
        print("unchanged files: 0")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="draft_delta.py",
        description="Compare two drafts and report the change in "
        "numbers: words before, after, and delta, per file and in "
        "total. Never a prose diff.",
    )
    parser.add_argument("old", help="old file or folder")
    parser.add_argument("new", help="new file or folder")
    parser.add_argument("--pattern", default=DEFAULT_PATTERN,
                        help="glob for draft files in folder mode "
                        "(default *.md)")
    parser.add_argument("--recursive", action="store_true",
                        help="recurse into subfolders in folder mode")
    args = parser.parse_args(argv)

    if not os.path.exists(args.old):
        print("error: old path not found: %s" % args.old)
        return 1
    if not os.path.exists(args.new):
        print("error: new path not found: %s" % args.new)
        return 1
    old_is_dir = os.path.isdir(args.old)
    new_is_dir = os.path.isdir(args.new)
    if old_is_dir != new_is_dir:
        print("error: old and new must both be files or both be folders")
        return 1

    if not old_is_dir:
        try:
            before = count_file_words(args.old)
        except UnicodeDecodeError:
            print("error: cannot decode as UTF-8: %s" % args.old)
            return 1
        except OSError as exc:
            print("error: cannot read file %s (%s)" % (
                args.old, exc.strerror))
            return 1
        try:
            after = count_file_words(args.new)
        except UnicodeDecodeError:
            print("error: cannot decode as UTF-8: %s" % args.new)
            return 1
        except OSError as exc:
            print("error: cannot read file %s (%s)" % (
                args.new, exc.strerror))
            return 1
        name = str(args.new)
        rows = []
        unchanged = []
        if after == before:
            unchanged = [name]
        else:
            rows = [(name, before, after)]
        print_report(args.old, args.new, "files", args.pattern,
                     args.recursive, rows, [], [], unchanged,
                     before, after)
        return 0

    old_counts, old_skipped = folder_counts(args.old, args.pattern,
                                            args.recursive)
    new_counts, new_skipped = folder_counts(args.new, args.pattern,
                                            args.recursive)
    if not old_counts and not new_counts and not old_skipped \
            and not new_skipped:
        print("error: no files matching %s in either folder" % args.pattern)
        return 1

    # A file that failed to read on either side is excluded from
    # every category; its note goes to stderr below.
    failed = {name for name, _r in old_skipped}
    failed |= {name for name, _r in new_skipped}
    for name in failed:
        old_counts.pop(name, None)
        new_counts.pop(name, None)

    matched_names = sorted(set(old_counts) & set(new_counts))
    rows = []
    unchanged = []
    unchanged_total = 0
    for name in matched_names:
        before = old_counts[name]
        after = new_counts[name]
        if after == before:
            unchanged.append(name)
            unchanged_total += before
        else:
            rows.append((name, before, after))
    added = [(name, new_counts[name])
             for name in sorted(set(new_counts) - set(old_counts))]
    removed = [(name, old_counts[name])
               for name in sorted(set(old_counts) - set(new_counts))]

    total_before = sum(b for _n, b, _a in rows) \
        + sum(w for _n, w in removed) + unchanged_total
    total_after = sum(a for _n, _b, a in rows) \
        + sum(w for _n, w in added) + unchanged_total

    print_report(args.old, args.new, "folders", args.pattern,
                 args.recursive, rows, added, removed, unchanged,
                 total_before, total_after)

    for name, reason in old_skipped:
        print("note: skipped %s in old (%s)" % (name, reason),
              file=sys.stderr)
    for name, reason in new_skipped:
        print("note: skipped %s in new (%s)" % (name, reason),
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
