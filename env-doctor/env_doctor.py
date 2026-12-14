#!/usr/bin/env python3
"""EnvDoctor: report which environment variables a project expects.

Scans source files for environment variable reads, compares them with the
names defined in the project's .env file, and reports:
  - expected variables, and where each is read
  - variables the code needs that .env does not define (missing)
  - variables .env defines that no code reads (unused)
  - variables read with a fallback default (marked optional)

Values are never read or printed. Only names. Stdlib only.

Usage: python3 env_doctor.py [PROJECT_DIR] [--env PATH]
Exit: 0 when nothing required is missing, 1 when a required variable is
missing, 2 on usage errors.
"""

import os
import re
import sys

SOURCE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rb", ".php"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next"}

# (pattern, group_with_name, has_default_group_or_None)
PATTERNS = [
    # Python: os.environ["X"], environ["X"]
    (re.compile(r"""environ\[\s*['"]([A-Z][A-Z0-9_]*)['"]\s*\]"""), False),
    # Python: os.environ.get("X") / os.getenv("X") with optional default
    (re.compile(r"""(?:environ\.get|getenv)\(\s*['"]([A-Z][A-Z0-9_]*)['"]\s*(,[^)]*)?\)"""), True),
    # JS/TS: process.env.X and process.env["X"]
    (re.compile(r"""process\.env\.([A-Z][A-Z0-9_]*)"""), False),
    (re.compile(r"""process\.env\[\s*['"]([A-Z][A-Z0-9_]*)['"]\s*\]"""), False),
    # Go: os.Getenv("X"), Ruby: ENV["X"] / ENV.fetch("X")
    (re.compile(r"""(?:Getenv|ENV\.fetch)\(\s*['"]([A-Z][A-Z0-9_]*)['"]"""), False),
    (re.compile(r"""ENV\[\s*['"]([A-Z][A-Z0-9_]*)['"]\s*\]"""), False),
    # PHP: getenv("X"), $_ENV["X"]
    (re.compile(r"""(?:getenv|_ENV)\s*\(?\s*\[?\s*['"]([A-Z][A-Z0-9_]*)['"]"""), False),
]

VAR_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def find_reads(root):
    """Return {name: {"files": set, "has_default": bool}}"""
    reads = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if os.path.splitext(fn)[1] not in SOURCE_EXTS:
                continue
            path = os.path.join(dirpath, fn)
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue
            rel = os.path.relpath(path, root)
            for pattern, default_aware in PATTERNS:
                for m in pattern.finditer(text):
                    name = m.group(1)
                    entry = reads.setdefault(name, {"files": set(), "has_default": False})
                    entry["files"].add(rel)
                    if default_aware and m.group(2):
                        entry["has_default"] = True
    return reads


def parse_env_names(path):
    names = []
    if not path or not os.path.isfile(path):
        return names
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):]
            if "=" not in line:
                continue
            name = line.split("=", 1)[0].strip()
            if VAR_NAME.match(name):
                names.append(name)
    return names


def main(argv):
    args = argv[1:]
    env_path = None
    positional = []
    i = 0
    while i < len(args):
        if args[i] == "--env" and i + 1 < len(args):
            env_path = args[i + 1]
            i += 2
        elif args[i] in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        else:
            positional.append(args[i])
            i += 1
    if len(positional) > 1:
        print("error: expected at most one project directory", file=sys.stderr)
        return 2
    root = os.path.abspath(positional[0]) if positional else os.getcwd()
    if not os.path.isdir(root):
        print("error: not a directory: %s" % root, file=sys.stderr)
        return 2
    if env_path is None:
        env_path = os.path.join(root, ".env")

    reads = find_reads(root)
    defined = set(parse_env_names(env_path))
    env_exists = os.path.isfile(env_path)

    missing_required = []
    missing_optional = []
    print("EnvDoctor: %s" % root)
    print(".env: %s" % (env_path if env_exists else "%s (not found)" % env_path))
    print("")
    if not reads:
        print("No environment variable reads found in source files.")
    else:
        print("Expected by code (%d):" % len(reads))
        for name in sorted(reads):
            info = reads[name]
            files = ", ".join(sorted(info["files"]))
            if name in defined:
                state = "defined"
            elif info["has_default"]:
                state = "not in .env, has a code default (optional)"
                missing_optional.append(name)
            else:
                state = "MISSING from .env"
                missing_required.append(name)
            suffix = ", default in code" if info["has_default"] and name in defined else ""
            print("  %s - %s%s [%s]" % (name, state, suffix, files))
    unused = sorted(defined - set(reads))
    if unused:
        print("")
        print("Defined in .env but never read (%d):" % len(unused))
        for name in unused:
            print("  %s" % name)
    print("")
    print("Summary: %d expected, %d defined, %d missing required, %d optional missing, %d unused"
          % (len(reads), len(defined), len(missing_required), len(missing_optional), len(unused)))
    return 1 if missing_required else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
