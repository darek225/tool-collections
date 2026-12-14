#!/usr/bin/env python3
"""StashSweep: scan a tree for git repos and report their stashes.

Read-only: only runs `git stash list` and `git stash show --name-only`.
Never runs pop/apply/drop/push or any mutating git command.

Usage:
    python3 stash_sweep.py ROOT [--older-than DAYS] [--today YYYY-MM-DD]
"""
import argparse
import os
import subprocess
import sys
from datetime import date, datetime


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="stash_sweep.py",
        description="Scan a directory tree for git repos and report stashes (read-only).",
    )
    p.add_argument("root", help="Root directory to scan recursively")
    p.add_argument("--older-than", type=int, default=90,
                   help="Flag stashes older than this many days (default: 90)")
    p.add_argument("--today", type=str, default=None,
                   help="Override today's date (YYYY-MM-DD) for age calculation")
    args = p.parse_args(argv)
    if args.older_than < 0:
        p.error("--older-than must be >= 0")
    if args.today is not None:
        try:
            args.today_date = datetime.strptime(args.today, "%Y-%m-%d").date()
        except ValueError:
            p.error("--today must be YYYY-MM-DD")
    else:
        args.today_date = date.today()
    if not os.path.isdir(args.root):
        print(f"error: ROOT is not a directory or does not exist: {args.root}", file=sys.stderr)
        sys.exit(2)
    return args


def find_repos(root):
    """Yield repo directories under root. A repo is a dir containing .git (dir or file)."""
    repos = []
    root_abs = os.path.abspath(root)
    for dirpath, dirnames, filenames in os.walk(root_abs):
        # Do not descend into .git directories
        if ".git" in dirnames:
            # Check if this dir is a repo root
            pass
        # Skip descending into .git itself
        dirnames[:] = [d for d in dirnames if d != ".git"]
        git_path = os.path.join(dirpath, ".git")
        if os.path.exists(git_path):
            repos.append(dirpath)
            # Do not descend into a found repo's internals beyond running git in it.
            # Still, stashes live in this repo; nested repos inside a repo would be
            # unusual, and spec says do not descend into found repo's internals.
            dirnames[:] = []
    repos.sort()
    return repos


def run_git(repo, args_list):
    """Run git with list-form args. Returns (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            ["git", "-C", repo] + args_list,
            capture_output=True, text=True, timeout=30,
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return 1, "", str(e)


def get_stashes(repo):
    """Return (stashes, error_reason_or_None).
    Each stash: dict with index (int), date (date), date_str, message, files (int or None)
    """
    # Format: index, ISO date, message separated by a unit separator unlikely in messages
    fmt = "%gd%x1f%ci%x1f%gs"
    rc, out, err = run_git(repo, ["stash", "list", f"--format={fmt}"])
    if rc != 0:
        reason = (err or out or "git stash list failed").strip().splitlines()
        reason = reason[0] if reason else "git stash list failed"
        return None, reason
    stashes = []
    lines = [l for l in out.splitlines() if l.strip()]
    for line in lines:
        parts = line.split("\x1f")
        if len(parts) < 3:
            continue
        ref = parts[0].strip()  # e.g. stash@{0}
        date_raw = parts[1].strip()
        message = parts[2].strip()
        # Extract index from stash@{N}
        idx = None
        try:
            if ref.startswith("stash@{") and ref.endswith("}"):
                idx = int(ref[len("stash@{"):-1])
        except ValueError:
            idx = None
        if idx is None:
            # Fallback: position in list
            idx = len(stashes)
        # Parse date: %ci gives "2024-01-15 10:00:00 +0000"
        stash_date = None
        date_str = date_raw
        try:
            # Take first 10 chars as YYYY-MM-DD
            stash_date = datetime.strptime(date_raw[:10], "%Y-%m-%d").date()
            date_str = stash_date.isoformat()
        except Exception:
            stash_date = None
        # Files touched
        rc2, out2, err2 = run_git(repo, ["stash", "show", "--name-only", f"stash@{{{idx}}}"])
        if rc2 != 0:
            files = None
        else:
            files = len([l for l in out2.splitlines() if l.strip()])
        stashes.append({
            "index": idx,
            "date": stash_date,
            "date_str": date_str,
            "message": message,
            "files": files,
            "ref": ref,
        })
    return stashes, None


def rel_path(path, root):
    try:
        r = os.path.relpath(path, os.path.abspath(root))
        return r if r else "."
    except Exception:
        return path


def main(argv=None):
    args = parse_args(argv)
    root = args.root
    today = args.today_date
    threshold = args.older_than

    repos = find_repos(root)

    total_repos = len(repos)
    repos_with = 0
    total_stashes = 0
    all_stashes = []  # (repo_rel, stash_dict, age)
    errors = []  # (repo_rel, reason)
    per_repo = []  # (repo_rel, [stash,...])

    for repo in repos:
        repo_rel = rel_path(repo, root)
        stashes, err = get_stashes(repo)
        if err is not None:
            errors.append((repo_rel, err))
            continue
        if stashes:
            repos_with += 1
            total_stashes += len(stashes)
            per_repo.append((repo_rel, stashes))
            for s in stashes:
                if s["date"] is not None:
                    age = (today - s["date"]).days
                else:
                    age = None
                s["age"] = age
                all_stashes.append((repo_rel, s))
        else:
            # No stashes: not in table, but counted in scanned
            pass

    # Output
    print("StashSweep")
    print(f"Root: {os.path.abspath(root)}")
    print(f"Today: {today.isoformat()}")
    print(f"Flag threshold: older than {threshold} days")
    print()

    if per_repo:
        print("Stashes by repo")
        print("---------------")
        for repo_rel, stashes in per_repo:
            print(f"\n{repo_rel}")
            # Table header
            print(f"  {'Index':<6} {'Date':<12} {'Age (days)':<11} {'Files':<7} Message")
            for s in stashes:
                age_str = str(s["age"]) if s["age"] is not None else "?"
                files_str = str(s["files"]) if s["files"] is not None else "unknown"
                print(f"  {s['index']:<6} {s['date_str']:<12} {age_str:<11} {files_str:<7} {s['message']}")
    else:
        print("Stashes by repo")
        print("---------------")
        print("  (no stashes found)")

    print()
    print("Summary")
    print("-------")
    print(f"Total repos scanned: {total_repos}")
    print(f"Repos with stashes: {repos_with}")
    print(f"Total stashes: {total_stashes}")

    # Oldest
    dated = [(r, s) for (r, s) in all_stashes if s["date"] is not None]
    oldest = None
    if dated:
        oldest_repo, oldest_stash = min(dated, key=lambda x: x[1]["date"])
        oldest = (oldest_repo, oldest_stash)
        print(f"Oldest stash: {oldest_repo} | {oldest_stash['date_str']} | age {oldest_stash['age']} days | {oldest_stash['message']}")
    else:
        print("Oldest stash: none")

    print()
    print(f"FLAGGED (older than {threshold} days)")
    print("-----------------------------------")
    flagged = [(r, s) for (r, s) in all_stashes if s["age"] is not None and s["age"] > threshold]
    # Sort oldest first
    flagged.sort(key=lambda x: x[1]["date"])
    if flagged:
        for repo_rel, s in flagged:
            files_str = str(s["files"]) if s["files"] is not None else "unknown"
            print(f"  {repo_rel} | stash@{{{s['index']}}} | {s['date_str']} | age {s['age']} days | files {files_str} | {s['message']}")
    else:
        print("  (none)")

    if errors:
        print()
        print("Could not read")
        print("--------------")
        for repo_rel, reason in errors:
            print(f"  {repo_rel}: {reason}")

    print()
    print("Read-only: this tool only runs git stash list and git stash show. It never runs pop, apply, drop, push, or any mutating git command.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
