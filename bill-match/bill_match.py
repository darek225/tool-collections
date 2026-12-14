#!/usr/bin/env python3
"""BillMatch: lay a statement over a plan.

Reads an expected-charges CSV (DuesList style) and an actual-charges
CSV, works out every expected occurrence inside a period, and pairs
each occurrence with at most one actual charge. Prints what matched,
what drifted in amount, what is missing, and what was never expected.

Standard library only. All money is decimal.Decimal, printed to the
cent. Dates are YYYY-MM-DD. Month arithmetic (add_months / add_years /
advance) is copied verbatim from dues_list.py in batch39/dues-list.

A --map CSV (columns file, field, column) remaps the header names
of either input CSV to the canonical fields, so a bank or billing
export with its own headers can be read without reformatting it.
"""

import argparse
import calendar
import csv
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

CYCLES = ("weekly", "monthly", "yearly")

NAME_RULE = (
    "names match when their normalized forms are equal, where "
    "normalization is: strip surrounding whitespace, lowercase, and "
    "collapse every run of internal whitespace to a single space. No "
    "substring or fuzzy matching. The aliases file is the only other "
    "route: an actual whose normalized description appears in the "
    "aliases file is treated as the expected name it maps to (both "
    "sides normalized the same way)."
)


def add_months(anchor, months):
    """Add `months` months to `anchor`, clamping the day to month end.

    The anchor day is preserved where possible: Jan 31 plus one month
    is Feb 28 (or Feb 29 in a leap year), and Jan 31 plus two months
    is Mar 31, not Mar 28.
    """
    total = (anchor.year * 12 + (anchor.month - 1)) + months
    year, month_zero = divmod(total, 12)
    month = month_zero + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def add_years(anchor, years):
    """Add `years` years to `anchor`, clamping Feb 29 to Feb 28."""
    try:
        return anchor.replace(year=anchor.year + years)
    except ValueError:
        # Feb 29 in a non-leap target year.
        return anchor.replace(year=anchor.year + years, day=28)


def advance(last_charged, cycle, steps):
    """The landing `steps` cycles after last_charged (steps >= 1)."""
    if cycle == "weekly":
        return last_charged + timedelta(days=7 * steps)
    if cycle == "monthly":
        return add_months(last_charged, steps)
    if cycle == "yearly":
        return add_years(last_charged, steps)
    raise ValueError(f"unknown cycle {cycle!r}")


def normalize(text):
    """Strip, lowercase, collapse internal whitespace runs to one space."""
    return " ".join((text or "").strip().lower().split())


def parse_amount(text, row_num):
    raw = (text or "").strip().replace("$", "").replace(",", "")
    if not raw:
        raise ValueError(f"row {row_num}: missing amount")
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"row {row_num}: bad amount {text!r}")


def parse_date(text, field, row_num):
    text = (text or "").strip()
    if not text:
        raise ValueError(f"row {row_num}: missing {field} date")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"row {row_num}: bad {field} date {text!r} (want YYYY-MM-DD)")


EXPECTED_FIELDS = ("name", "amount", "expected_date", "cycle", "last_charged")
ACTUALS_FIELDS = ("date", "description", "amount")


def open_reader(path, required, label, column_map=None):
    """Open a CSV and return (reader, get) with a checked header.

    A missing file or a bad header raises ValueError/OSError, which the
    caller turns into a hard error (exit 2). column_map optionally maps
    canonical field names to the header names this file actually uses
    (from a --map file); unmapped fields keep their canonical names.
    Header matching is case-insensitive and trims whitespace, the same
    normalization the canonical names already get.
    """
    effective = {}
    for field, column in (column_map or {}).items():
        effective[normalize(field)] = normalize(column)
    for name in required:
        effective.setdefault(normalize(name), normalize(name))
    fh = open(path, newline="", encoding="utf-8")
    reader = csv.DictReader(fh)
    if reader.fieldnames is None:
        fh.close()
        raise ValueError(f"{label} CSV has no header row")
    headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    missing = [effective[normalize(name)] for name in required
               if effective[normalize(name)] not in headers]
    if missing:
        fh.close()
        raise ValueError(
            f"bad header in {label} CSV: missing column(s) "
            f"{', '.join(missing)} (want {', '.join(effective[normalize(name)] for name in required)})"
        )

    def get(row, name):
        key = headers.get(effective.get(normalize(name), normalize(name)))
        return row.get(key, "") if key else ""

    return fh, reader, get, headers


def load_expected(path, column_map=None):
    """Return (rows, warnings) for the expected-charges CSV.

    Each row carries name, amount, and exactly one shape: a fixed
    expected_date, or cycle plus last_charged. A row with both shapes
    or neither is malformed: warned about by line number and skipped.
    """
    fh, reader, get, headers = open_reader(
        path, ("name", "amount"), "expected", column_map)

    def present(field):
        return normalize((column_map or {}).get(field, field)) in headers

    if not present("expected_date") and not (
        present("cycle") and present("last_charged")
    ):
        fh.close()
        raise ValueError(
            "bad header in expected CSV: need an expected_date column or "
            "cycle plus last_charged columns"
        )
    with fh:
        rows = []
        warnings = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            try:
                name = get(row, "name").strip()
                if not name:
                    raise ValueError(f"row {idx}: missing name")
                amount = parse_amount(get(row, "amount"), idx)
                fixed_raw = get(row, "expected_date").strip()
                cycle_raw = get(row, "cycle").strip()
                last_raw = get(row, "last_charged").strip()
                has_fixed = bool(fixed_raw)
                has_cycle = bool(cycle_raw) or bool(last_raw)
                if has_fixed and has_cycle:
                    raise ValueError(
                        f"row {idx}: give either expected_date or cycle "
                        f"plus last_charged, not both"
                    )
                if not has_fixed and not has_cycle:
                    raise ValueError(
                        f"row {idx}: give either expected_date or cycle "
                        f"plus last_charged"
                    )
                if has_fixed:
                    expected_date = parse_date(fixed_raw, "expected_date", idx)
                    rows.append(
                        {
                            "name": name,
                            "amount": amount,
                            "expected_date": expected_date,
                            "cycle": None,
                            "last_charged": None,
                            "line": idx,
                        }
                    )
                else:
                    cycle = cycle_raw.lower()
                    if cycle not in CYCLES:
                        raise ValueError(
                            f"row {idx}: cycle must be one of {', '.join(CYCLES)}"
                        )
                    last_charged = parse_date(last_raw, "last_charged", idx)
                    rows.append(
                        {
                            "name": name,
                            "amount": amount,
                            "expected_date": None,
                            "cycle": cycle,
                            "last_charged": last_charged,
                            "line": idx,
                        }
                    )
            except ValueError as exc:
                warnings.append(str(exc))
                continue
    return rows, warnings


def load_actuals(path, column_map=None):
    """Return (rows, warnings) for the actual-charges CSV.

    Columns: date, description, amount. Rows keep their file order.
    """
    fh, reader, get, _headers = open_reader(
        path, ("date", "description", "amount"), "actuals", column_map
    )
    with fh:
        rows = []
        warnings = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            try:
                charged = parse_date(get(row, "date"), "date", idx)
                description = get(row, "description").strip()
                if not description:
                    raise ValueError(f"row {idx}: missing description")
                amount = parse_amount(get(row, "amount"), idx)
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            rows.append(
                {
                    "date": charged,
                    "description": description,
                    "amount": amount,
                    "order": len(rows),
                    "line": idx,
                }
            )
    return rows, warnings


def load_aliases(path):
    """Return (mapping, warnings): normalized actual -> normalized expected."""
    fh, reader, get, _headers = open_reader(path, ("actual", "expected"), "aliases")
    with fh:
        mapping = {}
        warnings = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            actual = normalize(get(row, "actual"))
            expected = normalize(get(row, "expected"))
            if not actual or not expected:
                warnings.append(f"row {idx}: alias rows need both actual and expected")
                continue
            mapping[actual] = expected
    return mapping, warnings


def load_mapping(path):
    """Return (maps, warnings) for a --map column-mapping CSV.

    The mapping CSV has columns file, field, column: file is
    "expected" or "actuals", field is a canonical BillMatch field for
    that file, and column is the header name the user's CSV actually
    uses for that field. Fields with no row keep their canonical
    header names. An unknown file or field name is a hard error
    (ValueError, exit 2): it is almost certainly a typo, and silently
    ignoring it would map nothing. A row missing a value is warned
    about by line number and skipped, like malformed rows elsewhere.
    A repeated field warns and the later row wins.
    """
    fh, reader, get, _headers = open_reader(
        path, ("file", "field", "column"), "mapping")
    known = {"expected": EXPECTED_FIELDS, "actuals": ACTUALS_FIELDS}
    maps = {"expected": {}, "actuals": {}}
    with fh:
        warnings = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            which = normalize(get(row, "file"))
            field = normalize(get(row, "field"))
            column = (get(row, "column") or "").strip()
            if not which or not field or not column:
                warnings.append(
                    f"row {idx}: mapping rows need file, field, and column")
                continue
            if which not in known:
                raise ValueError(
                    f"mapping row {idx}: file must be 'expected' or "
                    f"'actuals', not {get(row, 'file').strip()!r}")
            if field not in known[which]:
                raise ValueError(
                    f"mapping row {idx}: unknown {which} field "
                    f"{get(row, 'field').strip()!r} (want one of "
                    f"{', '.join(known[which])})")
            if field in maps[which]:
                warnings.append(
                    f"row {idx}: {which} field {field} mapped twice, "
                    f"the later row wins")
            maps[which][field] = column
    return maps, warnings


def occurrences_in_period(row, start, end):
    """Every expected occurrence of one row inside [start, end]."""
    if row["expected_date"] is not None:
        if start <= row["expected_date"] <= end:
            return [row["expected_date"]]
        return []
    results = []
    anchor = row["last_charged"]
    if start <= anchor <= end:
        results.append(anchor)
    steps = 1
    while True:
        landing = advance(anchor, row["cycle"], steps)
        if landing > end:
            break
        if landing >= start:
            results.append(landing)
        steps += 1
    return results


def collect_occurrences(rows, start, end):
    occurrences = []
    for row in rows:
        for landing in occurrences_in_period(row, start, end):
            occurrences.append(
                {"name": row["name"], "date": landing, "amount": row["amount"]}
            )
    occurrences.sort(key=lambda o: (o["date"], o["name"].lower(), o["name"]))
    return occurrences


def match(occurrences, actuals, aliases, window, tolerance):
    """Pair expected occurrences with actuals, deterministically.

    Expected occurrences are processed in date order (ties by name).
    For each, unmatched actuals with a matching name inside the window
    are considered. Exact-amount candidates are preferred; within the
    preferred set the nearest date wins, then earliest actual file
    order. A pair with a nonzero difference is MATCHED when the
    difference is at or under the tolerance, else AMOUNT DRIFT.
    """
    for actual in actuals:
        key = normalize(actual["description"])
        actual["key"] = aliases.get(key, key)
        actual["used"] = False
    matched = []
    drift = []
    missing = []
    for occ in occurrences:
        occ_key = normalize(occ["name"])
        candidates = [
            a
            for a in actuals
            if not a["used"]
            and a["key"] == occ_key
            and abs((a["date"] - occ["date"]).days) <= window
        ]
        if not candidates:
            missing.append(occ)
            continue
        exact = [a for a in candidates if a["amount"] == occ["amount"]]
        pool = exact if exact else candidates
        pool.sort(
            key=lambda a: (abs((a["date"] - occ["date"]).days), a["order"])
        )
        chosen = pool[0]
        chosen["used"] = True
        delta = chosen["amount"] - occ["amount"]
        pair = {"occ": occ, "actual": chosen, "delta": delta}
        if abs(delta) <= tolerance:
            matched.append(pair)
        else:
            drift.append(pair)
    unexpected = [a for a in actuals if not a["used"]]
    unexpected.sort(key=lambda a: (a["date"], a["order"]))
    return matched, drift, missing, unexpected


def money(value):
    return f"${value.quantize(Decimal('0.01'))}"


def signed_money(value):
    quantized = value.quantize(Decimal("0.01"))
    if quantized < 0:
        return f"-${-quantized}"
    return f"+${quantized}"


def render(expected_name, actuals_name, start, end, window, tolerance,
           matched, drift, missing, unexpected, map_name=None):
    lines = []
    lines.append("BillMatch report")
    lines.append(f"Expected file: {expected_name}")
    lines.append(f"Actuals file: {actuals_name}")
    if map_name is not None:
        lines.append(f"Column map file: {map_name}")
    lines.append(f"Period: {start.isoformat()} to {end.isoformat()}")
    day_word = "day" if window == 1 else "days"
    lines.append(f"Match window: {window} {day_word}")
    lines.append(f"Tolerance: {money(tolerance)}")
    lines.append(f"Name rule: {NAME_RULE}")
    lines.append("")
    lines.append("MATCHED")
    if matched:
        for pair in matched:
            occ, actual = pair["occ"], pair["actual"]
            if pair["delta"] == 0:
                lines.append(
                    f"{occ['name']}  expected {occ['date'].isoformat()}  "
                    f"actual {actual['date'].isoformat()}  {money(occ['amount'])}"
                )
            else:
                lines.append(
                    f"{occ['name']}  expected {occ['date'].isoformat()} "
                    f"{money(occ['amount'])}  actual {actual['date'].isoformat()} "
                    f"{money(actual['amount'])}"
                )
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("AMOUNT DRIFT")
    if drift:
        for pair in drift:
            occ, actual = pair["occ"], pair["actual"]
            lines.append(
                f"{occ['name']}  expected {occ['date'].isoformat()} "
                f"{money(occ['amount'])}  actual {actual['date'].isoformat()} "
                f"{money(actual['amount'])}  delta {signed_money(pair['delta'])}"
            )
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("MISSING")
    if missing:
        for occ in missing:
            lines.append(
                f"{occ['name']}  expected {occ['date'].isoformat()}  "
                f"{money(occ['amount'])}"
            )
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("UNEXPECTED")
    if unexpected:
        for actual in unexpected:
            lines.append(
                f"{actual['description']}  {actual['date'].isoformat()}  "
                f"{money(actual['amount'])}"
            )
    else:
        lines.append("(none)")
    lines.append("")
    matched_total = sum((p["actual"]["amount"] for p in matched), Decimal("0"))
    drift_total = sum((p["delta"] for p in drift), Decimal("0"))
    missing_total = sum((o["amount"] for o in missing), Decimal("0"))
    unexpected_total = sum((a["amount"] for a in unexpected), Decimal("0"))
    lines.append("Summary")
    lines.append(f"Matched: {len(matched)}")
    lines.append(f"Amount drift: {len(drift)}")
    lines.append(f"Missing: {len(missing)}")
    lines.append(f"Unexpected: {len(unexpected)}")
    lines.append(f"Matched total: {money(matched_total)}")
    lines.append(f"Drift total delta: {signed_money(drift_total)}")
    lines.append(f"Missing total: {money(missing_total)}")
    lines.append(f"Unexpected total: {money(unexpected_total)}")
    return "\n".join(lines) + "\n"


def parse_tolerance(text):
    try:
        return Decimal(text.strip().replace("$", "").replace(",", ""))
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"bad tolerance amount {text!r}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare expected charges against actual charges."
    )
    parser.add_argument("expected_csv", help="expected CSV (name, amount, and "
                        "expected_date or cycle plus last_charged)")
    parser.add_argument("actuals_csv", help="actuals CSV (date, description, amount)")
    parser.add_argument("--start", type=date.fromisoformat, default=None,
                        help="period start, YYYY-MM-DD (default: earliest actual)")
    parser.add_argument("--end", type=date.fromisoformat, default=None,
                        help="period end, YYYY-MM-DD (default: latest actual)")
    parser.add_argument("--window", type=int, default=4,
                        help="match window in days (default: 4)")
    parser.add_argument("--tolerance", type=parse_tolerance,
                        default=Decimal("0.00"),
                        help="amount tolerance (default: 0.00)")
    parser.add_argument("--aliases", default=None,
                        help="aliases CSV (actual, expected)")
    parser.add_argument("--map", default=None, dest="map_path",
                        help="column mapping CSV (file, field, column) "
                             "mapping your CSV headers to BillMatch fields")
    args = parser.parse_args(argv)
    try:
        if args.window < 0:
            raise ValueError("--window must be 0 or more")
        if args.tolerance < 0:
            raise ValueError("--tolerance must be 0 or more")
        maps = {"expected": {}, "actuals": {}}
        map_warnings = []
        if args.map_path:
            maps, map_warnings = load_mapping(args.map_path)
        expected_rows, exp_warnings = load_expected(
            args.expected_csv, maps["expected"])
        actuals, act_warnings = load_actuals(
            args.actuals_csv, maps["actuals"])
        aliases = {}
        alias_warnings = []
        if args.aliases:
            aliases, alias_warnings = load_aliases(args.aliases)
        start = args.start
        end = args.end
        if start is None or end is None:
            if not actuals:
                raise ValueError(
                    "no actual charges, so give --start and --end"
                )
            if start is None:
                start = min(a["date"] for a in actuals)
            if end is None:
                end = max(a["date"] for a in actuals)
        if end < start:
            raise ValueError("--end must be on or after --start")
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in map_warnings + exp_warnings + act_warnings + alias_warnings:
        print(f"warning: {warning}", file=sys.stderr)
    occurrences = collect_occurrences(expected_rows, start, end)
    matched, drift, missing, unexpected = match(
        occurrences, actuals, aliases, args.window, args.tolerance
    )
    sys.stdout.write(
        render(args.expected_csv, args.actuals_csv, start, end,
               args.window, args.tolerance, matched, drift, missing,
               unexpected, map_name=args.map_path)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
