#!/usr/bin/env python3
"""PodcastChapterCheck: validate a podcast chapters file against the real
duration of the episode audio, read with ffprobe.

Single file, Python 3 standard library only, plus an ffprobe subprocess
call. No network, no accounts.
"""

import argparse
import os
import re
import subprocess
import sys

TIMESTAMP_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")

FFPROBE_TIMEOUT_SECONDS = 30


def parse_timestamp(token):
    """Return start seconds for a timestamp token, or None if it does not
    parse. Accepted forms: M:SS, MM:SS, H:MM:SS, HH:MM:SS. In the two-part
    form the first part is minutes. Minutes and seconds parts must be
    0-59; hours may be any value the form allows (1 or 2 digits)."""
    match = TIMESTAMP_RE.match(token)
    if not match:
        return None
    first, second, third = match.groups()
    if third is None:
        minutes = int(first)
        seconds = int(second)
        if minutes > 59 or seconds > 59:
            return None
        return minutes * 60 + seconds
    hours = int(first)
    minutes = int(second)
    seconds = int(third)
    if minutes > 59 or seconds > 59:
        return None
    return hours * 3600 + minutes * 60 + seconds


def fmt_hms(seconds):
    """Format seconds as H:MM:SS."""
    total = int(round(seconds))
    if total < 0:
        return "-" + fmt_hms(-seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return "%d:%02d:%02d" % (hours, minutes, secs)


def fmt_ts(seconds):
    """Format a chapter start as M:SS, or H:MM:SS at one hour and up."""
    total = int(round(seconds))
    if total < 0:
        return "-" + fmt_ts(-seconds)
    if total >= 3600:
        return fmt_hms(total)
    return "%d:%02d" % (total // 60, total % 60)


def get_duration(audio_path):
    """Return the episode duration in seconds from ffprobe, or None on
    any failure. Uses the subprocess list form with a timeout."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        audio_path,
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=FFPROBE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def parse_chapters(lines):
    """Parse chapters file lines. Returns (chapters, unparseable), where
    chapters is a list of dicts with line_no, start, token, title, and
    unparseable is a list of (line_no, raw_text). Blank lines and lines
    starting with # are skipped."""
    chapters = []
    unparseable = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        token = parts[0]
        title = parts[1].strip() if len(parts) > 1 else ""
        start = parse_timestamp(token)
        if start is None:
            unparseable.append((line_no, stripped))
            continue
        chapters.append({
            "line_no": line_no,
            "start": start,
            "token": token,
            "title": title,
        })
    return chapters, unparseable


def describe(chapter):
    title = chapter["title"] if chapter["title"] else "(no title)"
    return 'line %d, %s "%s"' % (chapter["line_no"], chapter["token"], title)


def run_checks(chapters, unparseable, duration, start_tolerance,
               max_gap_seconds, min_tail):
    """Run every check. Returns a list of (group_name, message) flags in
    a fixed group order."""
    flags = []

    # Unparseable lines: listed by line number, never guessed.
    for line_no, raw in unparseable:
        flags.append(("UNPARSEABLE",
                      'line %d: "%s"' % (line_no, raw)))

    if chapters:
        # 1. First chapter at or near 0:00.
        first = chapters[0]
        if first["start"] > start_tolerance:
            flags.append(("START",
                          "%s: first chapter starts %ss after 0:00, over "
                          "the %ss start tolerance"
                          % (describe(first), first["start"],
                             start_tolerance)))

        # 2. Increasing order, and 4. Gaps between consecutive starts.
        for prev, cur in zip(chapters, chapters[1:]):
            if cur["start"] <= prev["start"]:
                flags.append(("ORDER",
                              "%s: start %s is not after the previous "
                              "chapter start %s (line %d)"
                              % (describe(cur), fmt_ts(cur["start"]),
                                 fmt_ts(prev["start"]), prev["line_no"])))
            gap = cur["start"] - prev["start"]
            if gap > max_gap_seconds:
                flags.append(("GAP",
                              "%s: %ss gap since the previous chapter "
                              "(line %d), over the max gap"
                              % (describe(cur), gap, prev["line_no"])))

        # 3. Within duration.
        for chapter in chapters:
            if chapter["start"] >= duration:
                flags.append(("PAST END",
                              "%s: start %s is at or past the episode end "
                              "%s"
                              % (describe(chapter), fmt_ts(chapter["start"]),
                                 fmt_hms(duration))))

        # 5. Tail: from the last chapter start to the episode end.
        last = chapters[-1]
        tail = duration - last["start"]
        if tail < min_tail:
            flags.append(("TAIL",
                          "%s: last chapter leaves %ss of episode after "
                          "its start, under the %ss min tail"
                          % (describe(last), int(round(tail)), min_tail)))
        if tail > max_gap_seconds:
            flags.append(("GAP",
                          "final stretch: %ss from the last chapter (%s) "
                          "to the end of the episode, over the max gap, "
                          "with no chapters in it"
                          % (int(round(tail)), describe(last))))

        # 6. Duplicate timestamps, listed explicitly.
        seen = {}
        for chapter in chapters:
            if chapter["start"] in seen:
                first_seen = seen[chapter["start"]]
                flags.append(("DUPLICATE",
                              "%s: same start %s as line %d"
                              % (describe(chapter),
                                 fmt_ts(chapter["start"]),
                                 first_seen["line_no"])))
            else:
                seen[chapter["start"]] = chapter

    group_order = ["UNPARSEABLE", "START", "ORDER", "PAST END", "GAP",
                   "TAIL", "DUPLICATE"]
    flags.sort(key=lambda item: group_order.index(item[0]))
    return flags


def build_report(audio_path, chapters_path, duration, chapters,
                 unparseable, flags, start_tolerance, max_gap_minutes,
                 min_tail):
    lines = []
    lines.append("PodcastChapterCheck report")
    lines.append("Audio: %s" % audio_path)
    lines.append("Chapters: %s" % chapters_path)
    lines.append("Episode duration: %s" % fmt_hms(duration))
    lines.append("Chapter count: %d" % len(chapters))
    lines.append("Unparseable lines: %d" % len(unparseable))
    lines.append("Settings: start tolerance %ss, max gap %s min, "
                 "min tail %ss"
                 % (start_tolerance, max_gap_minutes, min_tail))
    lines.append("")
    lines.append("Flags: %d" % len(flags))
    if flags:
        current_group = None
        group_counts = {}
        for group, _message in flags:
            group_counts[group] = group_counts.get(group, 0) + 1
        for group, message in flags:
            if group != current_group:
                current_group = group
                lines.append("")
                lines.append("%s (%d)" % (group, group_counts[group]))
            lines.append("- %s" % message)
    lines.append("")
    if flags:
        lines.append("Verdict: %d flags" % len(flags))
    else:
        lines.append("Verdict: OK (no flags)")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a podcast chapters file against the real "
                    "duration of the episode audio (from ffprobe).")
    parser.add_argument("audio", help="episode audio file (any format "
                                      "ffprobe reads)")
    parser.add_argument("chapters", help="chapters text file, one "
                                         "chapter per line")
    parser.add_argument("--start-tolerance", type=int, default=5,
                        help="seconds from 0:00 the first chapter may "
                             "start within (default 5)")
    parser.add_argument("--max-gap", type=float, default=20,
                        help="max minutes allowed between consecutive "
                             "chapter starts (default 20)")
    parser.add_argument("--min-tail", type=int, default=30,
                        help="min seconds of episode that must remain "
                             "after the last chapter start (default 30)")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.audio):
        print("error: audio file not found: %s" % args.audio,
              file=sys.stderr)
        return 1
    if not os.path.isfile(args.chapters):
        print("error: chapters file not found: %s" % args.chapters,
              file=sys.stderr)
        return 1

    duration = get_duration(args.audio)
    if duration is None:
        print("error: ffprobe could not read a duration from: %s"
              % args.audio, file=sys.stderr)
        return 1

    try:
        with open(args.chapters, "r", encoding="utf-8",
                  errors="replace") as handle:
            chapter_lines = handle.readlines()
    except OSError:
        print("error: chapters file could not be read: %s" % args.chapters,
              file=sys.stderr)
        return 1

    chapters, unparseable = parse_chapters(chapter_lines)
    max_gap_seconds = args.max_gap * 60
    flags = run_checks(chapters, unparseable, duration,
                       args.start_tolerance, max_gap_seconds, args.min_tail)
    report = build_report(args.audio, args.chapters, duration, chapters,
                          unparseable, flags, args.start_tolerance,
                          args.max_gap, args.min_tail)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
