#!/usr/bin/env python3
"""DialogueShare: report dialogue versus narration words per chapter.

Usage:
    python3 dialogue_share.py <file-or-folder>

Input is a single manuscript file (.md or .txt) or a folder of
chapter files (.md and .txt). The report goes to stdout.

Quote convention: straight double quotes (") toggle dialogue
open and closed; curly double quotes (U+201C opens, U+201D closes)
also mark dialogue. Single quotes are never dialogue delimiters.
Narration words are derived as total words minus dialogue words,
so every chapter ties out exactly.

Standard library only.
"""

import re
import sys
from pathlib import Path

HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+(.*))?$")


# --- Counting and splitting functions copied verbatim from
# ChapterSplit (batch30/chapter-split/chapter_split.py) ---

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


# --- Splitting helpers copied verbatim from ChapterSplit ---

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


# --- Dialogue scanning ---

OPEN_CURLY = "\u201c"
CLOSE_CURLY = "\u201d"


def scan_dialogue(normalized):
    """Scan normalized text and return (dialogue_words, open_line).

    normalized is the text after strip_frontmatter and
    strip_markdown, which is the same text the word counter sees.
    open_line is the 1-based line number, counted in normalized,
    of a quotation mark that opened dialogue and never closed,
    or None when every opening is closed. The contents of an
    unclosed span still count as dialogue words.
    """
    spans = []
    current = []
    in_dialogue = False
    open_line = None
    line = 1
    for ch in normalized:
        if ch == "\n":
            if in_dialogue:
                current.append(ch)
            line += 1
            continue
        if ch == '"':
            if in_dialogue:
                spans.append("".join(current))
                current = []
                in_dialogue = False
                open_line = None
            else:
                in_dialogue = True
                open_line = line
            continue
        if ch == OPEN_CURLY:
            if not in_dialogue:
                in_dialogue = True
                open_line = line
                continue
            current.append(ch)
            continue
        if ch == CLOSE_CURLY:
            if in_dialogue:
                spans.append("".join(current))
                current = []
                in_dialogue = False
                open_line = None
                continue
            continue
        if in_dialogue:
            current.append(ch)
    if in_dialogue:
        spans.append("".join(current))
    dialogue = sum(count_words(span) for span in spans)
    return dialogue, open_line


def analyze_chapter(name, body_text):
    """Stats for one chapter. body_text has frontmatter removed."""
    total = count_body_words(body_text)
    normalized = strip_markdown(body_text)
    dialogue, open_line = scan_dialogue(normalized)
    narration = total - dialogue
    if total > 0:
        percent = dialogue / total * 100
    else:
        percent = None
    return {
        "name": name,
        "total": total,
        "dialogue": dialogue,
        "narration": narration,
        "percent": percent,
        "unbalanced_line": open_line,
    }


def format_percent(percent):
    if percent is None:
        return "-"
    return "%.1f%%" % percent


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


def build_report(input_label, chapters):
    stats = [analyze_chapter(name, body) for name, body in chapters]
    out = []
    out.append("DialogueShare report")
    out.append("Input: %s" % input_label)
    out.append("Quote convention: double quotes counted (straight double quotes toggle dialogue open and closed; curly double quotes U+201C opens and U+201D closes); single quotes are not dialogue delimiters.")
    out.append("Narration: narration words are derived as total words minus dialogue words, so each chapter ties out exactly.")
    out.append("")
    total_all = sum(s["total"] for s in stats)
    dialogue_all = sum(s["dialogue"] for s in stats)
    narration_all = total_all - dialogue_all
    any_approx = any(s["unbalanced_line"] is not None for s in stats)
    for s in stats:
        out.append("%s: total %d words, dialogue %d words, narration %d words, dialogue %s" % (
            s["name"], s["total"], s["dialogue"], s["narration"],
            format_percent(s["percent"])))
        if s["unbalanced_line"] is not None:
            out.append("  flag: unbalanced quote opened on line %d in the normalized text (after frontmatter and fenced-code removal); counts are APPROXIMATE" % s["unbalanced_line"])
    overall = (dialogue_all / total_all * 100) if total_all > 0 else None
    total_line = "TOTAL: total %d words, dialogue %d words, narration %d words, dialogue %s" % (
        total_all, dialogue_all, narration_all, format_percent(overall))
    if any_approx:
        total_line += " (includes APPROXIMATE chapter counts)"
    out.append(total_line)
    with_words = [s for s in stats if s["total"] > 0]
    if len(with_words) == 1:
        out.append("Only one chapter has words, so there is no highest/lowest comparison.")
    elif not with_words:
        out.append("No chapter has words, so there is no highest/lowest comparison.")
    else:
        highest = with_words[0]
        lowest = with_words[0]
        for s in with_words[1:]:
            if s["percent"] > highest["percent"]:
                highest = s
            if s["percent"] < lowest["percent"]:
                lowest = s
        out.append("Highest dialogue share: %s (%s); lowest dialogue share: %s (%s)" % (
            highest["name"], format_percent(highest["percent"]),
            lowest["name"], format_percent(lowest["percent"])))
    return "\n".join(out) + "\n"


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("error: usage: python3 dialogue_share.py <file-or-folder>", file=sys.stderr)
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
    sys.stdout.write(build_report(args[0], chapters))
    return 0


if __name__ == "__main__":
    sys.exit(main())
