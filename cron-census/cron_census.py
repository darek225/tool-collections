#!/usr/bin/env python3
"""CronCensus: a read-only inventory of scheduled automation on a machine.

Reads cron and systemd timer sources and prints one table:
SCHEDULE | COMMAND | SOURCE, plus a summary with per-source counts
and per-source notes for any source that is absent or unreadable.

It runs nothing it finds and changes nothing. The only external
commands it invokes are the read-only list commands `crontab -l`
and `systemctl list-timers --all --no-pager --no-legend`.

Usage:
    python3 cron_census.py [--root DIR]

With --root DIR, file sources are redirected to a snapshot:
    DIR/crontab.txt   user crontab (plain file, instead of `crontab -l`)
    DIR/etc-crontab   /etc/crontab equivalent
    DIR/cron.d/       /etc/cron.d equivalent
    DIR/timers.txt    saved `systemctl list-timers` output

For /etc/crontab and cron.d files, which carry an extra user field
between the schedule and the command, the user is shown as a
"(user) " prefix in the COMMAND column.
"""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMAND_WIDTH = 60
ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\s*=")


def truncate(text, width=COMMAND_WIDTH):
    if len(text) <= width:
        return text
    return text[: width - 3] + "..."


def parse_crontab_lines(lines, source, has_user=False):
    """Parse crontab-format lines into (schedule, command, source) rows."""
    rows = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ENV_RE.match(line):
            continue
        if line.startswith("@"):
            # @daily, @hourly, @reboot, etc.
            if has_user:
                parts = line.split(None, 2)
                if len(parts) < 3:
                    continue
                schedule, user, command = parts
                command = f"({user}) {command}"
            else:
                parts = line.split(None, 1)
                if len(parts) < 2:
                    continue
                schedule, command = parts
            rows.append((schedule, command, source))
        else:
            if has_user:
                parts = line.split(None, 6)
                if len(parts) < 7:
                    continue
                schedule = " ".join(parts[:5])
                user = parts[5]
                command = f"({user}) {parts[6]}"
            else:
                parts = line.split(None, 5)
                if len(parts) < 6:
                    continue
                schedule = " ".join(parts[:5])
                command = parts[5]
            rows.append((schedule, command, source))
    return rows


def parse_timer_lines(lines):
    """Parse `systemctl list-timers --all --no-pager --no-legend` output.

    Loose parsing: the last two whitespace-separated fields on a
    well-formed line are the timer unit and the unit it activates.
    The schedule column shows the timer unit plus the next elapse
    (weekday, date, time, timezone) when that looks parseable.
    The command column shows the service the timer activates.
    """
    rows = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        timer_idx = None
        for i, tok in enumerate(parts):
            if tok.endswith(".timer"):
                timer_idx = i
                break
        if timer_idx is None or timer_idx + 1 >= len(parts):
            continue
        unit = parts[timer_idx]
        activates = parts[timer_idx + 1]
        before = parts[:timer_idx]
        if before and before[0] not in ("-", "n/a") and len(before) >= 4:
            next_elapse = " ".join(before[:4])
            schedule = f"{unit} (next {next_elapse})"
        else:
            schedule = unit
        rows.append((schedule, activates, "systemd timer"))
    return rows


def read_file_lines(path):
    """Return (lines, error_string_or_None)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, str(exc)
    return text.splitlines(), None


def census(root):
    """Return (rows, source_reports).

    source_reports is a list of (source_label, count_or_None, note_or_None)
    in a stable order, one entry per attempted source group.
    """
    rows = []
    reports = []

    # --- user crontab -------------------------------------------------
    if root is not None:
        path = root / "crontab.txt"
        if not path.exists():
            reports.append(("user crontab", None,
                            f"absent (no file at {path})"))
        else:
            lines, err = read_file_lines(path)
            if err is not None:
                reports.append(("user crontab", None, f"unreadable ({err})"))
            else:
                found = parse_crontab_lines(lines, "user crontab")
                rows.extend(found)
                reports.append(("user crontab", len(found), None))
    else:
        if shutil.which("crontab") is None:
            reports.append(("user crontab", None,
                            "crontab command not installed"))
        else:
            try:
                proc = subprocess.run(
                    ["crontab", "-l"],
                    capture_output=True, text=True, timeout=15,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                reports.append(("user crontab", None,
                                f"could not run crontab -l ({exc})"))
            else:
                if proc.returncode != 0:
                    detail = (proc.stderr or "").strip().splitlines()
                    detail = detail[0] if detail else f"exit {proc.returncode}"
                    reports.append(("user crontab", None,
                                    f"no crontab or unreadable ({detail})"))
                else:
                    found = parse_crontab_lines(
                        proc.stdout.splitlines(), "user crontab")
                    rows.extend(found)
                    reports.append(("user crontab", len(found), None))

    # --- /etc/crontab -------------------------------------------------
    etc_path = (root / "etc-crontab") if root is not None else Path("/etc/crontab")
    if not etc_path.exists():
        reports.append(("/etc/crontab", None, f"absent (no file at {etc_path})"))
    else:
        lines, err = read_file_lines(etc_path)
        if err is not None:
            reports.append(("/etc/crontab", None, f"unreadable ({err})"))
        else:
            found = parse_crontab_lines(lines, "/etc/crontab", has_user=True)
            rows.extend(found)
            reports.append(("/etc/crontab", len(found), None))

    # --- /etc/cron.d/* ------------------------------------------------
    crond_dir = (root / "cron.d") if root is not None else Path("/etc/cron.d")
    if not crond_dir.is_dir():
        reports.append(("cron.d", None, f"absent (no directory at {crond_dir})"))
    else:
        try:
            entries = sorted(crond_dir.iterdir())
        except OSError as exc:
            reports.append(("cron.d", None, f"unreadable directory ({exc})"))
        else:
            count = 0
            notes = []
            files = [p for p in entries if p.is_file()]
            if not files:
                notes.append("directory present but contains no files")
            for path in files:
                lines, err = read_file_lines(path)
                if err is not None:
                    notes.append(f"{path.name} unreadable ({err})")
                    continue
                found = parse_crontab_lines(
                    lines, f"cron.d/{path.name}", has_user=True)
                rows.extend(found)
                count += len(found)
            reports.append(("cron.d", count, "; ".join(notes) if notes else None))

    # --- systemd timers -----------------------------------------------
    if root is not None:
        path = root / "timers.txt"
        if not path.exists():
            reports.append(("systemd timers", None,
                            f"absent (no file at {path})"))
        else:
            lines, err = read_file_lines(path)
            if err is not None:
                reports.append(("systemd timers", None, f"unreadable ({err})"))
            else:
                found = parse_timer_lines(lines)
                rows.extend(found)
                reports.append(("systemd timers", len(found), None))
    else:
        if shutil.which("systemctl") is None:
            reports.append(("systemd timers", None,
                            "systemctl command not installed"))
        else:
            try:
                proc = subprocess.run(
                    ["systemctl", "list-timers", "--all",
                     "--no-pager", "--no-legend"],
                    capture_output=True, text=True, timeout=15,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                reports.append(("systemd timers", None,
                                f"could not run systemctl list-timers ({exc})"))
            else:
                if proc.returncode != 0:
                    detail = (proc.stderr or "").strip().splitlines()
                    detail = detail[0] if detail else f"exit {proc.returncode}"
                    reports.append(("systemd timers", None,
                                    f"systemctl list-timers failed ({detail})"))
                else:
                    found = parse_timer_lines(proc.stdout.splitlines())
                    rows.extend(found)
                    reports.append(("systemd timers", len(found), None))

    return rows, reports


def render(rows, reports):
    display = [(sched, truncate(cmd), src) for sched, cmd, src in rows]
    sched_w = max([len("SCHEDULE")] + [len(r[0]) for r in display])
    cmd_w = max([len("COMMAND")] + [len(r[1]) for r in display])
    src_w = max([len("SOURCE")] + [len(r[2]) for r in display])

    out = []
    out.append(f"{'SCHEDULE':<{sched_w}} | {'COMMAND':<{cmd_w}} | {'SOURCE':<{src_w}}")
    out.append(f"{'-' * sched_w}-+-{'-' * cmd_w}-+-{'-' * src_w}")
    for sched, cmd, src in display:
        out.append(f"{sched:<{sched_w}} | {cmd:<{cmd_w}} | {src:<{src_w}}")
    out.append("")
    out.append(f"Total: {len(rows)} entries")
    out.append("Per source:")
    for label, count, note in reports:
        if count is not None and note:
            out.append(f"  {label}: {count} entries ({note})")
        elif count is not None:
            out.append(f"  {label}: {count} entries")
        else:
            out.append(f"  {label}: {note}")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Read-only inventory of cron and systemd timer schedules.")
    parser.add_argument(
        "--root", metavar="DIR", default=None,
        help="Read a snapshot from DIR (crontab.txt, etc-crontab, "
             "cron.d/, timers.txt) instead of the live machine.")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else None
    rows, reports = census(root)
    sys.stdout.write(render(rows, reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
