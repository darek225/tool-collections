#!/usr/bin/env python3
"""ChapterMeter: per-file word counts, targets, progress bars, reading time.

Usage:
    python3 chapter_meter.py <folder> [--target N] [--chapter-target N] [--wpm N]

Stdlib only. See README.md for the exact counting rules.
"""

import argparse
import os
import re
import sys

BAR_WIDTH = 20
MANUSCRIPT_EXTS = (".md", ".txt")
TARGETS_FILENAME = "targets.txt"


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


def count_file_words(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    text = strip_frontmatter(text)
    if path.lower().endswith(".md"):
        text = strip_markdown(text)
    return count_words(text)


def load_targets(folder):
    """Read targets.txt ('filename: N' per line). Returns {} if absent."""
    targets = {}
    path = os.path.join(folder, TARGETS_FILENAME)
    if not os.path.isfile(path):
        return targets
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or ":" not in line:
                continue
            name, _, value = line.partition(":")
            try:
                targets[name.strip()] = int(value.strip())
            except ValueError:
                continue
    return targets


def effective_target(filename, per_file_targets, chapter_target):
    """Precedence: targets.txt per-file entry beats --chapter-target."""
    if filename in per_file_targets:
        return per_file_targets[filename]
    return chapter_target


def percent_for(words, target, total_words):
    """Percent vs target when one applies, else the share of the total."""
    if target:
        return words * 100.0 / target
    if total_words:
        return words * 100.0 / total_words
    return 0.0


def make_bar(percent):
    filled = int(round(percent * BAR_WIDTH / 100.0))
    filled = max(0, min(BAR_WIDTH, filled))
    return "#" * filled + "-" * (BAR_WIDTH - filled)


def reading_time_str(total_words, wpm):
    minutes = int(round(total_words / float(wpm)))
    return "%dh %dm" % (minutes // 60, minutes % 60)


def list_manuscript_files(folder):
    names = [
        name
        for name in os.listdir(folder)
        if name.lower().endswith(MANUSCRIPT_EXTS)
        and os.path.isfile(os.path.join(folder, name))
    ]
    return sorted(names)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="chapter_meter.py",
        description="Word counts, targets, progress bars and reading time "
        "for a folder of manuscript files.",
    )
    parser.add_argument("folder", help="folder holding .md and .txt files")
    parser.add_argument("--target", type=int, default=None,
                        help="total-book word target")
    parser.add_argument("--chapter-target", type=int, default=None,
                        help="word target applied to every chapter")
    parser.add_argument("--wpm", type=int, default=200,
                        help="reading speed in words per minute (default 200)")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.folder):
        print("error: folder not found: %s" % args.folder)
        return 1
    if args.wpm <= 0:
        print("error: --wpm must be a positive number")
        return 1

    names = list_manuscript_files(args.folder)
    if not names:
        print("error: no .md or .txt manuscript files in %s" % args.folder)
        return 1

    per_file_targets = load_targets(args.folder)
    rows = []
    for name in names:
        words = count_file_words(os.path.join(args.folder, name))
        target = effective_target(name, per_file_targets, args.chapter_target)
        rows.append((name, words, target))

    total_words = sum(words for _, words, _ in rows)

    name_w = max(len("file"), max(len(name) for name, _, _ in rows))
    words_w = max(len("words"), max(len(str(words)) for _, words, _ in rows))
    target_w = max(len("target"), max(len(str(t)) if t else 1 for _, _, t in rows))

    print("%-*s  %*s  %*s  %-20s  %s" % (name_w, "file", words_w, "words",
                                         target_w, "target", "bar", "percent"))
    for name, words, target in rows:
        pct = percent_for(words, target, total_words)
        target_s = str(target) if target else "-"
        print("%-*s  %*d  %*s  %s  %.1f%%" % (
            name_w, name, words_w, words, target_w, target_s,
            make_bar(pct), pct))

    parts = ["total words: %d" % total_words]
    if args.target:
        parts.append("total target: %d" % args.target)
        parts.append("overall: %.1f%%" % (total_words * 100.0 / args.target))
    parts.append("reading time: %s" % reading_time_str(total_words, args.wpm))
    print(" | ".join(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
