#!/usr/bin/env python3
"""AdSlotFit: find the chapter boundary where a midroll ad break can land.

Given an episode chapters file and a target midroll time with a tolerance
window, report which chapter boundary inside the window is closest to the
target. Breaks land only on chapter boundaries, never inside a chapter.

Single file, Python 3 standard library only. No network, no accounts.
"""

import argparse
import os
import re
import sys

TIMESTAMP_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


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


def distance_phrase(boundary_start, target):
    distance = abs(boundary_start - target)
    if distance == 0:
        return "0 seconds - at the target"
    if boundary_start < target:
        return "%d seconds before target" % distance
    return "%d seconds after target" % distance


def build_report(chapters_path, chapters, unparseable, target, window):
    low = target - window
    high = target + window
    lines = []
    lines.append("AdSlotFit report")
    lines.append("Chapters: %s" % chapters_path)
    lines.append("Target: %s (%d seconds)" % (fmt_ts(target), target))
    lines.append("Window: %s (%d seconds)" % (fmt_ts(window), window))
    lines.append("Window range: %s to %s (%d to %d seconds)"
                 % (fmt_ts(low), fmt_ts(high), low, high))
    lines.append("Chapter count: %d" % len(chapters))
    lines.append("")
    inside = [c for c in chapters if low <= c["start"] <= high]
    if inside:
        chosen = min(inside,
                     key=lambda c: (abs(c["start"] - target), c["start"]))
        lines.append("Result: FIT - an ad break can land on a chapter "
                     "boundary inside the window")
        lines.append("Boundary: %s (%s)"
                     % (fmt_ts(chosen["start"]), fmt_hms(chosen["start"])))
        lines.append("Chapter: %s" % describe(chosen))
        lines.append("Distance: %s"
                     % distance_phrase(chosen["start"], target))
    else:
        nearest = min(chapters,
                      key=lambda c: (abs(c["start"] - target), c["start"]))
        lines.append("Result: NO FIT - no chapter boundary falls inside "
                     "the window")
        lines.append("Nearest boundary: %s (%s)"
                     % (fmt_ts(nearest["start"]),
                        fmt_hms(nearest["start"])))
        lines.append("Chapter: %s" % describe(nearest))
        lines.append("Distance: %s"
                     % distance_phrase(nearest["start"], target))
    if unparseable:
        lines.append("")
        lines.append("UNPARSEABLE (%d)" % len(unparseable))
        for line_no, raw in unparseable:
            lines.append('- line %d: "%s"' % (line_no, raw))
    return "\n".join(lines) + "\n"


class CleanParser(argparse.ArgumentParser):
    def error(self, message):
        print("error: %s" % message, file=sys.stderr)
        sys.exit(2)


def main(argv=None):
    parser = CleanParser(
        description="Find the chapter boundary where a midroll ad break "
                    "can land, given a target time and a tolerance window.")
    parser.add_argument("chapters", help="chapters text file, one chapter "
                                         "per line")
    parser.add_argument("--target", default=None,
                        help="target midroll time, M:SS or H:MM:SS")
    parser.add_argument("--window", default="3:00",
                        help="tolerance window around the target, M:SS or "
                             "H:MM:SS (default 3:00)")
    args = parser.parse_args(argv)

    if args.target is None:
        print("error: --target is required", file=sys.stderr)
        return 2
    target = parse_timestamp(args.target)
    if target is None:
        print("error: unparseable --target: %s" % args.target,
              file=sys.stderr)
        return 2
    if args.window is not None and args.window.startswith("-"):
        print("error: --window must not be negative: %s" % args.window,
              file=sys.stderr)
        return 2
    window = parse_timestamp(args.window) if args.window is not None else None
    if window is None:
        print("error: unparseable --window: %s" % args.window,
              file=sys.stderr)
        return 2
    if window < 0:
        print("error: --window must not be negative: %s" % args.window,
              file=sys.stderr)
        return 2

    if not os.path.isfile(args.chapters):
        print("error: chapters file not found: %s" % args.chapters,
              file=sys.stderr)
        return 2

    try:
        with open(args.chapters, "r", encoding="utf-8",
                  errors="replace") as handle:
            chapter_lines = handle.readlines()
    except OSError:
        print("error: chapters file could not be read: %s" % args.chapters,
              file=sys.stderr)
        return 2

    chapters, unparseable = parse_chapters(chapter_lines)
    if not chapters:
        print("error: no chapters found in: %s" % args.chapters,
              file=sys.stderr)
        return 2

    report = build_report(args.chapters, chapters, unparseable, target,
                          window)
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
