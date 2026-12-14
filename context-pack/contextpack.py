#!/usr/bin/env python3
"""ContextPack: pack a repo into one context file.

Walks a tree respecting .gitignore (a reasonable subset), skips binary
and large files, estimates tokens as chars/4, includes smallest files
first until a token budget is reached, and writes context.md plus
manifest.txt.

Stdlib only. Python 3.8+.
"""

import argparse
import fnmatch
import os
import sys

DEFAULT_BUDGET = 100000
# Files larger than this many bytes are skipped as "too large".
MAX_FILE_BYTES = 1_000_000

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svgz",
    ".tif", ".tiff", ".pdf", ".zip", ".gz", ".tgz", ".bz2", ".xz",
    ".7z", ".rar", ".tar", ".exe", ".dll", ".so", ".dylib", ".o",
    ".a", ".class", ".pyc", ".pyo", ".wasm", ".mp3", ".mp4", ".mov",
    ".avi", ".mkv", ".webm", ".wav", ".flac", ".ogg", ".woff",
    ".woff2", ".ttf", ".otf", ".eot", ".bin", ".dat", ".db",
    ".sqlite", ".sqlite3", ".pickle", ".pkl", ".npy", ".npz",
    ".parquet", ".feather", ".jar", ".war", ".dmg", ".iso", ".img",
}

# Directory names always skipped, in addition to .git.
ALWAYS_SKIP_DIRS = {".git", "__pycache__", ".mypy_cache", ".pytest_cache"}


def load_gitignore(root):
    """Return a list of (pattern, negated) rules from root/.gitignore.

    Subset supported: comments (#), blank lines, exact names, simple
    globs via fnmatch, directory patterns (trailing /), leading /
    anchoring to the repo root, and ! negation. Nested .gitignore
    files are not read; only the root one is.
    """
    rules = []
    path = os.path.join(root, ".gitignore")
    if not os.path.isfile(path):
        return rules
    try:
        fh = open(path, "r", encoding="utf-8", errors="replace")
    except OSError:
        return rules
    with fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            negated = line.startswith("!")
            if negated:
                line = line[1:].strip()
            if line:
                rules.append((line, negated))
    return rules


def _matches(pattern, rel_path, is_dir):
    """Check one gitignore pattern against a repo-relative path."""
    pat = pattern
    dir_only = pat.endswith("/")
    if dir_only:
        pat = pat.rstrip("/")
        if not is_dir:
            # A directory pattern also matches everything under it.
            parts = rel_path.split("/")
            for i in range(1, len(parts)):
                if _matches(pattern, "/".join(parts[:i]), True):
                    return True
            return False
    anchored = pat.startswith("/") or "/" in pat.rstrip("/")
    if anchored:
        pat = pat.lstrip("/")
        return fnmatch.fnmatchcase(rel_path, pat)
    # Unanchored: match against any path component or the basename.
    if fnmatch.fnmatchcase(rel_path, pat):
        return True
    for part in rel_path.split("/"):
        if fnmatch.fnmatchcase(part, pat):
            return True
    return False


def is_gitignored(rules, rel_path, is_dir):
    ignored = False
    for pattern, negated in rules:
        if _matches(pattern, rel_path, is_dir):
            ignored = not negated
    return ignored


def looks_binary(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in BINARY_EXTENSIONS:
        return True
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(8192)
    except OSError:
        return True
    return b"\x00" in chunk


def language_hint(path):
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    return ext if ext else ""


def _is_within(root_real, path):
    try:
        return os.path.commonpath([root_real, path]) == root_real
    except ValueError:
        return False


def pack(root, budget, out_dir):
    root = os.path.abspath(root)
    root_real = os.path.realpath(root)
    rules = load_gitignore(root)
    output_paths = _output_paths(out_dir)
    candidates = []  # (size_bytes, rel_path, abs_path)
    skipped = []     # (rel_path, reason)

    def _walk_error(exc):
        bad = exc.filename or root
        rel = os.path.relpath(bad, root).replace(os.sep, "/")
        skipped.append((rel, f"unreadable ({exc.strerror or exc})"))

    for dirpath, dirnames, filenames in os.walk(root, onerror=_walk_error):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        # Prune directories in place.
        kept = []
        for d in sorted(dirnames):
            rel = f"{rel_dir}/{d}" if rel_dir else d
            if os.path.islink(os.path.join(dirpath, d)):
                skipped.append((rel + "/", "symlink (not followed)"))
                continue
            if d in ALWAYS_SKIP_DIRS:
                reason = "gitignored (.git always skipped)" if d == ".git" else "built-in skip list"
                skipped.append((rel + "/", reason))
                continue
            if is_gitignored(rules, rel, True):
                skipped.append((rel + "/", "gitignored"))
                continue
            kept.append(d)
        dirnames[:] = kept

        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir else name
            apath = os.path.join(dirpath, name)
            # Do not pack our own outputs if they live inside the tree.
            if os.path.abspath(apath) in output_paths:
                skipped.append((rel, "output file"))
                continue
            if is_gitignored(rules, rel, False):
                skipped.append((rel, "gitignored"))
                continue
            # Never follow a symlink to a target outside the packed tree.
            if os.path.islink(apath):
                target = os.path.realpath(apath)
                if not _is_within(root_real, target):
                    skipped.append((rel, "symlink outside tree (not followed)"))
                    continue
            if not os.path.isfile(apath):
                skipped.append((rel, "not a regular file"))
                continue
            try:
                size = os.path.getsize(apath)
            except OSError as exc:
                skipped.append((rel, f"unreadable ({exc.strerror or exc})"))
                continue
            if size > MAX_FILE_BYTES:
                skipped.append((rel, f"too large ({size} bytes > {MAX_FILE_BYTES})"))
                continue
            if looks_binary(apath):
                skipped.append((rel, "binary"))
                continue
            candidates.append((size, rel, apath))

    # Smallest first: cheap files fill the budget with the most coverage.
    candidates.sort(key=lambda item: (item[0], item[1]))

    included = []  # (rel, est_tokens, text)
    total = 0
    for size, rel, apath in candidates:
        try:
            with open(apath, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            skipped.append((rel, f"unreadable ({exc.strerror or exc})"))
            continue
        est = (len(text) + 3) // 4  # chars/4, rounded up
        if total + est > budget:
            skipped.append((rel, "over budget"))
            continue
        included.append((rel, est, text))
        total += est

    # Raises OSError on failure; main() turns that into a clean error.
    os.makedirs(out_dir, exist_ok=True)
    context_path = os.path.join(out_dir, "context.md")
    manifest_path = os.path.join(out_dir, "manifest.txt")

    with open(context_path, "w", encoding="utf-8") as fh:
        fh.write(f"# ContextPack: {root}\n\n")
        fh.write(f"Files included: {len(included)}  Estimated tokens: {total}  Budget: {budget}\n")
        for rel, est, text in included:
            fh.write(f"\n## {rel}\n\n")
            fh.write(f"```{language_hint(rel)}\n")
            fh.write(text)
            if not text.endswith("\n"):
                fh.write("\n")
            fh.write("```\n")

    with open(manifest_path, "w", encoding="utf-8") as fh:
        fh.write("ContextPack manifest\n")
        fh.write(f"Root: {root}\n")
        fh.write(f"Budget (tokens): {budget}\n\n")
        fh.write("Included:\n")
        if included:
            width = max(len(rel) for rel, _est, _text in included)
            for rel, est, _text in included:
                fh.write(f"{rel:<{width}}  {est:>8}\n")
        fh.write(f"\nTotal included tokens: {total}\n")
        fh.write(f"Files included: {len(included)}\n\n")
        fh.write("Skipped:\n")
        ordered_skipped = sorted(skipped)
        if ordered_skipped:
            width = max(len(rel) for rel, _reason in ordered_skipped)
            for rel, reason in ordered_skipped:
                fh.write(f"{rel:<{width}}  {reason}\n")
        fh.write(f"Files skipped: {len(skipped)}\n")

    return {
        "included": included,
        "skipped": skipped,
        "total": total,
        "context_path": context_path,
        "manifest_path": manifest_path,
    }


def _output_paths(out_dir):
    out_dir = os.path.abspath(out_dir)
    return {
        os.path.join(out_dir, "context.md"),
        os.path.join(out_dir, "manifest.txt"),
    }


def parse_budget(value):
    """Parse a budget: plain integer, or integer with k/m suffix (100k, 1m)."""
    text = str(value).strip().lower()
    multiplier = 1
    if text.endswith("k"):
        multiplier = 1_000
        text = text[:-1]
    elif text.endswith("m"):
        multiplier = 1_000_000
        text = text[:-1]
    try:
        return int(text) * multiplier
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid budget value: {value!r}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="contextpack",
        description="Pack a repo into one context file (context.md) plus a manifest.",
    )
    parser.add_argument("root", nargs="?", default=".", help="repo root to pack (default: .)")
    parser.add_argument("--budget", type=parse_budget, default=DEFAULT_BUDGET,
                        help=f"token budget, estimated as chars/4; k/m suffix allowed (default: {DEFAULT_BUDGET})")
    parser.add_argument("--out", default=None,
                        help="output directory for context.md and manifest.txt (default: the repo root)")
    args = parser.parse_args(argv)
    if args.budget < 0:
        parser.error("--budget must be >= 0")
    if not os.path.exists(args.root):
        print(f"error: path does not exist: {args.root}", file=sys.stderr)
        return 2
    if not os.path.isdir(args.root):
        print(f"error: not a directory: {args.root}", file=sys.stderr)
        return 2
    out_dir = args.out if args.out else args.root
    try:
        result = pack(args.root, args.budget, out_dir)
    except OSError as exc:
        detail = exc.strerror or str(exc)
        target = exc.filename or out_dir
        print(f"error: cannot write output to {target}: {detail}", file=sys.stderr)
        return 2
    print("ContextPack complete")
    print(f"  Files included: {len(result['included'])}")
    print(f"  Files skipped:  {len(result['skipped'])}")
    print(f"  Tokens:         {result['total']} / {args.budget} budget")
    print(f"  Context:        {result['context_path']}")
    print(f"  Manifest:       {result['manifest_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
