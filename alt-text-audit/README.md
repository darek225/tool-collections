# AltTextAudit

A single file Python tool that scans a static site folder and audits the alt text of every `<img>` tag. It parses local HTML files only: it fetches nothing and modifies nothing.

## Usage

```
python3 alt_text_audit.py <folder>
```

It scans all `.html` and `.htm` files recursively. Pages are sorted by path; images keep document order within a page.

Requirements: Python 3, standard library only (`html.parser`).

## Flag rules

An image can carry several flags. Images with no flags are counted as clean.

- MISSING: the img tag has no alt attribute at all.
- EMPTY: the alt attribute is present but empty or whitespace only. This is acceptable for decorative images only when the tag also has `role="presentation"`, `role="none"`, or `aria-hidden="true"`; in that case it is not flagged and is counted as decorative-ok. Otherwise EMPTY is flagged.
- FILENAME: the alt text (trimmed, case-insensitive) equals the basename of src, with or without its extension (for example alt "hero-banner.jpg" or "hero-banner" for src "img/hero-banner.jpg"). It is also flagged when the alt equals the full src path. Only applies to non-empty alt.
- LONG: the alt text is longer than 150 characters.
- DUPLICATE: the same non-empty alt text is used on two or more different images (different src values, compared as written), anywhere in the site. Every occurrence after the first is flagged, and the duplicates section of the report lists the alt text, its total count, and the distinct srcs it appears on. The same src repeated with the same alt (for example a logo in a header and a footer) is not a duplicate.

Note: src values are compared exactly as written in the HTML. The same image file referenced by two different relative paths counts as two different src values.

## Report

The report has three parts:

- Summary: pages scanned, images found, clean count, decorative-ok count, and counts per flag type.
- Per page: each flagged image with its src and its flags.
- Duplicates: each duplicated alt text, its count, and the distinct srcs it appears on.

## Exit codes

- 0: no flags at all.
- 1: at least one flag.
- 2: missing or not-a-folder argument (clean error message, no traceback).

A folder with no HTML files produces a clean report of zeros and exit code 0.

## Smoke test

```
python3 smoke_test.py
```

It writes fixture pages in a temp directory, runs the tool, and asserts the exact per-flag counts (MISSING 1, EMPTY 1, FILENAME 1, LONG 1, DUPLICATE 1), the decorative-ok count, the total image count, exit code 1 on the fixture tree, exit code 0 on a clean tree, and exit code 2 with no traceback on a bad argument. It prints PASS with the assertion count and exits nonzero on failure.

## Real run

Run against `~/workspace/darekanderson-site` on 2026-12-12. Full report: `real-run-report.txt` in this folder.

- Pages scanned: 20
- Images found: 41
- Clean: 33
- Decorative-ok: 1
- MISSING: 0
- EMPTY: 0
- FILENAME: 0
- LONG: 1
- DUPLICATE: 6
- Exit code: 1

Hand check: 4 findings were verified by grepping the actual HTML: the LONG image in work/neverreteach.html (alt is 197 characters), and the DUPLICATE groups for "Bookvera homepage hero" (3 occurrences), "Long turf strip with planted beds along the building" (3 occurrences), and "Backseat repository page on GitHub" (2 occurrences). In each case the first occurrence in page order is unflagged and the later occurrences are flagged, as specified. The duplicate groups on this site are the same image files referenced from different page depths, so the src strings differ (`assets/...` versus `../assets/...`).

## Limit

AltTextAudit checks presence and simple quality rules only. Whether alt text describes the image well is a human judgment it does not make.
