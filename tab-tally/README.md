# TabTally

TabTally reads a browser tab or session export from a file and prints a pile report about the open tabs in it: how many there are, which domains they pile up on, which ones are duplicates, and which are the oldest.

## Offline guarantee

TabTally is fully offline. It never fetches any URL and opens no browser. It reads only the one file you pass it, and every count in the report comes from that file. The same statement is printed in the footer of every report.

## Supported formats

The format is detected by file extension first (.txt, .json, .html or .htm), then by sniffing the content when the extension does not say.

1. Plain text: one URL per line. A line may carry a title before the URL, separated by a tab or by " | ", and the URL token is taken. Blank lines and lines with no URL are counted as skipped lines. They are never guessed at.
2. JSON, in two shapes:
   - A top-level array whose items are URL strings, or objects with any of the keys url, URL, or href, plus an optional title and a timestamp key (lastAccessed, last_accessed, addDate, dateAdded, or timestamp).
   - The Firefox sessionstore shape: an object with windows[], each window having tabs[], each tab having entries[] with url fields. The last entry per tab is used, since that is the page the tab is actually on.
   - Other JSON objects are walked tolerantly for nested objects carrying a URL key. JSON that yields zero URLs is a clean error, not an empty report.
3. Bookmarks-style HTML (Netscape export): anchors of the form <A HREF="...">, parsed with the standard library html.parser. The ADD_DATE attribute is used as the timestamp when present.

Limits:

- Only http, https, and ftp URLs are recognized as URL tokens in text files.
- Timestamps are accepted as epoch seconds, epoch milliseconds (detected by magnitude), or ISO 8601 strings. Anything else is treated as no date for that entry.
- If no entry in the export carries a usable date, the report says plainly that this export carried no dates and skips the oldest section. Ages are never invented.
- Duplicate detection normalizes only two things: a trailing slash on the root path is removed, and default ports (80 for http, 443 for https) are removed. URLs that differ in any other way count as different tabs.
- Domain grouping strips a leading www. from the hostname. Subdomains are otherwise kept as they are.

## Report sections

1. Total tabs, unique domains count, and the skipped or unparsed line and entry count.
2. Tabs by domain, most tabs first.
3. Duplicate tabs: normalized URLs appearing more than once, with counts.
4. Oldest tabs, only when dates exist: the oldest 10, with dates and domains.
5. A footer stating the offline guarantee.

## Usage

```
python3 tab_tally.py <export-file>
python3 tab_tally.py --paste
```

Paste mode: if you do not have an export file, paste or pipe a plain list of URLs instead. Copy the URLs from wherever you have them (a notes app, a chat, a spreadsheet column), then run:

```
python3 tab_tally.py --paste
```

and paste the list, ending with Ctrl-D (Ctrl-Z then Enter on Windows). Or pipe any command's output in: `some-command | python3 tab_tally.py --paste`. The pasted lines are parsed with the same plain text rules as a .txt export: one URL per line, an optional title before the URL separated by a tab or " | ", and blank or non-URL lines counted as skipped. The report names its source as "pasted list (stdin)". Pasted lists carry no dates, so the report says so and skips the oldest section; every other section (totals, domains, duplicates) works exactly as in file mode. A paste with zero URLs is a clean error, exit 1.

Worked paste example. Pasting these four lines:

```
https://example.com/alpha
Docs | https://example.com/beta
https://example.com/alpha
just a note
```

prints:

```
TabTally pile report
Source file: pasted list (stdin)

Total tabs: 3
Unique domains: 1
Skipped lines/entries: 1

By domain (leading www. stripped from hostnames for grouping):
  example.com: 3

Duplicate tabs (normalization: trailing slash on the root path removed, default ports removed):
  https://example.com/alpha (x2)

Note: this export carried no dates, so the oldest tabs section is skipped.

Offline: TabTally never fetches any URL and opens no browser. Every count above comes only from the text you pasted.
```

Exit code is 0 on success. A missing file, an unrecognized format, or a file with zero URLs found prints a single clean error line to stderr (no traceback) and exits nonzero.

Requires Python 3, standard library only. Nothing to install.

## Example

No real tab, session, or bookmarks export was found on this machine. The browser profile directories under ~/.config/chromium and ~/.config/google-chrome contain only Crash Reports, there is no Downloads folder, and no Firefox profile, sessionstore file, or bookmarks export turned up in the places checked. So the run below is a clearly labeled fixture run, not a real export.

The fixture is a small JSON array of 6 tab objects with timestamps, written to /tmp/tabtally-demo/demo-tabs.json. Actual output of `python3 tab_tally.py /tmp/tabtally-demo/demo-tabs.json`:

```
TabTally pile report
Source file: /tmp/tabtally-demo/demo-tabs.json

Total tabs: 6
Unique domains: 3
Skipped lines/entries: 0

By domain (leading www. stripped from hostnames for grouping):
  example.com: 4
  blog.dev: 1
  news.site.org: 1

Duplicate tabs (normalization: trailing slash on the root path removed, default ports removed):
  https://www.example.com/alpha (x2)

Oldest tabs (oldest 10):
  2021-05-04 09:30 UTC  https://news.site.org/article  (news.site.org)
  2022-04-15 05:20 UTC  https://blog.dev/post  (blog.dev)
  2023-03-28 10:40 UTC  https://example.com/  (example.com)
  2023-07-22 04:26 UTC  https://example.com/beta  (example.com)
  2023-11-14 22:13 UTC  https://www.example.com/alpha  (example.com)
  2023-11-26 12:00 UTC  https://www.example.com/alpha  (example.com)

Offline: TabTally never fetches any URL and opens no browser. Every count above comes only from the file you gave it.
```

## Smoke test

```
python3 smoke_test.py
```

The smoke test generates its own fixtures in a temp dir (text, JSON array, Firefox sessionstore, bookmarks HTML, and an undated file), runs the tool as a subprocess, and checks exact totals, domain counts, duplicate counts, skipped counts, and the planted oldest tab in each dated fixture. It prints PASS or FAIL per assertion and exits nonzero on any failure.
