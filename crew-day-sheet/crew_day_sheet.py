#!/usr/bin/env python3
"""CrewDay Sheet: turn a plain text list of jobs into a one-page day sheet.

Input is a simple text file of job blocks (see README for the format).
Output is a single print-ready HTML page: jobs sorted by start time, each
with its address, crew, and a materials checklist, plus one consolidated
materials list for loading the truck.

Parsing is conservative on purpose. A line the parser does not understand
is an error with a line number, never a guess. Bad input exits 1 and no
sheet is written.

Usage:
    python3 crew_day_sheet.py day.txt [-o sheet.html]
"""

import html
import re
import sys

HEADER_FIELDS = ("business", "date")
JOB_FIELDS = ("address", "time", "crew", "materials")
REQUIRED_JOB_FIELDS = ("address", "time")

TIME_RE = re.compile(
    r"^\s*(\d{1,2})(?::(\d{2}))?\s*([AaPp][Mm])?\s*$")


class ParseError(Exception):
    pass


def parse_time(text, lineno):
    """Parse one time of day to minutes since midnight.

    Accepts '8:00 AM', '8 AM', '08:00', '13:30', '8:00am'. Anything else
    is a ParseError naming the line it came from.
    """
    m = TIME_RE.match(text)
    if not m:
        raise ParseError("line %d: cannot read time %r "
                         "(try '8:00 AM' or '13:30')" % (lineno, text))
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    meridiem = m.group(3).lower() if m.group(3) else None
    if minute > 59:
        raise ParseError("line %d: minutes out of range in time %r"
                         % (lineno, text))
    if meridiem:
        if hour < 1 or hour > 12:
            raise ParseError("line %d: hour out of range in time %r"
                             % (lineno, text))
        if meridiem == "pm" and hour != 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
    elif hour > 23:
        raise ParseError("line %d: hour out of range in time %r"
                         % (lineno, text))
    return hour * 60 + minute


def parse_time_window(text, lineno):
    """Parse 'START - END' or 'START to END' into (start, end) minutes."""
    parts = re.split(r"\s+to\s+|\s*-\s*", text.strip(), maxsplit=1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ParseError("line %d: time must be a window like "
                         "'8:00 AM - 10:30 AM', got %r" % (lineno, text))
    start = parse_time(parts[0], lineno)
    end = parse_time(parts[1], lineno)
    if end <= start:
        raise ParseError("line %d: time window ends before it starts: %r"
                         % (lineno, text))
    return start, end


def format_time(minutes):
    hour, minute = divmod(minutes, 60)
    meridiem = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return "%d:%02d %s" % (hour12, minute, meridiem)


def parse_day(text):
    """Parse the day file text into (header, jobs). Raises ParseError."""
    header = {}
    jobs = []
    current = None

    def finish_job():
        if current is None:
            return
        for field in REQUIRED_JOB_FIELDS:
            if field not in current:
                raise ParseError(
                    "line %d: job %r is missing a %s line"
                    % (current["_lineno"], current["name"],
                       field.capitalize()))
        jobs.append(current)

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ParseError("line %d: expected 'Field: value', got %r"
                             % (lineno, raw.rstrip()))
        field, value = line.split(":", 1)
        field = field.strip().lower()
        value = value.strip()
        if not value:
            raise ParseError("line %d: %s has no value"
                             % (lineno, field.capitalize()))

        if field == "job":
            finish_job()
            current = {"name": value, "_lineno": lineno}
        elif current is None and field in HEADER_FIELDS:
            if field in header:
                raise ParseError("line %d: duplicate %s header"
                                 % (lineno, field.capitalize()))
            header[field] = value
        elif current is not None and field in JOB_FIELDS:
            if field in current:
                raise ParseError("line %d: job %r already has a %s line"
                                 % (lineno, current["name"],
                                    field.capitalize()))
            if field == "time":
                current["start"], current["end"] = \
                    parse_time_window(value, lineno)
                current["time"] = value
            elif field == "materials":
                items = [item.strip() for item in value.split(";")]
                items = [item for item in items if item]
                if not items:
                    raise ParseError(
                        "line %d: materials line lists nothing" % lineno)
                current["materials"] = items
            else:
                current[field] = value
        else:
            raise ParseError("line %d: do not understand %r here "
                             "(fields are Job, Address, Time, Crew, "
                             "Materials; Business and Date go above the "
                             "first job)" % (lineno, field))
    finish_job()
    if not jobs:
        raise ParseError("no jobs found in the file")
    jobs.sort(key=lambda j: (j["start"], j["end"], j["name"].lower()))
    return header, jobs


def consolidated_materials(jobs):
    """All materials across jobs, deduplicated case-insensitively,
    alphabetical, first-seen spelling kept."""
    seen = {}
    for job in jobs:
        for item in job.get("materials", []):
            seen.setdefault(item.lower(), item)
    return [seen[key] for key in sorted(seen)]


def render_html(header, jobs):
    esc = html.escape
    business = esc(header.get("business", "Day Sheet"))
    date_line = esc(header.get("date", ""))
    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="en"><head><meta charset="utf-8">')
    parts.append("<title>%s%s</title>" % (
        business, (" - " + date_line) if date_line else ""))
    parts.append("""<style>
  * { box-sizing: border-box; }
  body { font-family: Arial, Helvetica, sans-serif; color: #111;
         margin: 24px; }
  h1 { font-size: 22px; margin: 0 0 2px 0; }
  .date { font-size: 14px; color: #444; margin-bottom: 16px; }
  .job { border: 1.5px solid #111; border-radius: 6px; padding: 10px 14px;
         margin-bottom: 12px; page-break-inside: avoid; }
  .job-head { display: flex; justify-content: space-between;
              align-items: baseline; }
  .job-name { font-size: 16px; font-weight: bold; }
  .job-time { font-size: 14px; font-weight: bold; white-space: nowrap; }
  .addr { font-size: 14px; margin: 2px 0; }
  .crew { font-size: 13px; color: #333; margin: 2px 0 6px 0; }
  ul.check { list-style: none; margin: 6px 0 2px 0; padding: 0;
             columns: 2; }
  ul.check li { font-size: 13px; padding: 1.5px 0;
                break-inside: avoid; }
  .box { display: inline-block; width: 11px; height: 11px;
         border: 1.5px solid #111; border-radius: 2px;
         margin-right: 7px; vertical-align: -1px; }
  h2 { font-size: 16px; margin: 18px 0 6px 0; }
  .consolidated { border: 1.5px dashed #555; border-radius: 6px;
                  padding: 10px 14px; page-break-inside: avoid; }
  .consolidated ul.check { columns: 3; }
  @page { margin: 12mm; }
  @media print { body { margin: 0; } }
</style>""")
    parts.append("</head><body>")
    parts.append("<h1>%s</h1>" % business)
    if date_line:
        parts.append('<div class="date">%s</div>' % date_line)
    for job in jobs:
        parts.append('<div class="job">')
        parts.append('<div class="job-head"><span class="job-name">%s</span>'
                     '<span class="job-time">%s - %s</span></div>'
                     % (esc(job["name"]), format_time(job["start"]),
                        format_time(job["end"])))
        parts.append('<div class="addr">%s</div>' % esc(job["address"]))
        if job.get("crew"):
            parts.append('<div class="crew">Crew: %s</div>'
                         % esc(job["crew"]))
        if job.get("materials"):
            parts.append('<ul class="check">')
            for item in job["materials"]:
                parts.append('<li><span class="box"></span>%s</li>'
                             % esc(item))
            parts.append("</ul>")
        parts.append("</div>")
    materials = consolidated_materials(jobs)
    if materials:
        parts.append("<h2>Load the truck: everything for the day</h2>")
        parts.append('<div class="consolidated"><ul class="check">')
        for item in materials:
            parts.append('<li><span class="box"></span>%s</li>' % esc(item))
        parts.append("</ul></div>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = None
    if "-o" in argv:
        idx = argv.index("-o")
        if idx + 1 >= len(argv):
            print("error: -o needs an output filename", file=sys.stderr)
            return 1
        out = argv[idx + 1]
        del argv[idx:idx + 2]
    if len(argv) != 1:
        print("usage: crew_day_sheet.py day.txt [-o sheet.html]", file=sys.stderr)
        print("CrewDay Sheet: turn a plain text list of the day's jobs into a printable HTML day sheet.", file=sys.stderr)
        print("Input: a text file with optional Business and Date headers, then one block per job with Job, Address, and Time lines (Crew and Materials are optional, materials separated by semicolons).", file=sys.stderr)
        print("Example: python3 crew_day_sheet.py sample-day.txt -o sample-day-sheet.html", file=sys.stderr)
        return 1
    path = argv[0]
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print("error: cannot read %s: %s" % (path, exc.strerror or exc),
              file=sys.stderr)
        return 1
    try:
        header, jobs = parse_day(text)
    except ParseError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    if out is None:
        base = path[:-4] if path.lower().endswith(".txt") else path
        out = base + "-sheet.html"
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(render_html(header, jobs))
    except OSError as exc:
        print("error: cannot write %s: %s" % (out, exc.strerror or exc),
              file=sys.stderr)
        return 1
    print("Wrote %s (%d jobs, first at %s)"
          % (out, len(jobs), format_time(jobs[0]["start"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
