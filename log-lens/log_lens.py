#!/usr/bin/env python3
"""LogLens: log file in, plain summary out. Stdlib only."""
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

LEVEL_PATTERNS = [
    ("ERROR", re.compile(r"\bERROR\b", re.I)),
    ("WARN", re.compile(r"\b(?:WARN|WARNING)\b", re.I)),
    ("INFO", re.compile(r"\bINFO\b", re.I)),
    ("DEBUG", re.compile(r"\bDEBUG\b", re.I)),
    ("TRACE", re.compile(r"\bTRACE\b", re.I)),
    ("CRITICAL", re.compile(r"\b(?:CRITICAL|FATAL)\b", re.I)),
]
LEVEL_ORDER = ["ERROR", "WARN", "INFO", "DEBUG", "TRACE", "CRITICAL"]
ERROR_RE = re.compile(r"\b(?:ERROR|CRITICAL|FATAL)\b", re.I)

ISO_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
)
SYSLOG_RE = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\b"
)
EPOCH_START_RE = re.compile(r"^\s*(\d{13}|\d{10})(?:\.\d+)?\b")
MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def _to_naive_utc(dt):
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def parse_timestamp(line):
    """Return (datetime, raw_text) for the first timestamp in a line, or None."""
    # Epoch at line start first, so a bare number is not missed.
    m = EPOCH_START_RE.match(line)
    if m:
        raw = m.group(1)
        try:
            value = int(raw)
            if len(raw) == 13:
                dt = datetime.fromtimestamp(value / 1000.0, tz=timezone.utc).replace(tzinfo=None)
            else:
                dt = datetime.fromtimestamp(value, tz=timezone.utc).replace(tzinfo=None)
            return dt, raw
        except (ValueError, OverflowError, OSError):
            pass
    m = ISO_RE.search(line)
    if m:
        raw = m.group(0)
        text = raw.replace("Z", "+00:00")
        # Normalize a +0000 style offset to +00:00 for fromisoformat.
        m_off = re.search(r"([+-]\d{2})(\d{2})$", text)
        if m_off:
            text = text[: m_off.start()] + m_off.group(1) + ":" + m_off.group(2)
        try:
            dt = datetime.fromisoformat(text)
            return _to_naive_utc(dt), raw
        except ValueError:
            pass
    m = SYSLOG_RE.search(line)
    if m:
        raw = m.group(0)
        try:
            parts = raw.split()
            month = MONTHS[parts[0]]
            day = int(parts[1])
            hh, mm, ss = (int(x) for x in parts[2].split(":"))
            # Year is not in syslog format. Use 2001 as a neutral year so
            # spans within the same log are still correct.
            dt = datetime(2001, month, day, hh, mm, ss)
            return dt, raw
        except (ValueError, KeyError):
            pass
    return None


def _normalize_json_value(value):
    if isinstance(value, dict):
        return {
            k: _normalize_json_value(v)
            for k, v in sorted(value.items())
            if k.lower() not in ("ts", "timestamp", "time", "datetime")
        }
    if isinstance(value, list):
        return [_normalize_json_value(v) for v in value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "<N>"
    if isinstance(value, str):
        v = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "<IP>", value)
        v = re.sub(r"0[xX][0-9a-fA-F]+", "<HEX>", v)
        v = re.sub(r"\b\d+(?:\.\d+)?\b", "<N>", v)
        return v
    return value


def normalize(line):
    s = line.strip()
    # JSON lines: stripping quoted contents would empty every key and value,
    # so normalize the parsed structure instead. String values stay readable,
    # numbers become <N>, and timestamp fields are dropped.
    if s.startswith("{"):
        try:
            parsed_json = json.loads(s)
        except Exception:
            parsed_json = None
        if isinstance(parsed_json, dict):
            return json.dumps(_normalize_json_value(parsed_json), sort_keys=True)
    # Remove timestamps so the same message at different times groups together.
    s = ISO_RE.sub(" ", s)
    s = SYSLOG_RE.sub(" ", s)
    s = re.sub(r"^\s*\d{10,13}(?:\.\d+)?\b", " ", s)
    # Quoted strings: drop contents.
    s = re.sub(r'"[^"]*"', '""', s)
    s = re.sub(r"'[^']*'", "''", s)
    # IPs, with or without a port.
    s = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "<IP>", s)
    # host:port and port N forms.
    s = re.sub(r"(?i)\bport\s*[:=]?\s*\d+\b", "port <PORT>", s)
    s = re.sub(r":\d{2,5}\b", ":<PORT>", s)
    # Hex strings.
    s = re.sub(r"0[xX][0-9a-fA-F]+", "<HEX>", s)
    s = re.sub(r"\b[0-9a-fA-F]{8,}\b", "<HEX>", s)
    # Remaining numbers.
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "<N>", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_failure(line):
    if ERROR_RE.search(line):
        return True
    if "Exception" in line or "Traceback" in line:
        return True
    return False


def truncate(text, limit=200):
    text = text.rstrip("\n").rstrip("\r")
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def summarize(lines, source_name):
    total = len(lines)
    blank = sum(1 for ln in lines if ln.strip() == "")
    out = []
    out.append(f"LogLens summary for: {source_name}")
    out.append(f"Total lines: {total}")
    out.append(f"Blank lines: {blank}")
    out.append(f"Non-blank lines: {total - blank}")
    if total == 0:
        out.append("")
        out.append("File is empty. Nothing to summarize.")
        return "\n".join(out)

    first_ts = None
    last_ts = None
    first_raw = None
    last_raw = None
    level_counts = Counter()
    failures = []
    error_lines = []

    for line in lines:
        try:
            parsed = parse_timestamp(line)
        except Exception:
            parsed = None
        if parsed is not None:
            dt, raw = parsed
            if first_ts is None:
                first_ts, first_raw = dt, raw
            last_ts, last_raw = dt, raw
        for name, pat in LEVEL_PATTERNS:
            if pat.search(line):
                level_counts[name] += 1
        if is_failure(line):
            failures.append(line)
        if ERROR_RE.search(line):
            error_lines.append(line)

    out.append("")
    out.append("Time span:")
    if first_ts is None:
        out.append("  no timestamps found")
    else:
        out.append(f"  First timestamp: {first_raw}")
        out.append(f"  Last timestamp: {last_raw}")
        try:
            span = last_ts - first_ts
        except Exception:
            span = timedelta(0)
        out.append(f"  Span: {span}")

    out.append("")
    out.append("Levels:")
    if not level_counts:
        out.append("  none found")
    else:
        for name in LEVEL_ORDER:
            if name in level_counts:
                out.append(f"  {name}: {level_counts[name]}")

    candidates = error_lines if error_lines else [ln for ln in lines if ln.strip()]
    groups = Counter()
    for line in candidates:
        try:
            key = normalize(line)
        except Exception:
            key = line.strip()
        if key:
            groups[key] += 1
    out.append("")
    out.append("Top repeated error messages:")
    if not groups:
        out.append("  none found")
    else:
        for text, count in groups.most_common(5):
            out.append(f"  {count} x {truncate(text, 200)}")

    out.append("")
    out.append("Failure lines:")
    if not failures:
        out.append("  no failure lines found")
    else:
        out.append(f"  First failure: {truncate(failures[0])}")
        out.append(f"  Last failure: {truncate(failures[-1])}")
    return "\n".join(out)


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 log_lens.py <logfile>", file=sys.stderr)
        print("       python3 log_lens.py -    (read from stdin)", file=sys.stderr)
        print("LogLens: print a plain text summary of a log file: line counts, time span, counts by level (ERROR, WARN, INFO, DEBUG, TRACE, CRITICAL), top repeated error messages, and first and last failure lines.", file=sys.stderr)
        print("Input: a text log file with lines such as '2026-12-12 09:00:01 INFO service started'. ISO, space separated, syslog, and epoch timestamps are recognized.", file=sys.stderr)
        print("Example: python3 log_lens.py sample-app.log", file=sys.stderr)
        return 2
    path = argv[1]
    if path == "-":
        try:
            data = sys.stdin.buffer.read()
        except Exception as exc:
            print(f"Error: could not read stdin: {exc}", file=sys.stderr)
            return 1
        text = data.decode("utf-8", errors="replace")
        lines = text.splitlines()
        print(summarize(lines, "stdin"))
        return 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except FileNotFoundError:
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: not a file: {path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read {path}: {exc}", file=sys.stderr)
        return 1
    print(summarize(lines, path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
