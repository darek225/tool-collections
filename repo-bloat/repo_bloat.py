#!/usr/bin/env python3
"""RepoBloat: report the largest blobs in a git repo's history.

Read-only. Uses only git read commands (rev-list, cat-file, log,
rev-parse) run via subprocess in list form. No gc, no repack, no
network, no writes to the repo.

Method:
  1. Stream `git rev-list --objects --all` to enumerate every object
     reachable from all refs, with the path each object was seen at.
  2. Feed object ids in chunks to
     `git cat-file --batch-check='%(objectname) %(objecttype) %(objectsize)'`
     and keep blobs only.
  3. Rank blobs by size, descending.
  4. For each top blob, find the commit that introduced it with
     `git log --all --find-object=<blob>` and take the earliest
     (last, in log order) commit that command reports. If that
     returns nothing, the commit is shown as "-".

Sizes are exactly as git reports them via cat-file: the
uncompressed object size.
"""

import argparse
import subprocess
import sys

BATCH_FORMAT = "%(objectname) %(objecttype) %(objectsize)"
CHUNK = 1024


def human(n):
    if n < 1024:
        return f"{n} B"
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        n = n / 1024.0
        if n < 1024:
            return f"{n:.1f} {unit}"
    return f"{n:.1f} PiB"


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    return 2


def introducing_commit(repo, oid):
    """Earliest commit reported by git log --find-object, or '-'."""
    try:
        proc = subprocess.run(
            ["git", "-C", repo, "log", "--all", "--format=%h",
             f"--find-object={oid}"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return "-"
    if proc.returncode != 0:
        return "-"
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not lines:
        return "-"
    # git log is newest first; the last line is the earliest commit
    # whose tree change altered this object's occurrence count.
    return lines[-1]


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="repo_bloat.py",
        description="Report the largest blobs in a git repo's history.",
    )
    parser.add_argument("repo", help="path to a git repo (bare repos work too)")
    parser.add_argument("--top", type=int, default=20,
                        help="how many blobs to report (default: 20)")
    args = parser.parse_args(argv)

    if args.top < 1:
        return fail("--top must be at least 1")

    import os
    if not os.path.exists(args.repo):
        return fail(f"path does not exist: {args.repo}")

    # Confirm it is a git repo (also works for bare repos).
    try:
        check = subprocess.run(
            ["git", "-C", args.repo, "rev-parse", "--git-dir"],
            capture_output=True, text=True,
        )
    except OSError as exc:
        return fail(f"could not run git: {exc}")
    if check.returncode != 0:
        return fail(f"not a git repository: {args.repo}")

    repo = args.repo

    try:
        rev = subprocess.Popen(
            ["git", "-C", repo, "rev-list", "--objects", "--all"],
            stdout=subprocess.PIPE, text=True,
        )
        cat = subprocess.Popen(
            ["git", "-C", repo, "cat-file",
             f"--batch-check={BATCH_FORMAT}"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
    except OSError as exc:
        return fail(f"could not run git: {exc}")

    # blobs: oid -> [size, first_path, path_count]
    blobs = {}
    total_objects = 0

    def process_chunk(chunk):
        """chunk: list of (oid, path). Feed to cat-file, keep blobs."""
        if not chunk:
            return
        for oid, _path in chunk:
            cat.stdin.write(oid + "\n")
        cat.stdin.flush()
        for oid, path in chunk:
            line = cat.stdout.readline()
            if not line:
                break
            parts = line.split()
            if len(parts) < 3:
                continue
            _name, otype, osize = parts[0], parts[1], parts[2]
            if otype != "blob":
                continue
            try:
                size = int(osize)
            except ValueError:
                continue
            if oid in blobs:
                blobs[oid][2] += 1
            else:
                blobs[oid] = [size, path, 1]

    try:
        chunk = []
        for line in rev.stdout:
            line = line.rstrip("\n")
            if not line:
                continue
            total_objects += 1
            if " " in line:
                oid, path = line.split(" ", 1)
            else:
                oid, path = line, ""
            chunk.append((oid, path))
            if len(chunk) >= CHUNK:
                process_chunk(chunk)
                chunk = []
        process_chunk(chunk)
    except (OSError, BrokenPipeError) as exc:
        return fail(f"git pipeline failed: {exc}")
    finally:
        try:
            cat.stdin.close()
        except OSError:
            pass

    rev_rc = rev.wait()
    cat.wait()
    if rev_rc != 0:
        return fail(f"git rev-list failed in: {repo}")

    total_blobs = len(blobs)
    sum_sizes = sum(v[0] for v in blobs.values())

    ranked = sorted(blobs.items(), key=lambda kv: kv[1][0], reverse=True)
    top = ranked[:args.top]

    print(f"Repo: {repo}")
    print("Refs scope: --all")
    print(f"Total objects enumerated: {total_objects}")
    print(f"Total blobs: {total_blobs}")
    print(f"Sum of blob sizes: {sum_sizes} bytes ({human(sum_sizes)})")
    print()
    print(f"Top {len(top)} blobs by size (sizes as git reports them):")
    print(f"{'Rank':<5} {'Size':>12} {'Human':>10} {'Paths':>6} "
          f"{'Introduced':<12} {'Blob':<42} Path")
    print("-" * 100)
    for i, (oid, (size, path, count)) in enumerate(top, 1):
        commit = introducing_commit(repo, oid)
        shown_path = path if path else "-"
        print(f"{i:<5} {size:>12} {human(size):>10} {count:>6} "
              f"{commit:<12} {oid:<42} {shown_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
