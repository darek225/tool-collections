#!/usr/bin/env python3
"""PageWeight: measure the true download weight of every page in a static site.

Usage:
    python3 page_weight.py SITE_DIR [--budget KB]

Rules (also stated in README.md):
- Page weight = the HTML file's own size + sizes of every local asset it
  references. A shared asset counts toward EVERY page that references it,
  because every page download includes it.
- Relative asset paths resolve against the page's own folder.
  A leading / resolves against SITE_DIR (the site root).
- srcset: only the first candidate is used.
- Duplicate references to the same asset on the same page count once.
- External references (http://, https://, protocol-relative //, data:) are
  never fetched or sized; they are counted and listed only.
- A referenced asset that is missing on disk contributes 0 and is listed
  in the MISSING section with the referencing page.
- Query strings and fragments (style.css?v=2, app.js#x) are stripped before
  resolving a local path.

Standard library only. Parsing uses html.parser.
"""

import argparse
import os
import sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

EXTERNAL_PREFIXES = ("http://", "https://", "//", "data:")


def is_external(ref):
    return ref.strip().lower().startswith(EXTERNAL_PREFIXES)


def first_srcset_candidate(srcset):
    """Return the URL of the first candidate in a srcset value, or ''."""
    if not srcset:
        return ""
    first = srcset.split(",")[0].strip()
    if not first:
        return ""
    return first.split()[0]


class AssetParser(HTMLParser):
    """Collect local and external asset references from one HTML page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []  # raw reference strings, in document order

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        tag = tag.lower()
        if tag == "link":
            self._add(attr.get("href"))
        elif tag == "script":
            self._add(attr.get("src"))
        elif tag == "img":
            self._add(attr.get("src"))
            self._add(first_srcset_candidate(attr.get("srcset")))
        elif tag == "source":
            self._add(attr.get("src"))
        elif tag == "video":
            self._add(attr.get("poster"))
            self._add(attr.get("src"))
        elif tag == "audio":
            self._add(attr.get("src"))

    # Self-closing tags (<img ... />) arrive here.
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def _add(self, value):
        if value and value.strip():
            self.refs.append(value.strip())


def resolve_local(ref, page_path, site_dir):
    """Resolve a local reference to an absolute filesystem path.

    Returns None if the reference is not a plain local path (for example a
    bare fragment, or a non-file scheme such as mailto:).
    """
    cleaned = ref.strip()
    if not cleaned or cleaned.startswith("#"):
        return None
    parts = urlsplit(cleaned)
    if parts.scheme and parts.scheme not in ("file",):
        return None
    path_part = unquote(parts.path)
    if not path_part:
        return None
    if path_part.startswith("/"):
        # Root-relative: resolve against SITE_DIR.
        return os.path.normpath(os.path.join(site_dir, path_part.lstrip("/")))
    # Page-relative: resolve against the page's folder.
    return os.path.normpath(os.path.join(os.path.dirname(page_path), path_part))


def format_bytes(num):
    """Human readable size, for example '12.3 KB'."""
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(value) < 1024.0 or unit == "GB":
            if unit == "B":
                return "%d B" % num
            return "%.1f %s" % (value, unit)
        value /= 1024.0
    return "%.1f GB" % value


def analyze_site(site_dir):
    """Analyze SITE_DIR and return a result dict.

    Keys: pages (list of dicts sorted heaviest first), assets (dict of
    absolute path -> {size, pages set}), missing (list of (asset, page)),
    external (dict url -> set of pages), parse_errors (list of (page, msg)),
    total_pages, unique_local_assets, sum_page_weights.
    All page and asset paths in the result are relative to site_dir.
    """
    site_dir = os.path.abspath(site_dir)
    pages = []
    assets = {}
    missing = []
    external = {}
    parse_errors = []

    html_files = []
    for root, dirs, files in os.walk(site_dir):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith((".html", ".htm")):
                html_files.append(os.path.join(root, name))

    for page_path in html_files:
        page_rel = os.path.relpath(page_path, site_dir)
        try:
            own_size = os.path.getsize(page_path)
        except OSError as exc:
            parse_errors.append((page_rel, str(exc)))
            continue

        refs = []
        try:
            with open(page_path, "r", encoding="utf-8", errors="replace") as fh:
                parser = AssetParser()
                parser.feed(fh.read())
                parser.close()
            refs = parser.refs
        except Exception as exc:  # a bad page is noted, never fatal
            parse_errors.append((page_rel, str(exc)))
            refs = []

        seen_local = set()
        asset_total = 0
        asset_count = 0
        for ref in refs:
            if is_external(ref):
                external.setdefault(ref, set()).add(page_rel)
                continue
            resolved = resolve_local(ref, page_path, site_dir)
            if resolved is None:
                continue
            if resolved in seen_local:
                continue
            seen_local.add(resolved)
            asset_rel = os.path.relpath(resolved, site_dir)
            if os.path.isfile(resolved):
                try:
                    size = os.path.getsize(resolved)
                except OSError:
                    missing.append((asset_rel, page_rel))
                    continue
                asset_total += size
                asset_count += 1
                entry = assets.setdefault(resolved, {"size": size, "pages": set()})
                entry["pages"].add(page_rel)
            else:
                missing.append((asset_rel, page_rel))

        pages.append(
            {
                "page": page_rel,
                "own_size": own_size,
                "asset_total": asset_total,
                "weight": own_size + asset_total,
                "asset_count": asset_count,
            }
        )

    pages.sort(key=lambda p: (-p["weight"], p["page"]))
    return {
        "site_dir": site_dir,
        "pages": pages,
        "assets": assets,
        "missing": missing,
        "external": external,
        "parse_errors": parse_errors,
        "total_pages": len(pages),
        "unique_local_assets": len(assets),
        "sum_page_weights": sum(p["weight"] for p in pages),
    }


def format_report(result, budget_bytes=None):
    lines = []
    lines.append("PageWeight report")
    lines.append("Site: %s" % result["site_dir"])
    lines.append(
        "Rule: page weight = HTML size + every local asset it references. "
        "Shared assets count toward every page that references them."
    )
    lines.append("Rule: a leading / resolves against the site root (SITE_DIR).")
    lines.append("Rule: srcset uses only the first candidate.")
    lines.append("")

    lines.append("HEAVIEST PAGES")
    header = "%-50s %12s %12s %12s %7s %s" % (
        "page",
        "own",
        "assets",
        "weight",
        "assets#",
        "over budget" if budget_bytes is not None else "",
    )
    lines.append(header.rstrip())
    over_budget = 0
    for page in result["pages"]:
        over = budget_bytes is not None and page["weight"] > budget_bytes
        if over:
            over_budget += 1
        flag = "OVER" if over else ""
        row = "%-50s %12s %12s %12s %7d %s" % (
            page["page"][:50],
            "%s (%d)" % (format_bytes(page["own_size"]), page["own_size"]),
            "%s (%d)" % (format_bytes(page["asset_total"]), page["asset_total"]),
            "%s (%d)" % (format_bytes(page["weight"]), page["weight"]),
            page["asset_count"],
            flag,
        )
        lines.append(row.rstrip())
    lines.append("")

    lines.append("LARGEST SINGLE ASSETS (top 15)")
    ranked = sorted(
        result["assets"].items(), key=lambda kv: (-kv[1]["size"], kv[0])
    )[:15]
    if ranked:
        for path, info in ranked:
            lines.append(
                "%-60s %12s (%d bytes)  referenced by %d page(s)"
                % (
                    os.path.relpath(path, result["site_dir"])[:60],
                    format_bytes(info["size"]),
                    info["size"],
                    len(info["pages"]),
                )
            )
    else:
        lines.append("(none)")
    lines.append("")

    lines.append("MISSING")
    if result["missing"]:
        for asset_rel, page_rel in sorted(result["missing"]):
            lines.append("%s  referenced by %s" % (asset_rel, page_rel))
    else:
        lines.append("(none)")
    lines.append("")

    lines.append("EXTERNAL (never fetched or sized)")
    if result["external"]:
        for url in sorted(result["external"]):
            lines.append(
                "%s  referenced by %d page(s)" % (url, len(result["external"][url]))
            )
    else:
        lines.append("(none)")
    lines.append("")

    if result["parse_errors"]:
        lines.append("PARSE ERRORS")
        for page_rel, msg in result["parse_errors"]:
            lines.append("%s: %s" % (page_rel, msg))
        lines.append("")

    external_refs = sum(len(v) for v in result["external"].values())
    external_unique = len(result["external"])
    lines.append("TOTALS")
    lines.append("Pages: %d" % result["total_pages"])
    lines.append("Total unique local assets: %d" % result["unique_local_assets"])
    lines.append(
        "Sum of page weights: %s (%d bytes)"
        % (format_bytes(result["sum_page_weights"]), result["sum_page_weights"])
    )
    lines.append(
        "External references: %d (unique URLs: %d)" % (external_refs, external_unique)
    )
    lines.append("Missing asset references: %d" % len(result["missing"]))
    lines.append("Parse errors: %d" % len(result["parse_errors"]))
    if budget_bytes is not None:
        lines.append(
            "Budget: %s (%d bytes); pages over budget: %d"
            % (format_bytes(budget_bytes), budget_bytes, over_budget)
        )
    return "\n".join(lines), over_budget


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="page_weight.py",
        description="Measure the download weight of every page in a static site: page size plus every local asset the page references.",
        epilog="Input: the folder holding the static site (HTML pages plus their local assets). Nothing is fetched over the network. Example: python3 page_weight.py sample-site --budget 100"
    )
    parser.add_argument("site_dir", help="Folder containing the static site (HTML pages and their local assets)")
    parser.add_argument(
        "--budget",
        type=float,
        default=None,
        metavar="KB",
        help="Per-page budget in KB (1 KB = 1024 bytes); pages over it are flagged",
    )
    args = parser.parse_args(argv)

    if not os.path.exists(args.site_dir):
        print("error: SITE_DIR does not exist: %s" % args.site_dir, file=sys.stderr)
        return 2
    if not os.path.isdir(args.site_dir):
        print("error: SITE_DIR is not a folder: %s" % args.site_dir, file=sys.stderr)
        return 2
    if args.budget is not None and args.budget < 0:
        print("error: --budget must be 0 or greater", file=sys.stderr)
        return 2

    budget_bytes = None
    if args.budget is not None:
        budget_bytes = int(args.budget * 1024)

    try:
        result = analyze_site(args.site_dir)
    except Exception as exc:
        print("error: could not analyze site: %s" % exc, file=sys.stderr)
        return 2

    report, _over = format_report(result, budget_bytes=budget_bytes)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
