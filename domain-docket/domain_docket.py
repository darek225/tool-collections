#!/usr/bin/env python3
"""DomainDocket: renewal report from a local text list of domains.

Single file, Python 3, standard library only.
LOCAL ONLY: never queries DNS, registrars, or any network.
"""
import argparse
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def parse_price(text):
    """Parse a price string like '12.99' or '$12.99' to Decimal. Raise ValueError."""
    s = text.strip()
    if s.startswith("$"):
        s = s[1:].strip()
    if not s:
        raise ValueError("empty price")
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"bad price: {text!r}")
    if value < 0:
        raise ValueError(f"bad price: {text!r}")
    # Reject non-numeric junk Decimal might accept like NaN/Infinity
    if not value.is_finite():
        raise ValueError(f"bad price: {text!r}")
    return value


def parse_date(text):
    return datetime.strptime(text.strip(), "%Y-%m-%d").date()


def flag_for(renewal, today):
    days = (renewal - today).days
    if days < 0:
        return "OVERDUE"
    if 0 <= days <= 30:
        return "DUE IN 30 DAYS"
    if 31 <= days <= 90:
        return "DUE IN 90 DAYS"
    return None


def load_list(path):
    """Return (valid, malformed). valid is list of dicts, malformed list of (lineno, text)."""
    valid = []
    malformed = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.readlines()
    for lineno, raw in enumerate(lines, start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        parts = [p.strip() for p in text.split("|")]
        if len(parts) not in (3, 4):
            malformed.append((lineno, text))
            continue
        domain, registrar, date_text = parts[0], parts[1], parts[2]
        price_text = parts[3] if len(parts) == 4 else ""
        if not domain or "." not in domain or " " in domain:
            malformed.append((lineno, text))
            continue
        try:
            renewal = parse_date(date_text)
        except ValueError:
            malformed.append((lineno, text))
            continue
        price = None
        if price_text:
            try:
                price = parse_price(price_text)
            except ValueError:
                malformed.append((lineno, text))
                continue
        valid.append({
            "domain": domain,
            "registrar": registrar,
            "renewal": renewal,
            "price": price,
        })
    return valid, malformed


def build_report(valid, malformed, today):
    valid_sorted = sorted(valid, key=lambda r: (r["renewal"], r["domain"]))
    lines = []
    lines.append("DomainDocket renewal report")
    lines.append(f"As of: {today.isoformat()}")
    lines.append("No lookups were performed: this report is based only on the local list file. No DNS, registrar, or network queries were made.")
    lines.append("")
    lines.append("Domains (sorted by renewal date):")
    overdue = 0
    due30 = 0
    due90 = 0
    total_burn = Decimal("0")
    no_price = 0
    for r in valid_sorted:
        flag = flag_for(r["renewal"], today)
        if flag == "OVERDUE":
            overdue += 1
        elif flag == "DUE IN 30 DAYS":
            due30 += 1
        elif flag == "DUE IN 90 DAYS":
            due90 += 1
        if r["price"] is None:
            price_str = "price not listed"
            no_price += 1
        else:
            price_str = f"${r['price']:.2f}"
            total_burn += r["price"]
        base = f"{r['renewal'].isoformat()} | {r['domain']} | {r['registrar']} | {price_str}"
        if flag:
            base += f" | {flag}"
        lines.append(base)
    lines.append("")
    lines.append("Summary:")
    lines.append(f"Total domains: {len(valid_sorted)}")
    lines.append(f"Overdue: {overdue}")
    lines.append(f"Due in 30 days: {due30}")
    lines.append(f"Due in 90 days: {due90}")
    lines.append(f"Total yearly burn: ${total_burn:.2f}")
    lines.append(f"Domains with no price listed: {no_price}")
    lines.append("")
    lines.append("Malformed lines:")
    if not malformed:
        lines.append("0 malformed lines")
    else:
        lines.append(f"{len(malformed)} malformed lines")
        for lineno, text in malformed:
            lines.append(f"Line {lineno}: {text}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="domain_docket.py", description="Renewal report from a local domain list. No lookups are performed. The list has one domain per line, fields separated by a pipe: domain | registrar | renewal-date | yearly-price (price optional).", epilog="Example: python3 domain_docket.py sample-domains.txt --today 2026-12-12 --out sample-report.txt")
    parser.add_argument("listfile", help="path to the domain list file, one domain per line: domain | registrar | YYYY-MM-DD | yearly-price")
    parser.add_argument("--today", default=None, help="as-of date YYYY-MM-DD (default: real current date)")
    parser.add_argument("--out", default=None, help="also write the report to this path")
    args = parser.parse_args(argv)

    if args.today:
        try:
            today = parse_date(args.today)
        except ValueError:
            print(f"ERROR: bad --today date (expected YYYY-MM-DD): {args.today}", file=sys.stderr)
            return 1
    else:
        today = date.today()

    try:
        valid, malformed = load_list(args.listfile)
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.listfile}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: cannot read file {args.listfile}: {exc.strerror or exc}", file=sys.stderr)
        return 1

    if not valid:
        print(f"ERROR: no valid domains found in {args.listfile}", file=sys.stderr)
        return 1

    report = build_report(valid, malformed, today)
    sys.stdout.write(report)

    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(report)
        except OSError as exc:
            print(f"ERROR: cannot write output file {args.out}: {exc.strerror or exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
