#!/usr/bin/env python3
"""SiteOrphan: find orphan pages, broken internal links, and unreachable
pages in a static HTML site.

Usage:
    python3 site_orphan.py <site_dir> [--entry PATH]

Reads static <a href> values only. Nothing is ever fetched over the
network. Standard library only.
"""

import os
import posixpath
import re
import sys
from collections import deque
from html.parser import HTMLParser
from urllib.parse import unquote

SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


class HrefCollector(HTMLParser):
    """Collect the href attribute of every <a> tag in a document."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs = []

    def _collect(self, tag, attrs):
        if tag.lower() != "a":
            return
        for name, value in attrs:
            if name.lower() == "href":
                self.hrefs.append(value if value is not None else "")
                return

    def handle_starttag(self, tag, attrs):
        self._collect(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._collect(tag, attrs)


def classify_href(raw_href):
    """Return 'skip' for external, fragment-only, or empty hrefs.

    Everything else returns 'internal'.
    """
    href = raw_href.strip()
    if not href:
        return "skip"
    if href.startswith("#"):
        return "skip"
    if href.startswith("//"):
        return "skip"
    if SCHEME_RE.match(href):
        return "skip"
    return "internal"


def resolve_href(source_page, raw_href, site_dir):
    """Resolve an internal href to a site-relative target path.

    Strips the query and fragment, URL-decodes, resolves relative to the
    linking page's directory, and normalizes. A target that is a
    directory on disk, or an href ending in '/', resolves to index.html
    inside that directory. Returns None when nothing is left after
    stripping (a query-only self reference).
    """
    path = raw_href.strip()
    path = path.split("#", 1)[0]
    path = path.split("?", 1)[0]
    ends_with_slash = path.endswith("/")
    path = unquote(path)
    if not path:
        return None
    if path.startswith("/"):
        combined = path.lstrip("/")
    else:
        base = posixpath.dirname(source_page)
        combined = posixpath.join(base, path) if base else path
    target = posixpath.normpath(combined)
    if target == ".":
        target = ""
    fs_path = os.path.join(site_dir, *target.split("/")) if target else site_dir
    if ends_with_slash or os.path.isdir(fs_path):
        target = posixpath.join(target, "index.html") if target else "index.html"
    return target


def find_pages(site_dir):
    """Return sorted site-relative paths of all .html/.htm files."""
    pages = []
    for root, dirs, files in os.walk(site_dir):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith((".html", ".htm")):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, site_dir)
                pages.append(rel.replace(os.sep, "/"))
    return sorted(pages)


def target_exists(site_dir, target):
    fs_path = os.path.join(site_dir, *target.split("/"))
    return os.path.isfile(fs_path)


def analyze(site_dir, entry):
    """Analyze the site and return a result dict.

    Keys: pages, internal_checked, skipped, orphans, broken, unreachable.
    broken is a list of (source_page, raw_href, resolved_target) tuples.
    """
    pages = find_pages(site_dir)
    page_set = set(pages)
    internal_checked = 0
    skipped = 0
    broken = []
    edges = {page: set() for page in pages}
    inbound = {page: set() for page in pages}

    for page in pages:
        fs_path = os.path.join(site_dir, *page.split("/"))
        try:
            with open(fs_path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            text = ""
        parser = HrefCollector()
        try:
            parser.feed(text)
            parser.close()
        except Exception:
            pass
        for raw_href in parser.hrefs:
            if classify_href(raw_href) == "skip":
                skipped += 1
                continue
            internal_checked += 1
            target = resolve_href(page, raw_href, site_dir)
            if target is None:
                skipped += 1
                internal_checked -= 1
                continue
            if not target_exists(site_dir, target):
                broken.append((page, raw_href, target))
                continue
            edges[page].add(target)
            if target in page_set and target != page:
                inbound[target].add(page)

    orphans = sorted(
        page for page in pages if page != entry and not inbound[page]
    )

    reachable = set()
    if entry in page_set:
        queue = deque([entry])
        reachable.add(entry)
        while queue:
            current = queue.popleft()
            for target in sorted(edges.get(current, ())):
                if target in page_set and target not in reachable:
                    reachable.add(target)
                    queue.append(target)
    unreachable = sorted(page for page in pages if page not in reachable)

    broken.sort()
    return {
        "pages": pages,
        "internal_checked": internal_checked,
        "skipped": skipped,
        "orphans": orphans,
        "broken": broken,
        "unreachable": unreachable,
    }


def format_report(site_dir, entry, result):
    lines = []
    lines.append("SiteOrphan report")
    lines.append("Site: %s" % site_dir)
    lines.append("Entry: %s" % entry)
    lines.append("Pages scanned: %d" % len(result["pages"]))
    lines.append("Internal links checked: %d" % result["internal_checked"])
    lines.append(
        "External/fragment links skipped: %d" % result["skipped"]
    )
    lines.append("")
    lines.append("Orphan pages (%d):" % len(result["orphans"]))
    if result["orphans"]:
        for page in result["orphans"]:
            lines.append("  %s" % page)
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("Broken internal links (%d):" % len(result["broken"]))
    if result["broken"]:
        for source, raw_href, target in result["broken"]:
            lines.append(
                "  %s -> href '%s' -> %s (does not exist)"
                % (source, raw_href, target)
            )
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("Unreachable pages (%d):" % len(result["unreachable"]))
    if result["unreachable"]:
        for page in result["unreachable"]:
            lines.append("  %s" % page)
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append(
        "Note: this report is based on static hrefs only. Nothing was "
        "fetched over the network. Sites routed on the client side will "
        "under-report."
    )
    return "\n".join(lines)


def main(argv):
    args = argv[1:]
    entry_arg = "index.html"
    positional = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--entry":
            if i + 1 >= len(args):
                print("error: --entry requires a path", file=sys.stderr)
                return 2
            entry_arg = args[i + 1]
            i += 2
        elif arg.startswith("--entry="):
            entry_arg = arg[len("--entry="):]
            i += 1
        elif arg in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        elif arg.startswith("-"):
            print("error: unknown option: %s" % arg, file=sys.stderr)
            return 2
        else:
            positional.append(arg)
            i += 1

    if len(positional) != 1:
        print(
            "error: usage: python3 site_orphan.py <site_dir> [--entry PATH]",
            file=sys.stderr,
        )
        return 2

    site_dir = positional[0]
    if not os.path.isdir(site_dir):
        print("error: site directory not found: %s" % site_dir, file=sys.stderr)
        return 2

    if os.path.isabs(entry_arg):
        entry_fs = entry_arg
        entry = os.path.relpath(entry_arg, site_dir).replace(os.sep, "/")
    else:
        entry_fs = os.path.join(site_dir, entry_arg)
        entry = posixpath.normpath(entry_arg.replace(os.sep, "/"))
    if not os.path.isfile(entry_fs):
        print("error: entry file not found: %s" % entry_arg, file=sys.stderr)
        return 2

    result = analyze(site_dir, entry)
    print(format_report(site_dir, entry, result))

    if result["orphans"] or result["broken"] or result["unreachable"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
