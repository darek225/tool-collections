# FeedDigest

FeedDigest reads an OPML file of feed subscriptions and builds a single
self-contained HTML page with the latest items from each feed, grouped
the way the OPML groups them. It is a one-shot personal digest, not a
feed reader: run it, open the page, read.

## Usage

```
python3 feed_digest.py FEEDS.opml [--out digest.html] [--per-feed N] [--timeout SECONDS]
```

- `--out` - output HTML path. Default: `digest.html`.
- `--per-feed N` - maximum items shown per feed. Default: 5.
- `--timeout SECONDS` - per-feed fetch timeout. Default: 10.

Example:

```
python3 feed_digest.py feeds.opml --out digest.html --per-feed 5
```

## Example output summary

A bounded real run against three public feeds (BBC News, NPR News, and
the Python Insider blog feed) printed:

```
Wrote digest.html: 3 feeds tried, 3 ok, 0 failed, 15 items.
```

The generated page opens with that same summary (feeds tried, feeds ok,
feeds failed, total items), then lists each group and feed with its
latest items (title linked, date as the feed gave it, newest first where
dates parse), and ends with a failed feeds table giving each failure in
plain words: the HTTP code, a timeout, a network error, or a parse
failure. The smoke test covers the same paths against a local test
server, including a 404 feed and a malformed feed.

## What it does

- Parses OPML: outline elements with an `xmlUrl` are feeds, nesting
  defines groups, and top-level ungrouped feeds go under an "Ungrouped"
  heading. Outlines without an `xmlUrl` are counted and named on the
  page, not fetched.
- Parses RSS 2.0 and Atom feeds tolerantly. If the first XML parse
  fails, one fallback pass (stripping control characters and a broken
  prolog) runs before the feed is declared a parse failure.
- Sorts items newest first where dates parse. Common RSS dates (RFC
  822) are parsed with `email.utils` and Atom dates (ISO 8601) with
  `datetime`. Unparseable dates display as the feed gave them and sort
  last.
- Escapes all feed-supplied text in the output. Feed titles are
  untrusted input.
- A per-feed failure never stops the digest. It lands in the failed
  feeds table with its reason. A bad OPML file (missing, or not XML)
  exits nonzero with a clean error and no traceback.

## Network behavior

This section states exactly what the tool does on the network.

- It fetches each feed listed in the OPML exactly once, with `urllib`,
  using the User-Agent `FeedDigest/0.1.0 (personal digest; fetches each feed once)`.
- It uses the per-feed timeout (default 10 seconds) and does not retry.
  Redirect handling is whatever `urllib` does by default; nothing more.
- It never fetches article links. It never fetches images, tracking
  pixels, or any other asset referenced by a feed. It does no feed
  discovery: an OPML entry without an `xmlUrl` is never probed.
- The output page has no external assets, so opening it fetches nothing
  either (links in it are ordinary links you choose to click or not).

## Requirements

- Python 3, standard library only (`urllib`, `xml.etree`, `html`,
  `email.utils`, `datetime`). Nothing to install.

## Limitations

- Formats: RSS 2.0 and Atom only. RDF/RSS 1.0 and JSON Feed are not
  supported.
- Dates: only common RFC 822 and ISO 8601 forms parse for sorting;
  anything else displays as given and sorts last.
- One fetch per feed, no caching, no state between runs. A slow or
  dead feed costs one timeout and a row in the failed table.
- The digest is a static snapshot. It does not track read state.

## Smoke test

```
python3 smoke_test.py
```

Local only. It starts a throwaway server on 127.0.0.1 serving an RSS
fixture, an Atom fixture, a 404, and a malformed feed, runs the tool
against an OPML fixture with two groups plus one outline without an
`xmlUrl`, and asserts the summary counts, per-feed item counts, group
order, both failure reasons, the no-URL note, HTML escaping, and clean
errors for bad OPML input. It prints the assertion count and PASS.
