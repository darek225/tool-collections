#!/usr/bin/env python3
"""RepoVitals: a pre-flight health report for a local git repo before a release.

Single file, Python 3 standard library only. Drives the git CLI via
subprocess in list form (never shell=True).
"""

import argparse
import html
import os
import subprocess
import sys

README_NAMES = {"readme", "readme.md", "readme.rst", "readme.txt"}
LICENSE_PREFIXES = ("license", "licence", "copying")
MAX_TODO_FILES = 2000


def run_git(repo, args):
    """Run git in repo, return (returncode, stdout stripped). Never raises."""
    try:
        proc = subprocess.run(
            ["git", "-C", repo] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError:
        return 1, ""
    return proc.returncode, proc.stdout.strip()


def human_size(num):
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return "%d B" % num
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f TB" % size


def is_test_path(path):
    parts = path.replace("\\", "/").split("/")
    name = parts[-1]
    dirs = parts[:-1]
    if "tests" in dirs or "test" in dirs:
        return True
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.endswith("_test.py") or name.endswith("_test.go"):
        return True
    if name.endswith(".test.js") or name.endswith(".spec.ts"):
        return True
    if name == "smoke_test.py":
        return True
    return False


def find_root_file(root, predicate):
    """Return the first filename at root matching predicate(name_lower), or None."""
    try:
        entries = sorted(os.listdir(root))
    except OSError:
        return None
    for entry in entries:
        full = os.path.join(root, entry)
        if os.path.isfile(full) and predicate(entry.lower()):
            return entry
    return None


def collect(repo_path):
    """Collect all checks. Returns a dict, or None if not a git repo."""
    rc, out = run_git(repo_path, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out != "true":
        return None
    rc, root = run_git(repo_path, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not root:
        root = os.path.abspath(repo_path)

    info = {}
    info["repo_path"] = os.path.abspath(repo_path)
    info["root"] = root

    rc, branch = run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
    info["branch"] = branch if rc == 0 and branch else "(unknown)"

    # 1. Working tree state
    rc, status_out = run_git(root, ["status", "--porcelain"])
    staged = unstaged = untracked = 0
    if rc == 0 and status_out:
        for line in status_out.splitlines():
            if len(line) < 2:
                continue
            x, y = line[0], line[1]
            if x == "?" and y == "?":
                untracked += 1
                continue
            if x not in (" ", "?"):
                staged += 1
            if y not in (" ", "?"):
                unstaged += 1
    info["staged"] = staged
    info["unstaged"] = unstaged
    info["untracked"] = untracked
    info["dirty_total"] = staged + unstaged + untracked
    info["clean"] = info["dirty_total"] == 0

    # Tracked files (used by several checks)
    rc, ls_out = run_git(root, ["ls-files"])
    tracked = ls_out.splitlines() if rc == 0 and ls_out else []
    info["tracked_count"] = len(tracked)

    # Total commit count
    rc, total_out = run_git(root, ["rev-list", "--count", "HEAD"])
    try:
        total_commits = int(total_out) if rc == 0 and total_out else 0
    except ValueError:
        total_commits = 0
    info["total_commits"] = total_commits

    # 2 and 3. Tags
    rc, tags_out = run_git(root, ["tag", "--list"])
    tags = tags_out.splitlines() if rc == 0 and tags_out else []
    info["tag_count"] = len(tags)
    rc, describe_out = run_git(root, ["describe", "--tags", "--abbrev=0"])
    last_tag = describe_out if rc == 0 and describe_out else None
    if last_tag is None and tags:
        rc2, sorted_out = run_git(root, ["tag", "--sort=-creatordate"])
        if rc2 == 0 and sorted_out:
            last_tag = sorted_out.splitlines()[0]
    info["last_tag"] = last_tag
    info["latest_tag"] = last_tag
    commits_since = None
    if last_tag:
        rc, since_out = run_git(root, ["rev-list", "--count", "%s..HEAD" % last_tag])
        if rc == 0 and since_out:
            try:
                commits_since = int(since_out)
            except ValueError:
                commits_since = None
    info["commits_since_tag"] = commits_since

    # 4. README
    readme_name = find_root_file(root, lambda n: n in README_NAMES)
    info["readme_name"] = readme_name
    readme_size = None
    if readme_name:
        try:
            readme_size = os.path.getsize(os.path.join(root, readme_name))
        except OSError:
            readme_size = 0
    info["readme_size"] = readme_size
    info["readme_present"] = readme_name is not None
    info["readme_nontrivial"] = readme_size is not None and readme_size > 200

    # 5. LICENSE
    license_name = find_root_file(
        root, lambda n: n.split(".")[0] in LICENSE_PREFIXES or n.startswith(LICENSE_PREFIXES)
    )
    info["license_name"] = license_name
    info["license_present"] = license_name is not None

    # 6. .gitignore
    info["gitignore_present"] = os.path.isfile(os.path.join(root, ".gitignore"))

    # 7. Test files
    test_files = [p for p in tracked if is_test_path(p)]
    info["test_count"] = len(test_files)
    info["test_examples"] = test_files[:5]

    # 8. Largest tracked files
    sized = []
    for rel in tracked:
        full = os.path.join(root, rel)
        try:
            size = os.path.getsize(full)
        except OSError:
            continue
        sized.append((size, rel))
    sized.sort(key=lambda item: (-item[0], item[1]))
    info["largest"] = sized[:10]

    # 9. TODO/FIXME count across tracked text files (info only)
    todo_count = 0
    scanned = 0
    for rel in tracked:
        if scanned >= MAX_TODO_FILES:
            break
        scanned += 1
        full = os.path.join(root, rel)
        try:
            with open(full, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\x00" in data:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        todo_count += text.count("TODO") + text.count("FIXME")
    info["todo_count"] = todo_count

    # 10. Branch count (info only)
    rc, branch_out = run_git(root, ["branch", "--list"])
    branches = [ln for ln in branch_out.splitlines() if ln.strip()] if rc == 0 else []
    info["branch_count"] = len(branches)

    # Verdict, driven by the stated rules only
    not_ready = []
    notes = []
    if not info["clean"]:
        not_ready.append(
            "working tree is dirty (%d entries: %d staged, %d unstaged, %d untracked)"
            % (info["dirty_total"], staged, unstaged, untracked)
        )
    if not info["readme_present"]:
        not_ready.append("README is missing")
    elif not info["readme_nontrivial"]:
        not_ready.append(
            "README is trivial (%d bytes, 200 bytes or fewer)" % (readme_size or 0)
        )
    if not info["license_present"]:
        notes.append("no LICENSE file")
    if not info["gitignore_present"]:
        notes.append("no .gitignore file")
    if info["tag_count"] == 0:
        notes.append("no tags")
    if info["test_count"] == 0:
        notes.append("no test files found")
    if last_tag and commits_since is not None and commits_since == 0:
        notes.append("zero commits since last tag")

    if not_ready:
        verdict = "NOT READY"
    elif notes:
        verdict = "READY WITH NOTES"
    else:
        verdict = "READY"
    info["not_ready_reasons"] = not_ready
    info["note_reasons"] = notes
    info["verdict"] = verdict
    return info


def render_text(info):
    lines = []
    lines.append("RepoVitals report")
    lines.append("Repo: %s" % info["root"])
    lines.append("Branch: %s" % info["branch"])
    lines.append("")
    lines.append("Checks:")
    if info["clean"]:
        lines.append("  Working tree: clean (0 entries)")
    else:
        lines.append(
            "  Working tree: dirty (%d staged, %d unstaged, %d untracked)"
            % (info["staged"], info["unstaged"], info["untracked"])
        )
    if info["last_tag"]:
        since = info["commits_since_tag"]
        lines.append(
            "  Last tag: %s (%s commits since tag)"
            % (info["last_tag"], since if since is not None else "unknown")
        )
    else:
        lines.append(
            "  Last tag: none (no tags exist; %d total commits)" % info["total_commits"]
        )
    lines.append(
        "  Tags: %d (latest: %s)"
        % (info["tag_count"], info["latest_tag"] if info["latest_tag"] else "none")
    )
    if info["readme_present"]:
        lines.append(
            "  README: %s (%d bytes, %s)"
            % (
                info["readme_name"],
                info["readme_size"] or 0,
                "non-trivial" if info["readme_nontrivial"] else "trivial",
            )
        )
    else:
        lines.append("  README: missing")
    lines.append(
        "  LICENSE: %s" % (info["license_name"] if info["license_present"] else "missing")
    )
    lines.append("  .gitignore: %s" % ("present" if info["gitignore_present"] else "missing"))
    lines.append("  Test files: %d found" % info["test_count"])
    for example in info["test_examples"]:
        lines.append("    - %s" % example)
    lines.append("  Branches (local): %d" % info["branch_count"])
    lines.append("  TODO/FIXME markers: %d" % info["todo_count"])
    lines.append("")
    lines.append("Largest tracked files:")
    if info["largest"]:
        for size, rel in info["largest"]:
            lines.append("  %10s  %s" % (human_size(size), rel))
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append("Verdict: %s" % info["verdict"])
    for reason in info["not_ready_reasons"]:
        lines.append("  NOT READY: %s" % reason)
    for reason in info["note_reasons"]:
        lines.append("  Note: %s" % reason)
    if not info["not_ready_reasons"] and not info["note_reasons"]:
        lines.append("  All verdict conditions pass.")
    return "\n".join(lines)


def render_html(info):
    def esc(value):
        return html.escape(str(value))

    if info["clean"]:
        tree_text = "clean (0 entries)"
    else:
        tree_text = "dirty (%d staged, %d unstaged, %d untracked)" % (
            info["staged"],
            info["unstaged"],
            info["untracked"],
        )
    if info["last_tag"]:
        tag_text = "%s (%s commits since tag)" % (
            info["last_tag"],
            info["commits_since_tag"] if info["commits_since_tag"] is not None else "unknown",
        )
    else:
        tag_text = "none (no tags exist; %d total commits)" % info["total_commits"]
    if info["readme_present"]:
        readme_text = "%s (%d bytes, %s)" % (
            info["readme_name"],
            info["readme_size"] or 0,
            "non-trivial" if info["readme_nontrivial"] else "trivial",
        )
    else:
        readme_text = "missing"

    rows = [
        ("Working tree", tree_text),
        ("Last tag", tag_text),
        ("Tags", "%d (latest: %s)" % (info["tag_count"], info["latest_tag"] or "none")),
        ("README", readme_text),
        ("LICENSE", info["license_name"] if info["license_present"] else "missing"),
        (".gitignore", "present" if info["gitignore_present"] else "missing"),
        ("Test files", "%d found" % info["test_count"]),
        ("Branches (local)", str(info["branch_count"])),
        ("TODO/FIXME markers", str(info["todo_count"])),
    ]
    rows_html = "\n".join(
        "<tr><th>%s</th><td>%s</td></tr>" % (esc(k), esc(v)) for k, v in rows
    )
    if info["test_examples"]:
        examples_html = "<ul>" + "".join(
            "<li>%s</li>" % esc(p) for p in info["test_examples"]
        ) + "</ul>"
    else:
        examples_html = "<p>No test files found.</p>"
    if info["largest"]:
        largest_html = "\n".join(
            "<tr><td>%s</td><td>%s</td></tr>" % (esc(human_size(s)), esc(p))
            for s, p in info["largest"]
        )
    else:
        largest_html = "<tr><td colspan=\"2\">(none)</td></tr>"
    reasons = []
    for reason in info["not_ready_reasons"]:
        reasons.append("<li>NOT READY: %s</li>" % esc(reason))
    for reason in info["note_reasons"]:
        reasons.append("<li>Note: %s</li>" % esc(reason))
    if not reasons:
        reasons.append("<li>All verdict conditions pass.</li>")
    reasons_html = "\n".join(reasons)

    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RepoVitals report - %s</title>
<style>
body { font-family: sans-serif; margin: 2em auto; max-width: 820px; padding: 0 1em; color: #222; }
table { border-collapse: collapse; width: 100%%; margin: 1em 0; }
th, td { border: 1px solid #ccc; padding: 0.4em 0.6em; text-align: left; }
th { background: #f0f0f0; }
.verdict { border: 2px solid #555; padding: 1em; margin: 1em 0; }
code { background: #f0f0f0; padding: 0.1em 0.3em; }
</style>
</head>
<body>
<h1>RepoVitals report</h1>
<p>Repo: <code>%s</code><br>Branch: <code>%s</code></p>
<h2>Checks</h2>
<table>
%s
</table>
<h2>Test file examples</h2>
%s
<h2>Largest tracked files</h2>
<table>
<tr><th>Size</th><th>Path</th></tr>
%s
</table>
<div class="verdict">
<h2>Verdict: %s</h2>
<ul>
%s
</ul>
</div>
</body>
</html>
""" % (
        esc(info["root"]),
        esc(info["root"]),
        esc(info["branch"]),
        rows_html,
        examples_html,
        largest_html,
        esc(info["verdict"]),
        reasons_html,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Pre-flight health report for a local git repo."
    )
    parser.add_argument("repo_path", nargs="?", default=".", help="path to the git repo (default: current directory)")
    parser.add_argument(
        "--html",
        dest="html_path",
        default="repovitals-report.html",
        help="path for the HTML report (default: repovitals-report.html in the current directory)",
    )
    args = parser.parse_args(argv)

    if not os.path.isdir(args.repo_path):
        print("error: %s is not a directory" % args.repo_path, file=sys.stderr)
        return 2
    # git itself may be missing; treat that as a clean error too.
    try:
        probe = subprocess.run(
            ["git", "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        if probe.returncode != 0:
            raise OSError("git failed")
    except OSError:
        print("error: git is not available on this system", file=sys.stderr)
        return 2

    info = collect(args.repo_path)
    if info is None:
        print("error: %s is not a git repository" % os.path.abspath(args.repo_path), file=sys.stderr)
        return 2

    print(render_text(info))
    try:
        with open(args.html_path, "w", encoding="utf-8") as fh:
            fh.write(render_html(info))
    except OSError as exc:
        print("error: could not write HTML report to %s: %s" % (args.html_path, exc), file=sys.stderr)
        return 2
    print("")
    print("HTML report: %s" % os.path.abspath(args.html_path))
    return 1 if info["verdict"] == "NOT READY" else 0


if __name__ == "__main__":
    sys.exit(main())
