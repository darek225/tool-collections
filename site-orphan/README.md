# SiteOrphan

SiteOrphan audits a static HTML site for pages nobody links to, broken
internal links, and pages a visitor starting at the home page can never
reach. It reads the files on disk only. Nothing is fetched over the
network.

## Usage

```
python3 site_orphan.py <site_dir> [--entry PATH]
```

- `<site_dir>` is the root folder of the site.
- `--entry` is the entry page, relative to the site root. It defaults
  to `index.html` at the site root.

The tool recursively finds every `.html` and `.htm` file under the site
directory, parses each one with `html.parser`, and collects the `href`
values of its `<a>` tags.

Each href is classified:

- Skipped: external hrefs (any scheme such as `http:`, `https:`,
  `mailto:`, `tel:`, `javascript:`, or `data:`, plus protocol-relative
  `//` hrefs), fragment-only hrefs (`#...`), and empty hrefs.
- Internal: everything else. Internal hrefs have their query and
  fragment stripped, are URL-decoded (`%20` and friends), are resolved
  relative to the linking page's directory, and are normalized. An href
  that points at a directory, or ends with `/`, resolves to the
  `index.html` inside that directory.

## The three reports

1. Orphan pages: pages with zero inbound links from any other page.
   Self-links do not count. The entry page is excluded.
2. Broken internal links: one line per occurrence, giving the source
   page, the raw href as written, and the resolved target path that
   does not exist on disk.
3. Unreachable pages: pages that cannot be reached from the entry page
   by following resolved internal links that exist (breadth-first
   search over the link graph).

The report header states how many pages were scanned, how many internal
links were checked, and how many external or fragment links were
skipped. Each of the three sets is printed sorted, as site-relative
paths.

## Exit codes

- 0: all three sets are empty.
- 1: at least one finding in any of the three sets.
- 2: bad input (missing site directory or missing entry file). The
  error is a clean one-line message, with no traceback.

## Example: darekanderson-site

Running the tool against a real site tree (20 pages):

```
$ python3 site_orphan.py ~/workspace/darekanderson-site
SiteOrphan report
Site: /home/hatch/workspace/darekanderson-site
Entry: index.html
Pages scanned: 20
Internal links checked: 275
External/fragment links skipped: 161

Orphan pages (1):
  editor.html

Broken internal links (0):
  (none)

Unreachable pages (1):
  editor.html
```

Exit code was 1. The findings were spot-checked by hand:

- `grep -rn 'editor\.html'` across every HTML file in the tree returns
  no references at all, while `editor.html` itself exists on disk
  (22,005 bytes). Zero inbound links confirms the orphan finding, and
  with no inbound links it is also unreachable from `index.html`.
- The only hrefs inside `editor.html` are two external URLs, which the
  tool correctly skips, so the page contributes no outbound edges.
- The zero broken count was sampled: the internal hrefs in
  `index.html` (among them `news.html`, `businesses.html`,
  `story.html`, `resume.html`, and `work/andola.html`) all resolve to
  files that exist on disk, and `work/andola.html` is linked from
  `index.html`, `businesses.html`, and sibling work pages, consistent
  with it appearing in none of the three finding sets.

## Limits

- Static hrefs only. The tool reads `<a href>` values written in the
  HTML files. It never fetches anything and runs no JavaScript.
- Client-side-routed sites will under-report: links generated at
  runtime by scripts are invisible to it.
- Only `<a>` tags are examined. Asset references (`<img>`, `<link>`,
  `<script>`) are out of scope.
- A link to an existing non-HTML file counts as a valid target but is
  not a page, so it never appears in the orphan or unreachable sets.

## Files

- `site_orphan.py`: the tool. Single file, Python 3, standard library
  only.
- `smoke_test.py`: builds fixture sites in a temp directory and asserts
  the exact orphan, broken, and unreachable sets, plus exit codes 0, 1,
  and 2. Run it with `python3 smoke_test.py`.
