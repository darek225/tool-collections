#!/usr/bin/env python3
"""WorktreeCensus: a read-only census of a git repo's worktrees.

WorktreeCensus never modifies the repository it inspects. It runs only
read-only git commands, all in list form with no shell:

    git worktree list --porcelain
    git -C <path> log -1 --format=%cs
    git -C <path> status --porcelain
    git -C <repo> rev-parse --is-inside-work-tree

It never runs prune, remove, add, fetch, checkout, or any other
mutating command. Stale, locked, prunable, and missing worktrees are
reported as facts for a human to act on; the tool itself never acts.

Usage:
    python3 worktree_census.py <repo-path> [--stale-days N]
                               [--today YYYY-MM-DD]
"""

import argparse
import datetime
import os
import subprocess
import sys


def run_git(args):
    """Run one read-only git command in list form, return stdout lines.

    Raises RuntimeError on a nonzero exit so callers can decide whether
    the failure is fatal (the worktree list) or per-tree (log/status).
    """
    result = subprocess.run(
        ["git"] + args,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "git %s failed: %s" % (" ".join(args), result.stderr.strip())
        )
    return result.stdout.splitlines()


def parse_date(text):
    return datetime.date.fromisoformat(text)


def parse_worktree_list(lines):
    """Parse `git worktree list --porcelain` output into entry dicts.

    Blocks are separated by blank lines. Keys seen in the wild:
    worktree, HEAD, branch, detached, bare, locked, prunable.
    """
    entries = []
    current = None
    for line in lines:
        if not line.strip():
            if current is not None:
                entries.append(current)
                current = None
            continue
        if current is None:
            current = {
                "path": None,
                "head": None,
                "branch": None,
                "detached": False,
                "bare": False,
                "locked": False,
                "prunable": False,
            }
        key, _, value = line.partition(" ")
        value = value.strip()
        if key == "worktree":
            current["path"] = value
        elif key == "HEAD":
            current["head"] = value
        elif key == "branch":
            # value looks like refs/heads/<name>; keep the short name.
            prefix = "refs/heads/"
            current["branch"] = (
                value[len(prefix):] if value.startswith(prefix) else value
            )
        elif key == "detached":
            current["detached"] = True
        elif key == "bare":
            current["bare"] = True
        elif key == "locked":
            current["locked"] = True
        elif key == "prunable":
            current["prunable"] = True
    if current is not None:
        entries.append(current)
    return entries


def head_date(path):
    """Last commit date (YYYY-MM-DD) on the HEAD of the tree at path."""
    lines = run_git(["-C", path, "log", "-1", "--format=%cs"])
    if not lines:
        raise RuntimeError("no commits found")
    return parse_date(lines[0].strip())


def dirty_count(path):
    """Number of changed/untracked entries in the tree at path."""
    lines = run_git(["-C", path, "status", "--porcelain"])
    return len([line for line in lines if line.strip()])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Read-only census of a local git repo's worktrees."
    )
    parser.add_argument("repo",
                        help="path to the local git repo (any of its "
                             "worktrees works)")
    parser.add_argument("--stale-days", type=int, default=90,
                        help="a worktree is stale when its HEAD commit "
                             "is older than this many days (default: 90)")
    parser.add_argument("--today", default=None,
                        help="reference date YYYY-MM-DD for ages "
                             "(default: today)")
    args = parser.parse_args(argv)

    repo = args.repo
    today = parse_date(args.today) if args.today else datetime.date.today()

    try:
        inside = run_git(["-C", repo, "rev-parse", "--is-inside-work-tree"])
        if not inside or inside[0].strip() != "true":
            print("error: %s is not a git work tree" % repo,
                  file=sys.stderr)
            return 2
        raw = run_git(["-C", repo, "worktree", "list", "--porcelain"])
    except RuntimeError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    entries = parse_worktree_list(raw)

    rows = []
    for entry in entries:
        path = entry["path"]
        if entry["bare"]:
            branch_label = "bare"
        elif entry["detached"]:
            branch_label = "detached"
        elif entry["branch"]:
            branch_label = entry["branch"]
        else:
            branch_label = "detached"

        flags = []
        if entry["bare"]:
            flags.append("bare")
        if entry["locked"]:
            flags.append("locked")
        if entry["prunable"]:
            flags.append("prunable")

        missing = not os.path.exists(path)
        if missing:
            flags.append("missing")

        date = None
        age = None
        dirty = None
        error = False
        if entry["bare"]:
            # A bare entry has no working tree to check for dirt. Its
            # HEAD date still comes from its own log.
            try:
                date = head_date(path)
            except RuntimeError:
                error = True
        elif not missing:
            try:
                date = head_date(path)
            except RuntimeError:
                error = True
            try:
                dirty = dirty_count(path)
            except RuntimeError:
                error = True
        if error:
            flags.append("error")

        stale = False
        if date is not None:
            age = (today - date).days
            stale = age > args.stale_days
            if stale:
                flags.append("STALE")

        rows.append({
            "path": path,
            "branch": branch_label,
            "detached": entry["detached"] or (
                not entry["bare"] and not entry["branch"]),
            "bare": entry["bare"],
            "date": date,
            "age": age,
            "dirty": dirty,
            "missing": missing,
            "stale": stale,
            "flags": flags,
        })

    path_w = max([len(r["path"]) for r in rows] + [4])
    branch_w = max([len(r["branch"]) for r in rows] + [6])

    out = []
    out.append("WorktreeCensus report")
    out.append("READ-ONLY: this tool only reads the repository. It never "
               "prunes, removes, adds, fetches, checks out, or writes "
               "anything.")
    out.append("Repo: %s" % repo)
    out.append("Today: %s" % today.isoformat())
    out.append("Stale threshold: %d days" % args.stale_days)
    out.append("")
    out.append("WORKTREES")
    out.append("%-*s  %-*s  %-10s  %-5s  %-13s  %s" % (
        path_w, "path", branch_w, "branch", "HEAD date", "age",
        "dirty", "flags"))
    for r in rows:
        date_text = r["date"].isoformat() if r["date"] else "unknown"
        age_text = str(r["age"]) if r["age"] is not None else "-"
        if r["bare"]:
            dirty_text = "bare"
        elif r["missing"]:
            dirty_text = "missing"
        elif r["dirty"] is None:
            dirty_text = "unknown"
        elif r["dirty"] == 0:
            dirty_text = "clean"
        else:
            dirty_text = "%d uncommitted" % r["dirty"]
        out.append("%-*s  %-*s  %-10s  %-5s  %-13s  %s" % (
            path_w, r["path"], branch_w, r["branch"], date_text,
            age_text, dirty_text, " ".join(r["flags"])))
    out.append("")

    total = len(rows)
    on_branch = len([r for r in rows if not r["detached"] and not r["bare"]])
    detached = len([r for r in rows if r["detached"]])
    bare = len([r for r in rows if r["bare"]])
    dirty_rows = [r for r in rows if r["dirty"]]
    stale_rows = [r for r in rows if r["stale"]]
    dated = [r for r in rows if r["age"] is not None]
    oldest = max(dated, key=lambda r: r["age"]) if dated else None

    out.append("SUMMARY")
    out.append("Worktrees: %d" % total)
    out.append("On a branch: %d" % on_branch)
    out.append("Detached HEAD: %d" % detached)
    if bare:
        out.append("Bare: %d" % bare)
    out.append("Dirty (at least one uncommitted change): %d"
               % len(dirty_rows))
    out.append("Stale (HEAD older than %d days): %d"
               % (args.stale_days, len(stale_rows)))
    if oldest is not None:
        out.append("Oldest worktree: %s (%s), last commit %s, %d days old"
                   % (oldest["path"], oldest["branch"],
                      oldest["date"].isoformat(), oldest["age"]))
    else:
        out.append("Oldest worktree: none (no worktree had a readable "
                   "HEAD date)")
    out.append("")
    out.append("Known limit: the HEAD date is the committer date of the "
               "tip commit on that worktree's HEAD. A detached worktree "
               "is aged by its commit's own date; it is never forced "
               "into a branch reading. Missing and prunable entries are "
               "reported as git lists them; this tool never prunes.")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
