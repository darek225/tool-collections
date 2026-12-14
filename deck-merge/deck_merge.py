#!/usr/bin/env python3
"""DeckMerge: merge two flashcard decks in the audit format.

Deck A's cards come first, in A's order. Cards only in deck B are
added after them, in B's order. On a conflict (same front, different
backs) deck A's version is kept in the merged deck, and deck B's
version is listed in the report's conflicts section, never dropped
silently.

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

def dedupe(cards):
    """Split a parsed deck into first occurrences and repeats.

    Returns (unique_cards, repeats) where unique_cards keeps the
    first occurrence of each front, in deck order, and repeats is a
    list of the later cards whose front was already seen.
    """
    seen = {}
    unique = []
    repeats = []
    for card in cards:
        if card["front"] in seen:
            repeats.append(card)
        else:
            seen[card["front"]] = card
            unique.append(card)
    return unique, repeats


def merge_decks(cards_a, cards_b):
    """Merge two parsed decks. Returns a result dict.

    Matching is on the exact front string after the loader's
    stripping. Near-duplicates (case or punctuation variants) are
    not merged.
    """
    unique_a, repeats_a = dedupe(cards_a)
    unique_b, repeats_b = dedupe(cards_b)
    by_front_a = {card["front"]: card for card in unique_a}

    merged = list(unique_a)
    added = []
    duplicates = []
    conflicts = []
    for card in unique_b:
        front = card["front"]
        if front not in by_front_a:
            added.append(card)
            merged.append(card)
        elif by_front_a[front]["back"] == card["back"]:
            duplicates.append(card)
        else:
            conflicts.append(
                {
                    "front": front,
                    "back_a": by_front_a[front]["back"],
                    "back_b": card["back"],
                }
            )
    return {
        "merged": merged,
        "kept_from_a": len(unique_a),
        "added": added,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "repeats_a": repeats_a,
        "repeats_b": repeats_b,
    }


def render_merged(result):
    """Render the merged deck as canonical front<TAB>back lines."""
    lines = [
        "%s\t%s" % (card["front"], card["back"]) for card in result["merged"]
    ]
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def malformed_text(malformed):
    if malformed:
        numbers = ", ".join(str(n) for n in malformed)
        return "%d (lines: %s)" % (len(malformed), numbers)
    return "0"


def render_report(path_a, path_b, cards_a, cards_b, malformed_a,
                  malformed_b, result, out_path):
    """Render the merge report text."""
    out = []
    out.append("DeckMerge report")
    out.append("Deck A: %s" % path_a)
    out.append("Deck B: %s" % path_b)
    out.append("Deck A cards: %d" % len(cards_a))
    out.append("Deck B cards: %d" % len(cards_b))
    out.append("Deck A malformed lines: %s" % malformed_text(malformed_a))
    out.append("Deck B malformed lines: %s" % malformed_text(malformed_b))
    out.append("Merged total: %d" % len(result["merged"]))
    out.append("Kept from A: %d" % result["kept_from_a"])
    out.append("Added from B: %d" % len(result["added"]))
    out.append("Duplicates: %d" % len(result["duplicates"]))
    out.append("Conflicts: %d" % len(result["conflicts"]))
    out.append(
        "Within-deck repeats in A: %d" % len(result["repeats_a"])
    )
    out.append(
        "Within-deck repeats in B: %d" % len(result["repeats_b"])
    )
    out.append(
        "Within-deck repeats: %d"
        % (len(result["repeats_a"]) + len(result["repeats_b"]))
    )
    for card in result["repeats_a"]:
        out.append(
            "  repeat in deck A, line %d: '%s'"
            % (card["line"], card["front"])
        )
    for card in result["repeats_b"]:
        out.append(
            "  repeat in deck B, line %d: '%s'"
            % (card["line"], card["front"])
        )
    out.append("Merged deck written to: %s" % out_path)
    out.append(
        "Matching is on the exact front string after stripping. "
        "Near-duplicates (case or punctuation variants) are not merged."
    )
    out.append("")
    out.append("Conflicts list:")
    if result["conflicts"]:
        for conflict in result["conflicts"]:
            out.append("  Front: %s" % conflict["front"])
            out.append("    deck A: %s" % conflict["back_a"])
            out.append("    deck B: %s" % conflict["back_b"])
    else:
        out.append("  (none)")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Merge two flashcard decks in the audit format."
    )
    parser.add_argument("deck_a", help="the base deck file (deck A)")
    parser.add_argument("deck_b", help="the deck file to merge in (deck B)")
    parser.add_argument(
        "--out",
        default=None,
        help="where the merged deck goes (default: merged-deck.txt "
        "in the current directory)",
    )
    args = parser.parse_args(argv)

    for path in (args.deck_a, args.deck_b):
        if not os.path.exists(path):
            print("error: no such file: %s" % path, file=sys.stderr)
            return 1

    try:
        cards_a, malformed_a = parse_deck(args.deck_a)
        cards_b, malformed_b = parse_deck(args.deck_b)
    except OSError as exc:
        print("error: cannot read deck file: %s" % exc, file=sys.stderr)
        return 1

    result = merge_decks(cards_a, cards_b)

    out_path = args.out if args.out else "merged-deck.txt"
    try:
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(render_merged(result))
    except OSError as exc:
        print("error: cannot write %s: %s" % (out_path, exc), file=sys.stderr)
        return 1

    sys.stdout.write(
        render_report(
            args.deck_a,
            args.deck_b,
            cards_a,
            cards_b,
            malformed_a,
            malformed_b,
            result,
            out_path,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
