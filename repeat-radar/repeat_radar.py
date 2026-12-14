#!/usr/bin/env python3
"""RepeatRadar: repeated words and phrases ranked by density per chapter.

Usage:
    python3 repeat_radar.py <input> [--top N] [--no-stopwords]
                            [--ignore FILE] [--output FILE]

The input is one manuscript file, or a chapter folder (all regular
files in the folder, sorted by name, read as chapters in order;
chapter name is the filename).

For each chapter, content words and two-word phrases (bigrams) are
ranked by repetition density: count x 1000 / chapter words. A crutch
word in a short chapter stands out here even when its book-wide raw
count is small. A book-wide section ranks aggregate counts the
WordHoard way (count descending, ties alphabetical) with each entry's
rate per 1,000 words against total words.

Stdlib only. See README.md for the density rule, the bigram rule,
and the honest split with WordHoard (batch39).
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path


# --- Counting functions copied verbatim from WordHoard ---

def strip_frontmatter(text):
    """Remove YAML frontmatter (--- ... ---) when it starts the file."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return text
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return "\n".join(lines[i + 1:])
    # No closing marker: treat the whole file as body, not frontmatter.
    return text


def strip_fenced_code_blocks(text):
    """Remove fenced code blocks (``` ... ```) entirely, line based."""
    kept = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(line)
    return "\n".join(kept)


def strip_markdown(text):
    """Apply the ChapterMeter Markdown stripping rules, in order."""
    text = strip_fenced_code_blocks(text)
    # Image syntax goes first so its alt text never survives as a link.
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    # Link syntax keeps only the visible text.
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # HTML tags.
    text = re.sub(r"<[^>]+>", " ", text)
    # Leading heading markers.
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]*", "", text)
    # Emphasis and inline code markers.
    text = text.replace("*", "").replace("_", "").replace("`", "")
    return text


def count_words(text):
    """A word is a whitespace-separated token with at least one alphanumeric."""
    return sum(1 for tok in text.split() if any(ch.isalnum() for ch in tok))


def count_body_words(body_text):
    """Word count of body text (frontmatter already removed)."""
    return count_words(strip_markdown(body_text))


# --- Built-in stopword list, copied verbatim from WordHoard ---

STOPWORDS = (
    "a", "about", "above", "after", "again", "against", "all", "am",
    "an", "and", "any", "are", "as", "at", "be", "because", "been",
    "before", "being", "below", "between", "both", "but", "by", "can",
    "could", "did", "do", "does", "doing", "down", "during", "each",
    "few", "for", "from", "further", "had", "has", "have", "having",
    "he", "her", "here", "hers", "herself", "him", "himself", "his",
    "how", "i", "if", "in", "into", "is", "it", "its", "itself",
    "just", "let", "me", "more", "most", "my", "no", "nor", "not",
    "now", "of", "off", "on", "once", "only", "or", "other", "our",
    "out", "over", "own", "same", "she", "should", "so", "some",
    "such", "than", "that", "the", "their", "theirs", "them",
    "themselves", "then", "there", "these", "they", "this", "those",
    "through", "to", "too", "under", "until", "up", "very", "was",
    "we", "were", "what", "when", "where", "which", "while", "who",
    "whom", "why", "will", "with", "would", "you", "your", "yours",
    "yourself",
)


def extract_tokens(text):
    """Frequency tokens for one source text.

    Uses the copied counter's tokenization rule: frontmatter is
    removed, Markdown is stripped with strip_markdown, the result is
    split on whitespace, and a token counts only if it contains at
    least one alphanumeric character. Every token is lowercased.
    The number of tokens returned equals
    count_body_words(strip_frontmatter(text)).
    """
    cleaned = strip_markdown(strip_frontmatter(text))
    return [tok.lower() for tok in cleaned.split()
            if any(ch.isalnum() for ch in tok)]


def read_text(path):
    """Read a file as UTF-8, or return None after printing an error."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print("error: cannot decode as UTF-8: %s" % path, file=sys.stderr)
        return None
    except OSError as exc:
        print("error: cannot read file: %s (%s)"
              % (path, exc.strerror or exc), file=sys.stderr)
        return None


def density(count, words):
    """Repetitions per 1,000 words. Caller guarantees words > 0."""
    return count * 1000.0 / words


def rank_by_density(counts, words, top):
    """Rank (label, count) pairs by density desc, count desc, label asc."""
    rows = sorted(
        counts.items(),
        key=lambda item: (-density(item[1], words), -item[1], item[0]))
    return rows[:top]


def rank_by_count(counts, top):
    """Rank (label, count) pairs by count desc, ties alphabetically."""
    rows = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return rows[:top]


def bigram_counts(tokens, excluded):
    """Count consecutive pairs in the raw token stream.

    A pair counts only when both tokens are content words (neither
    token is in the exclusion set).
    """
    counts = Counter()
    for first, second in zip(tokens, tokens[1:]):
        if first not in excluded and second not in excluded:
            counts[first + " " + second] += 1
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="repeat_radar.py",
        description="Print a per-chapter repetition density report "
        "for a manuscript file or a chapter folder.")
    parser.add_argument("input",
                        help="a manuscript text file, or a folder of "
                        "chapter files (read in filename order)")
    parser.add_argument("--top", type=int, default=10,
                        help="how many entries to list in each ranked "
                        "list (default 10)")
    parser.add_argument("--no-stopwords", action="store_true",
                        help="do not exclude the built-in stopword list")
    parser.add_argument("--ignore", default=None,
                        help="file of extra words to exclude, one word "
                        "per line, case-insensitive")
    parser.add_argument("--output", default=None,
                        help="write the report to this file instead of "
                        "stdout")
    args = parser.parse_args(argv)

    if args.top <= 0:
        print("error: --top must be a positive integer", file=sys.stderr)
        return 2

    in_path = Path(args.input)
    if not in_path.exists():
        print("error: input not found: %s" % args.input, file=sys.stderr)
        return 2

    if in_path.is_dir():
        try:
            entries = sorted(
                (p for p in in_path.iterdir() if p.is_file()),
                key=lambda p: p.name)
        except OSError as exc:
            print("error: cannot list folder: %s (%s)"
                  % (args.input, exc.strerror or exc), file=sys.stderr)
            return 2
        if not entries:
            print("error: no files in folder: %s" % args.input,
                  file=sys.stderr)
            return 2
        sources = entries
    elif in_path.is_file():
        sources = [in_path]
    else:
        print("error: input is not a file or folder: %s" % args.input,
              file=sys.stderr)
        return 2

    ignore_words = set()
    if args.ignore:
        ignore_path = Path(args.ignore)
        if not ignore_path.is_file():
            print("error: ignore file not found: %s" % args.ignore,
                  file=sys.stderr)
            return 2
        ignore_text = read_text(ignore_path)
        if ignore_text is None:
            return 2
        for line in ignore_text.splitlines():
            word = line.strip().lower()
            if word:
                ignore_words.add(word)

    texts = []
    for path in sources:
        text = read_text(path)
        if text is None:
            return 2
        texts.append(text)

    excluded = set()
    if not args.no_stopwords:
        excluded |= set(STOPWORDS)
    excluded |= ignore_words

    # Per-chapter token streams. A chapter's word count is the copied
    # counter total, which equals len(tokens) by construction.
    chapters = []
    total_words = 0
    book_counts = Counter()
    for path, text in zip(sources, texts):
        tokens = extract_tokens(text)
        words = len(tokens)
        total_words += words
        book_counts.update(tokens)
        content = Counter(tok for tok in tokens if tok not in excluded)
        chapters.append({
            "name": path.name,
            "words": words,
            "content": content,
            "bigrams": bigram_counts(tokens, excluded),
        })

    excluded_distinct = sum(1 for word in book_counts if word in excluded)

    book_words = Counter()
    book_bigrams = Counter()
    for chapter in chapters:
        book_words.update(chapter["content"])
        book_bigrams.update(chapter["bigrams"])

    # Densest repetition: per-chapter word entries only. Density ties
    # break by higher count, then word, then chapter name.
    densest = None
    for chapter in chapters:
        if chapter["words"] == 0:
            continue
        for word, n in chapter["content"].items():
            candidate = (density(n, chapter["words"]), n, word,
                         chapter["name"], chapter["words"])
            if densest is None:
                densest = candidate
                continue
            key_new = (-candidate[0], -candidate[1], candidate[2],
                       candidate[3])
            key_old = (-densest[0], -densest[1], densest[2], densest[3])
            if key_new < key_old:
                densest = candidate

    lines = []
    lines.append("RepeatRadar report")
    lines.append("Input: %s" % args.input)
    if in_path.is_dir():
        lines.append("Files: %d (%s)"
                     % (len(sources),
                        ", ".join(p.name for p in sources)))
    else:
        lines.append("Files: 1 (%s)" % sources[0].name)
    lines.append("Total words: %d" % total_words)
    if args.no_stopwords and not ignore_words:
        lines.append("Stopwords: not excluded")
    elif args.no_stopwords:
        lines.append(
            "Stopwords: built-in list not excluded; ignore file "
            "excluded %d distinct words" % excluded_distinct)
    else:
        lines.append(
            "Stopwords: excluded (%d distinct words excluded by the "
            "exclusion list)" % excluded_distinct)
    if ignore_words:
        lines.append("Ignore file: %s (%d words)"
                     % (args.ignore, len(ignore_words)))
    lines.append(
        "Density: repetitions per 1,000 words (count x 1000 / chapter "
        "words); book-wide rates use total words as the denominator")
    lines.append(
        "Bigrams: consecutive pairs in the raw token stream (before "
        "exclusion), counted only when both tokens are content words; "
        "bigram density uses the same chapter words denominator")
    lines.append(
        "Ties: per-chapter lists break density ties by higher count, "
        "then alphabetically; book-wide lists break count ties "
        "alphabetically; the densest repetition line breaks density "
        "ties by higher count, then word, then chapter name")
    if densest is None:
        lines.append("Densest repetition: none")
    else:
        rate, n, word, chapter_name, chapter_words = densest
        lines.append(
            "Densest repetition: %s in %s at %.2f per 1,000 words "
            "(%d times in %d words)"
            % (word, chapter_name, rate, n, chapter_words))

    for chapter in chapters:
        lines.append("")
        lines.append("Chapter: %s (%d words)"
                     % (chapter["name"], chapter["words"]))
        if chapter["words"] == 0:
            lines.append("Top words: none (chapter has 0 words)")
            lines.append("Top bigrams: none (chapter has 0 words)")
            continue
        lines.append("Top words:")
        word_rows = rank_by_density(chapter["content"], chapter["words"],
                                    args.top)
        if not word_rows:
            lines.append("(none)")
        for rank, (word, n) in enumerate(word_rows, start=1):
            lines.append("%d. %s: %d (%.2f per 1,000 words)"
                         % (rank, word, n,
                            density(n, chapter["words"])))
        lines.append("Top bigrams:")
        bigram_rows = rank_by_density(chapter["bigrams"],
                                      chapter["words"], args.top)
        if not bigram_rows:
            lines.append("(none)")
        for rank, (label, n) in enumerate(bigram_rows, start=1):
            lines.append("%d. %s: %d (%.2f per 1,000 words)"
                         % (rank, label, n,
                            density(n, chapter["words"])))

    lines.append("")
    lines.append("Book-wide (%d words)" % total_words)
    lines.append("Top words:")
    if total_words == 0:
        lines.append("(none)")
    else:
        book_word_rows = rank_by_count(book_words, args.top)
        if not book_word_rows:
            lines.append("(none)")
        for rank, (word, n) in enumerate(book_word_rows, start=1):
            lines.append("%d. %s: %d (%.2f per 1,000 words)"
                         % (rank, word, n, density(n, total_words)))
    lines.append("Top bigrams:")
    if total_words == 0:
        lines.append("(none)")
    else:
        book_bigram_rows = rank_by_count(book_bigrams, args.top)
        if not book_bigram_rows:
            lines.append("(none)")
        for rank, (label, n) in enumerate(book_bigram_rows, start=1):
            lines.append("%d. %s: %d (%.2f per 1,000 words)"
                         % (rank, label, n, density(n, total_words)))

    report = "\n".join(lines) + "\n"
    if args.output:
        try:
            Path(args.output).write_text(report, encoding="utf-8")
        except OSError as exc:
            print("error: cannot write output file: %s (%s)"
                  % (args.output, exc.strerror or exc), file=sys.stderr)
            return 2
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
