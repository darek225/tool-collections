#!/usr/bin/env python3
"""CueSheet: chapter lengths, percents, and a tie-out for a podcast
chapters file.

Reads a chapters file in the format shared with PodcastChapterCheck
(batch25/podcast-chapter-check), computes each chapter's length from
the next chapter's start (and from the episode end for the last
chapter), flags chapters under a minimum length, and prints a tie-out
proving the chapter lengths sum to the episode total when an end is
given.

The parsing code below (TIMESTAMP_RE, parse_timestamp, fmt_hms,
fmt_ts, parse_chapters) is copied verbatim from
podcast_chapter_check.py, so CueSheet and PodcastChapterCheck cannot
disagree about a timestamp.

Limits: the episode end is an input, not a measurement. CueSheet
never opens audio and never guesses an end. With no --end, the last
chapter's length is reported as unknown and the tie-out says the
total cannot be verified. All arithmetic is exact integer seconds;
percents use round-half-up to one decimal place.

Usage:
    python3 cue_sheet.py CHAPTERS.txt [--end 48:30 | --end 2910]
        [--min-length SECONDS]

Exit codes: 0 clean, 1 when findings exist (unparseable, too-short,
out-of-order, duplicate, or zero or negative length), 2 on usage or
IO errors (one-line error on stderr, never a traceback).
"""

import argparse
import os
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

VERSION = "0.1.0"

TIMESTAMP_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def parse_timestamp(token):
    """Return start seconds for a timestamp token, or None if it does not
    parse. Accepted forms: M:SS, MM:SS, H:MM:SS, HH:MM:SS. In the two-part
    form the first part is minutes. Minutes and seconds parts must be
    0-59; hours may be any value the form allows (1 or 2 digits)."""
    match = TIMESTAMP_RE.match(token)
    if not match:
        return None
    first, second, third = match.groups()
    if third is None:
        minutes = int(first)
        seconds = int(second)
        if minutes > 59 or seconds > 59:
            return None
        return minutes * 60 + seconds
    hours = int(first)
    minutes = int(second)
    seconds = int(third)
    if minutes > 59 or seconds > 59:
        return None
    return hours * 3600 + minutes * 60 + seconds


def fmt_hms(seconds):
    """Format seconds as H:MM:SS."""
    total = int(round(seconds))
    if total < 0:
        return "-" + fmt_hms(-seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return "%d:%02d:%02d" % (hours, minutes, secs)


def fmt_ts(seconds):
    """Format a chapter start as M:SS, or H:MM:SS at one hour and up."""
    total = int(round(seconds))
    if total < 0:
        return "-" + fmt_ts(-seconds)
    if total >= 3600:
        return fmt_hms(total)
    return "%d:%02d" % (total // 60, total % 60)


def parse_chapters(lines):
    """Parse chapters file lines. Returns (chapters, unparseable), where
    chapters is a list of dicts with line_no, start, token, title, and
    unparseable is a list of (line_no, raw_text). Blank lines and lines
    starting with # are skipped."""
    chapters = []
    unparseable = []
    for line_no, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        token = parts[0]
        title = parts[1].strip() if len(parts) > 1 else ""
        start = parse_timestamp(token)
        if start is None:
            unparseable.append((line_no, stripped))
            continue
        chapters.append({
            "line_no": line_no,
            "start": start,
            "token": token,
            "title": title,
        })
    return chapters, unparseable


class CleanError(Exception):
    """User-facing error, reported without a traceback (exit 2)."""


def parse_end_arg(text):
    """Parse --end: a plain seconds count, or a timestamp token in the
    same format as a chapter start (M:SS or H:MM:SS)."""
    token = text.strip()
    if token.isdigit():
        return int(token)
    value = parse_timestamp(token)
    if value is None:
        raise CleanError(
            "--end expects a timestamp (M:SS or H:MM:SS) or a plain "
            "seconds count, got: %s" % text)
    return value


def percent_str(length, denominator):
    """Percent of denominator for an integer length, one decimal,
    round-half-up. Returns 'unknown' when it cannot be computed."""
    if length is None or not denominator:
        return "unknown"
    value = (Decimal(length) * Decimal(100) / Decimal(denominator))
    rounded = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return "%s%%" % format(rounded, "f")


def compute_lengths(chapters, end_seconds):
    """One length per chapter: next start minus this start, and for
    the last chapter the episode end minus its start when an end is
    given, else None (unknown). Exact integer seconds."""
    lengths = []
    for idx, chapter in enumerate(chapters):
        if idx + 1 < len(chapters):
            lengths.append(chapters[idx + 1]["start"] - chapter["start"])
        elif end_seconds is not None:
            lengths.append(end_seconds - chapter["start"])
        else:
            lengths.append(None)
    return lengths


def find_findings(chapters, unparseable, lengths, min_length):
    """Return (findings, inline_flags).

    findings is a list of message strings. inline_flags maps a chapter
    index to a list of short flag labels printed on its table row.
    A zero or negative length is a finding in its own right, printed
    as such, never hidden.
    """
    findings = []
    inline = {idx: [] for idx in range(len(chapters))}

    for line_no, raw in unparseable:
        findings.append('UNPARSEABLE line %d: "%s"' % (line_no, raw))

    for idx, (chapter, length) in enumerate(zip(chapters, lengths)):
        if length is not None and length <= 0:
            label = "ZERO OR NEGATIVE LENGTH (%ds)" % length
            inline[idx].append(label)
            findings.append(
                'chapter %d, line %d, %s "%s": %s'
                % (idx + 1, chapter["line_no"], chapter["token"],
                   chapter["title"] or "(no title)", label))
        elif length is not None and length < min_length:
            label = "TOO SHORT (%ds < %ds)" % (length, min_length)
            inline[idx].append("TOO SHORT")
            findings.append(
                'chapter %d, line %d, %s "%s": %s'
                % (idx + 1, chapter["line_no"], chapter["token"],
                   chapter["title"] or "(no title)", label))

    for idx in range(1, len(chapters)):
        prev = chapters[idx - 1]
        cur = chapters[idx]
        if cur["start"] == prev["start"]:
            inline[idx].append("DUPLICATE START")
            findings.append(
                'chapter %d, line %d, %s "%s": DUPLICATE start, same '
                'as chapter %d (line %d)'
                % (idx + 1, cur["line_no"], cur["token"],
                   cur["title"] or "(no title)", idx, prev["line_no"]))
        elif cur["start"] < prev["start"]:
            inline[idx].append("OUT OF ORDER")
            findings.append(
                'chapter %d, line %d, %s "%s": OUT OF ORDER, start %s '
                'is before the previous chapter start %s (line %d)'
                % (idx + 1, cur["line_no"], cur["token"],
                   cur["title"] or "(no title)", fmt_ts(cur["start"]),
                   fmt_ts(prev["start"]), prev["line_no"]))
    return findings, inline


def build_report(chapters_path, chapters, unparseable, end_seconds,
                 end_token, min_length, lengths, findings, inline):
    out = []
    out.append("CueSheet report")
    out.append("Chapters: %s" % chapters_path)
    if end_seconds is not None:
        out.append("Episode end: %s (%ds)" % (end_token, end_seconds))
        out.append("Percent: share of the episode total (%ds), "
                   "round-half-up to one decimal" % end_seconds)
        denominator = end_seconds
    else:
        out.append("Episode end: not given")
        known = sum(l for l in lengths if l is not None)
        out.append("Percent: share of the known span (%ds, the sum of "
                   "the known chapter lengths) because the episode "
                   "end was not given; the last chapter percent is "
                   "unknown" % known)
        denominator = known
    out.append("Chapter count: %d" % len(chapters))
    out.append("Unparseable lines: %d" % len(unparseable))
    out.append("Min length: %ds (chapters shorter than this are "
               "flagged)" % min_length)
    out.append("Findings: %d" % len(findings))
    out.append("")

    title_width = max(
        [len(c["title"] or "(no title)") for c in chapters] + [5])
    out.append("%-3s %-10s %-10s %-*s %-16s %-8s %s"
               % ("#", "Start", "Start", title_width, "Title",
                  "Length", "Percent", "Flags"))
    out.append("%-3s %-10s %-10s %-*s %-16s %-8s %s"
               % ("", "(given)", "(normal)", title_width, "",
                  "(and seconds)", "", ""))
    for idx, chapter in enumerate(chapters):
        length = lengths[idx]
        if length is None:
            length_text = "unknown"
            percent = "unknown"
        else:
            length_text = "%s (%ds)" % (fmt_ts(length), length)
            percent = percent_str(length, denominator)
        title = chapter["title"] or "(no title)"
        flags_text = ", ".join(inline[idx])
        out.append("%-3d %-10s %-10s %-*s %-16s %-8s %s"
                   % (idx + 1, chapter["token"], fmt_ts(chapter["start"]),
                      title_width, title, length_text, percent,
                      flags_text))
    out.append("")

    out.append("UNPARSEABLE: %d" % len(unparseable))
    if unparseable:
        out.append("Unparseable lines are excluded from the math; "
                   "that is stated here, they are never silently "
                   "dropped.")
        for line_no, raw in unparseable:
            out.append('- line %d: "%s"' % (line_no, raw))
    out.append("")

    out.append("FINDINGS: %d" % len(findings))
    for message in findings:
        out.append("- %s" % message)
    if not findings:
        out.append("- none")
    out.append("")

    out.append("TIE-OUT")
    known_lengths = [l for l in lengths if l is not None]
    known_sum = sum(known_lengths)
    if end_seconds is not None:
        out.append("Sum of chapter lengths: %ds (%s)"
                   % (known_sum, fmt_ts(known_sum)))
        out.append("Episode total: %ds (%s)"
                   % (end_seconds, fmt_ts(end_seconds)))
        first_start = chapters[0]["start"] if chapters else 0
        if first_start:
            out.append("Uncovered before the first chapter: %ds"
                       % first_start)
        total_accounted = known_sum + first_start
        if total_accounted == end_seconds:
            if first_start:
                out.append("Match: YES, sum of chapter lengths plus "
                           "the %ds before the first chapter equals "
                           "the episode total exactly"
                           % first_start)
            else:
                out.append("Match: YES, sum of chapter lengths equals "
                           "the episode total exactly")
        else:
            out.append("Match: NO, sum of chapter lengths (%ds) plus "
                       "the time before the first chapter (%ds) is "
                       "%ds, which differs from the episode total "
                       "(%ds) by %ds"
                       % (known_sum, first_start, total_accounted,
                          end_seconds, total_accounted - end_seconds))
    else:
        out.append("Sum of known chapter lengths: %ds (%s)"
                   % (known_sum, fmt_ts(known_sum)))
        out.append("Episode total: unknown (no --end given)")
        out.append("Match: cannot be verified, the total cannot be "
                   "verified because the episode end was not given "
                   "and the last chapter length is unknown")
    return "\n".join(out) + "\n"


class CleanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise CleanError(message)


def run(argv):
    parser = CleanArgumentParser(
        prog="cue_sheet.py",
        description="Compute podcast chapter lengths, percents, and "
                    "a tie-out from a chapters file.")
    parser.add_argument("chapters", help="chapters text file, one "
                                         "chapter per line")
    parser.add_argument("--end", default=None,
                        help="episode end: a timestamp (M:SS or "
                             "H:MM:SS) or a plain seconds count; "
                             "optional")
    parser.add_argument("--min-length", dest="min_length", default="30",
                        help="flag chapters shorter than this many "
                             "seconds (default: 30)")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.chapters):
        raise CleanError("chapters file not found: %s" % args.chapters)
    try:
        min_length = int(args.min_length)
    except (TypeError, ValueError):
        raise CleanError("--min-length expects a whole number of "
                         "seconds, got: %s" % args.min_length)
    if min_length < 0:
        raise CleanError("--min-length must be 0 or more, got: %s"
                         % args.min_length)
    end_seconds = None
    end_token = None
    if args.end is not None:
        end_seconds = parse_end_arg(args.end)
        end_token = args.end.strip()
        if end_seconds < 0:
            raise CleanError("--end must be 0 or more, got: %s"
                             % args.end)

    try:
        with open(args.chapters, "r", encoding="utf-8",
                  errors="replace") as handle:
            chapter_lines = handle.readlines()
    except OSError as exc:
        raise CleanError("chapters file could not be read: %s (%s)"
                         % (args.chapters, exc))

    chapters, unparseable = parse_chapters(chapter_lines)
    if not chapters:
        raise CleanError("no chapters found in: %s" % args.chapters)

    lengths = compute_lengths(chapters, end_seconds)
    findings, inline = find_findings(chapters, unparseable, lengths,
                                     min_length)
    report = build_report(args.chapters, chapters, unparseable,
                          end_seconds, end_token, min_length, lengths,
                          findings, inline)
    return report, 1 if findings else 0


def main(argv=None):
    try:
        report, code = run(argv)
    except CleanError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    sys.stdout.write(report)
    return code


if __name__ == "__main__":
    sys.exit(main())
