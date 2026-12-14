#!/usr/bin/env python3
"""AltTextAudit: audit alt text on every <img> tag in a static site folder.

Python 3, standard library only (html.parser). Fully offline: parses local
HTML files, fetches nothing, modifies nothing.

Usage:
    python3 alt_text_audit.py <folder>

Exit codes:
    0  no flags at all
    1  at least one flag
    2  missing or not-a-folder argument (clean error, no traceback)
"""

import os
import sys
from html.parser import HTMLParser

FLAG_MISSING = "MISSING"
FLAG_EMPTY = "EMPTY"
FLAG_FILENAME = "FILENAME"
FLAG_LONG = "LONG"
FLAG_DUPLICATE = "DUPLICATE"
ALL_FLAGS = [FLAG_MISSING, FLAG_EMPTY, FLAG_FILENAME, FLAG_LONG, FLAG_DUPLICATE]

LONG_LIMIT = 150


class ImgCollector(HTMLParser):
    """Collect <img> tags in document order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "img":
            self.images.append(dict(attrs))

    def handle_startendtag(self, tag, attrs):
        if tag.lower() == "img":
            self.images.append(dict(attrs))


def is_decorative(attrs):
    role = (attrs.get("role") or "").strip().lower()
    if role in ("presentation", "none"):
        return True
    aria_hidden = (attrs.get("aria-hidden") or "").strip().lower()
    return aria_hidden == "true"


def basename_variants(src):
    """Return (basename, basename_without_extension) lowercased."""
    base = src.replace("\\", "/").rstrip("/").split("/")[-1]
    if "." in base:
        no_ext = base.rsplit(".", 1)[0]
    else:
        no_ext = base
    return base.lower(), no_ext.lower()


def audit_images(root, pages):
    """pages: list of (relative_page_path, list_of_attr_dicts).

    Returns (records, duplicates) where each record is a dict with keys
    page, src, alt (None if attribute absent), flags (list), decorative_ok
    (bool). duplicates is a list of dicts with keys alt, count, srcs,
    in first-appearance order.
    """
    records = []
    for page, images in pages:
        for attrs in images:
            src = attrs.get("src") or ""
            has_alt = "alt" in attrs
            alt = attrs.get("alt") if has_alt else None
            # An attribute written with no value parses as None; treat as "".
            if has_alt and alt is None:
                alt = ""
            record = {
                "page": page,
                "src": src,
                "alt": alt,
                "flags": [],
                "decorative_ok": False,
            }
            if not has_alt:
                record["flags"].append(FLAG_MISSING)
            else:
                trimmed = alt.strip()
                if trimmed == "":
                    if is_decorative(attrs):
                        record["decorative_ok"] = True
                    else:
                        record["flags"].append(FLAG_EMPTY)
                else:
                    # FILENAME (non-empty alt only)
                    base, no_ext = basename_variants(src)
                    lowered = trimmed.lower()
                    if (
                        lowered == base
                        or lowered == no_ext
                        or lowered == src.strip().lower()
                    ):
                        record["flags"].append(FLAG_FILENAME)
                    # LONG
                    if len(trimmed) > LONG_LIMIT:
                        record["flags"].append(FLAG_LONG)
            records.append(record)

    # DUPLICATE: same non-empty alt on two or more different src values.
    groups = {}
    order = []
    for idx, record in enumerate(records):
        if record["alt"] is None:
            continue
        key = record["alt"].strip()
        if key == "":
            continue
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(idx)

    duplicates = []
    for key in order:
        idxs = groups[key]
        srcs = []
        for idx in idxs:
            src = records[idx]["src"]
            if src not in srcs:
                srcs.append(src)
        if len(srcs) >= 2:
            duplicates.append({"alt": key, "count": len(idxs), "srcs": srcs})
            # Flag every occurrence after the first.
            for idx in idxs[1:]:
                records[idx]["flags"].append(FLAG_DUPLICATE)

    # Keep flags in a stable, spec order.
    for record in records:
        record["flags"] = [f for f in ALL_FLAGS if f in record["flags"]]

    return records, duplicates


def scan_folder(root):
    """Return (pages, records, duplicates). Pages are sorted by relative path."""
    html_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            if name.lower().endswith((".html", ".htm")):
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, root)
                html_files.append((rel, full))
    html_files.sort(key=lambda item: item[0])

    pages = []
    for rel, full in html_files:
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            text = ""
        parser = ImgCollector()
        parser.feed(text)
        parser.close()
        pages.append((rel, parser.images))

    records, duplicates = audit_images(root, pages)
    return [rel for rel, _ in html_files], records, duplicates


def build_report(root):
    pages, records, duplicates = scan_folder(root)

    flag_counts = {flag: 0 for flag in ALL_FLAGS}
    clean_count = 0
    decorative_ok_count = 0
    for record in records:
        for flag in record["flags"]:
            flag_counts[flag] += 1
        if record["decorative_ok"]:
            decorative_ok_count += 1
        elif not record["flags"]:
            clean_count += 1

    lines = []
    lines.append("Alt Text Audit Report")
    lines.append("Root: " + os.path.abspath(root))
    lines.append("")
    lines.append("Summary")
    lines.append("Pages scanned: %d" % len(pages))
    lines.append("Images found: %d" % len(records))
    lines.append("Clean: %d" % clean_count)
    lines.append("Decorative-ok: %d" % decorative_ok_count)
    lines.append("Flag counts:")
    for flag in ALL_FLAGS:
        lines.append("  %s: %d" % (flag, flag_counts[flag]))
    lines.append("")
    lines.append("Per page")
    by_page = {page: [] for page in pages}
    for record in records:
        if record["flags"]:
            by_page.setdefault(record["page"], []).append(record)
    for page in pages:
        lines.append(page)
        flagged = by_page.get(page, [])
        if not flagged:
            lines.append("  (no flagged images)")
        for record in flagged:
            lines.append(
                '  - src="%s" flags: %s'
                % (record["src"], ", ".join(record["flags"]))
            )
    lines.append("")
    lines.append("Duplicates")
    if not duplicates:
        lines.append("  (none)")
    for dup in duplicates:
        lines.append('  "%s" count: %d' % (dup["alt"], dup["count"]))
        for src in dup["srcs"]:
            lines.append('    src: "%s"' % src)
    lines.append("")

    total_flags = sum(flag_counts.values())
    return "\n".join(lines), total_flags


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 alt_text_audit.py <folder>", file=sys.stderr)
        return 2
    folder = argv[1]
    if not os.path.isdir(folder):
        print("Error: not a folder: %s" % folder, file=sys.stderr)
        return 2
    report, total_flags = build_report(folder)
    print(report, end="")
    return 1 if total_flags > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
