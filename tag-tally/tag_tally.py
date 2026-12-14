#!/usr/bin/env python3
"""TagTally: count dialogue tags per character in a manuscript.

Reads a single text/markdown file, or a folder of chapter files
(.md/.txt), and reports, for every extracted name that appears at
least --min times, how many dialogue tags that name has, which
verbs those tags use, and the per-chapter tag counts. A final
UNTAGGED section reports, per chapter and in total, how many
dialogue lines carry no counted tag.

Name extraction is copied from CastList (batch36): a candidate is
a word of length >= 3 whose first letter is an uppercase letter
(pattern: letters, optionally with an internal apostrophe).
Places and capitalized common words can appear, and
sentence-initial words are counted like any other capitalized
word.

Dialogue tag rule (heuristic): Work line by line, same line only.
A tag is counted when a closing quote character (straight " or
curly \u201d) is followed, after only whitespace and closing
punctuation such as ,;: , by either (a) NAME + VERB or (b)
VERB + NAME, where NAME is an extracted name and VERB is in the
verb list. The tag phrase must begin within at most 12 characters
after the closing quote before the tag phrase begins. Each
closing quote can produce at most one tag count. A name mentioned
in narration (no qualifying closing-quote tag pattern) is never
counted. This rule is a heuristic, not a reliable parse of the
prose.

Default verb list: said, asked, replied, whispered, shouted,
murmured, answered, cried. The list can be extended with
--verbs-file.

Standard library only.
"""

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

DEFAULT_VERBS = ["said", "asked", "replied", "whispered", "shouted",
                 "murmured", "answered", "cried"]

WINDOW = 12

GAP_CHARS = " \t,;:"

TAG_RULE = (
    "Dialogue tag rule (heuristic): Work line by line, same line "
    "only. A tag is counted when a closing quote character "
    "(straight \" or curly \u201d) is followed, after only "
    "whitespace and closing punctuation such as ,;: , by either "
    "(a) NAME + VERB or (b) VERB + NAME, where NAME is an extracted "
    "name and VERB is in the verb list. The tag phrase must begin "
    "within at most 12 characters after the closing quote before "
    "the tag phrase begins. Each closing quote can produce at "
    "most one tag count. A name mentioned in narration (no "
    "qualifying closing-quote tag pattern) is never counted. "
    "This rule is a heuristic, not a reliable parse of the prose."
)


def collect_files(path):
    """Return the list of manuscript files for a file or folder input."""
    p = Path(path)
    if p.is_file():
        return [p]
    if p.is_dir():
        files = [f for f in p.iterdir()
                 if f.is_file() and f.suffix.lower() in (".md", ".txt")]
        # Natural-ish sort: numeric prefix first when present.
        def sort_key(f):
            m = re.match(r"(\d+)", f.name)
            return (int(m.group(1)) if m else 10 ** 9, f.name.lower())
        return sorted(files, key=sort_key)
    return []


def scan(files):
    """Scan files. Returns {form: [(chapter_name, line_number), ...]}."""
    occurrences = defaultdict(list)
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in WORD_RE.finditer(line):
                word = match.group(0)
                if len(word) >= 3 and word[0].isupper():
                    occurrences[word].append((f.name, lineno))
    return occurrences


def chapter_counts(occ_list):
    """Per-chapter counts for one name, in first-seen chapter order."""
    counts = {}
    order = []
    for chapter, _lineno in occ_list:
        if chapter not in counts:
            counts[chapter] = 0
            order.append(chapter)
        counts[chapter] += 1
    return [(chapter, counts[chapter]) for chapter in order]


def closing_quote_positions(line):
    """Positions of closing quote characters on one line.

    A curly right double quote is always a closing quote. Straight
    double quotes are paired in order on the line, so the second,
    fourth, and so on are the closing quotes.
    """
    positions = []
    straight = [i for i, ch in enumerate(line) if ch == '"']
    positions.extend(straight[i] for i in range(1, len(straight), 2))
    positions.extend(i for i, ch in enumerate(line) if ch == "\u201d")
    return sorted(positions)


def find_tags_on_line(line, names, verbs):
    """Counted tags on one line, as a list of (name, verb) pairs."""
    tags = []
    verb_set = set(verbs)
    for pos in closing_quote_positions(line):
        start = pos + 1
        end = start
        while end < len(line) and line[end] in GAP_CHARS:
            end += 1
        if end - start > WINDOW:
            continue
        rest = line[end:]
        match = re.match(r"([A-Za-z]+(?:'[A-Za-z]+)?)\s+([A-Za-z]+)\b",
                         rest)
        if (match and match.group(1) in names
                and match.group(2).lower() in verb_set):
            tags.append((match.group(1), match.group(2).lower()))
            continue
        match = re.match(r"([A-Za-z]+)\s+([A-Za-z]+(?:'[A-Za-z]+)?)\b",
                         rest)
        if (match and match.group(1).lower() in verb_set
                and match.group(2) in names):
            tags.append((match.group(2), match.group(1).lower()))
    return tags


def has_paired_quote(line):
    """True when the line holds at least one paired quote segment."""
    if re.search(r'"[^"\n]+"', line):
        return True
    return bool(re.search(r"\u201c[^\u201d\n]+\u201d", line))


def is_untagged_line(line, tags):
    """True when a line has a paired quote segment and no tag."""
    return has_paired_quote(line) and not tags


def analyze(files, occurrences, verbs):
    """Count tags and untagged dialogue lines.

    Returns (tag_events, untagged_counts) where tag_events maps a
    name to a list of (chapter_name, line_number, verb) and
    untagged_counts maps each chapter name to its untagged line
    count, in file order.
    """
    names = set(occurrences)
    tag_events = defaultdict(list)
    untagged_counts = {}
    for f in files:
        untagged_counts[f.name] = 0
        text = f.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            tags = find_tags_on_line(line, names, verbs)
            for name, verb in tags:
                tag_events[name].append((f.name, lineno, verb))
            if is_untagged_line(line, tags):
                untagged_counts[f.name] += 1
    return tag_events, untagged_counts


def tag_chapter_counts(events):
    """Per-chapter tag counts for one name, in first-seen order."""
    return chapter_counts([(chapter, lineno)
                           for chapter, lineno, _verb in events])


def sorted_tag_names(occurrences, tag_events, names):
    """Sort by tag count desc, mentions desc, then name ascending."""
    return sorted(
        names,
        key=lambda name: (-len(tag_events.get(name, [])),
                          -len(occurrences[name]), name))


def load_verbs_file(path):
    """Extra verbs from a file, or None when the file is unusable.

    Format: one verb per line, or comma-separated, or a mix of
    both. Verbs are lowercased and duplicates are dropped.
    """
    p = Path(path)
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    verbs = []
    for token in re.split(r"[,\s]+", text):
        verb = token.strip().lower()
        if verb and verb not in verbs:
            verbs.append(verb)
    return verbs or None


def build_report(input_label, minimum, occurrences, files, verbs,
                 tag_events, untagged_counts):
    out = []
    out.append("TagTally report")
    out.append(f"Input: {input_label}")
    out.append(f"Minimum mentions for the tag list: {minimum}")
    out.append(f"Files scanned: {len(files)}")
    out.append(f"Distinct names found: {len(occurrences)}")
    out.append("Extraction is heuristic: candidates are capitalized "
               "words (length 3 or more, first letter uppercase). "
               "Places and capitalized common words can appear. "
               "The sheet is a reference to prune, never a verdict.")
    out.append(TAG_RULE)
    out.append(f"Window: at most {WINDOW} characters after the "
               "closing quote before the tag phrase begins.")
    out.append("Verb list used: " + ", ".join(verbs))
    out.append("Sort: tag count descending, then total mentions "
               "descending, then name ascending.")
    out.append("")

    names = sorted_tag_names(
        occurrences, tag_events,
        [name for name, occ in occurrences.items()
         if len(occ) >= minimum])
    out.append(f"TAGS (mentions >= {minimum})")
    out.append(f"Names in tag list: {len(names)}")
    if not names:
        out.append("No names meet the minimum.")
    for idx, name in enumerate(names, start=1):
        events = tag_events.get(name, [])
        out.append(f"{idx}. {name}: {len(events)} tag(s), "
                   f"{len(occurrences[name])} mention(s)")
        if events:
            verb_counts = Counter(verb for _c, _l, verb in events)
            verbs_text = "; ".join(
                f"{verb}: {verb_counts[verb]}"
                for verb in sorted(verb_counts))
            chapters_text = "; ".join(
                f"{chapter}: {count}"
                for chapter, count in tag_chapter_counts(events))
        else:
            verbs_text = "none"
            chapters_text = "none"
        out.append(f"   verbs: {verbs_text}")
        out.append(f"   chapters: {chapters_text}")
    out.append("")

    out.append("UNTAGGED DIALOGUE LINES")
    total_untagged = 0
    for f in files:
        count = untagged_counts.get(f.name, 0)
        total_untagged += count
        out.append(f"{f.name}: {count}")
    out.append(f"Total untagged dialogue lines: {total_untagged}")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count dialogue tags per character in a "
                    "manuscript.")
    parser.add_argument("input",
                        help="a manuscript file, or a folder of chapter "
                             "files (.md/.txt)")
    parser.add_argument("--min", type=int, default=3, dest="minimum",
                        help="minimum mentions for a name to appear in "
                             "the tag list (default: 3)")
    parser.add_argument("--verbs-file", dest="verbs_file", default=None,
                        help="file of extra speech verbs to add to the "
                             "default verb list (one verb per line or "
                             "comma-separated)")
    args = parser.parse_args(argv)

    if args.minimum < 1:
        parser.error("--min must be at least 1")

    verbs = list(DEFAULT_VERBS)
    if args.verbs_file is not None:
        extra = load_verbs_file(args.verbs_file)
        if extra is None:
            print(f"error: no verbs found in verbs file: "
                  f"{args.verbs_file}", file=sys.stderr)
            return 1
        for verb in extra:
            if verb not in verbs:
                verbs.append(verb)

    files = collect_files(args.input)
    if not files:
        print(f"error: no manuscript files found at: {args.input}",
              file=sys.stderr)
        return 1

    occurrences = scan(files)
    tag_events, untagged_counts = analyze(files, occurrences, verbs)
    sys.stdout.write(build_report(args.input, args.minimum,
                                  occurrences, files, verbs,
                                  tag_events, untagged_counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
