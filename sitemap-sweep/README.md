# SitemapSweep

SitemapSweep cross-checks a site's sitemap.xml against the files in the local site folder and reports where the two disagree. It is a single Python file, runs fully offline, and never fetches any URL. It only reads the local sitemap file and the local folder.

## Run it

No install step. Python 3, standard library only.

```
python3 sitemap_sweep.py <site_dir> [--sitemap PATH]
```

The sitemap defaults to `<site_dir>/sitemap.xml`. The `--sitemap` flag points at a different file. Exit code is 0 when the sweep completes, even when it finds problems. Findings are not errors. The exit code is nonzero only for unusable input: a missing site dir, a missing sitemap, or a sitemap that cannot be parsed.

## What it reports

1. Pages on disk missing from the sitemap: every .html or .htm file under the site dir, searched recursively, whose URL is not in the sitemap.
2. Sitemap entries with no file on disk.
3. Duplicate sitemap entries: the same `<loc>` appearing more than once, listed with its count.
4. lastmod: how many entries carry one, and which entries are stale. An entry is stale when its lastmod is older than the mtime of the file it maps to on disk. Date-only lastmod values are compared by calendar date against the file mtime's local calendar date; full timestamps are compared as instants.

Sitemap entries that cannot be mapped to a local path are listed separately as UNMAPPED, with a count. They are never counted as entries with no file on disk.

## URL to path mapping rules

- The base URL is taken from the sitemap's own `<loc>` values: the scheme and host of the first `<loc>` define the site's base. The local folder is the root of that base URL.
- A URL path of `/` maps to `index.html` in the site root. The site root `index.html` maps back to the site root URL.
- A URL path ending in `/` maps to `index.html` inside that folder, so `/about/` maps to `about/index.html`.
- A URL path ending in `.html` or `.htm` maps to that file, so `/about.html` maps to `about.html`.
- Anything else is UNMAPPED: a `<loc>` on a different host, a URL with a query string or fragment, or a path that is neither a folder path nor an .html/.htm file (dynamic routes, feeds, and similar).

## Sitemap index files

If the sitemap is an index file (a `<sitemapindex>` with child sitemaps), the tool looks for each child sitemap locally by filename, first in the site dir and then in the folder that holds the index file. Child sitemaps found locally are swept. Child sitemaps not found locally are listed as unresolved. Nothing is fetched, so a child sitemap that only exists on the live site cannot be swept.

## Real example

Run against a real local site tree (darekanderson-site, 20 HTML pages, sitemap with 15 entries) on 2026-12-12. Full captured output is in `real-run-report.txt` in this folder. The summary:

```
Base URL (from sitemap): https://darekanderson-site.vercel.app
Sitemap entries: 15 (15 unique)
Pages on disk (.html/.htm): 20

1. Pages on disk missing from the sitemap: 5
  - businesses.html
  - editor.html
  - news.html
  - study.html
  - updates.html

2. Sitemap entries with no file on disk: 0

3. Duplicate sitemap entries: 0

4. lastmod: 15 of 15 entries carry one; stale: 15
```

Two findings were spot-checked by hand. `businesses.html` exists on disk and the string "businesses" appears zero times in sitemap.xml, so it is correctly reported missing. `index.html` has a file mtime of 2026-12-02 against a sitemap lastmod of 2026-10-21, so it is correctly flagged stale. All 15 lastmod values on that site predate the current files on disk, which is why the stale count is 15.

## Test

```
python3 smoke_test.py
```

The smoke test builds fixture sites with one planted defect of each type, one unmapped external entry, and a clean fixture, runs the tool as a subprocess, and asserts the exact expected sets. Current result: PASS 17 FAIL 0.

## Requirements

- Python 3
- Standard library only, no packages to install
- No network access used or needed
