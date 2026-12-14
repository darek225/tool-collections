#!/usr/bin/env python3
"""BreakMap: map scene break positions per chapter of a manuscript.

Usage:
    python3 break_map.py <file-or-folder>

Input is a single manuscript file (.md or .txt) or a folder of
chapter files (.md and .txt). The report goes to stdout.

Scene break convention: within a chapter body, after frontmatter
and fenced-code removal, a line whose entire content, ignoring
spaces, is either three or more asterisks (*** or * * *) or the
hash marker ### (or # # #) is a scene break.

For each chapter the report gives the total word count, each break
position as a percent of the chapter word count (words before the
break divided by total words times 100, one decimal, rounded half
up), and the segment lengths: the word counts of the text runs
between consecutive breaks, including the run before the first
break and after the last break. Segment lengths include 0-word
segments, so they always sum exactly to the chapter total.

Standard library only.
"""

import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+(.*))?$")


# --- Counting functions copied verbatim from
# SceneLedger (batch38/scene-ledger/scene_ledger.py) ---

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



# --- Splitting helpers copied verbatim from SceneLedger ---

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



# --- Scene break and chapter loading copied verbatim from SceneLedger ---

def is_scene_break(line):
    """True when a line is a scene break under the one convention.

    The line's entire content, ignoring spaces, must be either
    three or more asterisks or exactly the hash marker ###.
    """
    compact = "".join(line.split())
    if compact == "###":
        return True
    return len(compact) >= 3 and set(compact) == {"*"}
def chapter_sort_key(path):
    """Numeric prefix first when present, then file name."""
    m = re.match(r"(\d+)", path.name)
    return (int(m.group(1)) if m else 10 ** 9, path.name.lower())
def load_chapters(input_path):
    """Return a list of (chapter_name, body_text) pairs."""
    p = Path(input_path)
    if p.is_dir():
        files = [f for f in p.iterdir()
                 if f.is_file() and f.suffix.lower() in (".md", ".txt")]
        files = sorted(files, key=chapter_sort_key)
        if not files:
            raise ValueError("no .md or .txt chapter files found in folder: %s" % input_path)
        chapters = []
        for f in files:
            text = f.read_text(encoding="utf-8")
            chapters.append((f.name, strip_frontmatter(text)))
        return chapters
    if p.is_file():
        if p.suffix.lower() not in (".md", ".txt"):
            raise ValueError("input file must be .md or .txt: %s" % input_path)
        text = p.read_text(encoding="utf-8")
        body = strip_frontmatter(text)
        preface_lines, segments = build_segments(body, 1)
        if not segments:
            return [(p.stem, body)]
        chapters = []
        preface_text = "\n".join(preface_lines)
        if count_body_words(preface_text) > 0:
            chapters.append(("Preface", preface_text))
        for pos, seg in enumerate(segments, start=1):
            title = seg["title"] or ("Chapter %d" % pos)
            chapters.append((title, "\n".join(seg["lines"])))
        return chapters
    raise ValueError("input not found: %s" % input_path)


# --- BreakMap analysis ---

def percent_of(words_before, total):
    """Percent of total, one decimal, rounded half up."""
    value = (Decimal(words_before * 100) / Decimal(total)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP)
    return str(value)


def analyze_chapter(name, body_text):
    """Break positions and segment lengths for one chapter.

    body_text has frontmatter removed. Fenced code blocks are
    removed before splitting, so a break marker inside a fenced
    block never counts. Segment lengths include 0-word segments
    and sum exactly to the chapter total.
    """
    total = count_body_words(body_text)
    if total == 0:
        return {"name": name, "total": 0, "positions": [], "segments": [0]}
    text = strip_fenced_code_blocks(body_text)
    segments = []
    current = []
    for line in text.splitlines():
        if is_scene_break(line):
            segments.append(current)
            current = []
        else:
            current.append(line)
    segments.append(current)
    counts = [count_body_words("\n".join(seg)) for seg in segments]
    positions = []
    running = 0
    for count in counts[:-1]:
        running += count
        positions.append(percent_of(running, total))
    return {"name": name, "total": total, "positions": positions,
            "segments": counts}


def build_report(input_label, chapters):
    stats = [analyze_chapter(name, body) for name, body in chapters]
    out = []
    out.append("BreakMap report")
    out.append("Input: %s" % input_label)
    out.append("Scene break convention: a line whose entire content, ignoring spaces, is three or more asterisks (*** or * * *) or the hash marker ### (or # # #) marks a scene break.")
    out.append("Positions are percents of word count, not page position: words before the break divided by total chapter words times 100, one decimal, rounded half up.")
    out.append("Segment rule: segment lengths are the word counts of the text runs between consecutive breaks, including the run before the first break and after the last break; 0-word segments are listed, so segment lengths sum exactly to the chapter total.")
    out.append("")
    for s in stats:
        seg_text = ", ".join(str(c) for c in s["segments"])
        if s["positions"]:
            pos_text = ", ".join(p + "%" for p in s["positions"])
            out.append("%s: %d words | breaks at %s | segments: %s" % (
                s["name"], s["total"], pos_text, seg_text))
        else:
            out.append("%s: %d words | no breaks | segments: %s" % (
                s["name"], s["total"], seg_text))
    total_words = sum(s["total"] for s in stats)
    total_breaks = sum(len(s["positions"]) for s in stats)
    out.append("TOTAL: %d chapters, %d words, %d breaks" % (
        len(stats), total_words, total_breaks))
    return "\n".join(out) + "\n"


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("error: usage: python3 break_map.py <file-or-folder>", file=sys.stderr)
        return 2
    try:
        chapters = load_chapters(args[0])
    except UnicodeDecodeError:
        print("error: cannot decode as UTF-8: %s" % args[0], file=sys.stderr)
        return 2
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read input: %s (%s)" % (args[0], exc.strerror or exc), file=sys.stderr)
        return 2
    if not chapters:
        print("error: no chapters found in input: %s" % args[0], file=sys.stderr)
        return 2
    sys.stdout.write(build_report(args[0], chapters))
    return 0


if __name__ == "__main__":
    sys.exit(main())
