#!/usr/bin/env python3
"""JobMargin: rank paid jobs by margin percent, worst first.

Single file, standard library only. All money math uses Decimal.

Two modes: batch mode reads a jobs CSV and ranks every paid job;
single-job mode (--job NAME --quoted Q --cost C --paid P) computes
the margin for one job given on the command line, with the same
margin basis and the same paid/unpaid rules as a CSV row.
"""

import csv
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
TENTH = Decimal("0.1")
EXPECTED_HEADER = ["job", "quoted", "cost", "paid"]


def parse_money(text):
    """Return a Decimal for text, or None if it is not a valid number."""
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, ValueError, AttributeError):
        return None
    if not value.is_finite():
        return None
    return value


def money(value):
    """Format a Decimal as dollars to the cent."""
    q = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if q == 0:
        q = abs(q)
    return f"${q:,.2f}"


def percent(margin, revenue):
    """Margin percent: margin dollars divided by paid revenue, 1 decimal."""
    if revenue == 0:
        return None
    pct = (margin / revenue * Decimal("100")).quantize(
        TENTH, rounding=ROUND_HALF_UP
    )
    if pct == 0:
        pct = abs(pct)
    return pct


def fmt_percent(pct):
    if pct is None:
        return "n/a"
    return f"{pct:.1f}%"


def load_jobs(path):
    """Read the CSV. Return (paid, unpaid, skipped_line_numbers).

    paid: list of dicts with job, revenue, cost, margin, pct.
    unpaid: list of (job, quoted) tuples.
    skipped: list of line numbers (header is line 1).
    Raises ValueError with a clean message for file or header errors.
    """
    try:
        fh = open(path, newline="", encoding="utf-8-sig")
    except FileNotFoundError:
        raise ValueError(f"file not found: {path}")
    except OSError as exc:
        raise ValueError(f"cannot read file: {path} ({exc.strerror or exc})")

    paid = []
    unpaid = []
    skipped = []
    with fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError(
                "bad header: file is empty, expected header job,quoted,cost,paid"
            )
        except csv.Error:
            raise ValueError(
                "bad header: file is not readable CSV, expected header "
                "job,quoted,cost,paid"
            )
        normalized = [cell.strip().lower() for cell in header]
        if normalized != EXPECTED_HEADER:
            raise ValueError(
                "bad header: expected job,quoted,cost,paid, got "
                + ",".join(header)
            )
        for line_no, row in enumerate(reader, start=2):
            if not row or all(cell.strip() == "" for cell in row):
                continue
            if len(row) != 4:
                skipped.append(line_no)
                continue
            job, quoted_raw, cost_raw, paid_raw = [c.strip() for c in row]
            if job == "":
                skipped.append(line_no)
                continue
            if quoted_raw == "":
                skipped.append(line_no)
                continue
            quoted = parse_money(quoted_raw)
            if quoted is None or quoted < 0:
                skipped.append(line_no)
                continue
            # Paid amount: empty means 0, which means unpaid.
            if paid_raw == "":
                paid_value = Decimal("0")
            else:
                paid_value = parse_money(paid_raw)
                if paid_value is None or paid_value < 0:
                    skipped.append(line_no)
                    continue
            # Cost: a bad number anywhere on the row is a parse failure.
            if cost_raw == "":
                cost_value = None
            else:
                cost_value = parse_money(cost_raw)
                if cost_value is None or cost_value < 0:
                    skipped.append(line_no)
                    continue
            if paid_value == 0:
                unpaid.append((job, quoted))
                continue
            # Paid row: an empty cost cell is a parse failure. Cost is 0
            # only when the cell is present and is 0.
            if cost_value is None:
                skipped.append(line_no)
                continue
            margin = paid_value - cost_value
            paid.append(
                {
                    "job": job,
                    "revenue": paid_value,
                    "cost": cost_value,
                    "margin": margin,
                    "pct": percent(margin, paid_value),
                }
            )
    return paid, unpaid, skipped


def build_report(paid, unpaid, skipped):
    paid_sorted = sorted(paid, key=lambda r: (r["pct"], r["job"].lower()))
    lines = []
    lines.append("JobMargin Report")
    if paid_sorted:
        worst = paid_sorted[0]
        lines.append(
            f"Worst margin paid job: {worst['job']} "
            f"({fmt_percent(worst['pct'])} margin)"
        )
    else:
        lines.append("Worst margin paid job: none (no paid jobs)")
    lines.append(
        "Basis: Margin percent is margin dollars divided by paid revenue. "
        "Overhead and drive time are excluded unless included in the cost figures."
    )
    lines.append(
        "Sort: Paid jobs are sorted worst margin first "
        "(margin percent ascending)."
    )
    lines.append("")
    lines.append("PAID JOBS")
    if paid_sorted:
        for r in paid_sorted:
            lines.append(
                f"{r['job']}: revenue {money(r['revenue'])}, "
                f"cost {money(r['cost'])}, margin {money(r['margin'])}, "
                f"margin percent {fmt_percent(r['pct'])}"
            )
    else:
        lines.append("None.")
    lines.append("")
    lines.append("TOTALS")
    total_revenue = sum((r["revenue"] for r in paid), Decimal("0"))
    total_cost = sum((r["cost"] for r in paid), Decimal("0"))
    total_margin = total_revenue - total_cost
    overall_pct = percent(total_margin, total_revenue)
    lines.append(
        f"Totals: revenue {money(total_revenue)}, cost {money(total_cost)}, "
        f"margin {money(total_margin)}, "
        f"overall margin percent {fmt_percent(overall_pct)}"
    )
    lines.append("")
    lines.append("UNPAID")
    if unpaid:
        for job, quoted in unpaid:
            lines.append(f"{job}: quoted {money(quoted)}")
    else:
        lines.append("None.")
    lines.append("")
    lines.append("SKIPPED")
    if skipped:
        lines.append(f"Skipped rows: {len(skipped)}")
        for line_no in skipped:
            lines.append(f"Line {line_no}")
    else:
        lines.append("Skipped rows: 0")
    return "\n".join(lines) + "\n"


def build_single_report(job, quoted, cost, paid):
    """Report for one job. cost may be None only when paid is 0."""
    lines = []
    lines.append("JobMargin Single-Job Report")
    lines.append(
        "Basis: Margin percent is margin dollars divided by paid revenue. "
        "Overhead and drive time are excluded unless included in the cost figures."
    )
    lines.append("")
    lines.append(f"Job: {job}")
    lines.append(f"Quoted: {money(quoted)}")
    if paid == 0:
        lines.append("Status: unpaid (paid $0.00), so no margin is computed.")
        lines.append(
            "In a batch report this job would appear under UNPAID with "
            "its quoted amount and be excluded from margin math and totals."
        )
        return "\n".join(lines) + "\n"
    margin = paid - cost
    pct = percent(margin, paid)
    lines.append(f"Revenue (paid): {money(paid)}")
    lines.append(f"Cost: {money(cost)}")
    lines.append(f"Margin: {money(margin)}")
    lines.append(f"Margin percent: {fmt_percent(pct)}")
    delta = paid - quoted
    if delta == 0:
        lines.append("Paid vs quoted: paid in full, exactly the quoted amount.")
    elif delta > 0:
        lines.append(
            f"Paid vs quoted: {money(delta)} more than quoted.")
    else:
        lines.append(
            f"Paid vs quoted: {money(-delta)} less than quoted.")
    return "\n".join(lines) + "\n"


USAGE = (
    "Usage: python3 job_margin.py <jobs.csv>\n"
    "       python3 job_margin.py --job NAME --quoted Q --cost C --paid P"
)

SINGLE_FLAGS = ("--job", "--quoted", "--cost", "--paid")


def run_single(args):
    """Single-job mode. Returns an exit code.

    Argument shape errors (unknown or missing flags, a flag with no
    value) are usage errors, exit 2. Bad values (non-numeric or
    negative amounts, a paid job with no cost) are value errors,
    exit 1, mirroring the batch mode's file error discipline.
    """
    values = {}
    i = 0
    while i < len(args):
        flag = args[i]
        if flag not in SINGLE_FLAGS or flag in values or i + 1 >= len(args):
            print(USAGE, file=sys.stderr)
            return 2
        values[flag] = args[i + 1]
        i += 2
    if "--job" not in values or "--quoted" not in values:
        print(USAGE, file=sys.stderr)
        return 2
    job = values["--job"].strip()
    if not job:
        print("Error: --job needs a non-empty name", file=sys.stderr)
        return 1
    quoted = parse_money(values["--quoted"])
    if quoted is None or quoted < 0:
        print(f"Error: bad quoted amount: {values['--quoted']}",
              file=sys.stderr)
        return 1
    paid_raw = values.get("--paid", "")
    if paid_raw.strip() == "":
        paid = Decimal("0")
    else:
        paid = parse_money(paid_raw)
        if paid is None or paid < 0:
            print(f"Error: bad paid amount: {paid_raw}", file=sys.stderr)
            return 1
    cost = None
    cost_raw = values.get("--cost", "")
    if cost_raw.strip() != "":
        cost = parse_money(cost_raw)
        if cost is None or cost < 0:
            print(f"Error: bad cost amount: {cost_raw}", file=sys.stderr)
            return 1
    if paid > 0 and cost is None:
        print("Error: a paid job needs a --cost amount "
              "(cost is 0 only when given as 0)", file=sys.stderr)
        return 1
    sys.stdout.write(build_single_report(job, quoted, cost, paid))
    return 0


def main(argv):
    args = argv[1:]
    if args and args[0].startswith("--"):
        return run_single(args)
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        paid, unpaid, skipped = load_jobs(args[0])
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(build_report(paid, unpaid, skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
