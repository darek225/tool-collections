#!/usr/bin/env python3
"""MeterRead: report usage and cost from a manual utility meter log CSV.

Input CSV columns: date, meter, reading, with an optional 4th column: note.
Readings are cumulative meter values. Rows may be out of order.

All money and usage math uses Decimal. Standard library only.
Manual log by design: no network, no accounts.
"""

import argparse
import csv
import sys
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
RESET_TEXT = "RESET"


def parse_decimal(text):
    """Return Decimal(text) or None if it is not a valid decimal number."""
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite():
        return None
    return value


def parse_date(text):
    """Return a date for YYYY-MM-DD text, or None."""
    parts = text.split("-")
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


@dataclass
class Row:
    line_no: int
    day: date
    meter: str
    is_reset: bool
    reading: object = None      # Decimal for a normal row, None for RESET
    reset_base: object = None   # Decimal or None, only for RESET rows


@dataclass
class Period:
    meter: str
    from_day: date
    to_day: date
    days: int
    usage: Decimal
    daily: Decimal
    cost: Decimal
    after_reset: bool = False
    spike: bool = False
    spike_prior_daily: object = None  # Decimal when spike is True


@dataclass
class Anomaly:
    meter: str
    line_no: int
    day: date
    reading: Decimal
    prev_day: date
    prev_reading: Decimal


@dataclass
class ResetEvent:
    meter: str
    line_no: int
    day: date
    base: object  # Decimal or None


@dataclass
class MeterResult:
    meter: str
    reading_count: int = 0
    periods: list = field(default_factory=list)
    anomalies: list = field(default_factory=list)
    resets: list = field(default_factory=list)

    @property
    def total_usage(self):
        total = Decimal("0")
        for period in self.periods:
            total += period.usage
        return total

    @property
    def total_days(self):
        return sum(period.days for period in self.periods)

    @property
    def total_cost(self):
        total = Decimal("0")
        for period in self.periods:
            total += period.cost
        return total

    @property
    def average_daily(self):
        days = self.total_days
        if days == 0:
            return None
        return self.total_usage / Decimal(days)


@dataclass
class ParseResult:
    rows_by_meter: dict = field(default_factory=dict)
    malformed: list = field(default_factory=list)    # (line_no, reason)
    duplicates: list = field(default_factory=list)   # (line_no, meter, day)


def parse_csv(path):
    """Read the CSV at path. Returns a ParseResult.

    Raises ValueError with a plain message for file level problems
    (missing file, bad header) so the caller can report it cleanly.
    Row level problems are collected in ParseResult.malformed and
    ParseResult.duplicates, never silently dropped.
    """
    try:
        handle = open(path, newline="", encoding="utf-8-sig")
    except FileNotFoundError:
        raise ValueError("file not found: %s" % path)
    except OSError as exc:
        raise ValueError("cannot read %s: %s" % (path, exc.strerror or exc))

    result = ParseResult()
    seen_keys = {}  # (meter, date) -> line_no of the row that was kept
    with handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("empty file: %s" % path)
        except csv.Error as exc:
            raise ValueError("cannot parse header: %s" % exc)
        header = [cell.strip().lower() for cell in header]
        if header[:3] != ["date", "meter", "reading"]:
            raise ValueError(
                "bad header: expected first columns date,meter,reading, got: %s"
                % ",".join(header)
            )
        try:
            for line_no, raw in enumerate(reader, start=2):
                if not raw or all(cell.strip() == "" for cell in raw):
                    continue  # blank line: not a data row, not counted
                if len(raw) < 3 or len(raw) > 4:
                    result.malformed.append(
                        (line_no, "expected 3 or 4 columns, got %d" % len(raw))
                    )
                    continue
                date_text = raw[0].strip()
                meter = raw[1].strip()
                reading_text = raw[2].strip()
                note = raw[3].strip() if len(raw) == 4 else ""
                day = parse_date(date_text)
                if day is None:
                    result.malformed.append(
                        (line_no, "bad date %r (want YYYY-MM-DD)" % date_text)
                    )
                    continue
                if meter == "":
                    result.malformed.append((line_no, "empty meter name"))
                    continue
                key = (meter, day)
                if key in seen_keys:
                    result.duplicates.append((line_no, meter, day))
                    continue
                if reading_text == RESET_TEXT:
                    base = None
                    if note != "":
                        base = parse_decimal(note)
                        if base is None:
                            result.malformed.append(
                                (line_no, "RESET note %r is not a number" % note)
                            )
                            continue
                    seen_keys[key] = line_no
                    row = Row(line_no=line_no, day=day, meter=meter,
                              is_reset=True, reset_base=base)
                else:
                    reading = parse_decimal(reading_text)
                    if reading is None:
                        result.malformed.append(
                            (line_no,
                             "bad reading %r (want a number or RESET)"
                             % reading_text)
                        )
                        continue
                    seen_keys[key] = line_no
                    row = Row(line_no=line_no, day=day, meter=meter,
                              is_reset=False, reading=reading)
                result.rows_by_meter.setdefault(meter, []).append(row)
        except csv.Error as exc:
            raise ValueError("cannot parse CSV: %s" % exc)
    return result


def build_period(meter, from_day, to_day, usage, rate, after_reset):
    days = (to_day - from_day).days
    daily = usage / Decimal(days) if days > 0 else Decimal("0")
    cost = (usage * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return Period(meter=meter, from_day=from_day, to_day=to_day, days=days,
                  usage=usage, daily=daily, cost=cost,
                  after_reset=after_reset)


def analyse_meter(meter, rows, rate, spike_pct):
    """Build periods, anomalies and reset events for one meter.

    Reset rule: in date sorted order, a RESET row must appear between the
    last old meter reading and the first new meter reading. If the RESET
    row carries a base in its 4th column, the period from the RESET date
    to the next normal reading has usage equal to that reading minus the
    base. If it carries no base, the next normal reading becomes the new
    base and no usage period is emitted across the reset. A lower reading
    with no RESET row since the last normal reading is an anomaly: it
    emits no period, never produces negative usage, and does not change
    the baseline, so the next valid period is measured from the last good
    reading.
    """
    ordered = sorted(rows, key=lambda r: (r.day, r.line_no))
    result = MeterResult(meter=meter)
    result.reading_count = sum(1 for r in ordered if not r.is_reset)
    threshold_factor = Decimal("1") + spike_pct / Decimal("100")

    baseline_reading = None
    baseline_day = None
    pending_reset = None  # ResetEvent waiting for the next normal row

    def add_period(period):
        prior = result.periods
        if prior:
            prior_total = Decimal("0")
            for old in prior:
                prior_total += old.daily
            prior_avg = prior_total / Decimal(len(prior))
            if period.daily > prior_avg * threshold_factor:
                period.spike = True
                period.spike_prior_daily = prior_avg
        result.periods.append(period)

    for row in ordered:
        if row.is_reset:
            event = ResetEvent(meter=meter, line_no=row.line_no,
                               day=row.day, base=row.reset_base)
            result.resets.append(event)
            pending_reset = event
            continue
        if pending_reset is not None:
            if pending_reset.base is not None:
                if row.reading < pending_reset.base:
                    result.anomalies.append(Anomaly(
                        meter=meter, line_no=row.line_no, day=row.day,
                        reading=row.reading, prev_day=pending_reset.day,
                        prev_reading=pending_reset.base))
                else:
                    add_period(build_period(
                        meter, pending_reset.day, row.day,
                        row.reading - pending_reset.base, rate, True))
            # With no base, this row is the new base and no period is made.
            baseline_reading = row.reading
            baseline_day = row.day
            pending_reset = None
            continue
        if baseline_reading is None:
            baseline_reading = row.reading
            baseline_day = row.day
            continue
        if row.reading < baseline_reading:
            result.anomalies.append(Anomaly(
                meter=meter, line_no=row.line_no, day=row.day,
                reading=row.reading, prev_day=baseline_day,
                prev_reading=baseline_reading))
            continue
        if (row.day - baseline_day).days <= 0:
            result.anomalies.append(Anomaly(
                meter=meter, line_no=row.line_no, day=row.day,
                reading=row.reading, prev_day=baseline_day,
                prev_reading=baseline_reading))
            continue
        add_period(build_period(meter, baseline_day, row.day,
                                row.reading - baseline_reading, rate, False))
        baseline_reading = row.reading
        baseline_day = row.day
    return result


def fmt_num(value):
    """Plain decimal text with trailing zeros trimmed."""
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text if text else "0"


def fmt_daily(value):
    return format(value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP), "f")


def fmt_money(value):
    return "$" + format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


TEMPLATE = """date,meter,reading,note
2027-01-01,electric,10000,starting reading: replace with your meter value
2027-01-01,water,5000,starting reading: replace with your meter value
2027-02-01,electric,10650,
2027-02-01,water,6650,
2027-03-01,electric,11300,
2027-03-01,water,8300,
2027-03-15,electric,RESET,0
2027-03-20,electric,120,first reading on the replacement meter
"""

CHART_WIDTH = 40


def chart_lines(periods):
    """ASCII usage-over-time chart lines for one meter's periods.

    One bar per period, labeled with the period end date and the
    exact Decimal usage from the period list. The longest bar is
    CHART_WIDTH characters; every other bar is usage scaled by the
    same factor, rounded half up to a whole character, so the chart
    is derived from the same Decimal values the report prints.
    """
    if not periods:
        return []
    max_usage = max(p.usage for p in periods)
    lines = []
    if max_usage <= 0:
        lines.append("  Usage over time: all periods are zero usage, "
                     "nothing to chart.")
        return lines
    per_char = max_usage / Decimal(CHART_WIDTH)
    lines.append("  Usage over time (bar per period, one # is about "
                 "%s units, longest bar is %d):" % (fmt_num(per_char),
                                                     CHART_WIDTH))
    for period in periods:
        count = int((period.usage / per_char).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
        if period.usage > 0 and count < 1:
            count = 1
        lines.append("    %s |%s %s" % (period.to_day.isoformat(),
                                        "#" * count,
                                        fmt_num(period.usage)))
    return lines


def build_report(parsed, results, source_name, rate, spike_pct):
    lines = []
    lines.append("MeterRead Report")
    lines.append("Input: %s" % source_name)
    lines.append("Rate: %s per unit" % fmt_num(rate))
    lines.append("Spike threshold: %s percent over the rolling average "
                 "of prior periods" % fmt_num(spike_pct))
    lines.append("")
    if not results:
        lines.append("No valid meter data found.")
        lines.append("")
    for res in results:
        lines.append("Meter: %s" % res.meter)
        lines.append("  Valid readings: %d" % res.reading_count)
        lines.append("  Periods:")
        if not res.periods:
            lines.append("    (none)")
        for period in res.periods:
            marker = " (first reading after reset)" if period.after_reset else ""
            lines.append(
                "    %s to %s: %d days, usage %s, daily %s, cost %s%s"
                % (period.from_day.isoformat(), period.to_day.isoformat(),
                   period.days, fmt_num(period.usage),
                   fmt_daily(period.daily), fmt_money(period.cost), marker))
            if period.spike:
                lines.append(
                    "    SPIKE: period %s to %s daily usage %s exceeds "
                    "rolling average of prior periods %s by more than "
                    "%s percent (possible leak or misread)."
                    % (period.from_day.isoformat(),
                       period.to_day.isoformat(),
                       fmt_daily(period.daily),
                       fmt_daily(period.spike_prior_daily),
                       fmt_num(spike_pct)))
        lines.extend(chart_lines(res.periods))
        lines.append("  Total usage: %s" % fmt_num(res.total_usage))
        lines.append("  Total cost: %s" % fmt_money(res.total_cost))
        if res.average_daily is None:
            lines.append("  Average daily usage: n/a (no complete periods)")
        else:
            lines.append("  Average daily usage: %s over %d days"
                         % (fmt_daily(res.average_daily), res.total_days))
        for event in res.resets:
            if event.base is None:
                lines.append(
                    "  Reset on %s (line %d): no base given, next reading "
                    "becomes the new base, no usage counted across the reset."
                    % (event.day.isoformat(), event.line_no))
            else:
                lines.append(
                    "  Reset on %s (line %d): new meter base %s, usage "
                    "after the reset is counted from that base."
                    % (event.day.isoformat(), event.line_no,
                       fmt_num(event.base)))
        for anomaly in res.anomalies:
            lines.append(
                "  ANOMALY: line %d, %s reading %s is lower than the "
                "previous reading %s on %s, with no reset row. No usage "
                "counted for this reading and no negative usage recorded."
                % (anomaly.line_no, anomaly.day.isoformat(),
                   fmt_num(anomaly.reading),
                   fmt_num(anomaly.prev_reading),
                   anomaly.prev_day.isoformat()))
        lines.append("")
    lines.append("Malformed rows: %d" % len(parsed.malformed))
    for line_no, reason in parsed.malformed:
        lines.append("  line %d: %s" % (line_no, reason))
    lines.append("Duplicate date+meter rows: %d" % len(parsed.duplicates))
    for line_no, meter, day in parsed.duplicates:
        lines.append(
            "  line %d: duplicate of an earlier %s row dated %s, "
            "reported here and not merged or counted again."
            % (line_no, meter, day.isoformat()))
    lines.append("")
    lines.append("Footer: MeterRead works from a manual log you keep "
                 "yourself. No network, no accounts, no uploads.")
    return "\n".join(lines) + "\n"


def decimal_arg(text):
    value = parse_decimal(text)
    if value is None:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="meter_read.py",
        description="Report usage and cost from a manual meter log CSV.")
    parser.add_argument("log", nargs="?", default=None,
                        help="path to the meter log CSV")
    parser.add_argument("--rate", type=decimal_arg, default=None,
                        help="cost per unit, for example 0.012")
    parser.add_argument("--template", action="store_true",
                        help="print a ready-to-fill log template and exit; "
                             "no log file or rate needed")
    parser.add_argument("--spike-pct", type=decimal_arg,
                        default=Decimal("50"),
                        help="spike threshold percent (default 50)")
    parser.add_argument("--out", default=None,
                        help="also write the report to this file")
    args = parser.parse_args(argv)

    if args.template:
        sys.stdout.write(TEMPLATE)
        return 0
    if args.log is None:
        parser.error("a log file is required (or use --template)")
    if args.rate is None:
        parser.error("--rate is required")

    if args.rate < 0:
        print("Error: --rate must not be negative.", file=sys.stderr)
        return 2
    if args.spike_pct < 0:
        print("Error: --spike-pct must not be negative.", file=sys.stderr)
        return 2

    try:
        parsed = parse_csv(args.log)
    except ValueError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 2

    results = []
    for meter in sorted(parsed.rows_by_meter):
        results.append(analyse_meter(meter, parsed.rows_by_meter[meter],
                                     args.rate, args.spike_pct))
    report = build_report(parsed, results, args.log, args.rate,
                          args.spike_pct)
    sys.stdout.write(report)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(report)
        except OSError as exc:
            print("Error: cannot write %s: %s"
                  % (args.out, exc.strerror or exc), file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
