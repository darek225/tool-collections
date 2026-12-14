#!/usr/bin/env python3
"""MailPile Triage: headers-only triage of a folder of .eml files.

Reads only the From, To, Subject, Date, and Message-ID headers plus
attachment presence and size from the MIME structure. Message body text
is never printed or stored. Fully offline, standard library only.
"""

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from datetime import timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path


def parse_date(msg):
    """Return a datetime from the Date header, or None if missing/bad."""
    raw = msg.get("Date")
    if raw is None:
        return None
    try:
        dt = parsedate_to_datetime(str(raw))
    except (TypeError, ValueError):
        return None
    return dt


def date_sort_key(dt):
    """Normalize a datetime so naive and aware values can be compared."""
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def sender_address(msg):
    raw = msg.get("From")
    if raw is None:
        return ""
    return parseaddr(str(raw))[1].strip().lower()


def sender_domain(address, msg):
    if msg.get("From") is None or not address or "@" not in address:
        return "(none)"
    domain = address.rsplit("@", 1)[1].strip().lower()
    return domain if domain else "(none)"


_PREFIX_RE = re.compile(r"^\s*(re|fwd|fw)\s*:\s*", re.IGNORECASE)


def normalize_subject(subject):
    text = subject or ""
    while True:
        stripped = _PREFIX_RE.sub("", text, count=1)
        if stripped == text:
            break
        text = stripped
    return " ".join(text.split()).casefold()


def attachment_size(part):
    """Decoded size of one attachment part, from its raw payload string.

    For base64 parts the size is computed from the payload length only:
    decoded = 3 * (b64_chars // 4) - padding_count. The payload is never
    decoded into output and never printed. Non-attachment parts are never
    passed to this function, so body payloads are never accessed.
    """
    payload = part.get_payload()
    if not isinstance(payload, str):
        return 0
    cte = str(part.get("Content-Transfer-Encoding") or "").strip().lower()
    if cte == "base64":
        compact = "".join(payload.split())
        if not compact:
            return 0
        padding = len(compact) - len(compact.rstrip("="))
        size = 3 * (len(compact) // 4) - padding
        return size if size > 0 else 0
    return len(payload.encode("utf-8", "surrogateescape"))


def list_attachments(msg):
    """Return [(filename, size)] for attachment parts only."""
    found = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        try:
            disposition = part.get_content_disposition()
        except Exception:
            disposition = None
        filename = part.get_filename()
        if disposition == "attachment" or filename:
            found.append((filename or "(unnamed)", attachment_size(part)))
    return found


def scan(folder):
    """Parse every .eml file in folder (non-recursive)."""
    records = []
    unparseable = []
    paths = sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".eml"),
        key=lambda p: p.name.lower(),
    )
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            unparseable.append(path.name)
            continue
        if not data:
            unparseable.append(path.name)
            continue
        try:
            msg = BytesParser(policy=policy.default).parsebytes(data)
        except Exception:
            unparseable.append(path.name)
            continue
        dt = parse_date(msg)
        address = sender_address(msg)
        attachments = list_attachments(msg)
        records.append(
            {
                "file": path.name,
                "date_dt": dt,
                "date_iso": dt.isoformat() if dt is not None else "",
                "month": (
                    f"{dt.year:04d}-{dt.month:02d}" if dt is not None else "unknown"
                ),
                "from_addr": address,
                "from_raw": str(msg.get("From") or "").strip(),
                "domain": sender_domain(address, msg),
                "subject": str(msg.get("Subject") or "").strip(),
                "message_id": str(msg.get("Message-ID") or "").strip(),
                "attachments": attachments,
                "attachment_bytes": sum(size for _name, size in attachments),
            }
        )
    return records, unparseable


def find_duplicates(records):
    """Group duplicates with union-find over the two rules.

    Rule 1: same Message-ID (non-empty).
    Rule 2: same (normalized subject, date, sender address).
    A pair matching both rules is one group, counted once.
    """
    parent = list(range(len(records)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_mid = defaultdict(list)
    by_composite = defaultdict(list)
    for i, rec in enumerate(records):
        if rec["message_id"]:
            by_mid[rec["message_id"]].append(i)
        if rec["date_dt"] is not None:
            date_key = date_sort_key(rec["date_dt"]).isoformat()
        else:
            date_key = ""
        key = (normalize_subject(rec["subject"]), date_key, rec["from_addr"])
        by_composite[key].append(i)

    mid_keys = set()
    for mid, idxs in by_mid.items():
        if len(idxs) > 1:
            mid_keys.update(idxs)
            for other in idxs[1:]:
                union(idxs[0], other)
    composite_keys = set()
    for key, idxs in by_composite.items():
        if len(idxs) > 1:
            composite_keys.update(idxs)
            for other in idxs[1:]:
                union(idxs[0], other)

    components = defaultdict(list)
    for i in range(len(records)):
        components[find(i)].append(i)

    groups = []
    for idxs in components.values():
        if len(idxs) < 2:
            continue
        rules = []
        if any(i in mid_keys for i in idxs):
            # Confirm a Message-ID is actually shared inside this component.
            mids = Counter(
                records[i]["message_id"] for i in idxs if records[i]["message_id"]
            )
            if any(count > 1 for count in mids.values()):
                rules.append("message-id")
        if any(i in composite_keys for i in idxs):
            keys = Counter(
                (
                    normalize_subject(records[i]["subject"]),
                    date_sort_key(records[i]["date_dt"]).isoformat()
                    if records[i]["date_dt"] is not None
                    else "",
                    records[i]["from_addr"],
                )
                for i in idxs
            )
            if any(count > 1 for count in keys.values()):
                rules.append("subject+date+sender")
        if not rules:
            rules.append("subject+date+sender")
        groups.append(
            {
                "rule": "+".join(rules),
                "files": sorted(records[i]["file"] for i in idxs),
                "count": len(idxs),
            }
        )
    groups.sort(key=lambda g: g["files"][0].lower())
    return groups


def build_report(folder, records, unparseable, top_n):
    lines = []
    lines.append("MailPile Triage")
    lines.append(f"Folder: {folder}")
    lines.append("")
    lines.append("Totals:")
    lines.append(f"  Messages parsed: {len(records)}")
    lines.append(f"  Unparseable: {len(unparseable)}")
    for name in unparseable:
        lines.append(f"  Unparseable file: {name}")
    dated = [r for r in records if r["date_dt"] is not None]
    if dated:
        first = min(dated, key=lambda r: date_sort_key(r["date_dt"]))
        last = max(dated, key=lambda r: date_sort_key(r["date_dt"]))
        lines.append(
            f"  Date range: {first['date_iso']} to {last['date_iso']}"
        )
    else:
        lines.append("  Date range: unknown")
    total_bytes = sum(r["attachment_bytes"] for r in records)
    lines.append(
        f"  Total attachment bytes: {total_bytes} "
        "(decoded size computed from base64 length)"
    )
    lines.append("")
    lines.append("By sender domain:")
    domain_counts = Counter(r["domain"] for r in records)
    if domain_counts:
        for domain, count in sorted(
            domain_counts.items(), key=lambda kv: (-kv[1], kv[0])
        ):
            lines.append(f"  {domain}: {count}")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("By month:")
    month_counts = Counter(r["month"] for r in records)
    if month_counts:
        for month in sorted(month_counts):
            lines.append(f"  {month}: {month_counts[month]}")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append(f"Largest attachments (top {top_n}):")
    flat = []
    for rec in records:
        for filename, size in rec["attachments"]:
            flat.append((size, filename, rec))
    flat.sort(key=lambda item: (-item[0], item[1].lower(), item[2]["file"].lower()))
    if flat:
        for size, filename, rec in flat[:top_n]:
            sender = rec["from_addr"] or "(none)"
            date = rec["date_iso"] or "unknown"
            subject = rec["subject"] or "(no subject)"
            lines.append(
                f"  {filename} | {size} bytes | {subject} | {sender} | "
                f"{date} | {rec['file']}"
            )
    else:
        lines.append("  (none)")
    lines.append("")
    groups = find_duplicates(records)
    lines.append("Duplicates:")
    lines.append(f"  Duplicate groups: {len(groups)}")
    for i, group in enumerate(groups, 1):
        lines.append(
            f"  Group {i}: rule={group['rule']} | count={group['count']} | "
            f"files: {', '.join(group['files'])}"
        )
    return "\n".join(lines) + "\n"


def write_csv(path, records):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "file",
                "date",
                "from",
                "domain",
                "subject",
                "message_id",
                "attachments",
                "attachment_bytes",
            ]
        )
        for rec in records:
            writer.writerow(
                [
                    rec["file"],
                    rec["date_iso"],
                    rec["from_addr"],
                    rec["domain"],
                    rec["subject"],
                    rec["message_id"],
                    len(rec["attachments"]),
                    rec["attachment_bytes"],
                ]
            )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Headers-only triage of a folder of .eml files: totals, sender domains, months, largest attachments, and duplicates, without ever reading message bodies.",
        epilog="Input: a folder of .eml files (scanned non-recursively). Only headers and MIME attachment sizes are read. Example: python3 mailpile_triage.py sample-mail --csv sample-mail-index.csv"
    )
    parser.add_argument("folder", help="Folder of .eml files to scan (non-recursive)")
    parser.add_argument("--csv", dest="csv_path", default=None,
                        help="Write a per-message CSV index to this path")
    parser.add_argument("--top", type=int, default=10,
                        help="Rows in the largest attachments list (default 10)")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"error: folder not found or not a directory: {args.folder}",
              file=sys.stderr)
        return 2
    if args.top < 0:
        print("error: --top must be 0 or greater", file=sys.stderr)
        return 2

    records, unparseable = scan(folder)
    sys.stdout.write(build_report(folder, records, unparseable, args.top))
    if args.csv_path:
        try:
            write_csv(Path(args.csv_path), records)
        except OSError as exc:
            print(f"error: could not write CSV: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
