#!/usr/bin/env python3
"""TabTally: print a pile report about open tabs from an exported file.

Fully offline. TabTally never fetches any URL and opens no browser.
It only reads the one file it is given.

Usage:
    python3 tab_tally.py <export-file>
    python3 tab_tally.py --paste        (read a pasted URL list from stdin)
    some-command | python3 tab_tally.py --paste

Paste mode: plain text lines are read from standard input until EOF and
parsed with the same plain text rules as a .txt export (one URL per
line, optional title before the URL separated by a tab or " | ").
No export file is needed. Pasted lists carry no dates, so the report
notes that and skips the oldest section.

Supported input formats (detected by extension first, then by content):
  1. Plain text: one URL per line. A line may carry a title before the
     URL, separated by a tab or by " | "; the URL token is taken.
     Blank lines and lines with no URL are counted as skipped.
  2. JSON:
     a. A top-level array of URL strings, or of objects with any of the
        keys url / URL / href, plus optional title and a timestamp key
        (lastAccessed, last_accessed, addDate, dateAdded, timestamp).
     b. Firefox sessionstore shape: an object with windows[], each with
        tabs[], each with entries[] holding url fields. The last entry
        per tab is used.
  3. Bookmarks-style HTML (Netscape export): <A HREF="..."> anchors,
     parsed with html.parser. The ADD_DATE attribute is the timestamp
     when present.

Timestamps: epoch seconds, epoch milliseconds (detected by magnitude),
and ISO 8601 strings are accepted. If no entry carries a usable date,
the report says so plainly and skips the oldest section.
"""

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlparse, urlunsplit

TIMESTAMP_KEYS = ("lastAccessed", "last_accessed", "addDate", "dateAdded", "timestamp")
URL_KEYS = ("url", "URL", "href")
DEFAULT_PORTS = {"http": 80, "https": 443}


class CleanError(Exception):
    """An error that is reported as one line, with no traceback."""


class Entry:
    def __init__(self, url, title=None, when=None):
        self.url = url
        self.title = title
        self.when = when  # aware datetime in UTC, or None


def parse_timestamp(value):
    """Return an aware UTC datetime, or None if the value is unusable."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return _epoch_to_datetime(float(value))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        # Numeric strings are treated as epoch values.
        try:
            return _epoch_to_datetime(float(text))
        except ValueError:
            pass
        # ISO 8601.
        iso = text
        if iso.endswith(("Z", "z")):
            iso = iso[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _epoch_to_datetime(number):
    # Magnitude detection: values at or above 1e12 are milliseconds.
    if abs(number) >= 1e12:
        number = number / 1000.0
    try:
        return datetime.fromtimestamp(number, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def pick_timestamp(mapping):
    for key in TIMESTAMP_KEYS:
        if key in mapping:
            when = parse_timestamp(mapping.get(key))
            if when is not None:
                return when
    return None


def is_url_token(token):
    token = token.strip()
    if not token or any(ch.isspace() for ch in token):
        return False
    try:
        parsed = urlparse(token)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https", "ftp") and bool(parsed.netloc)


def domain_of(url):
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return "(unknown)"
    if host.startswith("www."):
        host = host[len("www."):]
    return host or "(unknown)"


def normalize_url(url):
    """Normalize only: trailing slash on the root path, and default ports."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return url
    netloc = parsed.netloc
    if parsed.port is not None and DEFAULT_PORTS.get(parsed.scheme) == parsed.port:
        host = parsed.hostname or ""
        if parsed.username:
            userinfo = parsed.username
            if parsed.password:
                userinfo += ":" + parsed.password
            host = userinfo + "@" + host
        netloc = host
    path = parsed.path
    if path == "/":
        path = ""
    return urlunsplit((parsed.scheme, netloc, path, parsed.query, parsed.fragment))


# ---------------------------------------------------------------- text ----

def parse_text(text):
    entries = []
    skipped = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            skipped += 1
            continue
        if is_url_token(line):
            entries.append(Entry(line))
            continue
        # Title-prefixed line: split on tab or on " | " and take the URL token.
        candidates = []
        for chunk in line.split("\t"):
            candidates.extend(chunk.split(" | "))
        url_token = None
        for candidate in candidates:
            candidate = candidate.strip()
            if is_url_token(candidate):
                url_token = candidate
                break
        if url_token is not None:
            entries.append(Entry(url_token))
        else:
            skipped += 1
    return entries, skipped


# ---------------------------------------------------------------- JSON ----

def parse_json(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise CleanError("unrecognized format: file looks like JSON but does not parse")
    entries = []
    skipped = 0

    if isinstance(data, list):
        for item in data:
            if isinstance(item, str):
                if is_url_token(item.strip()):
                    entries.append(Entry(item.strip()))
                else:
                    skipped += 1
            elif isinstance(item, dict):
                url = None
                for key in URL_KEYS:
                    if isinstance(item.get(key), str) and item[key].strip():
                        url = item[key].strip()
                        break
                if url is None:
                    skipped += 1
                else:
                    title = item.get("title") if isinstance(item.get("title"), str) else None
                    entries.append(Entry(url, title=title, when=pick_timestamp(item)))
            else:
                skipped += 1
        return entries, skipped

    if isinstance(data, dict) and isinstance(data.get("windows"), list):
        # Firefox sessionstore shape.
        for window in data["windows"]:
            if not isinstance(window, dict):
                skipped += 1
                continue
            tabs = window.get("tabs")
            if not isinstance(tabs, list):
                continue
            for tab in tabs:
                if not isinstance(tab, dict):
                    skipped += 1
                    continue
                tab_entries = tab.get("entries")
                if not isinstance(tab_entries, list) or not tab_entries:
                    skipped += 1
                    continue
                last = tab_entries[-1]  # last entry per tab
                if not isinstance(last, dict) or not isinstance(last.get("url"), str):
                    skipped += 1
                    continue
                when = pick_timestamp(last)
                if when is None:
                    when = pick_timestamp(tab)
                title = last.get("title") if isinstance(last.get("title"), str) else None
                entries.append(Entry(last["url"].strip(), title=title, when=when))
        return entries, skipped

    if isinstance(data, dict):
        # Tolerant walk: collect any nested object carrying a URL key.
        def walk(node):
            nonlocal skipped
            if isinstance(node, dict):
                url = None
                for key in URL_KEYS:
                    if isinstance(node.get(key), str) and node[key].strip():
                        url = node[key].strip()
                        break
                if url is not None:
                    title = node.get("title") if isinstance(node.get("title"), str) else None
                    entries.append(Entry(url, title=title, when=pick_timestamp(node)))
                    return
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(data)
        return entries, skipped

    raise CleanError("unrecognized format: JSON top level is not an array or object")


# ---------------------------------------------------------------- HTML ----

class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entries = []
        self.skipped = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attr = {k.lower(): v for k, v in attrs}
        href = attr.get("href")
        if not href or not is_url_token(href.strip()):
            self.skipped += 1
            return
        when = parse_timestamp(attr.get("add_date"))
        self.entries.append(Entry(href.strip(), when=when))


def parse_html(text):
    parser = AnchorParser()
    parser.feed(text)
    parser.close()
    return parser.entries, parser.skipped


# ------------------------------------------------------------- detection --

def detect_and_parse(path, raw):
    text = raw.decode("utf-8", errors="replace")
    lower_name = path.lower()
    stripped = text.lstrip()

    if lower_name.endswith(".json"):
        return parse_json(text)
    if lower_name.endswith((".html", ".htm")):
        return parse_html(text)
    if lower_name.endswith(".txt"):
        return parse_text(text)

    # No telling extension: sniff the content.
    if stripped.startswith(("{", "[")):
        return parse_json(text)
    lowered = text.lower()
    if "<a " in lowered and "href" in lowered:
        return parse_html(text)
    if "<!doctype netscape" in lowered or "<html" in lowered:
        return parse_html(text)
    if any(is_url_token(line.strip()) for line in text.splitlines() if line.strip()):
        return parse_text(text)
    raise CleanError("unrecognized format: not text URLs, JSON, or bookmarks HTML")


# --------------------------------------------------------------- report ---

def build_report(source_name, entries, skipped, footer=None):
    lines = []
    lines.append("TabTally pile report")
    lines.append("Source file: " + source_name)
    lines.append("")
    lines.append("Total tabs: %d" % len(entries))

    domains = Counter(domain_of(e.url) for e in entries)
    lines.append("Unique domains: %d" % len(domains))
    lines.append("Skipped lines/entries: %d" % skipped)
    lines.append("")

    lines.append("By domain (leading www. stripped from hostnames for grouping):")
    for domain, count in sorted(domains.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append("  %s: %d" % (domain, count))
    lines.append("")

    lines.append(
        "Duplicate tabs (normalization: trailing slash on the root path "
        "removed, default ports removed):"
    )
    normalized = Counter(normalize_url(e.url) for e in entries)
    duplicates = sorted(
        ((url, count) for url, count in normalized.items() if count > 1),
        key=lambda kv: (-kv[1], kv[0]),
    )
    if duplicates:
        for url, count in duplicates:
            lines.append("  %s (x%d)" % (url, count))
    else:
        lines.append("  None.")
    lines.append("")

    dated = [e for e in entries if e.when is not None]
    if dated:
        lines.append("Oldest tabs (oldest 10):")
        for entry in sorted(dated, key=lambda e: e.when)[:10]:
            stamp = entry.when.strftime("%Y-%m-%d %H:%M UTC")
            lines.append("  %s  %s  (%s)" % (stamp, entry.url, domain_of(entry.url)))
        lines.append("")
    else:
        lines.append("Note: this export carried no dates, so the oldest tabs section is skipped.")
        lines.append("")

    if footer is None:
        footer = (
            "Offline: TabTally never fetches any URL and opens no browser. "
            "Every count above comes only from the file you gave it."
        )
    lines.append(footer)
    return "\n".join(lines)


PASTE_FOOTER = (
    "Offline: TabTally never fetches any URL and opens no browser. "
    "Every count above comes only from the text you pasted."
)


def run_paste():
    text = sys.stdin.read()
    entries, skipped = parse_text(text)
    if not entries:
        print("Error: no URLs found in the pasted text", file=sys.stderr)
        return 1
    print(build_report("pasted list (stdin)", entries, skipped, footer=PASTE_FOOTER))
    return 0


def main(argv):
    if len(argv) == 2 and argv[1] == "--paste":
        return run_paste()
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print("Usage: python3 tab_tally.py <export-file>", file=sys.stderr)
        print("       python3 tab_tally.py --paste  (read a pasted URL list from stdin)", file=sys.stderr)
        return 2 if len(argv) != 2 else 0
    path = argv[1]
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except FileNotFoundError:
        print("Error: file not found: %s" % path, file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read file: %s" % exc, file=sys.stderr)
        return 1
    try:
        entries, skipped = detect_and_parse(path, raw)
    except CleanError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1
    if not entries:
        print("Error: no URLs found in file: %s" % path, file=sys.stderr)
        return 1
    print(build_report(path, entries, skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
