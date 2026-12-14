#!/usr/bin/env python3
"""DiskDocket: disk-usage report for one or more root directories.

Read-only. Sizes come from os.scandir and stat (lstat semantics via
follow_symlinks=False) only. File contents are never opened.

Symlink rule: symlinks are never followed. A symlink contributes 0 bytes,
is not counted as a file, and a symlinked directory is not descended into.
A symlink pointing outside the tree therefore contributes nothing from
its target.

Unreadable paths: any path that raises OSError while scanning or statting
is counted in the unreadable count for its root and skipped. Scanning
never crashes on an unreadable path.

Sort orders:
- Top files: size descending, then path ascending (tie break).
- Top directories: size descending, then path ascending (tie break).
- Extension totals: bytes descending, then extension ascending.

Sizes are shown as exact byte counts plus a human readable form, for
example: 1536 bytes (1.5 KB). Human form uses 1024 based units.
"""

import argparse
import os
import sys
from collections import defaultdict

UNITS = ["B", "KB", "MB", "GB", "TB", "PB"]


def human(n):
    """Return a human readable size using 1024 based units."""
    if n < 1024:
        return f"{n} B"
    value = float(n)
    unit = "B"
    for unit in UNITS:
        if value < 1024 or unit == UNITS[-1]:
            break
        value /= 1024.0
    if value == int(value):
        return f"{int(value)} {unit}"
    return f"{value:.1f} {unit}"


def fmt(n):
    return f"{n} bytes ({human(n)})"


def extension_of(name):
    """Extension for grouping: lowercased suffix including the dot.

    Files with no extension, and dotfiles with no other dot, group
    under "(none)".
    """
    _, ext = os.path.splitext(name)
    if not ext:
        return "(none)"
    return ext.lower()


def scan_root(root):
    """Scan one root directory. Returns a dict of results.

    Keys: root, total, file_count, files (list of (path, size)),
    depth1 (dict rel_dir -> bytes), depth2 (dict rel_dir -> bytes),
    extensions (dict ext -> (count, bytes)), unreadable (int),
    symlink_count (int).
    """
    total = 0
    files = []
    depth1 = {}
    depth2 = {}
    extensions = {}
    unreadable = 0
    symlink_count = 0

    # Record every real directory seen (even empty ones) at depth 1 and 2.
    def note_dir(rel):
        parts = rel.split(os.sep)
        if len(parts) >= 1 and parts[0]:
            depth1.setdefault(os.path.join(parts[0]), 0)
        if len(parts) >= 2:
            depth2.setdefault(os.path.join(parts[0], parts[1]), 0)

    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            unreadable += 1
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    symlink_count += 1
                    continue
                if entry.is_dir(follow_symlinks=False):
                    rel_dir = os.path.relpath(entry.path, root)
                    note_dir(rel_dir)
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    try:
                        size = entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        unreadable += 1
                        continue
                    total += size
                    files.append((entry.path, size))
                    ext = extension_of(entry.name)
                    count, byte_total = extensions.get(ext, (0, 0))
                    extensions[ext] = (count + 1, byte_total + size)
                    rel = os.path.relpath(entry.path, root)
                    parts = rel.split(os.sep)
                    if len(parts) >= 2:
                        key1 = parts[0]
                        depth1[key1] = depth1.get(key1, 0) + size
                    if len(parts) >= 3:
                        key2 = os.path.join(parts[0], parts[1])
                        depth2[key2] = depth2.get(key2, 0) + size
                else:
                    # Other types (fifo, socket, device): count nothing.
                    continue
            except OSError:
                unreadable += 1
                continue

    return {
        "root": root,
        "total": total,
        "file_count": len(files),
        "files": files,
        "depth1": depth1,
        "depth2": depth2,
        "extensions": extensions,
        "unreadable": unreadable,
        "symlink_count": symlink_count,
    }


def scan_roots(roots):
    """Scan all roots and aggregate shared views."""
    per_root = [scan_root(r) for r in roots]
    all_files = []
    ext_totals = {}
    for result in per_root:
        all_files.extend(result["files"])
        for ext, (count, byte_total) in result["extensions"].items():
            c, b = ext_totals.get(ext, (0, 0))
            ext_totals[ext] = (c + count, b + byte_total)
    all_files.sort(key=lambda item: (-item[1], item[0]))
    return {
        "per_root": per_root,
        "all_files": all_files,
        "extensions": ext_totals,
        "total": sum(r["total"] for r in per_root),
        "unreadable": sum(r["unreadable"] for r in per_root),
    }


def sorted_dirs(d):
    return sorted(d.items(), key=lambda item: (-item[1], item[0]))


def sorted_extensions(d):
    return sorted(d.items(), key=lambda item: (-item[1][1], item[0]))


def build_report(roots):
    data = scan_roots(roots)
    lines = []
    lines.append("DiskDocket report")
    lines.append("Symlink rule: symlinks are never followed and count as 0 bytes; "
                 "symlinked directories are not descended into.")
    lines.append("Sort orders: top files and directories by size descending, "
                 "then path ascending; extensions by bytes descending, then name ascending.")
    lines.append("")
    for result in data["per_root"]:
        lines.append(f"Root: {result['root']}")
        lines.append(f"  Total size: {fmt(result['total'])}")
        lines.append(f"  Files: {result['file_count']}")
        lines.append(f"  Unreadable paths: {result['unreadable']}")
        lines.append(f"  Symlinks skipped: {result['symlink_count']}")
        lines.append("  Top directories at depth 1:")
        if result["depth1"]:
            for name, size in sorted_dirs(result["depth1"]):
                lines.append(f"    {fmt(size)}  {name}")
        else:
            lines.append("    (none)")
        lines.append("  Top directories at depth 2:")
        if result["depth2"]:
            for name, size in sorted_dirs(result["depth2"]):
                lines.append(f"    {fmt(size)}  {name}")
        else:
            lines.append("    (none)")
        lines.append("")
    lines.append("Top 20 largest files (all roots):")
    top = data["all_files"][:20]
    if top:
        for path, size in top:
            lines.append(f"  {fmt(size)}  {path}")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("File types by extension (all roots):")
    if data["extensions"]:
        for ext, (count, byte_total) in sorted_extensions(data["extensions"]):
            lines.append(f"  {ext}: {count} files, {fmt(byte_total)}")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append(f"Grand total: {fmt(data['total'])} across {len(roots)} root(s)")
    lines.append(f"Unreadable paths (all roots): {data['unreadable']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="disk_docket.py",
        description="Disk-usage report for one or more root directories.",
    )
    parser.add_argument("roots", nargs="+", metavar="ROOT",
                        help="root directory to scan (one or more)")
    args = parser.parse_args(argv)
    for root in args.roots:
        if not os.path.exists(root):
            print(f"error: root not found: {root}", file=sys.stderr)
            return 2
        if not os.path.isdir(root):
            print(f"error: root is not a directory: {root}", file=sys.stderr)
            return 2
    print(build_report(args.roots))
    return 0


if __name__ == "__main__":
    sys.exit(main())
