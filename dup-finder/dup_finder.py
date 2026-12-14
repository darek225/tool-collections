#!/usr/bin/env python3
"""DupFinder: read-only duplicate file finder.

Walks a folder tree, groups files with identical content, and reports how
much space the extra copies waste. Files are grouped by size first; only
files whose size collides with another file get hashed, so big trees stay
fast. Nothing is ever deleted, moved, or modified. The tool only reads.

Usage:
    python3 dup_finder.py <folder> [--min-size BYTES] [--top N]

Exit code 0 on a completed scan, 1 on a usage error (bad path, bad flag).
"""

import argparse
import hashlib
import os
import sys
from collections import defaultdict

CHUNK = 1024 * 1024


def human(n):
    """Format a byte count for humans."""
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return "%d B" % n
            return "%.1f %s" % (size, unit)
        size /= 1024.0


def hash_file(path):
    """SHA-256 of a file, read in chunks. Returns None if unreadable."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while True:
                block = fh.read(CHUNK)
                if not block:
                    break
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


def scan(root, min_size=0):
    """Return (groups, stats).

    groups: list of dicts {size, files, wasted} sorted by wasted space,
    biggest first. Only groups of 2+ files with identical content appear.
    stats: counters for files seen, hashed, skipped, and unreadable.
    """
    by_size = defaultdict(list)
    stats = {"seen": 0, "hashed": 0, "skipped_link": 0, "unreadable": 0}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            if os.path.islink(path):
                stats["skipped_link"] += 1
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                stats["unreadable"] += 1
                continue
            if size < min_size:
                continue
            stats["seen"] += 1
            by_size[size].append(path)

    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        if size == 0:
            # Every empty file has the same content by definition.
            groups.append({"size": 0, "files": list(paths), "wasted": 0})
            continue
        by_hash = defaultdict(list)
        for path in paths:
            digest = hash_file(path)
            if digest is None:
                stats["unreadable"] += 1
                continue
            stats["hashed"] += 1
            by_hash[digest].append(path)
        for digest, same in by_hash.items():
            if len(same) >= 2:
                groups.append({
                    "size": size,
                    "files": same,
                    "wasted": size * (len(same) - 1),
                })

    groups.sort(key=lambda g: (-g["wasted"], -g["size"], g["files"][0]))
    return groups, stats


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Find duplicate files (read-only, never deletes).")
    parser.add_argument("folder", help="folder tree to scan")
    parser.add_argument("--min-size", type=int, default=0,
                        help="ignore files smaller than this many bytes")
    parser.add_argument("--top", type=int, default=0,
                        help="show only the top N groups (default: all)")
    args = parser.parse_args(argv)

    root = args.folder
    if not os.path.isdir(root):
        print("error: %s is not a folder" % root, file=sys.stderr)
        return 1
    if args.min_size < 0:
        print("error: --min-size must be 0 or more", file=sys.stderr)
        return 1

    groups, stats = scan(root, min_size=args.min_size)
    shown = groups[:args.top] if args.top > 0 else groups
    total_wasted = sum(g["wasted"] for g in groups)

    print("DupFinder report for %s" % os.path.abspath(root))
    print("Read-only scan: nothing was deleted, moved, or modified.")
    print("Files scanned: %d (hashed %d, symlinks skipped %d, unreadable %d)"
          % (stats["seen"], stats["hashed"], stats["skipped_link"],
             stats["unreadable"]))
    print("")
    if not groups:
        print("No duplicate files found.")
        return 0
    for i, g in enumerate(shown, 1):
        print("Group %d: %d copies x %s each, %s wasted"
              % (i, len(g["files"]), human(g["size"]), human(g["wasted"])))
        for path in g["files"]:
            print("  %s" % path)
    if len(shown) < len(groups):
        print("... and %d more groups (use --top 0 to see all)"
              % (len(groups) - len(shown)))
    print("")
    print("Total: %d duplicate groups, %s in extra copies."
          % (len(groups), human(total_wasted)))
    print("DupFinder only reports. Deleting anything is your call, by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
