#!/usr/bin/env python3
"""VoiceNote Sorter: sort audio memos into YYYY/MM folders by date.

Usage:
    python3 voice_note_sorter.py <folder> [--apply] [--undo] [--undo-log PATH]

Default mode is a dry run: it prints the planned moves and writes nothing.
Date precedence per file:
    1. A date embedded in the filename (YYYY-MM-DD or YYYYMMDD, validated
       as a real calendar date).
    2. File modification time.
"""

import argparse
import datetime
import html
import json
import os
import re
import shutil
import subprocess
import sys

AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".ogg"}
DEFAULT_UNDO_NAME = "voice-note-sorter-undo.json"
INDEX_NAME = "index.html"

DASHED_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
COMPACT_RE = re.compile(r"(\d{4})(\d{2})(\d{2})")
YEAR_RE = re.compile(r"^\d{4}$")
MONTH_RE = re.compile(r"^\d{2}$")


def date_from_filename(name):
    """Return a datetime.date from the filename, or None."""
    for pattern in (DASHED_RE, COMPACT_RE):
        m = pattern.search(name)
        if m:
            try:
                return datetime.date(int(m.group(1)), int(m.group(2)),
                                     int(m.group(3)))
            except ValueError:
                return None
    return None


def file_date(path):
    """Return (date, source) using filename first, then mtime."""
    d = date_from_filename(os.path.basename(path))
    if d is not None:
        return d, "filename"
    ts = os.path.getmtime(path)
    return datetime.date.fromtimestamp(ts), "mtime"


def probe_duration(path):
    """Return duration in seconds (float) or None if unknown."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    out = result.stdout.strip()
    if not out:
        return None
    try:
        return float(out)
    except ValueError:
        return None


def format_duration(seconds):
    if seconds is None:
        return "unknown"
    total = int(round(seconds))
    return "%d:%02d" % (total // 60, total % 60)


def format_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return "%.1f %s" % (size, unit) if unit != "B" else "%d B" % num_bytes
        size /= 1024
    return "%d B" % num_bytes


def is_in_dated_subfolder(rel_path):
    """True if rel_path sits under a YYYY/MM pair of directories."""
    parts = rel_path.split(os.sep)
    return (len(parts) >= 3 and YEAR_RE.match(parts[0])
            and MONTH_RE.match(parts[1]))


def scan(root, undo_log_path):
    """Find sortable audio files under root, recursively."""
    found = []
    undo_abs = os.path.abspath(undo_log_path)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if os.path.splitext(name)[1].lower() not in AUDIO_EXTS:
                continue
            full = os.path.join(dirpath, name)
            if os.path.abspath(full) == undo_abs:
                continue
            if name.lower() == INDEX_NAME:
                continue
            rel = os.path.relpath(full, root)
            if is_in_dated_subfolder(rel):
                continue
            found.append(full)
    return sorted(found)


def plan_moves(root, files):
    """Build the move plan, resolving collisions with _2, _3, ... suffixes."""
    plan = []
    reserved = set()
    for src in files:
        d, source = file_date(src)
        dest_dir = os.path.join(root, "%04d" % d.year, "%02d" % d.month)
        base = os.path.basename(src)
        stem, ext = os.path.splitext(base)
        dest = os.path.join(dest_dir, base)
        renamed = False
        n = 2
        while os.path.exists(dest) or os.path.abspath(dest) in reserved:
            dest = os.path.join(dest_dir, "%s_%d%s" % (stem, n, ext))
            renamed = True
            n += 1
        reserved.add(os.path.abspath(dest))
        plan.append({
            "src": src,
            "dest": dest,
            "date": d,
            "date_source": source,
            "duration": probe_duration(src),
            "size": os.path.getsize(src),
            "renamed": renamed,
        })
    return plan


def print_plan(root, plan, applied):
    for row in plan:
        rel_src = os.path.relpath(row["src"], root)
        rel_dest = os.path.relpath(row["dest"], root)
        line = "%s -> %s | date %s (%s) | duration %s | size %s" % (
            rel_src, rel_dest, row["date"].isoformat(), row["date_source"],
            format_duration(row["duration"]), format_size(row["size"]))
        if row["renamed"]:
            line += " | renamed: destination existed"
        print(line)
    total_size = sum(r["size"] for r in plan)
    verb = "Moved" if applied else "Would move"
    print("Summary: %s %d file(s), total size %s." % (
        verb, len(plan), format_size(total_size)))


def write_index(root, plan):
    rows = []
    for row in sorted(plan, key=lambda r: (r["date"], r["dest"])):
        rel_dest = os.path.relpath(row["dest"], root).replace(os.sep, "/")
        rows.append(
            '    <li><a href="%s">%s</a> | %s | %s | %s</li>' % (
                html.escape(rel_dest, quote=True),
                html.escape(os.path.basename(row["dest"])),
                row["date"].isoformat(),
                format_duration(row["duration"]),
                format_size(row["size"])))
    body = "\n".join(rows)
    page = (
        "<!DOCTYPE html>\n<html>\n<head><meta charset=\"utf-8\">"
        "<title>Voice Notes Index</title></head>\n<body>\n"
        "<h1>Voice Notes</h1>\n<ul>\n%s\n</ul>\n</body>\n</html>\n" % body)
    index_path = os.path.join(root, INDEX_NAME)
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(page)
    return index_path


def do_apply(root, plan, undo_log_path):
    moves = []
    dirs_created = []
    for row in plan:
        dest_dir = os.path.dirname(row["dest"])
        chain = []
        d = dest_dir
        while not os.path.isdir(d):
            chain.append(d)
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        os.makedirs(dest_dir, exist_ok=True)
        for created in reversed(chain):
            if created not in dirs_created:
                dirs_created.append(created)
        shutil.move(row["src"], row["dest"])
        moves.append({"from": os.path.abspath(row["src"]),
                      "to": os.path.abspath(row["dest"])})
    index_path = write_index(root, plan)
    log = {
        "moves": moves,
        "dirs_created": [os.path.abspath(d) for d in dirs_created],
        "index_created": True,
        "index_path": os.path.abspath(index_path),
    }
    with open(undo_log_path, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    return log


def do_undo(undo_log_path):
    if not os.path.isfile(undo_log_path):
        print("Error: undo log not found: %s" % undo_log_path,
              file=sys.stderr)
        return 2
    try:
        with open(undo_log_path, "r", encoding="utf-8") as f:
            log = json.load(f)
    except (OSError, ValueError) as exc:
        print("Error: could not read undo log: %s" % exc, file=sys.stderr)
        return 2
    for move in reversed(log.get("moves", [])):
        src, dest = move["to"], move["from"]
        if not os.path.exists(src):
            print("Warning: already gone, skipping: %s" % src)
            continue
        parent = os.path.dirname(dest)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.move(src, dest)
        print("Restored: %s -> %s" % (src, dest))
    for d in sorted(log.get("dirs_created", []),
                    key=lambda p: p.count(os.sep), reverse=True):
        try:
            os.rmdir(d)
            print("Removed empty directory: %s" % d)
        except OSError:
            pass
    if log.get("index_created"):
        index_path = log.get("index_path") or os.path.join(
            os.path.dirname(os.path.abspath(undo_log_path)), INDEX_NAME)
        if os.path.exists(index_path):
            os.remove(index_path)
            print("Removed index: %s" % index_path)
    os.remove(undo_log_path)
    print("Undo complete. Removed undo log: %s" % undo_log_path)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Sort voice notes into YYYY/MM folders by date. "
                    "Default is a dry run that writes nothing.")
    parser.add_argument("folder", help="Folder to scan for audio files.")
    parser.add_argument("--apply", action="store_true",
                        help="Perform the moves and write index.html plus "
                             "an undo log.")
    parser.add_argument("--undo", action="store_true",
                        help="Undo a previous --apply run using the undo log.")
    parser.add_argument("--undo-log", default=None,
                        help="Path to the undo log (default: "
                             "<folder>/voice-note-sorter-undo.json).")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.folder)
    if not os.path.isdir(root):
        print("Error: folder not found: %s" % args.folder, file=sys.stderr)
        return 2
    undo_log_path = (os.path.abspath(args.undo_log) if args.undo_log
                     else os.path.join(root, DEFAULT_UNDO_NAME))

    if args.undo:
        return do_undo(undo_log_path)

    files = scan(root, undo_log_path)
    if not files:
        print("No sortable audio files found in %s." % root)
        print("Summary: Would move 0 file(s), total size 0 B.")
        return 0
    plan = plan_moves(root, files)
    if args.apply:
        do_apply(root, plan, undo_log_path)
        print_plan(root, plan, applied=True)
        print("Wrote index: %s" % os.path.join(root, INDEX_NAME))
        print("Wrote undo log: %s" % undo_log_path)
    else:
        print("Dry run: nothing will be written. Re-run with --apply to sort.")
        print_plan(root, plan, applied=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
