#!/usr/bin/env python3
"""GymLog Totals: read a plain workout log and print per-exercise numbers.

Usage:
    python3 gym_log.py LOGFILE [--unit lb|kg]

Input format, one exercise entry per line:
    YYYY-MM-DD, Exercise Name, SETSxREPSxWEIGHT
The set spec may repeat comma-separated for multiple set groups, e.g.
    2026-12-01, Squat, 3x5x100, 1x3x110
Blank lines and lines starting with # are ignored. Any other line that
does not parse is counted and listed by line number, never guessed at.

Exit codes:
    0  success (unread lines are allowed, as long as one entry parsed)
    1  file missing or unreadable, or zero entries parsed
    2  usage error (bad arguments, including an invalid --unit value)

Standard library only.
"""

import argparse
import re
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

SET_RE = re.compile(r"^(\d+)x(\d+)x(\d+(?:\.\d+)?)$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fmt_number(value):
    """Format a Fraction as an integer when whole, else a plain decimal."""
    if value.denominator == 1:
        return str(value.numerator)
    dec = Decimal(value.numerator) / Decimal(value.denominator)
    text = format(dec.normalize(), "f")
    return text


def fmt_1rm(value):
    """Format a Fraction estimated 1RM rounded to 1 decimal (half up).

    Rounding is for display only. All comparisons use the unrounded
    Fraction value.
    """
    dec = Decimal(value.numerator) / Decimal(value.denominator)
    return str(dec.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def epley(weight, reps):
    """Estimated one-rep max by Epley: weight * (1 + reps / 30).

    Applied as stated to all sets, including 1-rep sets, so a 1-rep set
    returns weight * 31 / 30, not the weight itself.
    """
    return weight * Fraction(30 + reps, 30)


class SetGroup:
    def __init__(self, sets, reps, weight):
        self.sets = sets
        self.reps = reps
        self.weight = weight  # Fraction
        self.e1rm = epley(weight, reps)

    def spec(self):
        return "%dx%dx%s" % (self.sets, self.reps, fmt_number(self.weight))


class Entry:
    def __init__(self, entry_date, name, groups, order):
        self.date = entry_date
        self.name = name
        self.groups = groups
        self.order = order


def parse_line(text):
    """Parse one non-blank, non-comment line. Return an Entry or None."""
    parts = [part.strip() for part in text.split(",")]
    if len(parts) < 3:
        return None
    date_text, name = parts[0], parts[1]
    if not DATE_RE.match(date_text) or not name:
        return None
    try:
        year, month, day = (int(piece) for piece in date_text.split("-"))
        entry_date = date(year, month, day)
    except ValueError:
        return None
    groups = []
    for spec in parts[2:]:
        match = SET_RE.match(spec)
        if not match:
            return None
        sets = int(match.group(1))
        reps = int(match.group(2))
        weight = Fraction(match.group(3))
        if sets < 1 or reps < 1 or weight < 0:
            return None
        groups.append(SetGroup(sets, reps, weight))
    if not groups:
        return None
    return Entry(entry_date, name, groups, 0)


def better_group(candidate, candidate_date, current, current_date):
    """True if candidate beats current as best set.

    Rule: highest estimated 1RM wins; ties broken by heavier weight,
    then earliest date. Comparisons use unrounded Fraction values.
    """
    if current is None:
        return True
    if candidate.e1rm != current.e1rm:
        return candidate.e1rm > current.e1rm
    if candidate.weight != current.weight:
        return candidate.weight > current.weight
    return candidate_date < current_date


def summarize(entries):
    """Group entries by exercise and compute totals, best set, and PRs."""
    by_name = {}
    for entry in entries:
        by_name.setdefault(entry.name, []).append(entry)

    summaries = []
    for name, exercise_entries in by_name.items():
        volume = Fraction(0)
        total_sets = 0
        total_reps = 0
        best = None
        best_date = None
        for entry in exercise_entries:
            for group in entry.groups:
                volume += group.sets * group.reps * group.weight
                total_sets += group.sets
                total_reps += group.sets * group.reps
                if better_group(group, entry.date, best, best_date):
                    best = group
                    best_date = entry.date

        # PR progression: walk dates in order. For each date, take that
        # date's best set group. If its estimated 1RM is above every
        # earlier date's best, that date is one PR event. An equal 1RM
        # on a later date is not a PR event.
        ordered = sorted(exercise_entries, key=lambda e: (e.date, e.order))
        prs = []
        running_best = None
        running_date = None
        index = 0
        while index < len(ordered):
            current_date = ordered[index].date
            day_best = None
            day_best_date = None
            while index < len(ordered) and ordered[index].date == current_date:
                for group in ordered[index].groups:
                    if better_group(group, current_date, day_best, day_best_date):
                        day_best = group
                        day_best_date = current_date
                index += 1
            if running_best is None or day_best.e1rm > running_best.e1rm:
                prs.append((current_date, day_best))
                running_best = day_best
                running_date = current_date
            _ = running_date

        summaries.append(
            {
                "name": name,
                "volume": volume,
                "sets": total_sets,
                "reps": total_reps,
                "best": best,
                "best_date": best_date,
                "prs": prs,
            }
        )

    summaries.sort(key=lambda item: (-item["volume"], item["name"]))
    return summaries


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="gym_log.py",
        description="Read a plain workout log and print per-exercise totals: volume, sets, reps, best set, and a PR progression with estimated 1RM.",
        epilog="Input: a text log with one line per exercise per day, in the form '2026-11-16, Squat, 3x5x95' (date, exercise, sets x reps x weight; comma-separated extra sets allowed). Example: python3 gym_log.py sample-log.txt"
    )
    parser.add_argument("logfile", help="path to the workout log file (lines like '2026-11-16, Squat, 3x5x95')")
    parser.add_argument(
        "--unit",
        choices=["lb", "kg"],
        default="lb",
        help="label for the weight unit in the output (default lb); "
        "labels only, converts nothing",
    )
    args = parser.parse_args(argv)

    try:
        with open(args.logfile, "r", encoding="utf-8") as handle:
            raw_lines = handle.read().splitlines()
    except FileNotFoundError:
        print("error: file not found: %s" % args.logfile, file=sys.stderr)
        return 1
    except OSError as exc:
        print("error: cannot read file: %s (%s)" % (args.logfile, exc.strerror or exc), file=sys.stderr)
        return 1

    entries = []
    unread = []  # list of (line number, text)
    for lineno, raw in enumerate(raw_lines, start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        entry = parse_line(text)
        if entry is None:
            unread.append((lineno, text))
        else:
            entry.order = len(entries)
            entries.append(entry)

    if not entries:
        print("error: no entries parsed from %s" % args.logfile, file=sys.stderr)
        return 1

    unit = args.unit
    dates = [entry.date for entry in entries]

    out = []
    out.append("GymLog Totals")
    out.append("Unit: %s (label only, no conversion)" % unit)
    out.append(
        "Formula: estimated 1RM = weight * (1 + reps / 30) (Epley), "
        "applied to all sets including 1-rep sets"
    )
    out.append("Date range: %s to %s" % (min(dates).isoformat(), max(dates).isoformat()))
    out.append("Entries: %d" % len(entries))
    out.append("Lines not read: %d" % len(unread))
    out.append("")

    for summary in summarize(entries):
        out.append("Exercise: %s" % summary["name"])
        out.append("  Total volume: %s %s" % (fmt_number(summary["volume"]), unit))
        out.append("  Total sets: %d" % summary["sets"])
        out.append("  Total reps: %d" % summary["reps"])
        best = summary["best"]
        out.append(
            "  Best set: %s on %s, estimated 1RM: %s %s"
            % (best.spec(), summary["best_date"].isoformat(), fmt_1rm(best.e1rm), unit)
        )
        out.append("  PR progression:")
        for pr_date, group in summary["prs"]:
            out.append(
                "    %s: %s, estimated 1RM: %s %s"
                % (pr_date.isoformat(), group.spec(), fmt_1rm(group.e1rm), unit)
            )
        out.append("")

    out.append("Lines not read:")
    if unread:
        for lineno, text in unread:
            out.append("  Line %d: %s" % (lineno, text))
    else:
        out.append("  (none)")

    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
