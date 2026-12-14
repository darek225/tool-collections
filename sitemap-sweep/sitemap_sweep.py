#!/usr/bin/env python3
"""SitemapSweep: cross-check a local sitemap.xml against the local site folder.

Fully offline. Parses the local sitemap file only and never fetches any URL.

Usage:
    python3 sitemap_sweep.py <site_dir> [--sitemap PATH]

URL to path mapping rules:
  - The base URL is taken from the sitemap's own <loc> values: the scheme
    and host of the first <loc> define the site's base. The local folder
    <site_dir> is the root of that base URL.
  - A URL path of / (or empty) maps to <site_dir>/index.html.
  - A URL path ending in / maps to index.html inside that folder,
    so /about/ maps to about/index.html.
  - A URL path ending in .html or .htm maps to that file,
    so /about.html maps to about.html.
  - Any other <loc> (different host, a query string, a fragment, or a path
    that is neither a folder path nor an .html/.htm file) cannot be mapped
    to a local file. It is reported as UNMAPPED and is never counted as a
    sitemap entry with no file on disk.

Reverse mapping (disk to URL):
  - <site_dir>/index.html maps to the site root URL (base + /).
  - <dir>/index.html maps to base + /<dir>/.
  - Any other .html/.htm file maps to base + /<relative path>.

lastmod rule:
  - Where a sitemap entry carries a <lastmod>, it is reported.
  - An entry is flagged STALE when its lastmod is older than the mtime of
    the file it maps to on disk. Date-only lastmod values are compared by
    calendar date against the file mtime's local calendar date; full
    timestamps are compared as instants.

Sitemap index files:
  - If the sitemap is a <sitemapindex>, each child sitemap is looked up
    locally by filename: first in <site_dir>, then in the folder that holds
    the index file. Child sitemaps found locally are swept. Child sitemaps
    not found locally are listed as unresolved; nothing is fetched.

Exit code: 0 when the sweep completes (findings are not errors).
Nonzero for unusable input: missing site dir, missing sitemap, or a
sitemap that cannot be parsed.
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit, unquote


def local_name(tag):
    return tag.rsplit('}', 1)[-1]


def parse_sitemap(path):
    """Return (kind, entries).

    kind is 'urlset' or 'sitemapindex'.
    For a urlset, entries is a list of (loc, lastmod_or_None).
    For a sitemapindex, entries is a list of child loc strings.
    Raises ValueError on unparseable or unexpected content.
    """
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError('unparseable XML: %s' % exc)
    root = tree.getroot()
    kind = local_name(root.tag)
    if kind == 'urlset':
        entries = []
        for url_el in root:
            if local_name(url_el.tag) != 'url':
                continue
            loc = None
            lastmod = None
            for child in url_el:
                name = local_name(child.tag)
                if name == 'loc' and child.text:
                    loc = child.text.strip()
                elif name == 'lastmod' and child.text:
                    lastmod = child.text.strip()
            if loc:
                entries.append((loc, lastmod))
        return 'urlset', entries
    if kind == 'sitemapindex':
        children = []
        for sm_el in root:
            if local_name(sm_el.tag) != 'sitemap':
                continue
            for child in sm_el:
                if local_name(child.tag) == 'loc' and child.text:
                    children.append(child.text.strip())
        return 'sitemapindex', children
    raise ValueError('unexpected root element <%s>' % kind)


def url_to_relpath(loc, base_scheme, base_netloc):
    """Map a sitemap loc to a site relative path, or None if unmappable."""
    parts = urlsplit(loc)
    if parts.scheme != base_scheme or parts.netloc != base_netloc:
        return None
    if parts.query or parts.fragment:
        return None
    path = unquote(parts.path)
    if path in ('', '/'):
        return 'index.html'
    if path.endswith('/'):
        return path.lstrip('/') + 'index.html'
    if path.lower().endswith(('.html', '.htm')):
        return path.lstrip('/')
    return None


def relpath_to_url(rel, base):
    """Map a site relative .html/.htm path back to its URL."""
    rel = rel.replace(os.sep, '/')
    if rel == 'index.html':
        return base + '/'
    if rel.endswith('/index.html'):
        return base + '/' + rel[:-len('index.html')]
    return base + '/' + rel


def parse_lastmod(value):
    """Return (datetime, is_date_only) or None if unparseable."""
    value = value.strip()
    try:
        return datetime.strptime(value, '%Y-%m-%d').date(), True
    except ValueError:
        pass
    text = value
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    try:
        return datetime.fromisoformat(text), False
    except ValueError:
        return None


def is_stale(lastmod_value, mtime):
    """True when lastmod is older than the file mtime. None if unparseable."""
    parsed = parse_lastmod(lastmod_value)
    if parsed is None:
        return None
    value, date_only = parsed
    if date_only:
        return value < datetime.fromtimestamp(mtime).date()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value < datetime.fromtimestamp(mtime, tz=timezone.utc)


def collect_disk_pages(site_dir):
    pages = []
    for dirpath, dirnames, filenames in os.walk(site_dir):
        dirnames.sort()
        for name in sorted(filenames):
            if name.lower().endswith(('.html', '.htm')):
                full = os.path.join(dirpath, name)
                pages.append(os.path.relpath(full, site_dir))
    return pages


def sweep(site_dir, entries, lines):
    """Run the four checks over urlset entries, appending report lines."""
    first = urlsplit(entries[0][0]) if entries else None
    base_scheme = first.scheme if first else ''
    base_netloc = first.netloc if first else ''
    base = ('%s://%s' % (base_scheme, base_netloc)) if base_netloc else ''

    locs = [loc for loc, _ in entries]
    counts = Counter(locs)

    mapped = {}       # loc -> relpath
    unmapped = []     # locs that do not map to a local path
    for loc in locs:
        if loc in mapped or loc in unmapped:
            continue
        rel = url_to_relpath(loc, base_scheme, base_netloc)
        if rel is None:
            unmapped.append(loc)
        else:
            mapped[loc] = rel

    disk_pages = collect_disk_pages(site_dir)
    disk_set = set(p.replace(os.sep, '/') for p in disk_pages)
    sitemap_urls = set()
    for loc, rel in mapped.items():
        sitemap_urls.add(relpath_to_url(rel.replace(os.sep, '/'), base))

    # 1. Pages on disk missing from the sitemap.
    missing_from_sitemap = sorted(
        p for p in disk_set if relpath_to_url(p, base) not in sitemap_urls)

    # 2. Sitemap entries with no file on disk.
    no_file = sorted(
        loc for loc, rel in mapped.items()
        if rel.replace(os.sep, '/') not in disk_set)

    # 3. Duplicate sitemap entries.
    duplicates = sorted((loc, n) for loc, n in counts.items() if n > 1)

    # 4. lastmod reporting and staleness.
    with_lastmod = [(loc, lm) for loc, lm in entries if lm]
    stale = []
    for loc, lm in with_lastmod:
        rel = mapped.get(loc)
        if rel is None:
            continue
        full = os.path.join(site_dir, rel)
        if not os.path.isfile(full):
            continue
        mtime = os.path.getmtime(full)
        verdict = is_stale(lm, mtime)
        if verdict:
            stale.append((loc, lm, datetime.fromtimestamp(mtime).strftime('%Y-%m-%d')))

    lines.append('Base URL (from sitemap): %s' % (base or '(none)'))
    lines.append('Sitemap entries: %d (%d unique)' % (len(locs), len(counts)))
    lines.append('Pages on disk (.html/.htm): %d' % len(disk_pages))
    lines.append('')
    lines.append('1. Pages on disk missing from the sitemap: %d'
                 % len(missing_from_sitemap))
    for p in missing_from_sitemap:
        lines.append('  - %s' % p)
    lines.append('')
    lines.append('2. Sitemap entries with no file on disk: %d' % len(no_file))
    for loc in no_file:
        lines.append('  - %s' % loc)
    lines.append('')
    lines.append('3. Duplicate sitemap entries: %d' % len(duplicates))
    for loc, n in duplicates:
        lines.append('  - %s (x%d)' % (loc, n))
    lines.append('')
    lines.append('4. lastmod: %d of %d entries carry one; stale: %d'
                 % (len(with_lastmod), len(entries), len(stale)))
    for loc, lm, mdate in stale:
        lines.append('  - STALE %s lastmod=%s file mtime=%s' % (loc, lm, mdate))
    lines.append('')
    lines.append('Unmapped sitemap entries (not counted as missing): %d'
                 % len(unmapped))
    for loc in unmapped:
        lines.append('  - %s' % loc)

    return {
        'missing_from_sitemap': missing_from_sitemap,
        'no_file': no_file,
        'duplicates': duplicates,
        'stale': stale,
        'unmapped': unmapped,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Cross-check a local sitemap.xml against the local site folder. Offline.')
    parser.add_argument('site_dir', help='Local site folder (the site root)')
    parser.add_argument('--sitemap', default=None,
                        help='Sitemap path (default: <site_dir>/sitemap.xml)')
    args = parser.parse_args(argv)

    site_dir = args.site_dir
    if not os.path.isdir(site_dir):
        print('error: site dir not found: %s' % site_dir, file=sys.stderr)
        return 2
    sitemap_path = args.sitemap or os.path.join(site_dir, 'sitemap.xml')
    if not os.path.isfile(sitemap_path):
        print('error: sitemap not found: %s' % sitemap_path, file=sys.stderr)
        return 2
    try:
        kind, data = parse_sitemap(sitemap_path)
    except (ValueError, OSError) as exc:
        print('error: cannot read sitemap %s: %s' % (sitemap_path, exc),
              file=sys.stderr)
        return 2

    lines = []
    lines.append('SitemapSweep report')
    lines.append('Site dir: %s' % os.path.abspath(site_dir))
    lines.append('Sitemap: %s' % os.path.abspath(sitemap_path))
    lines.append('')

    if kind == 'sitemapindex':
        lines.append('This sitemap is an index file with %d child sitemaps.'
                     % len(data))
        found = []
        unresolved = []
        for child_loc in data:
            filename = os.path.basename(urlsplit(child_loc).path)
            candidates = [os.path.join(site_dir, filename),
                          os.path.join(os.path.dirname(os.path.abspath(sitemap_path)),
                                       filename)]
            hit = next((c for c in candidates if os.path.isfile(c)), None)
            if hit:
                found.append((child_loc, hit))
            else:
                unresolved.append(child_loc)
        lines.append('Child sitemaps found locally: %d' % len(found))
        for child_loc, hit in found:
            lines.append('  - %s -> %s' % (child_loc, hit))
        lines.append('Child sitemaps not found locally (unresolved, never fetched): %d'
                     % len(unresolved))
        for child_loc in unresolved:
            lines.append('  - %s' % child_loc)
        for child_loc, hit in found:
            try:
                child_kind, child_entries = parse_sitemap(hit)
            except (ValueError, OSError) as exc:
                lines.append('')
                lines.append('Child sitemap %s could not be parsed: %s'
                             % (hit, exc))
                continue
            if child_kind != 'urlset':
                lines.append('')
                lines.append('Child sitemap %s is itself an index; not swept.'
                             % hit)
                continue
            lines.append('')
            lines.append('--- Sweep of child sitemap: %s ---' % hit)
            sweep(site_dir, child_entries, lines)
        print('\n'.join(lines))
        return 0

    sweep(site_dir, data, lines)
    print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())
