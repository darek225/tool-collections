#!/usr/bin/env python3
"""FeedDigest 0.1.0 - build one self-contained HTML digest from an OPML file.

Stdlib only. Fetches each feed in the OPML exactly once with urllib,
using the User-Agent below. Never fetches article links, images, or
anything else. No retries.
"""

import argparse
import html
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

VERSION = "0.1.0"
USER_AGENT = "FeedDigest/0.1.0 (personal digest; fetches each feed once)"
DEFAULT_GROUP = "Ungrouped"


# ---------------------------------------------------------------- OPML

class OpmlError(Exception):
    pass


def _outline_label(elem):
    return (elem.get("text") or elem.get("title") or "").strip()


def parse_opml(path):
    """Return (groups, no_url) where groups is an ordered list of
    {"name": str, "feeds": [{"name","xml_url","html_url"}]} and
    no_url is a list of labels for outlines without xmlUrl and
    without child outlines."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise OpmlError(f"cannot read OPML file '{path}': {exc.strerror or exc}")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise OpmlError(f"OPML file '{path}' is not valid XML: {exc}")

    body = None
    for elem in root.iter():
        if _local(elem.tag) == "body":
            body = elem
            break
    container = body if body is not None else root

    groups = []
    by_name = {}

    def get_group(name):
        if name not in by_name:
            group = {"name": name, "feeds": []}
            by_name[name] = group
            groups.append(group)
        return by_name[name]

    no_url = []

    def walk(parent, group_name):
        for child in parent:
            if _local(child.tag) != "outline":
                continue
            xml_url = (child.get("xmlUrl") or child.get("xmlurl") or "").strip()
            label = _outline_label(child)
            children = [c for c in child if _local(c.tag) == "outline"]
            if xml_url:
                feed = {
                    "name": label or xml_url,
                    "xml_url": xml_url,
                    "html_url": (child.get("htmlUrl") or "").strip(),
                }
                get_group(group_name)["feeds"].append(feed)
                # A feed outline could in theory nest more outlines.
                if children:
                    walk(child, group_name)
            elif children:
                walk(child, label or group_name)
            else:
                no_url.append(label or "(unnamed outline)")

    walk(container, DEFAULT_GROUP)
    # Drop groups that ended up empty (e.g. a group holding only a
    # no-url outline), preserving order of the rest.
    groups = [g for g in groups if g["feeds"]]
    return groups, no_url


# ---------------------------------------------------------------- feeds

def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(elem, name):
    return [c for c in elem if _local(c.tag) == name]


def _first(elem, name):
    for c in elem:
        if _local(c.tag) == name:
            return c
    return None


def _text(elem):
    if elem is None:
        return ""
    return "".join(elem.itertext()).strip()


def _strip_control_chars(data):
    # Remove control characters XML 1.0 forbids (keep tab, LF, CR).
    return bytes(b for b in data if b in (9, 10, 13) or b >= 32)


def _parse_xml_tolerant(data):
    """Parse feed XML. On ParseError, one fallback pass: strip control
    characters and drop anything before the first '<' (a broken prolog
    or stray junk). Raises ET.ParseError if both passes fail."""
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        cleaned = _strip_control_chars(data)
        idx = cleaned.find(b"<")
        if idx > 0:
            cleaned = cleaned[idx:]
        # Also drop a broken XML declaration if one is present but the
        # document after it parses: try removing up to the first '?>'.
        try:
            return ET.fromstring(cleaned)
        except ET.ParseError:
            end = cleaned.find(b"?>")
            if end != -1:
                body = cleaned[end + 2:].lstrip()
                return ET.fromstring(body)
            raise


def parse_date(raw):
    """Return an aware datetime or None."""
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
    except (TypeError, ValueError):
        pass
    try:
        text = raw
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _atom_link(entry):
    fallback = ""
    for link in _children(entry, "link"):
        href = (link.get("href") or "").strip()
        if not href:
            continue
        rel = (link.get("rel") or "alternate").strip()
        if rel == "alternate":
            return href
        if not fallback:
            fallback = href
    return fallback


def parse_feed(data):
    """Return {"title", "site_link", "items":[{title,link,date_raw,dt}]}.
    Raises ValueError with a plain-words reason on parse failure."""
    try:
        root = _parse_xml_tolerant(data)
    except ET.ParseError as exc:
        raise ValueError(f"parse failure: XML could not be parsed ({exc})")

    items = []
    title = ""
    site_link = ""

    root_name = _local(root.tag)
    channel = None
    if root_name == "rss":
        channel = _first(root, "channel")
    elif root_name == "channel":
        channel = root
    elif root_name == "feed":
        title = _text(_first(root, "title"))
        site_link = _atom_link(root)
        for entry in _children(root, "entry"):
            date_raw = _text(_first(entry, "updated")) or _text(_first(entry, "published"))
            items.append({
                "title": _text(_first(entry, "title")) or "(untitled)",
                "link": _atom_link(entry),
                "date_raw": date_raw,
                "dt": parse_date(date_raw),
            })
    if channel is not None:
        title = _text(_first(channel, "title"))
        site_link = _text(_first(channel, "link"))
        for item in _children(channel, "item"):
            date_raw = _text(_first(item, "pubDate")) or _text(_first(item, "date"))
            items.append({
                "title": _text(_first(item, "title")) or "(untitled)",
                "link": _text(_first(item, "link")),
                "date_raw": date_raw,
                "dt": parse_date(date_raw),
            })
    elif root_name not in ("feed",):
        raise ValueError("parse failure: XML parsed but is not an RSS or Atom feed")

    # Newest first where dates parse; unparseable or missing dates last,
    # keeping their original relative order.
    indexed = list(enumerate(items))
    indexed.sort(key=lambda pair: (0, -pair[1]["dt"].timestamp()) if pair[1]["dt"] else (1, pair[0]))
    items = [item for _, item in indexed]
    return {"title": title, "site_link": site_link, "items": items}


def fetch_feed(feed, timeout):
    """Fetch once. Return (parsed, None) or (None, reason_string)."""
    req = urllib.request.Request(feed["xml_url"], headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except urllib.error.HTTPError as exc:
        return None, f"HTTP error: server returned status {exc.code}"
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            return None, "timeout: the feed did not respond in time"
        return None, f"network error: {reason}"
    except TimeoutError:
        return None, "timeout: the feed did not respond in time"
    except OSError as exc:
        return None, f"network error: {exc}"
    try:
        return parse_feed(data), None
    except ValueError as exc:
        return None, str(exc)


# ---------------------------------------------------------------- HTML

CSS = """
body { font-family: Georgia, serif; margin: 2em auto; max-width: 760px; padding: 0 1em; color: #222; }
h1 { font-size: 1.6em; } h2 { border-bottom: 2px solid #444; padding-bottom: .2em; margin-top: 1.6em; }
h3 { margin-bottom: .3em; } ul { margin-top: .3em; } li { margin: .25em 0; }
.date { color: #666; font-size: .85em; } .summary { font-weight: bold; }
table { border-collapse: collapse; width: 100%; } th, td { border: 1px solid #bbb; padding: .35em .5em; text-align: left; vertical-align: top; }
.meta { color: #555; font-size: .9em; }
"""


def esc(text):
    return html.escape(str(text), quote=True)


def render(groups_results, no_url, summary, generated):
    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="en"><head><meta charset="utf-8">')
    parts.append("<title>Feed Digest</title>")
    parts.append(f"<style>{CSS}</style></head><body>")
    parts.append("<h1>Feed Digest</h1>")
    parts.append(f'<p class="meta">Generated {esc(generated)}</p>')
    parts.append(
        '<p class="summary">'
        f"Feeds tried: {summary['tried']}. "
        f"Feeds ok: {summary['ok']}. "
        f"Feeds failed: {summary['failed']}. "
        f"Total items: {summary['items']}."
        "</p>"
    )
    if no_url:
        names = ", ".join(esc(n) for n in no_url)
        parts.append(
            f'<p class="meta">Outlines without xmlUrl: {len(no_url)} '
            f"(not fetched): {names}.</p>"
        )

    failed = []
    for group in groups_results:
        parts.append(f"<h2>{esc(group['name'])}</h2>")
        for entry in group["feeds"]:
            feed = entry["feed"]
            if entry["error"]:
                failed.append((feed["name"], feed["xml_url"], entry["error"]))
                parts.append(f"<h3>{esc(feed['name'])}</h3>")
                parts.append('<p class="meta">Failed - see the failed feeds table below.</p>')
                continue
            parsed = entry["parsed"]
            heading = esc(feed["name"])
            site = parsed["site_link"] or feed["html_url"]
            if site:
                heading = f'<a href="{esc(site)}">{heading}</a>'
            parts.append(f"<h3>{heading}</h3>")
            if parsed["items"]:
                parts.append("<ul>")
                for item in parsed["items"]:
                    title_html = esc(item["title"])
                    if item["link"]:
                        title_html = f'<a href="{esc(item["link"])}">{title_html}</a>'
                    date_html = ""
                    if item["date_raw"]:
                        date_html = f' <span class="date">{esc(item["date_raw"])}</span>'
                    parts.append(f"<li>{title_html}{date_html}</li>")
                parts.append("</ul>")
            else:
                parts.append('<p class="meta">No items in this feed.</p>')

    parts.append("<h2>Failed Feeds</h2>")
    if failed:
        parts.append("<table><tr><th>Feed</th><th>URL</th><th>Reason</th></tr>")
        for name, url, reason in failed:
            parts.append(
                f"<tr><td>{esc(name)}</td><td>{esc(url)}</td><td>{esc(reason)}</td></tr>"
            )
        parts.append("</table>")
    else:
        parts.append("<p>No feeds failed.</p>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------- main

def main(argv=None):
    parser = argparse.ArgumentParser(description="Build an HTML digest from an OPML file.")
    parser.add_argument("opml", help="Path to the OPML file")
    parser.add_argument("--out", default="digest.html", help="Output HTML path (default digest.html)")
    parser.add_argument("--per-feed", type=int, default=5, help="Max items per feed (default 5)")
    parser.add_argument("--timeout", type=float, default=10, help="Per-feed timeout in seconds (default 10)")
    args = parser.parse_args(argv)

    try:
        groups, no_url = parse_opml(args.opml)
    except OpmlError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    per_feed = max(0, args.per_feed)
    results = []
    tried = ok = failed_count = total_items = 0
    for group in groups:
        out_group = {"name": group["name"], "feeds": []}
        for feed in group["feeds"]:
            tried += 1
            parsed, error = fetch_feed(feed, args.timeout)
            if error:
                failed_count += 1
                out_group["feeds"].append({"feed": feed, "parsed": None, "error": error})
            else:
                ok += 1
                parsed = dict(parsed)
                parsed["items"] = parsed["items"][:per_feed]
                total_items += len(parsed["items"])
                out_group["feeds"].append({"feed": feed, "parsed": parsed, "error": None})
        results.append(out_group)

    summary = {"tried": tried, "ok": ok, "failed": failed_count, "items": total_items}
    generated = datetime.now().strftime("%Y-%m-%d %H:%M %Z").strip() or datetime.now().strftime("%Y-%m-%d")
    page = render(results, no_url, summary, generated)
    try:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(page)
    except OSError as exc:
        print(f"error: cannot write output '{args.out}': {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}: {tried} feeds tried, {ok} ok, {failed_count} failed, {total_items} items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
