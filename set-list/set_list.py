#!/usr/bin/env python3
"""SetList: choose the subset of a media pool that best fills a slot.

Durations come from ffprobe (format duration), one subprocess call
per file, in list form with no shell, exactly as PlaylistRuntime
(batch30) does it. Input is either a folder of media files or a
text playlist file with one path per line.

Selection works in whole seconds (each duration rounded half up).
For pools of up to 24 probed items the subset is chosen by exact
search (dynamic programming over seconds) maximizing filled
seconds; ties break first by fewer items, then by the
lexicographically smallest tuple of item names. For pools over 24
items a greedy longest-first fit runs instead. The report names
which rule ran. Play order is the input order of the chosen items
(folder input means name order).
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

EXACT_LIMIT = 24

ROUNDING_RULE = (
    "Rounding rule: each duration is the ffprobe format duration "
    "rounded to the nearest whole second (half up); all selection "
    "and total math uses these rounded durations, so the printed "
    "numbers are self-consistent."
)

SELECTION_RULE = (
    "Selection rule: for pools of up to 24 probed items, exact "
    "search (dynamic programming over seconds) maximizes filled "
    "seconds, breaking ties by fewer items, then by the "
    "lexicographically smallest tuple of item names; for pools "
    "over 24 items, greedy longest-first fit runs instead."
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
    """Parse a slot length into whole seconds.

    Accepted forms: a plain number of seconds ("90"), a number with
    a unit suffix ("45s", "30m", "1h"), unit combinations
    ("1h30m", "1m30s"), and colon forms ("25:30" is MM:SS,
    "1:02:03" is H:MM:SS). Returns None when the text matches none
    of these. Mirrors PlaylistRuntime's parse_target.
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


# SetList calls the same parser parse_slot; both names are kept so
# the slot wording and the PlaylistRuntime wording both work.
parse_slot = parse_target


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


def select_exact(items, slot):
    """Exact DP over seconds. items is a list of (name, seconds).

    Returns the chosen indices, in input order. Maximizes filled
    seconds; ties break by fewer items, then by the
    lexicographically smallest tuple of item names.
    """
    # dp[s] is (item_count, names_tuple, indices_tuple) for the
    # best solution filling exactly s seconds, or None.
    dp = [None] * (slot + 1)
    dp[0] = (0, (), ())
    for index, (name, seconds) in enumerate(items):
        if seconds <= 0 or seconds > slot:
            continue
        for total in range(slot - seconds, -1, -1):
            prev = dp[total]
            if prev is None:
                continue
            cand = (prev[0] + 1, prev[1] + (name,),
                    prev[2] + (index,))
            current = dp[total + seconds]
            if current is None or cand[:2] < current[:2]:
                dp[total + seconds] = cand
    for total in range(slot, -1, -1):
        if dp[total] is not None:
            return list(dp[total][2])
    return []


def select_greedy(items, slot):
    """Greedy longest-first fit. Returns chosen indices, input order.

    Repeatedly takes the longest remaining item that still fits
    the remaining capacity; duration ties break by the smallest
    item name, then by input order, so the result is
    deterministic.
    """
    remaining = list(range(len(items)))
    capacity = slot
    chosen = []
    while True:
        fitting = [i for i in remaining
                   if 0 < items[i][1] <= capacity]
        if not fitting:
            break
        pick = min(fitting,
                   key=lambda i: (-items[i][1], items[i][0], i))
        chosen.append(pick)
        remaining.remove(pick)
        capacity -= items[pick][1]
    return sorted(chosen)


def select_items(items, slot):
    """Choose a subset of items (list of (name, seconds)).

    Returns (chosen_indices_in_input_order, rule) where rule is
    "exact" for pools of up to 24 items and "greedy" above that.
    Items longer than the slot never fit either rule.
    """
    if len(items) <= EXACT_LIMIT:
        return select_exact(items, slot), "exact"
    return select_greedy(items, slot), "greedy"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="set_list.py",
        description="Choose the subset of a media pool that best "
                    "fills a target slot without going over.")
    parser.add_argument(
        "source",
        help="a folder of media files, or a text playlist file "
             "with one path per line")
    parser.add_argument(
        "--slot", "--target", dest="slot", metavar="LEN",
        default=None,
        help="target slot length, e.g. 90, 45s, 30m, 1h, 1h30m, "
             "25:30, or 1:02:03")
    args = parser.parse_args(argv)

    if args.slot is None:
        print("error: a target slot is required (--slot LEN)",
              file=sys.stderr)
        return 1
    slot_seconds = parse_slot(args.slot)
    if slot_seconds is None:
        print("error: could not parse --slot %r (accepted: "
              "90, 45s, 30m, 1h, 1h30m, 25:30, 1:02:03)"
              % args.slot, file=sys.stderr)
        return 1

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
            return 1
    else:
        print("error: %s is neither a folder nor a playlist file"
              % args.source, file=sys.stderr)
        return 1

    ffprobe_ok = shutil.which("ffprobe") is not None

    probed = []    # (name, rounded_seconds), input order
    not_used = []  # (name, reason), input order
    for path in paths:
        name = os.path.basename(path)
        if not ffprobe_ok:
            not_used.append((name, "ffprobe not found on PATH"))
            continue
        seconds, reason = probe_duration(path)
        if seconds is None:
            not_used.append((name, reason))
        elif seconds > slot_seconds:
            not_used.append((name, "longer than the slot"))
        else:
            probed.append((name, seconds))

    chosen_indices, rule = select_items(probed, slot_seconds)
    chosen = [probed[i] for i in chosen_indices]
    total = sum(seconds for _, seconds in chosen)
    unfilled = slot_seconds - total

    lines = []
    lines.append("SetList report")
    lines.append("Source: %s %s (%d files)"
                 % (mode, args.source, len(paths)))
    lines.append("Slot: %s (%d seconds)"
                 % (format_duration(slot_seconds), slot_seconds))
    lines.append("Selection rule used: %s" % rule)
    lines.append(ROUNDING_RULE)
    lines.append(SELECTION_RULE)
    lines.append("")
    lines.append("SET LIST (play order):")
    name_width = max([len(name) for name, _ in chosen] + [4])
    lines.append("%3s  %-*s  %s  %s" % ("#", name_width, "Name",
                                        "Duration", "Running total"))
    lines.append("%3s  %-*s  %s  %s" % ("---", name_width, "-" * 4,
                                       "--------", "-------------"))
    running = 0
    for index, (name, seconds) in enumerate(chosen, 1):
        running += seconds
        lines.append("%3d  %-*s  %s  %s"
                     % (index, name_width, name,
                        format_duration(seconds),
                        format_duration(running)))
    lines.append("")
    lines.append("Total filled: %s (%d seconds)"
                 % (format_duration(total), total))
    lines.append("UNFILLED: %d seconds" % unfilled)
    lines.append("")
    lines.append("NOT USED:")
    if not_used:
        for name, reason in not_used:
            lines.append("- %s: %s" % (name, reason))
    else:
        lines.append("- none")

    print("\n".join(lines))
    if not probed and not chosen:
        # Nothing could be probed at all: the report above still
        # prints, but the run is a failure.
        if not_used and all(reason != "longer than the slot"
                            for _, reason in not_used):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
