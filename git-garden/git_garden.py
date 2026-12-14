#!/usr/bin/env python3
"""GitGarden: a read-only branch hygiene report for a local git repo.

GitGarden never modifies the repository it inspects. It runs only
read-only git commands (branch, log, status, stash list, merge-base,
rev-parse, symbolic-ref), all in list form with no shell. It never
deletes, prunes, fetches, checks out, or writes anything. Prune
candidates are printed with the exact manual command a human could
run; the tool itself never runs it.

Usage:
    python3 git_garden.py [REPO] [--base BRANCH] [--stale-days N]
                          [--today YYYY-MM-DD]
"""

import argparse
import datetime
import subprocess
import sys


def run_git(repo, args):
    """Run one read-only git command in list form, return stdout lines."""
    result = subprocess.run(
        ["git", "-C", repo] + args,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "git %s failed: %s" % (" ".join(args), result.stderr.strip())
        )
    return [line for line in result.stdout.splitlines()]


def parse_date(text):
    return datetime.date.fromisoformat(text)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Read-only branch hygiene report for a local git repo."
    )
    parser.add_argument("repo", nargs="?", default=".",
                        help="path to the local git repo (default: .)")
    parser.add_argument("--base", default=None,
                        help="base branch for merged checks "
                             "(default: the repo's current branch)")
    parser.add_argument("--stale-days", type=int, default=90,
                        help="a branch is stale when its last commit is "
                             "older than this many days (default: 90)")
    parser.add_argument("--today", default=None,
                        help="reference date YYYY-MM-DD for ages "
                             "(default: today)")
    args = parser.parse_args(argv)

    repo = args.repo
    today = parse_date(args.today) if args.today else datetime.date.today()

    try:
        inside = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
        if not inside or inside[0].strip() != "true":
            print("error: %s is not a git work tree" % repo, file=sys.stderr)
            return 2

        current_lines = run_git(repo, ["symbolic-ref", "--short", "HEAD"])
        current = current_lines[0].strip() if current_lines else ""
        base = args.base if args.base else current

        # Branch names with last commit date, one tab-separated row each.
        rows = run_git(repo, [
            "branch",
            "--format=%(refname:short)%09%(committerdate:short)",
        ])
        branches = []
        for row in rows:
            name, _, date_text = row.partition("\t")
            branches.append((name.strip(), parse_date(date_text.strip())))

        merged = set()
        for line in run_git(repo, ["branch", "--merged", base,
                                   "--format=%(refname:short)"]):
            merged.add(line.strip())

        status_lines = run_git(repo, ["status", "--porcelain"])
        uncommitted = len([l for l in status_lines if l.strip()])
        stash_lines = run_git(repo, ["stash", "list"])
        stash_count = len([l for l in stash_lines if l.strip()])
    except RuntimeError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    info = []
    for name, last_date in branches:
        age = (today - last_date).days
        info.append({
            "name": name,
            "date": last_date,
            "age": age,
            "merged": name in merged,
            "stale": age > args.stale_days,
            "current": name == current,
        })
    info.sort(key=lambda b: b["name"])

    prune = [b for b in info
             if b["merged"] and b["stale"] and b["name"] != base]
    review = [b for b in info
              if b["stale"] and not b["merged"] and b["name"] != base]

    out = []
    out.append("GitGarden report")
    out.append("READ-ONLY: this tool only reads the repository. It never "
               "deletes, prunes, fetches, checks out, or writes anything.")
    out.append("Repo: %s" % repo)
    out.append("Base branch: %s" % base)
    out.append("Today: %s" % today.isoformat())
    out.append("Stale threshold: %d days" % args.stale_days)
    out.append("")
    out.append("BRANCHES")
    out.append("%s %-30s %-12s %-11s %-8s %s" % (
        " ", "branch", "last commit", "age (days)", "merged", "stale"))
    for b in info:
        mark = "*" if b["current"] else " "
        out.append("%s %-30s %-12s %-11d %-8s %s" % (
            mark,
            b["name"],
            b["date"].isoformat(),
            b["age"],
            "yes" if b["merged"] else "no",
            "STALE" if b["stale"] else "",
        ))
    out.append("")
    out.append("Uncommitted changes: %d changed/untracked entries "
               "(git status --porcelain)" % uncommitted)
    out.append("Stashes: %d" % stash_count)
    out.append("")
    out.append("PRUNE CANDIDATES (merged into %s AND stale; "
               "candidates only, nothing is deleted)" % base)
    if prune:
        for b in prune:
            out.append("  %s  manual command: git branch -d %s"
                       % (b["name"], b["name"]))
    else:
        out.append("  (none)")
    out.append("")
    out.append("REVIEW (stale but NOT merged into %s; look before "
               "any decision, these are not prune candidates)" % base)
    if review:
        for b in review:
            out.append("  %s" % b["name"])
    else:
        out.append("  (none)")
    out.append("")
    out.append("Known limit: merged means reachable from the base branch "
               "under the ancestor rule. A branch that was squash-merged "
               "reads as unmerged here, so unmerged is a prompt to look, "
               "not a verdict.")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
