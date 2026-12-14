# PageWeight

PageWeight measures the true download weight of every page in a static site. For each HTML page it adds the page file size to the sizes of the local assets that page references (stylesheets, scripts, images), then reports the heaviest pages, the largest single assets, missing asset references, and external references. With `--budget KB` it flags every page over a per-page weight budget you set.

Who it is for: anyone shipping a static site who wants to know which pages are heavy, which shared assets drive that weight, and which referenced files are missing, before deploying. It reads files on disk only. Nothing is fetched over the network, ever.

## Worked example

The sample folder `sample-site/` in this directory holds two pages sharing one stylesheet, plus a script, an image, and one missing image reference. Run:

```bash
python3 page_weight.py sample-site
```

Output (excerpt):

```text
PageWeight report
Site: /home/hatch/workspace/overnight-tools/batch15/page-weight/sample-site
Rule: page weight = HTML size + every local asset it references. Shared assets count toward every page that references them.
Rule: a leading / resolves against the site root (SITE_DIR).
Rule: srcset uses only the first candidate.

HEAVIEST PAGES
page                                                        own       assets       weight assets#
index.html                                          160 B (160) 1.3 KB (1344) 1.5 KB (1504)       3
about.html                                          132 B (132)  225 B (225)  357 B (357)       1

LARGEST SINGLE ASSETS (top 15)
logo.png                                                           1004 B (1004 bytes)  referenced by 1 page(s)

...

TOTALS
Pages: 2
Total unique local assets: 3
Sum of page weights: 1.8 KB (1861 bytes)
External references: 0 (unique URLs: 0)
Missing asset references: 1
Parse errors: 0
```

## Usage

```
python3 page_weight.py SITE_DIR [--budget KB]
```

- `SITE_DIR` is the root folder of the site, scanned recursively for `.html` and `.htm` files.
- `--budget KB` is an optional per-page budget in KB (1 KB = 1024 bytes). Pages over the budget are flagged `OVER` in the heaviest-pages table and counted in the summary.

Exit code is 0 on a completed run. A missing or non-folder `SITE_DIR` exits nonzero with a clean one-line error and no traceback. A page that fails to parse is counted in the parse-error total and noted in the report; it never crashes the run.

## What counts as an asset reference

Parsed with `html.parser` from:

- `<link href>` (stylesheets, icons, and any other link target)
- `<script src>`
- `<img src>`, plus `srcset` (first candidate only, see Limitations)
- `<source src>`
- `<video poster>`, `<video src>`, and `<audio src>`

## Rules, stated plainly

- Shared-asset rule: page weight = the HTML file's own size + the sizes of every local asset it references. A shared asset counts toward EVERY page that references it, because every one of those page downloads includes it. The totals section reports unique local assets separately, so the sum of page weights is intentionally larger than the size of the asset set on disk when assets are shared.
- Root-relative rule: a relative path resolves against the page's own folder. A leading `/` resolves against SITE_DIR (the site root). For example, `/assets/site.css` on any page means `SITE_DIR/assets/site.css`.
- Duplicate references to the same asset on the same page count once for that page.
- Query strings and fragments are stripped before resolving a local path (`style.css?v=2` resolves to `style.css`).
- Missing assets: a referenced local asset that is not on disk contributes 0 to the page weight and is listed in the MISSING section with the referencing page.
- External references: `http://`, `https://`, protocol-relative `//`, and `data:` references are never fetched or sized. They are counted and listed in the EXTERNAL section with the number of pages referencing each URL.

## Output

1. Heaviest-pages table (page, own size, asset total, page weight, asset count), sorted heaviest first. Sizes are shown in human units with exact bytes in parentheses.
2. Largest single assets table (asset, size, referenced-by count), top 15.
3. MISSING section.
4. EXTERNAL section.
5. Totals: page count, total unique local assets, sum of page weights, external and missing counts, and (with `--budget`) the over-budget count.

## Example: darekanderson-site

Real run against the local portfolio site at `~/workspace/darekanderson-site`:

```
$ python3 page_weight.py ~/workspace/darekanderson-site
Pages: 20
Total unique local assets: 45
Sum of page weights: 9.1 MB (9506484 bytes)
External references: 55 (unique URLs: 20)
Missing asset references: 0
Parse errors: 0
```

Heaviest page: `index.html` at 2,517,636 bytes (own size 22,214 bytes + 2,495,422 bytes of assets across 17 assets). Largest single asset: `assets/video/hero-clips/idle.mp4` at 951,754 bytes, referenced by 1 page.

Hand verification of the heaviest page: the 17 assets referenced by `index.html` were listed with `ls -l` (among them `assets/video/hero-clips/idle.mp4` at 951,754 bytes, `assets/video/ambient-loop.mp4` at 923,475 bytes, `assets/web2.css` at 61,656 bytes, and `notes.xml` at 50,992 bytes) and summed together with `index.html` itself at 22,214 bytes. The `ls -l` sizes sum to exactly 2,517,636 bytes, matching the tool's reported page weight.

## Requirements

- Python 3, standard library only. No packages to install, no network access used.

## Limitations

- srcset rule: only the first candidate of a `srcset` attribute is used. Responsive image sets are not sized in full, and the browser's actual choice may differ.
- No fetching ever: external references are counted and listed only, so their real download size is not included in any page weight.
- Inline styles and inline scripts have no separate file, so they count only as part of the HTML file's own size.
- Static references only: asset URLs built at runtime by JavaScript are invisible to the parser.
- CSS-internal references (for example `url(...)` backgrounds and `@import` inside a stylesheet) are not followed. Only references written in the HTML pages are counted.

## Files

- `page_weight.py`: the tool. Single file, Python 3, standard library only.
- `smoke_test.py`: builds a fixture site in a temp dir with files of exact known byte sizes and asserts per-page weights, shared-asset counting, the missing and external sections, largest-asset ordering, and budget flag behavior. Run it with `python3 smoke_test.py`. Current result: 28 assertions passed, PASS.
