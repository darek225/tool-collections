#!/usr/bin/env python3
"""MeetNoteChase: extract open action items from meeting notes into one chase page.

Single-file, Python 3 standard library only. Read-only: it never edits the notes.
Scans a folder non-recursively for .md and .txt files.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

TODO_RE = re.compile(r"\btodo\b", re.IGNORECASE)
ACTION_RE = re.compile(r"action\s*:|action\s+item", re.IGNORECASE)
OWNER_RE = re.compile(r"@([A-Za-z][A-Za-z0-9_-]*)")
UNCHECKED_RE = re.compile(r"^\s*[-*]\s*\[\s\]\s*")
CHECKED_RE = re.compile(r"^\s*[-*]\s*\[[xX]\]\s*")
ANY_CHECKBOX_STRIP_RE = re.compile(r"^\s*[-*]\s*\[\s\]\s*")

ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SLASH_YEAR_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
SLASH_YEARLESS_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?!/\d)")
WRITTEN_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|Sept|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+(\d{1,2})(?:\s*,\s*(\d{4}))?\b",
    re.IGNORECASE,
)


def _safe_date(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _next_occurrence(month, day, today):
    candidate = _safe_date(today.year, month, day)
    if candidate is None:
        return None
    if candidate < today:
        candidate = _safe_date(today.year + 1, month, day)
    return candidate


def parse_due(text, today):
    """Return the first parseable due date in text, or None.

    Priority: ISO, slash with year, slash yearless, written month name.
    Yearless forms resolve to the next occurrence on or after today.
    """
    m = ISO_RE.search(text)
    if m:
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d is not None:
            return d
    m = SLASH_YEAR_RE.search(text)
    if m:
        d = _safe_date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        if d is not None:
            return d
    m = SLASH_YEARLESS_RE.search(text)
    if m:
        d = _next_occurrence(int(m.group(1)), int(m.group(2)), today)
        if d is not None:
            return d
    m = WRITTEN_RE.search(text)
    if m:
        month = MONTHS.get(m.group(1).lower().rstrip("."))
        if month is not None:
            day = int(m.group(2))
            if m.group(3):
                d = _safe_date(int(m.group(3)), month, day)
                if d is not None:
                    return d
            else:
                d = _next_occurrence(month, day, today)
                if d is not None:
                    return d
    return None


def is_action_candidate(line):
    if CHECKED_RE.search(line):
        return False
    if UNCHECKED_RE.search(line):
        return True
    if TODO_RE.search(line):
        return True
    if ACTION_RE.search(line):
        return True
    if OWNER_RE.search(line):
        return True
    return False


def clean_item_text(line):
    text = line.strip()
    text = ANY_CHECKBOX_STRIP_RE.sub("", text, count=1)
    return text.strip()


def scan_folder(folder, today):
    items = []
    files = sorted(
        p for p in Path(folder).iterdir()
        if p.is_file() and p.suffix.lower() in (".md", ".txt")
    )
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for idx, raw in enumerate(lines, start=1):
            if not is_action_candidate(raw):
                continue
            owner_match = OWNER_RE.search(raw)
            owner = owner_match.group(1) if owner_match else None
            due = parse_due(raw, today)
            items.append({
                "text": clean_item_text(raw),
                "owner": owner,
                "due": due,
                "source": path.name,
                "line": idx,
            })
    dated = sorted(
        [i for i in items if i["due"] is not None],
        key=lambda i: (i["due"], i["source"], i["line"]),
    )
    nodate = sorted(
        [i for i in items if i["due"] is None],
        key=lambda i: (i["source"], i["line"]),
    )
    return dated, nodate


def _escape(text):
    return text.replace("|", "\\|")


def _row(item, today):
    if item["due"] is not None:
        due_s = item["due"].isoformat()
        flag = "OVERDUE" if item["due"] < today else ""
    else:
        due_s = "no date"
        flag = ""
    owner = item["owner"] if item["owner"] else "-"
    return "| {} | {} | {} | {} | {} | {} |".format(
        due_s, flag, owner, _escape(item["source"]), item["line"], _escape(item["text"])
    )


def render(folder, today, dated, nodate):
    total = len(dated) + len(nodate)
    overdue = sum(1 for i in dated if i["due"] < today)
    out = []
    out.append("# MeetNoteChase")
    out.append("")
    out.append("- Notes folder: {}".format(folder))
    out.append("- Today: {}".format(today.isoformat()))
    out.append("- Total items: {}".format(total))
    out.append("- Dated items: {}".format(len(dated)))
    out.append("- No date items: {}".format(len(nodate)))
    out.append("- Overdue items: {}".format(overdue))
    out.append("")
    out.append("## Dated items")
    out.append("")
    if dated:
        out.append("| Due | Flag | Owner | Source | Line | Item |")
        out.append("| --- | --- | --- | --- | --- | --- |")
        for item in dated:
            out.append(_row(item, today))
    else:
        out.append("None.")
    out.append("")
    out.append("## No date")
    out.append("")
    if nodate:
        out.append("| Due | Flag | Owner | Source | Line | Item |")
        out.append("| --- | --- | --- | --- | --- | --- |")
        for item in nodate:
            out.append(_row(item, today))
    else:
        out.append("None.")
    out.append("")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="meet_note_chase.py",
        description="Extract open action items from meeting notes into one chase page, sorted oldest due date first, with overdue items flagged.",
        epilog="Input: a folder of .md or .txt meeting notes (non-recursive). A line is an action item when it has a TODO marker, an action: marker, an @name, or an unchecked checkbox. Example: python3 meet_note_chase.py sample-notes --today 2026-12-12"
    )
    parser.add_argument("folder", help="Folder of meeting notes (.md and .txt, non-recursive)")
    parser.add_argument("--today", default=None, help="Reference date YYYY-MM-DD (default: real current date)")
    parser.add_argument("-o", "--output", default=None, help="Write output to this file instead of stdout")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.exists():
        print("error: folder does not exist: {}".format(args.folder), file=sys.stderr)
        return 1
    if not folder.is_dir():
        print("error: not a folder: {}".format(args.folder), file=sys.stderr)
        return 1

    if args.today:
        try:
            parts = args.today.split("-")
            if len(parts) != 3:
                raise ValueError("bad format")
            today = date(int(parts[0]), int(parts[1]), int(parts[2]))
            # Enforce exact YYYY-MM-DD shape
            if args.today != today.isoformat():
                raise ValueError("bad format")
        except ValueError:
            print("error: --today must be YYYY-MM-DD, got: {}".format(args.today), file=sys.stderr)
            return 2
    else:
        today = date.today()

    dated, nodate = scan_folder(folder, today)
    page = render(str(folder), today, dated, nodate)

    if args.output:
        try:
            Path(args.output).write_text(page, encoding="utf-8")
        except OSError as exc:
            print("error: could not write output file: {}".format(exc), file=sys.stderr)
            return 1
    else:
        print(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
