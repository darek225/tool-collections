#!/usr/bin/env python3
"""PlaylistRuntime: print a runtime table for a set of media files.

Durations come from ffprobe (format duration), one subprocess call
per file, in list form with no shell. Input is either a folder of
media files or a text playlist file with one path per line.
"""

import argparse
import math
import os
import re
import shutil
import subprocess
import sys

MEDIA_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".ogg",
                    ".mp4", ".mkv"}

ROUNDING_RULE = (
    "Rounding rule: each duration is the ffprobe format duration "
    "rounded to the nearest whole second (half up); the total and "
    "the target check use these rounded durations, so the printed "
    "numbers are self-consistent."
)


def format_duration(seconds):
    """Whole seconds as M:SS under one hour, H:MM:SS at or above."""
    seconds = int(seconds)
    if seconds < 3600:
        return "%d:%02d" % (seconds // 60, seconds % 60)
    return "%d:%02d:%02d" % (seconds // 3600,
                             (seconds % 3600) // 60,
                             seconds % 60)


def round_half_up(value):
    return int(math.floor(value + 0.5))


def parse_target(text):
    """Parse a target slot length into whole seconds.

    Accepted forms: a plain number of seconds ("90"), a number with
    a unit suffix ("45s", "30m", "1h"), unit combinations
    ("1h30m", "1m30s"), and colon forms ("25:30" is MM:SS,
    "1:02:03" is H:MM:SS). Returns None when the text matches none
    of these.
    """
    text = text.strip()
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        return int(text)
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text)
    if m and any(m.groups()):
        hours, minutes, seconds = (int(g) if g else 0
                                   for g in m.groups())
        return hours * 3600 + minutes * 60 + seconds
    m = re.fullmatch(r"(\d+):([0-5]\d)(?::([0-5]\d))?", text)
    if m:
        first, second, third = m.groups()
        if third is not None:
            return int(first) * 3600 + int(second) * 60 + int(third)
        return int(first) * 60 + int(second)
    return None


def probe_duration(path):
    """Return (rounded_seconds, None) or (None, reason)."""
    if not os.path.isfile(path):
        return None, "file not found"
    cmd = ["ffprobe", "-v", "error",
           "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1",
           path]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=60)
    except OSError:
        return None, "ffprobe could not be run"
    except subprocess.TimeoutExpired:
        return None, "ffprobe timed out"
    raw = proc.stdout.strip()
    try:
        duration = float(raw)
    except ValueError:
        return None, "ffprobe could not read a duration"
    if proc.returncode != 0 or duration < 0:
        return None, "ffprobe could not read a duration"
    return round_half_up(duration), None


def collect_from_folder(folder):
    names = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if os.path.isfile(full) and \
                os.path.splitext(name)[1].lower() in MEDIA_EXTENSIONS:
            names.append(name)
    names.sort()
    return [os.path.join(folder, name) for name in names]


def collect_from_playlist(playlist_path):
    base = os.path.dirname(os.path.abspath(playlist_path))
    paths = []
    with open(playlist_path, "r", encoding="utf-8",
              errors="replace") as handle:
        for line in handle:
            entry = line.strip()
            if not entry or entry.startswith("#"):
                continue
            if os.path.isabs(entry):
                paths.append(entry)
            else:
                near = os.path.join(base, entry)
                if os.path.exists(near):
                    paths.append(near)
                else:
                    paths.append(entry)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="playlist_runtime.py",
        description="Print a runtime table for media files "
                    "using ffprobe.")
    parser.add_argument(
        "source",
        help="a folder of media files, or a text playlist file "
             "with one path per line")
    parser.add_argument(
        "--target", metavar="LEN", default=None,
        help="target slot length, e.g. 90, 45s, 30m, 1h, 1h30m, "
             "25:30, or 1:02:03")
    parser.add_argument(
        "--sort", choices=["name"], default=None,
        help="sort the file list by name; folder input is already "
             "in name order, so this only reorders playlist input")
    args = parser.parse_args(argv)

    target_seconds = None
    if args.target is not None:
        target_seconds = parse_target(args.target)
        if target_seconds is None:
            print("error: could not parse --target %r (accepted: "
                  "90, 45s, 30m, 1h, 1h30m, 25:30, 1:02:03)"
                  % args.target, file=sys.stderr)
            return 2

    if os.path.isdir(args.source):
        mode = "folder"
        paths = collect_from_folder(args.source)
    elif os.path.isfile(args.source):
        mode = "playlist"
        try:
            paths = collect_from_playlist(args.source)
        except OSError as exc:
            print("error: could not read playlist: %s" % exc,
                  file=sys.stderr)
            return 2
    else:
        print("error: %s is neither a folder nor a playlist file"
              % args.source, file=sys.stderr)
        return 2

    if args.sort == "name":
        paths = sorted(paths,
                       key=lambda p: os.path.basename(p).lower())

    ffprobe_ok = shutil.which("ffprobe") is not None

    readable = []   # (name, rounded_seconds)
    unreadable = []  # (name, reason)
    for path in paths:
        name = os.path.basename(path)
        if not ffprobe_ok:
            unreadable.append((name, "ffprobe not found on PATH"))
            continue
        seconds, reason = probe_duration(path)
        if seconds is None:
            unreadable.append((name, reason))
        else:
            readable.append((name, seconds))

    lines = []
    lines.append("PlaylistRuntime report")
    lines.append("Source: %s %s (%d files)"
                 % (mode, args.source, len(paths)))
    lines.append(ROUNDING_RULE)
    lines.append("")
    name_width = max([len(name) for name, _ in readable] + [4])
    lines.append("%3s  %-*s  %s" % ("#", name_width, "Name",
                                    "Duration"))
    lines.append("%3s  %-*s  %s" % ("---", name_width, "-" * 4,
                                    "--------"))
    for index, (name, seconds) in enumerate(readable, 1):
        lines.append("%3d  %-*s  %s" % (index, name_width, name,
                                        format_duration(seconds)))
    lines.append("")
    total = sum(seconds for _, seconds in readable)
    lines.append("Total runtime: %s (%d readable files)"
                 % (format_duration(total), len(readable)))
    if readable:
        longest = max(readable, key=lambda item: item[1])
        shortest = min(readable, key=lambda item: item[1])
        lines.append("Longest: %s (%s)"
                     % (longest[0], format_duration(longest[1])))
        lines.append("Shortest: %s (%s)"
                     % (shortest[0], format_duration(shortest[1])))
    else:
        lines.append("Longest: none")
        lines.append("Shortest: none")

    if target_seconds is not None:
        lines.append("Target slot: %s" % format_duration(target_seconds))
        diff = total - target_seconds
        if diff > 0:
            lines.append("Target check: over by %d s (%s)"
                         % (diff, format_duration(diff)))
        elif diff < 0:
            lines.append("Target check: fits, under by %d s (%s)"
                         % (-diff, format_duration(-diff)))
        else:
            lines.append("Target check: exact fit (0 s)")

    if unreadable:
        lines.append("")
        lines.append("UNREADABLE (excluded from the total):")
        for name, reason in unreadable:
            lines.append("- %s: %s" % (name, reason))

    print("\n".join(lines))
    if not readable:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
