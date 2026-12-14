#!/usr/bin/env python3
"""CommitCard: print a weekly activity card for a local git repo.

Read-only. Drives the git CLI with list-form subprocess arguments (never a
shell) and changes nothing in the repo.

Window rule (stated plainly, and used everywhere below):
  For a window of N days, a commit counts if its committer date in local
  time falls on or after the calendar date N days before today and on or
  before today. So the calendar date N days ago is included, and the
  calendar date N+1 days ago is excluded. Per-day rows run from that
  start date through today, inclusive.
"""

import argparse
import html
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta

TYPES = [
    "build",
    "chore",
    "ci",
    "docs",
    "feat",
    "fix",
    "perf",
    "refactor",
    "style",
    "test",
    "other/unprefixed",
]

TYPE_RE = re.compile(
    r"^(feat|fix|docs|chore|refactor|test|perf|build|ci|style)"
    r"(\([^)]*\))?!?:\s",
    re.IGNORECASE,
)


def run_git(repo, args):
    return subprocess.run(
        ["git", "-C", repo] + args,
        capture_output=True,
        text=True,
        check=False,
    )


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    return 2


def load_commits(repo):
    """Return a list of dicts: timestamp, author, subject, files."""
    result = run_git(
        repo,
        [
            "log",
            "--pretty=format:COMMIT%x1f%ct%x1f%an%x1f%ae%x1f%s",
            "--name-only",
        ],
    )
    if result.returncode != 0:
        # An empty repo (no commits yet) is not an error for this tool.
        head = run_git(repo, ["rev-parse", "--verify", "HEAD"])
        if head.returncode != 0:
            return []
        raise RuntimeError(result.stderr.strip() or "git log failed")
    commits = []
    current = None
    for line in result.stdout.splitlines():
        if line.startswith("COMMIT\x1f"):
            parts = line.split("\x1f")
            # parts: COMMIT, timestamp, author name, author email, subject
            if len(parts) != 5:
                continue
            current = {
                "timestamp": int(parts[1]),
                "author": (
                    f"{parts[2]} <{parts[3]}>" if parts[3] else parts[2]
                ),
                "subject": parts[4],
                "files": [],
            }
            commits.append(current)
        elif line.strip() and current is not None:
            current["files"].append(line.strip())
    return commits


def commit_type(subject):
    match = TYPE_RE.match(subject.strip())
    if match:
        return match.group(1).lower()
    return "other/unprefixed"


def window_start(now, days):
    start_date = now.date() - timedelta(days=days)
    return datetime(start_date.year, start_date.month, start_date.day,
                    tzinfo=now.tzinfo)


def in_window(commit, now, days):
    start_date = now.date() - timedelta(days=days)
    day = datetime.fromtimestamp(commit["timestamp"], tz=now.tzinfo).date()
    return start_date <= day <= now.date()


def summarise(commits, now, days):
    selected = [c for c in commits if in_window(c, now, days)]
    start_date = (now.date() - timedelta(days=days))
    per_day = Counter()
    for commit in selected:
        day = datetime.fromtimestamp(
            commit["timestamp"], tz=now.tzinfo).date()
        per_day[day] += 1
    days_list = []
    day = start_date
    while day <= now.date():
        days_list.append((day, per_day.get(day, 0)))
        day += timedelta(days=1)
    authors = Counter(c["author"] for c in selected)
    types = Counter(commit_type(c["subject"]) for c in selected)
    files = Counter()
    for commit in selected:
        for name in set(commit["files"]):
            files[name] += 1
    return {
        "total": len(selected),
        "per_day": days_list,
        "authors": sorted(authors.items(), key=lambda kv: (-kv[1], kv[0])),
        "types": sorted(
            ((name, types.get(name, 0)) for name in TYPES),
            key=lambda kv: (-kv[1], kv[0]),
        ),
        "files": sorted(files.items(), key=lambda kv: (-kv[1], kv[0]))[:10],
    }


def sorted_types_full(types_counter_items):
    return types_counter_items


def render_text(repo, now, days, summary, total7, total30):
    tz_name = now.tzname() or "local"
    offset = now.strftime("%z")
    start = window_start(now, days).date()
    lines = []
    lines.append("CommitCard")
    lines.append(f"Repository: {repo}")
    lines.append(
        f"Timezone: {tz_name} (UTC{offset}) local time"
    )
    lines.append(
        f"Range read: {start.isoformat()} to {now.date().isoformat()} "
        f"(local time)"
    )
    lines.append(
        "Window rule: commits whose local date is on or after the "
        f"date {days} days ago, and on or before today, are included."
    )
    lines.append("")
    lines.append("Totals:")
    lines.append(f"Last 7 days: {total7}")
    lines.append(f"Last 30 days: {total30}")
    lines.append(f"Selected window total: {summary['total']}")
    lines.append("")
    lines.append(f"Commits per day ({days} days):")
    for day, count in summary["per_day"]:
        lines.append(f"{day.isoformat()}: {count}")
    lines.append("")
    lines.append(f"Commits by author ({days} days):")
    if summary["authors"]:
        for name, count in summary["authors"]:
            lines.append(f"{name}: {count}")
    else:
        lines.append("(none)")
    lines.append("")
    lines.append(f"Commits by type ({days} days):")
    lines.append(
        "Commits with no recognised conventional prefix count as "
        "other/unprefixed."
    )
    for name, count in summary["types"]:
        lines.append(f"{name}: {count}")
    lines.append("")
    lines.append(f"Most-changed files ({days} days, top 10):")
    if summary["files"]:
        for name, count in summary["files"]:
            lines.append(f"{name}: {count}")
    else:
        lines.append("(none)")
    lines.append("")
    lines.append(f"Bar chart (commits per day, {days} days):")
    for day, count in summary["per_day"]:
        bar = "#" * count
        lines.append(f"{day.isoformat()} | {bar} {count}")
    return "\n".join(lines) + "\n"


def render_html(repo, now, days, summary, total7, total30):
    tz_name = now.tzname() or "local"
    offset = now.strftime("%z")
    start = window_start(now, days).date()
    esc = html.escape

    def table(headers, rows):
        out = ["<table>", "<tr>"]
        out += [f"<th>{esc(h)}</th>" for h in headers]
        out.append("</tr>")
        for row in rows:
            out.append("<tr>")
            out += [f"<td>{esc(str(cell))}</td>" for cell in row]
            out.append("</tr>")
        out.append("</table>")
        return "\n".join(out)

    max_day = max((count for _, count in summary["per_day"]), default=0)
    bars = []
    for day, count in summary["per_day"]:
        width = int(100 * count / max_day) if max_day else 0
        bars.append(
            f'<div class="bar-row"><span>{day.isoformat()}</span>'
            f'<div class="bar" style="width:{width}%"></div>'
            f"<span>{count}</span></div>"
        )
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        "<title>CommitCard</title>",
        "<style>",
        "body{font-family:system-ui,sans-serif;max-width:800px;"
        "margin:2em auto;padding:0 1em}",
        "table{border-collapse:collapse;margin:1em 0}",
        "th,td{border:1px solid #999;padding:4px 10px;text-align:left}",
        ".bar-row{display:flex;gap:8px;align-items:center;margin:2px 0}",
        ".bar{background:#4a7;height:14px;min-width:0}",
        "</style>",
        "</head>",
        "<body>",
        "<h1>CommitCard</h1>",
        f"<p>Repository: {esc(repo)}</p>",
        f"<p>Timezone: {esc(tz_name)} (UTC{esc(offset)}) local time</p>",
        f"<p>Range read: {start.isoformat()} to "
        f"{now.date().isoformat()} (local time)</p>",
        "<p>Window rule: commits whose local date is on or after the "
        f"date {days} days ago, and on or before today, are included.</p>",
        "<h2>Totals</h2>",
        f"<p>Last 7 days: {total7}</p>",
        f"<p>Last 30 days: {total30}</p>",
        f"<p>Selected window total: {summary['total']}</p>",
        "<h2>Commits per day</h2>",
        table(["Date", "Commits"],
              [(d.isoformat(), c) for d, c in summary["per_day"]]),
        "<h2>Bar chart (commits per day)</h2>",
        "\n".join(bars),
        "<h2>Commits by author</h2>",
        table(["Author", "Commits"], summary["authors"] or [("(none)", 0)]),
        "<h2>Commits by type</h2>",
        "<p>Commits with no recognised conventional prefix count as "
        "other/unprefixed.</p>",
        table(["Type", "Commits"], summary["types"]),
        "<h2>Most-changed files (top 10)</h2>",
        table(["File", "Commits"], summary["files"] or [("(none)", 0)]),
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print a weekly activity card for a local git repo."
    )
    parser.add_argument("repo", nargs="?", default=".",
                        help="path to the git repo (default: .)")
    parser.add_argument("--days", type=int, choices=[7, 30], default=7,
                        help="window in days: 7 or 30 (default: 7)")
    parser.add_argument("--html", metavar="PATH", default=None,
                        help="also write a one-page HTML version to PATH")
    args = parser.parse_args(argv)

    check = run_git(args.repo, ["rev-parse", "--is-inside-work-tree"])
    if check.returncode != 0 or check.stdout.strip() != "true":
        return fail(f"not a git repository: {args.repo}")
    try:
        commits = load_commits(args.repo)
    except Exception as exc:  # keep the error clean, no traceback
        return fail(str(exc))

    now = datetime.now().astimezone()
    summary = summarise(commits, now, args.days)
    total7 = summarise(commits, now, 7)["total"]
    total30 = summarise(commits, now, 30)["total"]

    text = render_text(args.repo, now, args.days, summary, total7, total30)
    sys.stdout.write(text)

    if args.html:
        page = render_html(args.repo, now, args.days, summary,
                           total7, total30)
        try:
            with open(args.html, "w", encoding="utf-8") as handle:
                handle.write(page)
        except OSError as exc:
            return fail(f"could not write HTML file: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
