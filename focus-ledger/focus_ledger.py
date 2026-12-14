#!/usr/bin/env python3
"""FocusLedger: personal focus/time ledger report generator.

Single file, Python 3, standard library only. Pure local, no network.
Reads a plain text log and writes a self-contained HTML report.
"""
import argparse
import html
import os
import re
import sys
from datetime import datetime, timedelta

UNTAGGED = "(untagged)"

RANGE_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s*->\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})$"
)
DURATION_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+(\S+)$")
DURATION_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?$")


def fmt_minutes(minutes):
    """Format minutes as H:MM (e.g. 150 -> 2:30)."""
    minutes = int(minutes)
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def parse_duration(text):
    """Parse '90m', '2h', '1h30m' to minutes. Return None if invalid."""
    m = DURATION_RE.match(text.strip())
    if not m:
        return None
    hours_s, mins_s = m.group(1), m.group(2)
    if hours_s is None and mins_s is None:
        return None
    total = 0
    if hours_s is not None:
        total += int(hours_s) * 60
    if mins_s is not None:
        total += int(mins_s)
    if total <= 0:
        return None
    return total


def parse_log(text):
    """Return (blocks, malformed).

    blocks: list of dicts with keys minutes, label, project, date (str YYYY-MM-DD).
    malformed: list of (line_number, original_text).
    """
    blocks = []
    malformed = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        # Need at least: time-spec | label ; optional third field is project
        if len(parts) not in (2, 3) or not parts[1]:
            # label is required in form; empty label counts as malformed
            # Also a single field or 4+ fields is malformed.
            malformed.append((lineno, raw))
            continue
        spec = parts[0]
        label = parts[1]
        project = UNTAGGED
        if len(parts) == 3:
            proj = parts[2]
            if not proj.startswith("#") or len(proj) < 2 or not proj[1:].strip():
                malformed.append((lineno, raw))
                continue
            project = proj[1:].strip()
        # Try range form first (contains ->)
        if "->" in spec:
            m = RANGE_RE.match(spec)
            if not m:
                malformed.append((lineno, raw))
                continue
            try:
                start = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
                end = datetime.strptime(m.group(2), "%Y-%m-%d %H:%M")
            except ValueError:
                malformed.append((lineno, raw))
                continue
            if end < start:
                end += timedelta(days=1)
            if end == start:
                malformed.append((lineno, raw))
                continue
            minutes = int((end - start).total_seconds() // 60)
            if minutes <= 0:
                malformed.append((lineno, raw))
                continue
            blocks.append({
                "minutes": minutes,
                "label": label,
                "project": project,
                "date": start.strftime("%Y-%m-%d"),
            })
        else:
            m = DURATION_LINE_RE.match(spec)
            if not m:
                malformed.append((lineno, raw))
                continue
            date_str, dur_str = m.group(1), m.group(2)
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                malformed.append((lineno, raw))
                continue
            minutes = parse_duration(dur_str)
            if minutes is None:
                malformed.append((lineno, raw))
                continue
            blocks.append({
                "minutes": minutes,
                "label": label,
                "project": project,
                "date": date_str,
            })
    return blocks, malformed


def compute_stats(blocks):
    total = sum(b["minutes"] for b in blocks)
    per_project = {}
    per_day = {}
    for b in blocks:
        per_project[b["project"]] = per_project.get(b["project"], 0) + b["minutes"]
        per_day[b["date"]] = per_day.get(b["date"], 0) + b["minutes"]
    projects_sorted = sorted(per_project.items(), key=lambda kv: (-kv[1], kv[0]))
    days_sorted = sorted(per_day.items())
    longest = max(blocks, key=lambda b: b["minutes"]) if blocks else None
    # Streak: consecutive days with any focus ending on most recent date present
    streak = 0
    if days_sorted:
        day_set = set(per_day.keys())
        cur = datetime.strptime(days_sorted[-1][0], "%Y-%m-%d").date()
        while cur.strftime("%Y-%m-%d") in day_set:
            streak += 1
            cur -= timedelta(days=1)
    return {
        "total": total,
        "per_project": projects_sorted,
        "per_day": days_sorted,
        "longest": longest,
        "streak": streak,
    }


def build_html(blocks, malformed, stats):
    total = stats["total"]
    per_project = stats["per_project"]
    per_day = stats["per_day"]
    longest = stats["longest"]
    streak = stats["streak"]
    max_day = max((m for _, m in per_day), default=0)

    project_rows = "\n".join(
        f'<tr><td>{html.escape(p)}</td><td data-project-minutes="{m}">{m}</td>'
        f'<td>{fmt_minutes(m)}</td></tr>'
        for p, m in per_project
    )
    day_rows = "\n".join(
        f'<tr><td>{html.escape(d)}</td><td data-day-minutes="{m}">{m}</td>'
        f'<td>{fmt_minutes(m)}</td></tr>'
        for d, m in per_day
    )
    bar_rows_parts = []
    for d, m in per_day:
        pct = (m / max_day * 100) if max_day else 0
        bar_rows_parts.append(
            f'<div class="bar-row"><span class="bar-date">{html.escape(d)}</span>'
            f'<div class="bar-track"><div class="bar" style="width:{pct:.1f}%"></div></div>'
            f'<span class="bar-min" data-bar-minutes="{m}">{m} min ({fmt_minutes(m)})</span></div>'
        )
    bar_rows = "\n".join(bar_rows_parts)

    if longest:
        longest_html = (
            f'<p id="longest">Longest single block: <span data-longest-minutes="{longest["minutes"]}">'
            f'{longest["minutes"]}</span> minutes ({fmt_minutes(longest["minutes"])}) - '
            f'{html.escape(longest["label"])} - project {html.escape(longest["project"])} - '
            f'started {html.escape(longest["date"])}</p>'
        )
    else:
        longest_html = '<p id="longest">Longest single block: none</p>'

    if malformed:
        items = "\n".join(
            f'<li>Line {n}: {html.escape(t)}</li>' for n, t in malformed
        )
        malformed_html = f'<p>{len(malformed)} malformed lines</p>\n<ul>\n{items}\n</ul>'
    else:
        malformed_html = '<p>0 malformed lines</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>FocusLedger Report</title>
<style>
body {{ font-family: sans-serif; margin: 2em; color: #222; }}
table {{ border-collapse: collapse; margin-bottom: 1.5em; }}
th, td {{ border: 1px solid #ccc; padding: 4px 10px; text-align: left; }}
.bar-row {{ display: flex; align-items: center; gap: 10px; margin: 4px 0; }}
.bar-date {{ width: 110px; }}
.bar-track {{ flex: 1; background: #eee; height: 18px; }}
.bar {{ background: #2f6f4e; height: 18px; }}
.bar-min {{ width: 160px; }}
</style>
</head>
<body>
<h1>FocusLedger Report</h1>
<p id="total">Total focus time: <span data-total-minutes="{total}">{total}</span> minutes ({fmt_minutes(total)})</p>
<p id="streak">Current streak: <span data-streak="{streak}">{streak}</span> day(s). Streak definition: consecutive days with any logged focus, ending on the most recent date present in the log.</p>
<p>Overnight rule: in range form, if END is earlier than START, END rolls forward to the next day. All of a block's minutes are attributed to the day the block STARTED.</p>
<h2>Totals per project</h2>
<table>
<tr><th>Project</th><th>Minutes</th><th>H:MM</th></tr>
{project_rows}
</table>
<h2>Totals per day</h2>
<table>
<tr><th>Day</th><th>Minutes</th><th>H:MM</th></tr>
{day_rows}
</table>
<h2>Longest block</h2>
{longest_html}
<h2>Per-day bar summary</h2>
{bar_rows}
<h2>Malformed lines</h2>
<div id="malformed" data-malformed-count="{len(malformed)}">
{malformed_html}
</div>
</body>
</html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(prog="focus_ledger.py", description="FocusLedger report generator: read a plain text log of focus blocks and write an HTML report with totals per project and per day, the longest block, and the current streak. Log lines are either 'START -> END | label | #project' with YYYY-MM-DD HH:MM times, or 'YYYY-MM-DD DUR | label | #project' with a duration such as 1h30m.", epilog="Example: python3 focus_ledger.py sample-week.txt --out sample-report.html")
    parser.add_argument("logfile", help="path to the focus log text file, one block per line (range form or duration form, see the description)")
    parser.add_argument("--out", default="focus-report.html", help="output HTML path (default: focus-report.html)")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.logfile):
        print(f"ERROR: log file not found: {args.logfile}")
        return 1
    try:
        with open(args.logfile, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"ERROR: cannot read log file {args.logfile}: {exc.strerror or exc}")
        return 1

    blocks, malformed = parse_log(text)
    if not blocks:
        print("ERROR: no valid focus blocks found in log (empty log).")
        return 1

    stats = compute_stats(blocks)
    page = build_html(blocks, malformed, stats)
    try:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(page)
    except OSError as exc:
        print(f"ERROR: cannot write output {args.out}: {exc.strerror or exc}")
        return 1

    print(f"Total focus time: {stats['total']} minutes ({fmt_minutes(stats['total'])})")
    print("Totals per project:")
    for proj, mins in stats["per_project"]:
        print(f"  {proj}: {mins} minutes ({fmt_minutes(mins)})")
    print(f"Current streak: {stats['streak']} day(s)")
    print(f"Malformed lines: {len(malformed)}")
    print(f"Report written to: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
