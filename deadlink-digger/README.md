# DeadLink Digger

Scans a folder recursively for Markdown files and checks their LOCAL links:
dead file links and dead heading anchors. Fully offline. It never makes a
network call; external links are counted as skipped and never fetched.

Single file, Python 3, standard library only.

## Usage

```bash
python3 deadlink_digger.py <folder>
```

Example output:

```text
docs/guide.md:12: old-page.md (dead file)
docs/guide.md:30: setup.md#instalation (dead anchor)
Files scanned: 4
Links found: 17
External skipped: 5
Dead file links: 1
Dead anchors: 1
```

One line per finding (source file, line number, link target, reason), then a
summary. Exit code is 1 if any dead links are found, 0 if clean, and 2 for
bad input (missing folder, not a folder, wrong arguments), with a clean error
message and no traceback.

## What counts as a link

- Inline links and image links, with an optional quoted title.
- Full and collapsed reference links, resolved against reference definitions
  in the same file. Shortcut reference links (a bare bracketed word with no
  second pair of brackets) are NOT supported.
- Links inside fenced code blocks are ignored, and reference definition
  lines themselves are not counted as links.

## How checking works

- A target with a scheme (http, https, mailto, any scheme) or a
  protocol-relative target starting with two slashes is external: SKIPPED,
  never fetched, counted in the skipped total.
- Otherwise the target is local. It is split into a path part and an anchor
  part at the first hash character. The path is URL-decoded (percent escapes
  such as %20) and resolved relative to the linking file's directory. If the
  path part is non-empty and nothing exists there, it is a DEAD FILE LINK.
  An empty path part means the target file is the linking file itself.
- If an anchor is present and the target file exists and is a Markdown file,
  the anchor is checked against the target file's heading slugs using GitHub
  rules: ATX headings (one to six hash characters), slug is lowercase,
  characters that are not letters, digits, underscore, hyphen, or space are
  removed, spaces become hyphens, and repeated headings get -1, -2 suffixes
  in order. An anchor that matches no slug is a DEAD ANCHOR.

## Real run

Run against the overnight-tools tree itself on 2026-12-12:

```bash
python3 deadlink_digger.py ~/workspace/overnight-tools
```

Result: exit code 0, no dead links. The file count is a snapshot of the
tree at run time; sibling tools in the same batch were being built in
parallel and added Markdown files of their own during the session.

- Files scanned: 99
- Links found: 4
- External skipped: 0
- Dead file links: 0
- Dead anchors: 0

Hand verification: an independent grep over the tree found exactly 4 inline
or image link occurrences in its Markdown files, matching the tool's count,
and every one of the 4 targets was confirmed to exist on disk (demo images
and a demo clip in the skill-doctor, context-pack, and shorts-slicer asset
folders). Separate greps confirmed the tree contains no anchor links, no
reference-style links or definitions, and no external URL links in Markdown,
matching the zero counts above. Zero dead links is the real result for this
tree.

## Smoke test

```bash
python3 smoke_test.py
```

Builds fixture docs in a temp dir and asserts exact counts: 1 dead file
link, 2 dead anchors (one same-file, one cross-file), plus valid file,
same-file anchor, cross-file punctuation-heading anchor, and duplicate
heading anchor cases, and 2 external links counted as skipped.

## Files

- deadlink_digger.py: the tool
- smoke_test.py: the smoke test
- README.md: this file
- RELEASE_NOTES.md, X_POST.md: release drafts
