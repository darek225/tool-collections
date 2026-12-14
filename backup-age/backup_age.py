#!/usr/bin/env python3
"""BackupAge: report newest and oldest files per backup group, flag stale groups.

Read-only: stats files only, never writes, deletes, or opens file contents.
Usage: python3 backup_age.py FOLDER [FOLDER ...] [--stale-days N]
       [--today YYYY-MM-DD] [--group auto|subfolder|pattern] [--fail-on-stale]
"""

import argparse
import os
import re
import stat
import sys
from datetime import date, datetime

GROUPING_RULE = (
    "Grouping rule: subfolder mode makes each immediate subfolder of a "
    "scanned folder one group (all files under it, recursively) and files "
    "directly in the scanned folder form a group named (root). Pattern mode "
    "groups files across the whole tree by a key derived from the file name: "
    "the stem with any trailing date, time, or sequence tail removed, "
    "lowercased. Auto mode uses subfolder mode when a scanned folder has at "
    "least one immediate subfolder containing files, otherwise pattern mode."
)

DATE_TAIL_RE = re.compile(
    r"[-_.\s]*("
    r"\d{4}[-_]\d{2}[-_]\d{2}([-_ ]?\d{2}[-_:]?\d{2}([-_:]?\d{2})?)?"
    r"|\d{4}[-_]\d{2}"
    r"|\d{8}([-_ ]?\d{6})?"
    r"|v\d+"
    r"|#\d+"
    r"|\d+"
    r")[-_.\s]*$",
    re.IGNORECASE,
)


def pattern_key(filename):
    """Derive the pattern group key from a file name."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    rest = stem
    while True:
        stripped = rest.rstrip("-_. ")
        match = DATE_TAIL_RE.search(stripped)
        if not match:
            rest = stripped
            break
        candidate = stripped[: match.start()].rstrip("-_. ")
        if candidate == stripped:
            break
        rest = candidate
        if not rest:
            break
    key = rest.strip().lower()
    if not key:
        return stem
    return key


def human_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if size < 1024.0 or unit == "PB":
            if unit == "B":
                return "%d B" % num_bytes
            return "%.1f %s" % (size, unit)
        size /= 1024.0


def collect_files(folder):
    """Return a list of (relative_path, full_path, size, mtime_date)."""
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            try:
                info = os.stat(full)
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            rel = os.path.relpath(full, folder)
            found.append((rel, full, info.st_size,
                          datetime.fromtimestamp(info.st_mtime).date()))
    return found


def group_files(folder, files, mode):
    """Return (effective_mode, dict of group label -> list of file records)."""
    effective = mode
    if mode == "auto":
        has_subfolder_files = any(os.sep in rel for rel, _, _, _ in files)
        effective = "subfolder" if has_subfolder_files else "pattern"
    groups = {}
    for rel, full, size, mdate in files:
        if effective == "subfolder":
            parts = rel.split(os.sep)
            label = parts[0] if len(parts) > 1 else "(root)"
        else:
            label = pattern_key(rel)
        groups.setdefault(label, []).append((rel, full, size, mdate))
    return effective, groups


def build_groups(folders, mode):
    """Build the merged, sorted group report rows for all folders."""
    multi = len(folders) > 1
    rows = []
    modes_used = []
    for folder in folders:
        files = collect_files(folder)
        effective, groups = group_files(folder, files, mode)
        modes_used.append("%s: %s" % (folder, effective))
        for label, items in groups.items():
            display = "%s: %s" % (folder, label) if multi else label
            newest = max(items, key=lambda item: (item[3], item[0]))
            oldest = min(items, key=lambda item: (item[3], item[0]))
            rows.append({
                "name": display,
                "count": len(items),
                "size": sum(item[2] for item in items),
                "newest_name": os.path.basename(newest[1]),
                "newest_date": newest[3],
                "oldest_name": os.path.basename(oldest[1]),
                "oldest_date": oldest[3],
            })
    return rows, modes_used


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="backup_age.py",
        description="Report newest and oldest files per backup group and "
                    "flag groups with nothing recent.")
    parser.add_argument("folders", nargs="+", metavar="FOLDER")
    parser.add_argument("--stale-days", type=int, default=7,
                        help="stale when newest file age in days is strictly "
                             "greater than this (default 7)")
    parser.add_argument("--today", default=None, metavar="YYYY-MM-DD",
                        help="override today's date (tests, reproducible demos)")
    parser.add_argument("--group", choices=("auto", "subfolder", "pattern"),
                        default="auto", help="grouping mode (default auto)")
    parser.add_argument("--fail-on-stale", action="store_true",
                        help="exit 1 when any group is stale")
    args = parser.parse_args(argv)

    if args.stale_days < 0:
        print("Error: --stale-days must be 0 or greater", file=sys.stderr)
        return 2
    if args.today is None:
        today = date.today()
    else:
        try:
            today = datetime.strptime(args.today, "%Y-%m-%d").date()
        except ValueError:
            print("Error: bad --today %r, expected YYYY-MM-DD" % args.today,
                  file=sys.stderr)
            return 2
        if args.today != today.isoformat():
            print("Error: bad --today %r, expected YYYY-MM-DD" % args.today,
                  file=sys.stderr)
            return 2
    for folder in args.folders:
        if not os.path.isdir(folder):
            print("Error: folder not found or not a directory: %s" % folder,
                  file=sys.stderr)
            return 2

    rows, modes_used = build_groups(args.folders, args.group)
    for row in rows:
        row["age"] = (today - row["newest_date"]).days
        row["stale"] = row["age"] > args.stale_days
    rows.sort(key=lambda row: (-row["age"], row["name"]))

    print("BackupAge report")
    print("Today: %s" % today.isoformat())
    print("Stale threshold: newest file age > %d days" % args.stale_days)
    print("Grouping mode requested: %s" % args.group)
    print("Grouping mode used: %s" % "; ".join(modes_used))
    print(GROUPING_RULE)
    print("")
    for row in rows:
        print("Group: %s" % row["name"])
        print("  Files: %d" % row["count"])
        print("  Total size: %d bytes (%s)" % (row["size"], human_size(row["size"])))
        print("  Newest: %s %s age %d days" % (
            row["newest_name"], row["newest_date"].isoformat(), row["age"]))
        print("  Oldest: %s %s" % (
            row["oldest_name"], row["oldest_date"].isoformat()))
        print("  Status: %s" % ("STALE" if row["stale"] else "OK"))
    stale_count = sum(1 for row in rows if row["stale"])
    print("Summary: %d groups, %d stale" % (len(rows), stale_count))

    if args.fail_on_stale and stale_count:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
