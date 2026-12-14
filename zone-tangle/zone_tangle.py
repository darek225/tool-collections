#!/usr/bin/env python3
"""ZoneTangle - DST danger-date finder for a recurring event.

Single-file, standard library only. Uses zoneinfo for all timezone math.
"""
import argparse
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def tz_db_version():
    """Return tz database version string if available, else a system note."""
    # 1. tzdata pip package
    try:
        import tzdata  # type: ignore
        v = getattr(tzdata, "__version__", None)
        if v:
            return f"tz database version: {v} (tzdata package)"
    except Exception:
        pass
    try:
        from importlib.metadata import version as _pkg_version
        v = _pkg_version("tzdata")
        if v:
            return f"tz database version: {v} (tzdata package)"
    except Exception:
        pass
    # 2. system tzdata.zi header, e.g. "# version 2024a"
    for candidate in ("/usr/share/zoneinfo/tzdata.zi",):
        try:
            with open(candidate, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith("# version"):
                        ver = line.replace("# version", "").strip()
                        if ver:
                            return f"tz database version: {ver} (system tz database)"
                    if line and not line.startswith("#"):
                        break
        except Exception:
            pass
    return "tz database version: unknown (system tz database)"


def format_offset(dt):
    off = dt.utcoffset()
    if off is None:
        return "+00:00"
    total = int(off.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{(total % 3600) // 60:02d}"


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="zone_tangle.py",
        description="DST danger-date finder for a recurring event.",
    )
    p.add_argument("--weekday", required=True, help="mon, tue, wed, thu, fri, sat, or sun")
    p.add_argument("--time", required=True, dest="time_str", help="local wall time HH:MM")
    p.add_argument("--zone", required=True, dest="home_zone", help="home IANA zone name")
    p.add_argument("--to", required=True, dest="to", help="comma-separated target IANA zone names")
    p.add_argument("--count", type=int, default=8, help="number of occurrences (default 8)")
    p.add_argument("--from", dest="from_date", default=None, help="start date YYYY-MM-DD (default today)")
    p.add_argument("--html", dest="html_file", default=None, help="write standalone HTML table to FILE")
    p.add_argument("--json", dest="json_out", nargs="?", const="-", default=None,
                   help="write JSON output to stdout (no value) or to FILE")
    args = p.parse_args(argv)

    # Clean validation, no tracebacks.
    wd = args.weekday.strip().lower()[:3]
    if wd not in WEEKDAYS:
        p.error(f"invalid --weekday '{args.weekday}' (expected mon..sun)")
    args.weekday_num = WEEKDAYS[wd]
    args.weekday_label = wd

    parts = args.time_str.strip().split(":")
    if len(parts) != 2:
        p.error(f"invalid --time '{args.time_str}' (expected HH:MM)")
    try:
        hh, mm = int(parts[0]), int(parts[1])
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError
        args.wall_time = time(hh, mm)
    except ValueError:
        p.error(f"invalid --time '{args.time_str}' (expected HH:MM)")

    if args.from_date is None:
        args.start_date = date.today()
    else:
        try:
            args.start_date = datetime.strptime(args.from_date.strip(), "%Y-%m-%d").date()
        except ValueError:
            p.error(f"invalid --from '{args.from_date}' (expected YYYY-MM-DD)")

    if args.count < 1:
        p.error("--count must be at least 1")

    targets = [z.strip() for z in args.to.split(",") if z.strip()]
    if not targets:
        p.error("--to must list at least one zone")
    args.target_zones = targets

    # Validate zones
    try:
        args.home_tz = ZoneInfo(args.home_zone)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        print(f"error: unknown time zone '{args.home_zone}': {exc}", file=sys.stderr)
        sys.exit(2)
    args.target_tzs = []
    for name in targets:
        try:
            args.target_tzs.append(ZoneInfo(name))
        except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
            print(f"error: unknown time zone '{name}': {exc}", file=sys.stderr)
            sys.exit(2)
    return args


def build_occurrences(args):
    # First date on or after start matching weekday
    delta = (args.weekday_num - args.start_date.weekday()) % 7
    first = args.start_date + timedelta(days=delta)
    occurrences = []
    prev_times = {}  # zone name -> (hour, minute) of previous converted time
    for i in range(args.count):
        occ_date = first + timedelta(days=7 * i)
        home_dt = datetime.combine(occ_date, args.wall_time, tzinfo=args.home_tz)
        targets = {}
        shifted = []
        for name, tz in zip(args.target_zones, args.target_tzs):
            conv = home_dt.astimezone(tz)
            key_time = (conv.hour, conv.minute)
            if name in prev_times and prev_times[name] != key_time:
                shifted.append(name)
            prev_times[name] = key_time
            targets[name] = {
                "date": conv.date().isoformat(),
                "time": conv.strftime("%H:%M"),
                "datetime": conv.isoformat(),
                "utc_offset": format_offset(conv),
            }
        occurrences.append({
            "date": occ_date.isoformat(),
            "weekday": WEEKDAY_NAMES[occ_date.weekday()],
            "home_zone": args.home_zone,
            "home_date": home_dt.date().isoformat(),
            "home_time": home_dt.strftime("%H:%M"),
            "home_datetime": home_dt.isoformat(),
            "home_utc_offset": format_offset(home_dt),
            "targets": targets,
            "shifted_zones": shifted,
            "flagged": bool(shifted),
        })
    return occurrences


def render_text(args, occurrences):
    tzver = tz_db_version()
    header_home = f"Home {args.home_zone}"
    headers = ["Date", header_home] + list(args.target_zones) + ["Flag"]
    rows = []
    for occ in occurrences:
        home_cell = f"{occ['home_date']} {occ['home_time']} ({occ['home_utc_offset']})"
        row = [occ["date"], home_cell]
        for name in args.target_zones:
            t = occ["targets"][name]
            row.append(f"{t['date']} {t['time']} ({t['utc_offset']})")
        if occ["flagged"]:
            row.append("SHIFT: " + ", ".join(occ["shifted_zones"]))
        else:
            row.append("")
        rows.append(row)
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    def fmt(cells):
        return " | ".join(c.ljust(widths[i]) for i, c in enumerate(cells)).rstrip()
    lines = []
    lines.append(f"ZoneTangle: weekly {args.weekday_label} {args.wall_time.strftime('%H:%M')} in {args.home_zone}")
    lines.append(fmt(headers))
    lines.append("-+-".join("-" * w for w in widths))
    for row in rows:
        lines.append(fmt(row))
    lines.append("")
    lines.append(tzver)
    return "\n".join(lines) + "\n"


def render_html(args, occurrences):
    tzver = tz_db_version()
    home = args.home_zone
    target_headers = "".join(f"<th>{name}</th>" for name in args.target_zones)
    body_rows = []
    for occ in occurrences:
        cls = ' class="flagged"' if occ["flagged"] else ""
        cells = [f"<td>{occ['date']}</td>",
                 f"<td>{occ['home_date']} {occ['home_time']} ({occ['home_utc_offset']})</td>"]
        for name in args.target_zones:
            t = occ["targets"][name]
            cells.append(f"<td>{t['date']} {t['time']} ({t['utc_offset']})</td>")
        flag = ("SHIFT: " + ", ".join(occ["shifted_zones"])) if occ["flagged"] else ""
        cells.append(f"<td>{flag}</td>")
        body_rows.append(f"<tr{cls}>" + "".join(cells) + "</tr>")
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>ZoneTangle - {args.weekday_label} {args.wall_time.strftime('%H:%M')} {home}</title>\n"
        "<style>\n"
        "body{font-family:system-ui,sans-serif;margin:2em;}\n"
        "table{border-collapse:collapse;}\n"
        "th,td{border:1px solid #999;padding:6px 10px;text-align:left;}\n"
        "th{background:#eee;}\n"
        "tr.flagged{background:#ffe08a;}\n"
        ".flagged{background:#ffe08a;}\n"
        "</style>\n</head>\n<body>\n"
        f"<h1>ZoneTangle: weekly {args.weekday_label} {args.wall_time.strftime('%H:%M')} in {home}</h1>\n"
        "<table>\n<thead><tr>"
        f"<th>Date</th><th>Home {home}</th>{target_headers}<th>Flag</th>"
        "</tr></thead>\n<tbody>\n"
        + "\n".join(body_rows)
        + "\n</tbody>\n</table>\n"
        f"<p>{tzver}</p>\n</body>\n</html>\n"
    )


def main(argv=None):
    args = parse_args(argv)
    occurrences = build_occurrences(args)

    if args.html_file:
        try:
            Path(args.html_file).write_text(render_html(args, occurrences), encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write HTML file '{args.html_file}': {exc}", file=sys.stderr)
            return 2

    json_text = json.dumps(occurrences, indent=2) + "\n"
    if args.json_out is not None:
        if args.json_out == "-":
            sys.stdout.write(json_text)
            return 0
        try:
            Path(args.json_out).write_text(json_text, encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write JSON file '{args.json_out}': {exc}", file=sys.stderr)
            return 2

    sys.stdout.write(render_text(args, occurrences))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
