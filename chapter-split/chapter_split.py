#!/usr/bin/env python3
"""ChapterSplit: split a one-file Markdown manuscript into per-chapter
files on H1 headings (or H2 headings with --level 2) and print a
manifest whose word counts tie out exactly to the whole-file count.

Usage:
    python3 chapter_split.py <manuscript.md> [--out DIR]
                             [--level 1|2] [--force]

Stdlib only. See README.md for the frontmatter rule, the tie-out
rule, and the no-overwrite rule.

Word counting is copied from DraftGauge (batch23/draft-gauge) so the
rules are identical: YAML frontmatter is excluded, fenced code blocks
are removed, link syntax keeps its link text (the URL is not counted),
images count zero, and a word is a whitespace-separated token that
contains at least one alphanumeric character.
"""

import argparse
import re
import sys
from pathlib import Path

HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+(.*))?$")


# --- Counting functions copied from DraftGauge (do not edit lightly) ---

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


# --- Splitting ---

def split_frontmatter(text):
    """Return (frontmatter_text_or_None, body_text).

    Mirrors strip_frontmatter: a frontmatter block exists only when
    the first line is --- and a closing --- or ... line follows.
    The returned frontmatter text keeps its delimiter lines verbatim.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return "\n".join(lines[:i + 1]), "\n".join(lines[i + 1:])
    return None, text


def slugify(text, fallback):
    """Filesystem-safe slug from heading text."""
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower())
    slug = slug.strip("-")[:50].strip("-")
    return slug or fallback


def find_split_lines(body_lines, level):
    """Indices of body lines that start a new chapter at the given level.

    Fence state is tracked line by line with the same rule the
    counting code uses (a line whose stripped form starts with ```
    toggles the fence), so a heading inside a fenced code block is
    never a split point.
    """
    splits = []
    in_fence = False
    for idx, line in enumerate(body_lines):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == level:
            splits.append(idx)
    return splits


def build_segments(body_text, level):
    """Split body text into (preface_lines, chapter_segments).

    Each chapter segment is a dict with 'title' and 'lines'; its
    first line is its heading line. Preface lines are the lines
    before the first heading at the split level (possibly empty).
    """
    lines = body_text.splitlines()
    splits = find_split_lines(lines, level)
    if not splits:
        return lines, []
    preface = lines[:splits[0]]
    chapters = []
    for pos, start in enumerate(splits):
        end = splits[pos + 1] if pos + 1 < len(splits) else len(lines)
        m = HEADING_RE.match(lines[start])
        title = (m.group(2) or "").strip() if m else ""
        chapters.append({"title": title, "lines": lines[start:end]})
    return preface, chapters


def join_lines(lines):
    text = "\n".join(lines)
    return text + "\n" if text else ""


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="chapter_split.py",
        description="Split a Markdown manuscript into per-chapter "
        "files on H1 headings (or H2 with --level 2) and print a "
        "manifest whose word counts tie out exactly.")
    parser.add_argument("input", help="the manuscript Markdown file")
    parser.add_argument("--out", default=None,
                        help="output folder (default: a chapters "
                        "folder next to the input file)")
    parser.add_argument("--level", type=int, choices=(1, 2), default=1,
                        help="heading level to split on (default 1)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite existing chapter files")
    args = parser.parse_args(argv)

    in_path = Path(args.input)
    if not in_path.is_file():
        print("error: input file not found: %s" % args.input,
              file=sys.stderr)
        return 1
    try:
        text = in_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print("error: cannot decode as UTF-8: %s" % args.input,
              file=sys.stderr)
        return 1
    except OSError as exc:
        print("error: cannot read input file: %s (%s)"
              % (args.input, exc.strerror or exc), file=sys.stderr)
        return 1

    out_dir = Path(args.out) if args.out else in_path.parent / "chapters"
    if out_dir.exists() and not out_dir.is_dir():
        print("error: output path is not a folder: %s" % out_dir,
              file=sys.stderr)
        return 1

    frontmatter, body = split_frontmatter(text)
    whole_words = count_body_words(strip_frontmatter(text))

    preface_lines, chapters = build_segments(body, args.level)

    # Plan every output file before writing anything.
    # Each entry: (filename, file_content, counted_body_text).
    planned = []
    no_chapters = not chapters
    if no_chapters:
        stem_slug = slugify(in_path.stem, "manuscript")
        planned.append(("01-%s.md" % stem_slug, text, body))
    else:
        if any(line.strip() for line in preface_lines):
            planned.append(("00-preface.md", join_lines(preface_lines),
                            "\n".join(preface_lines)))
        for num, seg in enumerate(chapters, start=1):
            slug = slugify(seg["title"], "chapter-%d" % num)
            content = join_lines(seg["lines"])
            if num == 1 and frontmatter is not None:
                content = frontmatter + "\n" + content
            planned.append(("%02d-%s.md" % (num, slug), content,
                            "\n".join(seg["lines"])))

    # No-overwrite rule: check all targets before writing any file.
    if not args.force:
        for name, _content, _counted in planned:
            target = out_dir / name
            if target.exists():
                print("error: file exists (use --force to overwrite): %s"
                      % target, file=sys.stderr)
                return 1

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, content, _counted in planned:
            (out_dir / name).write_text(content, encoding="utf-8")
    except OSError as exc:
        print("error: cannot write output: %s (%s)"
              % (out_dir, exc.strerror or exc), file=sys.stderr)
        return 1

    # Word counts. A chapter count is the DraftGauge count of the
    # chapter's own body text, heading line included: the counter
    # strips the # markers and counts the heading text as words,
    # exactly as it does in the whole file. Frontmatter is excluded
    # from every count (it is removed before counting), and fenced
    # code is excluded on both sides. Split points are never inside
    # a fence, so the fence state at the start of every segment is
    # "outside a fence" in both the whole file and the segment, and
    # the segment counts therefore sum to the whole-file count by
    # construction. The named adjustments below are all 0 and say why.
    rows = []
    for name, _content, counted in planned:
        rows.append((name, count_body_words(counted)))
    chapters_sum = sum(n for _name, n in rows)

    print("ChapterSplit manifest: %s" % in_path.name)
    print("split level: H%d" % args.level)
    print("output folder: %s" % out_dir)
    if no_chapters:
        print("no chapters found: no H%d headings; wrote a single "
              "copy of the whole file" % args.level)
    for name, words in rows:
        print("%s: %d words" % (name, words))
    print("tie-out:")
    print("chapters sum: %d words" % chapters_sum)
    print("adjustment (chapter headings): 0 words (heading text is "
          "counted inside each chapter count, as in the whole file, "
          "so no adjustment is needed)")
    if frontmatter is not None:
        print("adjustment (frontmatter): 0 words (frontmatter is "
              "kept with chapter 1 and excluded by the counting "
              "rules on both sides)")
    else:
        print("adjustment (frontmatter): 0 words (no frontmatter "
              "present)")
    print("adjustment (fenced code blocks): 0 words (fenced code is "
          "excluded by the counting rules on both sides)")
    print("whole-file count: %d words" % whole_words)
    difference = whole_words - chapters_sum
    if difference == 0:
        print("tie-out: counts tie out exactly (difference 0)")
    else:
        print("tie-out: MISMATCH (difference %d)" % difference)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
