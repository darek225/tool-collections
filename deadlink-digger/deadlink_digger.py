#!/usr/bin/env python3
"""DeadLink Digger: scan a folder of Markdown files for dead LOCAL links.

Fully offline. External links (http://, https://, mailto:, any scheme) are
counted as skipped and never fetched. Local links are checked for file
existence and, when they carry a #anchor, for a matching GitHub-style
heading slug in the target Markdown file.

Usage:
    python3 deadlink_digger.py <folder>

Exit codes: 0 = no dead links, 1 = dead links found, 2 = bad input.
Standard library only.
"""

import os
import re
import sys
from urllib.parse import unquote

SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
INLINE_LINK_RE = re.compile(
    r"!?\[[^\]]*\]\(\s*(<[^>]*>|[^\s)]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)"
)
REF_DEF_RE = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(<[^>]*>|\S+)")
REF_LINK_RE = re.compile(r"!?\[([^\]]*)\]\[([^\]]*)\]")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def slugify(text):
    """GitHub heading slug: lowercase, drop chars that are not
    letters/digits/underscore/hyphen/space, spaces become hyphens."""
    out = []
    for ch in text.lower():
        if ch.isalnum() or ch in "_- ":
            out.append(ch)
    return "".join(out).replace(" ", "-")


def collect_slugs(path):
    """Return the set of heading slugs for a Markdown file, with -1, -2
    suffixes for repeated headings, in document order."""
    slugs = set()
    counts = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return slugs
    in_fence = False
    for line in lines:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = slugify(m.group(2))
        n = counts.get(base, 0)
        counts[base] = n + 1
        slugs.add(base if n == 0 else "%s-%d" % (base, n))
    return slugs


def normalize_label(label):
    return " ".join(label.strip().lower().split())


def extract_links(lines):
    """Yield (line_number, target) for inline, image, and full/collapsed
    reference links. Fenced code blocks and reference definition lines are
    skipped. Shortcut reference links ([text] alone) are not supported."""
    defs = {}
    for line in lines:
        m = REF_DEF_RE.match(line)
        if m:
            target = m.group(2)
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            defs[normalize_label(m.group(1))] = target
    in_fence = False
    for lineno, line in enumerate(lines, 1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if REF_DEF_RE.match(line):
            continue
        found = []
        for m in INLINE_LINK_RE.finditer(line):
            target = m.group(1)
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            found.append((m.start(), target))
        for m in REF_LINK_RE.finditer(line):
            label = m.group(2) if m.group(2) else m.group(1)
            target = defs.get(normalize_label(label))
            if target is not None:
                found.append((m.start(), target))
        for _pos, target in sorted(found):
            yield lineno, target


def is_external(target):
    return bool(SCHEME_RE.match(target)) or target.startswith("//")


def scan(root):
    md_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if name.lower().endswith(".md"):
                md_files.append(os.path.join(dirpath, name))

    findings = []  # (source, line, target, reason)
    links_found = 0
    external_skipped = 0
    slug_cache = {}

    def slugs_for(path):
        key = os.path.abspath(path)
        if key not in slug_cache:
            slug_cache[key] = collect_slugs(path)
        return slug_cache[key]

    for source in md_files:
        try:
            with open(source, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError as exc:
            print("warning: cannot read %s: %s" % (source, exc), file=sys.stderr)
            continue
        for lineno, target in extract_links(lines):
            links_found += 1
            if is_external(target):
                external_skipped += 1
                continue
            if "#" in target:
                path_part, anchor = target.split("#", 1)
            else:
                path_part, anchor = target, ""
            path_part = unquote(path_part)
            anchor = unquote(anchor)
            if path_part:
                dest = os.path.normpath(
                    os.path.join(os.path.dirname(source), path_part)
                )
            else:
                dest = source
            if path_part and not os.path.exists(dest):
                findings.append((source, lineno, target, "dead file"))
                continue
            if anchor and os.path.isfile(dest) and dest.lower().endswith(".md"):
                if anchor not in slugs_for(dest):
                    findings.append((source, lineno, target, "dead anchor"))
    return md_files, findings, links_found, external_skipped


def main(argv):
    if len(argv) != 2:
        print("usage: deadlink_digger.py <folder>", file=sys.stderr)
        return 2
    root = argv[1]
    if not os.path.exists(root):
        print("error: no such folder: %s" % root, file=sys.stderr)
        return 2
    if not os.path.isdir(root):
        print("error: not a folder: %s" % root, file=sys.stderr)
        return 2

    md_files, findings, links_found, external_skipped = scan(root)
    dead_files = sum(1 for f in findings if f[3] == "dead file")
    dead_anchors = sum(1 for f in findings if f[3] == "dead anchor")

    for source, lineno, target, reason in findings:
        print("%s:%d: %s (%s)" % (source, lineno, target, reason))
    print("Files scanned: %d" % len(md_files))
    print("Links found: %d" % links_found)
    print("External skipped: %d" % external_skipped)
    print("Dead file links: %d" % dead_files)
    print("Dead anchors: %d" % dead_anchors)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
