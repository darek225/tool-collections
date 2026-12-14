#!/usr/bin/env python3
"""FlashCardAudit: audit flashcard deck files for structural defects.

Checks structure only. It never judges whether a card is correct,
well written, or worth studying.

Card format: one card per line, front<TAB>back, or front,back in a
.csv file. Blank lines are skipped and are not counted as cards.
Also supported: plain CSV with a front,back header row (the header
is skipped), and Anki export .txt files (the # header lines are
skipped, the #separator: header picks the field separator, and
fields past the second, such as tags, are ignored).
"""

import argparse
import csv
import os
import sys
from collections import Counter, defaultdict

DEFAULT_MAX_FRONT_CHARS = 120
DEFAULT_MAX_BACK_CHARS = 400
MAX_EXAMPLES = 10
DISPLAY_LIMIT = 80

CHECK_NAMES = [
    "duplicate_fronts",
    "near_duplicate_fronts",
    "empty_backs",
    "empty_fronts",
    "long_fronts",
    "back_repeats_front",
    "long_backs",
]

CHECK_LABELS = {
    "duplicate_fronts": "Duplicate fronts",
    "near_duplicate_fronts": "Near-duplicate fronts",
    "empty_backs": "Empty backs",
    "empty_fronts": "Empty fronts",
    "long_fronts": "Long fronts",
    "back_repeats_front": "Back repeats front",
    "long_backs": "Long backs",
}

TRAILING_PUNCTUATION = ".,;:!?"


def normalize_front(front):
    """Normalize a front for near-duplicate comparison."""
    text = front.strip().lower()
    text = " ".join(text.split())
    text = text.rstrip(TRAILING_PUNCTUATION).strip()
    return text


def shorten(text, limit=DISPLAY_LIMIT):
    """Truncate a string for display, marking the cut plainly."""
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def parse_deck(path):
    """Parse one deck file. Returns (cards, malformed_line_numbers).

    Each card is a dict with keys: line, front, back. Front and back
    are stripped of surrounding whitespace. A line with no separator
    is malformed: counted, listed by line number, and not a card.

    Three input shapes are supported:

    1. The family format: one card per line, front<TAB>back, or
       front,back in a .csv file (parsed with the csv module; extra
       comma fields belong to the back).
    2. Plain CSV with a header row: in a .csv file, a first row of
       front,back (any case) is a header and is skipped, not a card.
    3. Anki export (.txt): header lines starting with #separator:,
       #html:, #columns:, #guid column:, #notetype column:,
       #deck column:, or #tags column: are metadata and are
       skipped, never cards and never malformed. When a #separator:
       header is present, each card line is split on that separator
       (tab, comma, or pipe) and only the first two fields are the
       card: field 1 is the front, field 2 is the back, and any
       further fields (tags and the like) are ignored. A card line
       with fewer than two fields is malformed.
    """
    cards = []
    malformed = []
    if path.lower().endswith(".csv"):
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            first_row = True
            for row in reader:
                line_no = reader.line_num
                if not row or all(not cell.strip() for cell in row):
                    continue
                if (
                    first_row
                    and len(row) >= 2
                    and row[0].strip().lower() == "front"
                    and row[1].strip().lower() == "back"
                ):
                    first_row = False
                    continue
                first_row = False
                if len(row) < 2:
                    malformed.append(line_no)
                    continue
                front = row[0].strip()
                back = ",".join(row[1:]).strip()
                cards.append({"line": line_no, "front": front, "back": back})
        return cards, malformed

    anki_prefixes = (
        "#separator:", "#html:", "#columns:", "#guid column:",
        "#notetype column:", "#deck column:", "#tags column:",
    )
    anki_separator = None
    with open(path, encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            lowered = line.lower()
            if any(lowered.startswith(p) for p in anki_prefixes):
                if lowered.startswith("#separator:"):
                    value = lowered.split(":", 1)[1].strip()
                    if value in ("tab", "comma", "pipe"):
                        anki_separator = value
                continue
            if anki_separator is not None:
                if anki_separator == "tab":
                    fields = line.split("\t")
                elif anki_separator == "pipe":
                    fields = line.split("|")
                else:
                    fields = next(csv.reader([line]))
                if len(fields) < 2:
                    malformed.append(line_no)
                    continue
                cards.append(
                    {
                        "line": line_no,
                        "front": fields[0].strip(),
                        "back": fields[1].strip(),
                    }
                )
                continue
            if "\t" in line:
                front, back = line.split("\t", 1)
            elif "," in line:
                front, back = line.split(",", 1)
            else:
                malformed.append(line_no)
                continue
            cards.append(
                {"line": line_no, "front": front.strip(), "back": back.strip()}
            )
    return cards, malformed

def audit_cards(cards, max_front_chars, max_back_chars):
    """Run every check over a parsed card list. Returns a dict of lists."""
    checks = {name: [] for name in CHECK_NAMES}

    fronts = [card["front"] for card in cards if card["front"]]
    counts = Counter(fronts)
    for front in sorted(counts):
        if counts[front] >= 2:
            checks["duplicate_fronts"].append(
                {"front": front, "count": counts[front]}
            )

    by_normalized = defaultdict(list)
    for front in fronts:
        by_normalized[normalize_front(front)].append(front)
    for normalized in sorted(by_normalized):
        distinct = sorted(set(by_normalized[normalized]))
        if len(distinct) >= 2:
            checks["near_duplicate_fronts"].append(
                {"normalized": normalized, "fronts": distinct}
            )

    for card in cards:
        front = card["front"]
        back = card["back"]
        if front and not back:
            checks["empty_backs"].append(card)
        if back and not front:
            checks["empty_fronts"].append(card)
        if len(front) > max_front_chars:
            checks["long_fronts"].append(card)
        if front and back and front.lower() == back.lower():
            checks["back_repeats_front"].append(card)
        if len(back) > max_back_chars:
            checks["long_backs"].append(card)

    return checks


def audit_deck(path, max_front_chars, max_back_chars):
    """Parse and audit one deck file. Returns a result dict."""
    cards, malformed = parse_deck(path)
    checks = audit_cards(cards, max_front_chars, max_back_chars)
    return {
        "path": path,
        "name": os.path.basename(path),
        "cards": cards,
        "card_count": len(cards),
        "malformed": malformed,
        "checks": checks,
        "counts": {name: len(checks[name]) for name in CHECK_NAMES},
    }


def example_lines(name, items):
    """Render the offending items for one check, truncated sensibly."""
    lines = []
    for item in items[:MAX_EXAMPLES]:
        if name == "duplicate_fronts":
            lines.append("  - '%s' x%d" % (shorten(item["front"]), item["count"]))
        elif name == "near_duplicate_fronts":
            shown = ", ".join("'%s'" % shorten(front) for front in item["fronts"])
            lines.append("  - %s" % shown)
        elif name == "empty_fronts":
            lines.append(
                "  - line %d, back: '%s'" % (item["line"], shorten(item["back"]))
            )
        elif name == "long_fronts":
            lines.append(
                "  - line %d (%d chars): '%s'"
                % (item["line"], len(item["front"]), shorten(item["front"]))
            )
        elif name == "long_backs":
            lines.append(
                "  - line %d, front '%s' (%d chars)"
                % (item["line"], shorten(item["front"]), len(item["back"]))
            )
        else:
            lines.append(
                "  - line %d: '%s'" % (item["line"], shorten(item["front"]))
            )
    if len(items) > MAX_EXAMPLES:
        lines.append("  - ... and %d more" % (len(items) - MAX_EXAMPLES))
    return lines


def render_report(results, max_front_chars, max_back_chars):
    """Render the full report text for a list of deck results."""
    out = []
    out.append("FlashCardAudit report")
    out.append(
        "This tool checks structure only. It does not judge whether "
        "cards are correct, well written, or worth studying."
    )
    out.append(
        "Limits: long front over %d chars, long back over %d chars."
        % (max_front_chars, max_back_chars)
    )
    out.append("")

    for result in results:
        out.append("Deck: %s" % result["name"])
        out.append("Cards: %d" % result["card_count"])
        if result["malformed"]:
            numbers = ", ".join(str(n) for n in result["malformed"])
            out.append(
                "Malformed lines: %d (lines: %s)"
                % (len(result["malformed"]), numbers)
            )
        else:
            out.append("Malformed lines: 0")
        for name in CHECK_NAMES:
            items = result["checks"][name]
            out.append("%s: %d" % (CHECK_LABELS[name], len(items)))
            out.extend(example_lines(name, items))
        out.append("")

    total_cards = sum(r["card_count"] for r in results)
    total_malformed = sum(len(r["malformed"]) for r in results)
    out.append("Totals")
    out.append("Decks audited: %d" % len(results))
    out.append("Total cards: %d" % total_cards)
    out.append("Total malformed lines: %d" % total_malformed)
    for name in CHECK_NAMES:
        total = sum(r["counts"][name] for r in results)
        out.append("Total %s: %d" % (CHECK_LABELS[name].lower(), total))
    return "\n".join(out) + "\n"


def collect_deck_paths(path):
    """Return the list of deck files to audit for a file or folder path."""
    if os.path.isdir(path):
        names = sorted(os.listdir(path))
        paths = []
        for name in names:
            full = os.path.join(path, name)
            if os.path.isfile(full) and name.lower().endswith((".txt", ".tsv", ".csv")):
                paths.append(full)
        return paths
    return [path]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Audit flashcard deck files for structural defects."
    )
    parser.add_argument("path", help="a deck file, or a folder of deck files")
    parser.add_argument(
        "--max-front-chars",
        type=int,
        default=DEFAULT_MAX_FRONT_CHARS,
        help="flag fronts longer than this many characters (default 120)",
    )
    parser.add_argument(
        "--max-back-chars",
        type=int,
        default=DEFAULT_MAX_BACK_CHARS,
        help="flag backs longer than this many characters (default 400)",
    )
    args = parser.parse_args(argv)

    if not os.path.exists(args.path):
        print("error: no such file or folder: %s" % args.path, file=sys.stderr)
        return 1

    paths = collect_deck_paths(args.path)
    if not paths:
        print(
            "error: no deck files (.txt, .tsv, .csv) found in: %s" % args.path,
            file=sys.stderr,
        )
        return 1

    results = []
    for path in paths:
        try:
            results.append(
                audit_deck(path, args.max_front_chars, args.max_back_chars)
            )
        except OSError as exc:
            print("error: cannot read %s: %s" % (path, exc), file=sys.stderr)
            return 1

    sys.stdout.write(
        render_report(results, args.max_front_chars, args.max_back_chars)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
