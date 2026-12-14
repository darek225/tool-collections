#!/usr/bin/env python3
"""ReadmeFreshness: check a project's README for stale references.

Two tiers, reported separately:
  EXACT (mechanical): missing referenced file paths, version mismatches.
  BEST-EFFORT (heuristic): commands in fenced code blocks not found.

Read-only. Exit 1 if the EXACT tier has any finding, else 0.
Exit 2 on a clean usage / missing-README error.
Standard library only.
"""
import json
import os
import re
import shutil
import subprocess
import sys

README_NAMES = ["README.md", "README", "readme.md", "Readme.md", "README.txt"]

KNOWN_EXTS = {
    ".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".csv",
    ".html", ".htm", ".css", ".js", ".ts", ".tsx", ".jsx", ".sh",
    ".bash", ".cfg", ".ini", ".xml", ".png", ".jpg", ".jpeg", ".gif",
    ".svg", ".pdf", ".zip", ".log", ".rs", ".go", ".java", ".c",
    ".cpp", ".h", ".rb", ".pl", ".sql", ".r", ".lua",
}

VERSION_RE = re.compile(r"\bv?(\d+\.\d+\.\d+)\b")

# Shell builtins / keywords and common non-shell starters that are never
# external binaries worth reporting in the best-effort tier.
SKIP_TOKENS = {
    "cd", "echo", "export", "source", ".", "set", "unset", "alias",
    "if", "then", "else", "elif", "fi", "for", "while", "until", "do",
    "done", "case", "esac", "test", "[", "[[", "return", "exit",
    "import", "from", "def", "class", "print", "pass", "with", "as",
    "try", "except", "finally", "raise", "lambda", "function",
    "select", "in", "and", "or", "not", "is", "None", "True", "False",
    "#", "//", "/*",
}


def find_readme(root):
    for name in README_NAMES:
        p = os.path.join(root, name)
        if os.path.isfile(p):
            return p
    return None


def is_path_shaped(span):
    """Decide whether a backtick span is a relative path reference."""
    s = span.strip()
    if not s:
        return False
    if any(c in s for c in " \t"):
        return False
    if "://" in s or s.startswith(("http:", "https:", "mailto:")):
        return False
    if s.startswith("-"):  # flag
        return False
    if s.startswith(("/", "~")):  # absolute or home path, not relative
        return False
    if any(c in s for c in "<>\"'|=*?{}"):
        return False
    if "..." in s:  # ellipsis example, not a literal path
        return False
    if s.startswith(".") and not s.startswith(("./", "../")):
        return False  # bare extension like .html, or a hidden-name fragment
    if ":" in s:  # host:port, drive, or key:value fragment
        return False
    if "/" in s:
        return True
    _, ext = os.path.splitext(s)
    return ext.lower() in KNOWN_EXTS and len(s) > len(ext)


def clean_ref(raw):
    s = raw.strip().strip("<>")
    s = s.split("#", 1)[0]
    s = s.split()[0] if s.split() else s
    return s.rstrip(".,;:")


def extract_path_refs(lines):
    """Yield (line_no, path, kind) for backtick spans and markdown links."""
    refs = []
    in_fence = False
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for m in re.finditer(r"`([^`]+)`", line):
            span = m.group(1)
            if is_path_shaped(span):
                refs.append((i, clean_ref(span), "backtick"))
        for m in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", line):
            target = m.group(1).strip()
            if not target:
                continue
            low = target.lower()
            if low.startswith(("http://", "https://", "mailto:", "#", "//")):
                continue
            target = clean_ref(target)
            if not target or "://" in target:
                continue
            refs.append((i, target, "link"))
    # de-duplicate identical (line, path) pairs, keep first kind
    seen = set()
    out = []
    for item in refs:
        key = (item[0], item[1])
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def check_paths(root, lines):
    findings = []
    for line_no, path, kind in extract_path_refs(lines):
        candidate = os.path.normpath(os.path.join(root, path))
        if not os.path.exists(candidate):
            findings.append((line_no, path, kind))
    return findings


# ---------------- version check (EXACT) ----------------

def readme_versions(lines):
    """Return list of (line_no, version) distinct, in first-seen order."""
    found = []
    seen = set()
    for i, line in enumerate(lines, 1):
        low = line.lower()
        if "shields.io" in low or "badge" in low or line.lstrip().startswith("[!["):
            continue
        # Strip URLs so a version inside a link target is not counted.
        text = re.sub(r"https?://\S+", "", line)
        for m in VERSION_RE.finditer(text):
            v = m.group(1)
            if v not in seen:
                seen.add(v)
                found.append((i, v))
    return found


def version_source(root):
    """Return (version, source_label) or (None, None). Priority order fixed."""
    vf = os.path.join(root, "VERSION")
    if os.path.isfile(vf):
        try:
            text = open(vf, encoding="utf-8", errors="replace").read()
        except OSError:
            text = ""
        m = VERSION_RE.search(text)
        if m:
            return m.group(1), "VERSION file"
    pj = os.path.join(root, "package.json")
    if os.path.isfile(pj):
        try:
            data = json.load(open(pj, encoding="utf-8", errors="replace"))
            v = data.get("version")
            if isinstance(v, str):
                m = VERSION_RE.search(v)
                if m:
                    return m.group(1), "package.json"
        except (OSError, ValueError):
            pass
    pp = os.path.join(root, "pyproject.toml")
    if os.path.isfile(pp):
        try:
            text = open(pp, encoding="utf-8", errors="replace").read()
        except OSError:
            text = ""
        m = re.search(r"(?m)^\s*version\s*=\s*\"([^\"]+)\"", text)
        if m:
            vm = VERSION_RE.search(m.group(1))
            if vm:
                return vm.group(1), "pyproject.toml"
    if os.path.isdir(os.path.join(root, ".git")):
        try:
            r = subprocess.run(
                ["git", "-C", root, "tag", "--sort=-v:refname"],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                for tag in r.stdout.splitlines():
                    m = VERSION_RE.search(tag.strip())
                    if m:
                        return m.group(1), "newest git tag"
        except (OSError, subprocess.SubprocessError):
            pass
    return None, None


def check_version(root, lines):
    """Return (findings, note). findings: list of strings."""
    stated = readme_versions(lines)
    if not stated:
        return [], "no version stated in README (version check skipped)"
    src_v, src_label = version_source(root)
    if src_v is None:
        versions = ", ".join(v for _, v in stated)
        return [], (
            "no version source found (README states %s; not a finding)" % versions
        )
    findings = []
    for line_no, v in stated:
        if v != src_v:
            findings.append(
                "line %d: README states version %s but %s says %s"
                % (line_no, v, src_label, src_v)
            )
    if not findings:
        return [], "README version matches %s (%s)" % (src_label, src_v)
    return findings, "version source: %s (%s)" % (src_label, src_v)


# ---------------- commands check (BEST-EFFORT) ----------------

def fenced_lines(lines):
    in_fence = False
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            yield i, line


def check_commands(root, lines):
    """Return list of (line_no, command), de-duplicated by command."""
    findings = []
    seen = set()
    prev_continues = False
    for line_no, raw in fenced_lines(lines):
        stripped = raw.strip()
        continued = prev_continues
        prev_continues = stripped.endswith("\\")
        if not stripped or stripped.startswith("#"):
            continue
        if continued:
            continue
        if raw[:1] in (" ", "\t") and stripped.startswith(("-", "--")):
            continue  # indented flag continuation of a previous command
        if stripped.startswith(("\\", "|", ">", "&&", "||", ";")):
            continue
        if stripped.startswith("$ "):
            stripped = stripped[2:].lstrip()
        if stripped.startswith("sudo "):
            stripped = stripped[5:].lstrip()
        token = stripped.split()[0] if stripped.split() else ""
        if not token:
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token):
            continue  # assignment line
        if token in SKIP_TOKENS:
            continue
        if any(c in token for c in "();:{}\"'`"):
            continue
        if token in seen:
            continue
        seen.add(token)
        if shutil.which(token) is not None:
            continue
        candidate = os.path.normpath(os.path.join(root, token))
        if os.path.exists(candidate):
            continue
        # A bare name that is a file elsewhere in the project tree root
        # listing was covered above; also accept ./name style via candidate.
        findings.append((line_no, token))
    return findings


# ---------------- main ----------------

def main(argv):
    if len(argv) != 2:
        print("error: usage: python3 readme_freshness.py <project-folder>",
              file=sys.stderr)
        return 2
    root = argv[1]
    if not os.path.isdir(root):
        print("error: not a folder: %s" % root, file=sys.stderr)
        return 2
    readme = find_readme(root)
    if readme is None:
        print("error: no README found in %s (looked for %s)"
              % (root, ", ".join(README_NAMES)), file=sys.stderr)
        return 2
    try:
        text = open(readme, encoding="utf-8", errors="replace").read()
    except OSError as e:
        print("error: cannot read %s: %s" % (readme, e), file=sys.stderr)
        return 2
    lines = text.splitlines()

    path_findings = check_paths(root, lines)
    version_findings, version_note = check_version(root, lines)
    exact_count = len(path_findings) + len(version_findings)

    command_findings = check_commands(root, lines)

    out = []
    out.append("ReadmeFreshness report for %s" % os.path.abspath(root))
    out.append("README: %s" % os.path.basename(readme))
    out.append("")
    out.append("== EXACT TIER ==")
    out.append("Missing referenced paths:")
    if path_findings:
        for line_no, path, kind in path_findings:
            out.append("  line %d: %s (%s reference)" % (line_no, path, kind))
    else:
        out.append("  none")
    out.append("Version check: %s" % version_note)
    if version_findings:
        for f in version_findings:
            out.append("  %s" % f)
    out.append("Exact findings: %d (missing paths: %d, version mismatches: %d)"
               % (exact_count, len(path_findings), len(version_findings)))
    out.append("")
    out.append("== BEST-EFFORT TIER ==")
    out.append("Commands in fenced code blocks not found on PATH or in the project:")
    if command_findings:
        for line_no, cmd in command_findings:
            out.append("  line %d: %s" % (line_no, cmd))
    else:
        out.append("  none")
    out.append("Best-effort findings: %d" % len(command_findings))
    out.append("")
    out.append("Exit code rule: exit 1 only when the EXACT tier has a finding; "
               "best-effort findings never change the exit code.")
    print("\n".join(out))
    return 1 if exact_count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
