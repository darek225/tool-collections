#!/usr/bin/env python3
"""GitGhost: find stale local branches across git repos. Read-only."""

import os
import subprocess
import sys
from datetime import date, datetime

VERSION = "0.1.0"
EXIT_OK = 0
EXIT_USAGE = 2


def fail(message):
    sys.stderr.write("error: %s\n" % message)
    return EXIT_USAGE


def run_git(repo, args):
    """Run a read-only git command in repo. Return (returncode, stdout stripped)."""
    try:
        result = subprocess.run(
            ["git", "-C", repo] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError:
        return 1, ""
    return result.returncode, result.stdout.strip()


def is_repo(path):
    code, _ = run_git(path, ["rev-parse", "--git-dir"])
    return code == 0


def find_repos(path):
    repos = []
    if is_repo(path):
        repos.append(path)
    try:
        entries = sorted(os.listdir(path))
    except OSError:
        return repos
    for entry in entries:
        if entry == ".git":
            continue
        child = os.path.join(path, entry)
        if os.path.isdir(child) and is_repo(child):
            if child not in repos:
                repos.append(child)
    return repos


def branch_exists(repo, name):
    code, _ = run_git(repo, ["show-ref", "--verify", "--quiet", "refs/heads/" + name])
    return code == 0


def default_branch(repo, local_branches):
    code, out = run_git(repo, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if code == 0 and out:
        name = out.split("/", 1)[1] if "/" in out else out
        if name:
            return name
    if "main" in local_branches:
        return "main"
    if "master" in local_branches:
        return "master"
    return None


def branch_info(repo, branch, default, today, threshold):
    code, date_str = run_git(repo, ["log", "-1", "--format=%cs", branch])
    if code != 0 or not date_str:
        tip_date = None
        age = None
    else:
        try:
            tip_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            age = (today - tip_date).days
        except ValueError:
            tip_date = None
            age = None

    if default is None:
        merged = "unknown"
        ahead = None
        behind = None
    elif branch == default:
        merged = "yes"
        ahead = 0
        behind = 0
    else:
        code, _ = run_git(repo, ["merge-base", "--is-ancestor", branch, default])
        if code == 0:
            merged = "yes"
        elif code == 1:
            merged = "no"
        else:
            merged = "unknown"
        code, out = run_git(
            repo, ["rev-list", "--left-right", "--count", "%s...%s" % (default, branch)]
        )
        if code == 0 and out:
            parts = out.split()
            if len(parts) == 2:
                try:
                    behind = int(parts[0])
                    ahead = int(parts[1])
                except ValueError:
                    ahead = None
                    behind = None
            else:
                ahead = None
                behind = None
        else:
            ahead = None
            behind = None

    # Upstream: read from for-each-ref for this branch.
    code, upstream = run_git(
        repo,
        ["for-each-ref", "--format=%(upstream)", "refs/heads/" + branch],
    )
    if code != 0:
        upstream = ""
    if upstream:
        has_upstream = "yes"
        code, _ = run_git(repo, ["rev-parse", "--verify", "--quiet", upstream])
        gone = "no" if code == 0 else "yes"
        upstream_short = upstream
        if upstream_short.startswith("refs/remotes/"):
            upstream_short = upstream_short[len("refs/remotes/"):]
    else:
        has_upstream = "no"
        gone = "n/a"
        upstream_short = "-"

    stale = age is not None and age > threshold
    return {
        "branch": branch,
        "date": tip_date.isoformat() if tip_date else "unknown",
        "age": age,
        "merged": merged,
        "ahead": ahead,
        "behind": behind,
        "upstream": upstream_short,
        "has_upstream": has_upstream,
        "gone": gone,
        "stale": stale,
    }


def parse_args(argv):
    path = None
    days = 90
    today = date.today()
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--days":
            i += 1
            if i >= len(argv):
                return None, None, None, "--days needs a value"
            try:
                days = int(argv[i])
            except ValueError:
                return None, None, None, "--days must be an integer"
            if days < 0:
                return None, None, None, "--days must be 0 or greater"
        elif arg == "--today":
            i += 1
            if i >= len(argv):
                return None, None, None, "--today needs a value"
            try:
                today = datetime.strptime(argv[i], "%Y-%m-%d").date()
            except ValueError:
                return None, None, None, "--today must be YYYY-MM-DD"
        elif arg in ("-h", "--help"):
            return "help", None, None, None
        elif arg.startswith("-"):
            return None, None, None, "unknown option: %s" % arg
        else:
            if path is not None:
                return None, None, None, "only one path may be given"
            path = arg
        i += 1
    if path is None:
        return None, None, None, "missing path"
    return path, days, today, None


USAGE = "usage: python3 git_ghost.py <path> [--days N] [--today YYYY-MM-DD]"


def main(argv):
    path, days, today, err = parse_args(argv)
    if path == "help":
        print(USAGE)
        print("Find stale local branches across git repos. Read-only, no fetch.")
        print("")
        print("Input: a path to one git repo, or a folder whose immediate child folders are repos.")
        print("For each local branch it reports the tip commit date, age in days, merged status,")
        print("ahead and behind counts against the default branch, and upstream state.")
        print("Branches older than --days (default 90) are flagged STALE.")
        print("--today YYYY-MM-DD pins the date ages are measured against.")
        print("Example: python3 git_ghost.py sample-repos --today 2026-12-12")
        return EXIT_OK
    if err:
        return fail(err)
    if not os.path.isdir(path):
        return fail("path does not exist or is not a directory: %s" % path)

    repos = find_repos(path)
    if not repos:
        return fail("not a git repo and no git repos found under: %s" % path)

    print("GitGhost %s" % VERSION)
    print("Scan path: %s" % os.path.abspath(path))
    print("Today: %s" % today.isoformat())
    print("Stale threshold: %d days" % days)
    print("Read-only: no fetch was done. Remote state is whatever the local refs say.")
    print("Sort: grouped by repo, branches oldest first within each repo.")
    print("")

    total_branches = 0
    total_stale = 0

    for repo in repos:
        code, out = run_git(repo, ["for-each-ref", "--format=%(refname:short)", "refs/heads/"])
        branches = [line for line in out.splitlines() if line] if code == 0 else []
        default = default_branch(repo, branches)
        infos = [branch_info(repo, b, default, today, days) for b in branches]
        infos.sort(key=lambda info: (info["age"] is None, -(info["age"] or 0)))
        total_branches += len(infos)
        total_stale += sum(1 for info in infos if info["stale"])

        print("Repo: %s" % os.path.abspath(repo))
        print("Default branch: %s" % (default if default else "unknown"))
        if not infos:
            print("  (no local branches)")
        for info in infos:
            age_text = "%dd" % info["age"] if info["age"] is not None else "unknown"
            ahead_text = str(info["ahead"]) if info["ahead"] is not None else "-"
            behind_text = str(info["behind"]) if info["behind"] is not None else "-"
            line = (
                "  %s | date=%s | age=%s | merged=%s | ahead=%s behind=%s "
                "| upstream=%s | has_upstream=%s | gone=%s"
                % (
                    info["branch"],
                    info["date"],
                    age_text,
                    info["merged"],
                    ahead_text,
                    behind_text,
                    info["upstream"],
                    info["has_upstream"],
                    info["gone"],
                )
            )
            if info["stale"]:
                line += " | STALE"
            print(line)
        print("")

    print("Summary:")
    print("Repos scanned: %d" % len(repos))
    print("Branches total: %d" % total_branches)
    print("Stale branches: %d" % total_stale)
    return EXIT_OK


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(EXIT_OK)
    except Exception as exc:  # clean error, no traceback
        sys.stderr.write("error: %s\n" % exc)
        sys.exit(EXIT_USAGE)
