#!/usr/bin/env python3
"""ExportNames: read-only naming consistency audit for a folder of exports.

Single file, standard library only. The audit never renames, moves, or
writes anything in the audited folder. The only file it can create is the
optional --output report, at the path the user names.
"""

import argparse
import os
import re
import sys
from collections import Counter

NUMBER_RE = re.compile(r"^([A-Za-z]*)(\d+)$")

BASIS = (
    "Pattern inferred from the most common filename shape: same extension, "
    "separator, number component position, number letter prefix, leading "
    "components, and suffix component count. The modal number width is "
    "the most common digit width among files with the modal shape."
)


def split_name(name):
    """Split a filename into (stem, extension).

    The extension is the last "." suffix including the dot, or "" if the
    name has no dot. Comparison is case-sensitive everywhere.
    """
    idx = name.rfind(".")
    if idx == -1:
        return name, ""
    return name[:idx], name[idx:]


def separator_of(stem):
    """The file's separator: "-", else "_", else " ", else "" (none)."""
    if "-" in stem:
        return "-"
    if "_" in stem:
        return "_"
    if " " in stem:
        return " "
    return ""


def analyze(name):
    """Parse one filename. Return an info dict, or None if it has no
    number component (a component matching ^([A-Za-z]*)(digits)$)."""
    stem, ext = split_name(name)
    sep = separator_of(stem)
    comps = stem.split(sep) if sep else [stem]
    for i, comp in enumerate(comps):
        m = NUMBER_RE.match(comp)
        if m:
            return {
                "name": name,
                "ext": ext,
                "sep": sep,
                "index": i,
                "prefix": m.group(1),
                "digits": m.group(2),
                "width": len(m.group(2)),
                "number": int(m.group(2)),
                "before": tuple(comps[:i]),
                "after": len(comps) - i - 1,
            }
    return None


def shape_of(info):
    """A file's shape: everything about its name except the slug text and
    the number's digit width."""
    return (
        info["ext"],
        info["sep"],
        info["index"],
        info["prefix"],
        info["before"],
        info["after"],
    )


def disp_ext(ext):
    return ext if ext else "none"


def disp_sep(sep):
    return sep if sep else "none"


def differ_reason(info, modal):
    """First differing aspect between a non-modal file and the modal
    shape, checked in the fixed order: extension, separator, number
    component, leading components, suffix component count."""
    m_ext, m_sep, m_index, m_prefix, m_before, m_after = modal
    if info["ext"] != m_ext:
        return (
            f"different extension: {disp_ext(info['ext'])}, "
            f"modal is {disp_ext(m_ext)}"
        )
    if info["sep"] != m_sep:
        return (
            f"wrong separator: uses '{disp_sep(info['sep'])}', "
            f"modal is '{disp_sep(m_sep)}'"
        )
    if info["index"] != m_index or info["prefix"] != m_prefix:
        return "number component differs"
    if info["before"] != m_before:
        return "leading components differ"
    if info["after"] > m_after:
        return "extra suffix component(s)"
    return "missing suffix component(s)"


def render_pattern(modal, width):
    """Render the modal shape readably: leading components joined by the
    separator, then the letter prefix and one "#" per modal width digit,
    then one "<part>" per trailing component position, then the
    extension. Example: show-ep##-<part>.mp4"""
    ext, sep, _index, prefix, before, after = modal
    parts = list(before) + [prefix + "#" * width] + ["<part>"] * after
    return sep.join(parts) + ext


def sequence_math(numbered):
    """Duplicates and gaps over a list of info dicts with "number" and
    "name". Return (duplicates, gaps, (min, max) or None). Duplicates is
    a dict of number -> sorted filenames, ordered by number."""
    by_number = {}
    for info in numbered:
        by_number.setdefault(info["number"], []).append(info["name"])
    duplicates = {
        n: sorted(names)
        for n, names in sorted(by_number.items())
        if len(names) > 1
    }
    if not by_number:
        return duplicates, [], None
    lo, hi = min(by_number), max(by_number)
    gaps = [n for n in range(lo, hi + 1) if n not in by_number]
    return duplicates, gaps, (lo, hi)


def audit_inferred(names):
    """Infer the modal pattern from the filenames.

    Return (header_lines, conforming_infos, duplicates, gaps, rng,
    breaks) where breaks maps filename -> reason.
    """
    breaks = {}
    voters = []
    for name in names:
        info = analyze(name)
        if info is None:
            breaks[name] = "missing number"
        else:
            voters.append(info)
    if not voters:
        header = ["Modal pattern: none (no file has a number component)"]
        return header, [], {}, [], None, breaks

    counts = Counter(shape_of(i) for i in voters)
    best_count = max(counts.values())
    candidates = [s for s, c in counts.items() if c == best_count]

    def smallest_filename(shape):
        return min(i["name"] for i in voters if shape_of(i) == shape)

    modal = min(candidates, key=smallest_filename)
    modal_infos = [i for i in voters if shape_of(i) == modal]

    width_counts = Counter(i["width"] for i in modal_infos)
    best_width_count = max(width_counts.values())
    tied_widths = {w for w, c in width_counts.items() if c == best_width_count}
    modal_width = None
    for info in sorted(modal_infos, key=lambda x: x["name"]):
        if info["width"] in tied_widths:
            modal_width = info["width"]
            break

    conforming = []
    for info in voters:
        if shape_of(info) == modal:
            if info["width"] == modal_width:
                conforming.append(info)
            else:
                breaks[info["name"]] = (
                    f"number width {info['width']}, modal is {modal_width}"
                )
        else:
            breaks[info["name"]] = differ_reason(info, modal)

    duplicates, gaps, rng = sequence_math(conforming)
    header = [
        f"Modal pattern: {render_pattern(modal, modal_width)}",
        f"Basis: {BASIS}",
    ]
    return header, conforming, duplicates, gaps, rng, breaks


def audit_pattern(names, pattern_text, compiled):
    """Audit filenames against a user supplied regex (fullmatch, exactly
    one capture group holding the sequence number).

    Return (header_lines, matched_infos, duplicates, gaps, rng, breaks).
    """
    breaks = {}
    matched = []
    for name in names:
        m = compiled.fullmatch(name)
        if m is None:
            breaks[name] = "does not match --pattern"
            continue
        group = m.group(1)
        if group is None or not (group.isascii() and group.isdigit()):
            breaks[name] = "pattern group is not a number"
            continue
        matched.append({"name": name, "number": int(group)})
    duplicates, gaps, rng = sequence_math(matched)
    header = [f"Pattern: {pattern_text}"]
    return header, matched, duplicates, gaps, rng, breaks


def build_report(folder, total, hidden, header, conforming_count, rng,
                 duplicates, gaps, breaks):
    lines = []
    lines.append("ExportNames Report")
    lines.append(f"Folder: {folder}")
    lines.append(f"Files audited: {total}")
    if hidden:
        lines.append(f"Skipped hidden files: {hidden}")
    lines.extend(header)
    lines.append(f"Conforming: {conforming_count}")
    if rng is not None:
        lines.append(f"Number range: {rng[0]} to {rng[1]}")
    else:
        lines.append("Number range: none")
    lines.append("")
    lines.append("DUPLICATES")
    if duplicates:
        for number, filenames in duplicates.items():
            lines.append(f"{number}: {', '.join(filenames)}")
    else:
        lines.append("none")
    lines.append("")
    lines.append("GAPS")
    if gaps:
        for number in gaps:
            lines.append(str(number))
    else:
        lines.append("none")
    lines.append("")
    lines.append("BREAKS")
    if breaks:
        for name in sorted(breaks):
            lines.append(f"{name}: {breaks[name]}")
    else:
        lines.append("none")
    return "\n".join(lines) + "\n"


def main(argv):
    parser = argparse.ArgumentParser(
        prog="export_names.py",
        description="Read-only naming consistency audit for a folder "
                    "of exported files.",
    )
    parser.add_argument("folder", help="folder of exported files to audit")
    parser.add_argument(
        "--pattern",
        metavar="REGEX",
        help="regex the whole filename must fullmatch, with exactly one "
             "capture group holding the sequence number",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="write the report to FILE instead of stdout",
    )
    args = parser.parse_args(argv[1:])

    if not os.path.exists(args.folder):
        print(f"Error: folder not found: {args.folder}", file=sys.stderr)
        return 2
    if not os.path.isdir(args.folder):
        print(f"Error: not a folder: {args.folder}", file=sys.stderr)
        return 2

    compiled = None
    if args.pattern is not None:
        try:
            compiled = re.compile(args.pattern)
        except re.error as exc:
            print(f"Error: bad regex: {exc}", file=sys.stderr)
            return 2
        if compiled.groups != 1:
            print(
                "Error: --pattern must contain exactly one capture group",
                file=sys.stderr,
            )
            return 2

    try:
        entries = sorted(os.listdir(args.folder))
    except OSError as exc:
        print(
            f"Error: cannot read folder: {args.folder} "
            f"({exc.strerror or exc})",
            file=sys.stderr,
        )
        return 2
    names = [
        n for n in entries
        if os.path.isfile(os.path.join(args.folder, n))
    ]
    hidden = sum(1 for n in names if n.startswith("."))
    audited = [n for n in names if not n.startswith(".")]

    if compiled is not None:
        header, numbered, duplicates, gaps, rng, breaks = audit_pattern(
            audited, args.pattern, compiled
        )
    else:
        header, numbered, duplicates, gaps, rng, breaks = audit_inferred(
            audited
        )

    report = build_report(
        args.folder, len(audited), hidden, header, len(numbered), rng,
        duplicates, gaps, breaks,
    )
    if args.output is not None:
        try:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(report)
        except OSError as exc:
            print(
                f"Error: cannot write output: {args.output} "
                f"({exc.strerror or exc})",
                file=sys.stderr,
            )
            return 2
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
