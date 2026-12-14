#!/usr/bin/env python3
"""SceneCast: build per-scene name rosters from a manuscript.

Usage:
    python3 scene_cast.py <file-or-folder> [--min N]

Input is a single manuscript file, or a folder of chapter files
(.md/.txt). Chapters are the files in collect_files order; a
single-file input is exactly 1 chapter. Scenes are identified as
(chapter file name, scene index within that chapter starting at 1).

Extraction is copied verbatim from CastList: a candidate is a word
of length >= 3 whose first letter is uppercase (letters, optionally
an internal apostrophe). Places and capitalized common words can
appear; the report is a reference to prune, never a verdict.

Scene convention is copied verbatim from SceneLedger: a scene
break is a line whose entire content, ignoring spaces, is three or
more asterisks or exactly ###. Scenes are segments between break
lines after frontmatter and fenced-code removal; a segment with
0 words (per count_body_words) is dropped and never counted; a
chapter with no breaks is one scene.

Chapter presence uses the copied scan() over the chapter files
(whole file text, including frontmatter and fenced code, exactly
as CastList does). --min N (default 3) is the minimum total
mentions (chapter-scan basis) for a name to be reported.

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


def is_scene_break(line):
    """True when a line is a scene break under the one convention.

    The line's entire content, ignoring spaces, must be either
    three or more asterisks or exactly the hash marker ###.
    """
    compact = "".join(line.split())
    if compact == "###":
        return True
    return len(compact) >= 3 and set(compact) == {"*"}


def split_scene_segments(body_text):
    """Kept scene segment texts for one chapter body.

    Frontmatter must already be removed by the caller. Fenced code
    blocks are removed before splitting, segments are split on
    scene break lines, and segments with 0 words (per
    count_body_words) are dropped, matching the emptiness rule of
    SceneLedger's split_scene_word_counts.
    """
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
    kept = []
    for seg in segments:
        seg_text = "\n".join(seg)
        if count_body_words(seg_text) > 0:
            kept.append(seg_text)
    return kept


def scan_text(text):
    """Candidate name counts in one text, using the CastList rule."""
    counts = defaultdict(int)
    for line in text.splitlines():
        for match in WORD_RE.finditer(line):
            word = match.group(0)
            if len(word) >= 3 and word[0].isupper():
                counts[word] += 1
    return counts


def build_report(input_label, minimum, files, occurrences, chapters_scenes):
    """chapters_scenes: list of (file_name, [segment name-count dicts])."""
    reported = {name for name, occ in occurrences.items()
                if len(occ) >= minimum}
    below = len(occurrences) - len(reported)
    total_scenes = sum(len(scenes) for _name, scenes in chapters_scenes)

    # Per-chapter counts on the chapter-scan basis.
    chapter_counts = {}
    for name, occ in occurrences.items():
        per = defaultdict(int)
        for chapter, _lineno in occ:
            per[chapter] += 1
        chapter_counts[name] = per

    # Scene presence per reported name: list of (file_name, scene_index).
    scene_presence = {name: [] for name in reported}
    for fname, scenes in chapters_scenes:
        for idx, counts in enumerate(scenes, start=1):
            for name in counts:
                if name in reported:
                    scene_presence[name].append((fname, idx))

    out = []
    out.append("SceneCast report")
    out.append(f"Input: {input_label}")
    out.append(f"Minimum mentions: {minimum}")
    out.append(f"Files scanned: {len(files)}")
    out.append(f"Total chapters: {len(files)}")
    out.append(f"Total scenes: {total_scenes}")
    out.append(f"Distinct names found: {len(occurrences)}")
    out.append(f"Names below the minimum (fewer than {minimum} mention(s)): {below}")
    out.append("Extraction is heuristic: candidates are capitalized words (length 3 or more, first letter uppercase). Places and capitalized common words can appear. The sheet is a reference to prune, never a verdict.")
    out.append("Scene convention: a line whose entire content, ignoring spaces, is three or more asterisks or exactly ### is a scene break; scenes are the segments between break lines after frontmatter and fenced code removal, and a segment with 0 words is dropped and never counted; a chapter with no breaks is one scene.")
    out.append("")

    out.append("SCENE ROSTERS")
    for fname, scenes in chapters_scenes:
        for idx, counts in enumerate(scenes, start=1):
            roster = {name: c for name, c in counts.items()
                      if name in reported}
            total_mentions = sum(roster.values())
            out.append(f"{fname} scene {idx}: {len(roster)} name(s), {total_mentions} mention(s)")
            for name in sorted(roster, key=lambda n: (-roster[n], n)):
                out.append(f"  {name}: {roster[name]}")
    out.append("")

    out.append("NAMES")
    ordered = sorted(
        reported,
        key=lambda n: (-len(scene_presence[n]), -len(occurrences[n]), n))
    out.append(f"Names reported: {len(ordered)}")
    for idx, name in enumerate(ordered, start=1):
        scenes = scene_presence[name]
        chapters_present = len(chapter_counts[name])
        out.append(f"{idx}. {name}: {len(occurrences[name])} mention(s), {len(scenes)} scene(s), {chapters_present} chapter(s)")
        if scenes:
            scene_list = "; ".join(f"{fname} scene {k}" for fname, k in scenes)
        else:
            scene_list = "none"
        out.append(f"   scenes: {scene_list}")
    out.append("")

    out.append("FINDINGS")
    findings = []
    file_order = {f.name: pos for pos, f in enumerate(files)}
    scenes_by_chapter = {fname: scenes for fname, scenes in chapters_scenes}
    for name in sorted(reported):
        for fname in sorted(chapter_counts[name],
                            key=lambda fn: file_order.get(fn, 0)):
            in_roster = any(name in counts
                            for counts in scenes_by_chapter.get(fname, []))
            if not in_roster:
                findings.append(
                    f"{name}: present in {fname} ({chapter_counts[name][fname]} mention(s)) but in no scene roster")
    if findings:
        out.extend(findings)
    else:
        out.append("Findings: none")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build per-scene name rosters from a manuscript.")
    parser.add_argument("input",
                        help="a manuscript file, or a folder of chapter "
                             "files (.md/.txt)")
    parser.add_argument("--min", type=int, default=3, dest="minimum",
                        help="minimum total mentions for a name to be "
                             "reported (default: 3)")
    args = parser.parse_args(argv)

    if args.minimum < 1:
        print("error: --min must be at least 1", file=sys.stderr)
        return 2

    files = collect_files(args.input)
    if not files:
        print(f"error: no manuscript files found at: {args.input}",
              file=sys.stderr)
        return 2

    occurrences = scan(files)
    chapters_scenes = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        body = strip_frontmatter(text)
        segments = split_scene_segments(body)
        chapters_scenes.append((f.name, [scan_text(seg) for seg in segments]))

    sys.stdout.write(build_report(args.input, args.minimum,
                                  files, occurrences, chapters_scenes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
