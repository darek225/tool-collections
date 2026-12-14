#!/usr/bin/env python3
"""LicenseLineup: an offline dependency license picture for a project.

Reads only local files. Never queries a registry or the network.

Usage:
    python3 license_lineup.py <project_dir> [--site-packages PATH]

Exit codes:
    0  successful scan
    2  usage error (bad arguments, missing directory, or no supported
       manifest found in the project directory)
"""

import json
import os
import re
import sys

try:
    import tomllib
except ImportError:  # Python before 3.11: pyproject.toml is skipped
    tomllib = None

OFFLINE_LINE = (
    "Offline only: this tool reads only local files and never queries "
    "a registry or the network."
)

PERMISSIVE_PATTERNS = [
    "mit",
    "apache-2.0",
    "apache license 2.0",
    "bsd",
    "isc",
    "python software foundation",
    "unlicense",
    "cc0",
]

COPYLEFT_PATTERNS = [
    "gpl",
    "lgpl",
    "agpl",
    "mpl",
    "epl",
    "eupl",
    "cddl",
]

BUCKET_RULES = [
    "Bucket rules:",
    "  permissive = license string matches any of MIT, Apache-2.0 / Apache License 2.0, BSD (any BSD-* variant), ISC, Python Software Foundation, Unlicense, CC0. MPL-2.0 is NOT permissive (see copyleft).",
    "  copyleft = license string matches any of GPL (any), LGPL, AGPL, MPL, EPL, EUPL, CDDL.",
    "  unknown = no local license found, or a string matching neither list (including \"SEE LICENSE IN ...\" and proprietary strings, which are labeled as found-but-unclassified with the raw string shown).",
    "  Matching is case-insensitive substring matching on a normalized string. Copyleft patterns are checked before permissive patterns.",
    "  risk watch = the strong copyleft subset of the copyleft bucket (the AGPL and GPL family; LGPL and the weaker copyleft licenses such as MPL, EPL, EUPL, and CDDL are not in it) is repeated in its own section after the Copyleft section, because those are the licenses whose source-disclosure terms reach your own code most directly.",
]


def is_strong_copyleft(license_str):
    """True for the AGPL / GPL family, False for LGPL and weaker copyleft.

    Works on the same normalized string classify() uses. "gpl" must
    not be preceded by a letter, so "lgpl" does not count, while
    "gpl-3.0", "gplv3", and "agpl-3.0" do. The spelled-out GNU
    General Public License name also counts.
    """
    if license_str is None:
        return False
    norm = " ".join(str(license_str).strip().lower().split())
    if not norm:
        return False
    if "agpl" in norm:
        return True
    if "gnu general public license" in norm:
        return True
    return re.search(r"(?<![a-z])gpl", norm) is not None


def classify(license_str):
    """Return 'permissive', 'copyleft', or 'unknown' for a found string."""
    if license_str is None:
        return "unknown"
    norm = " ".join(str(license_str).strip().lower().split())
    if not norm:
        return "unknown"
    for pat in COPYLEFT_PATTERNS:
        if pat in norm:
            return "copyleft"
    for pat in PERMISSIVE_PATTERNS:
        if pat in norm:
            return "permissive"
    return "unknown"


class Dep:
    def __init__(self, name, version, ecosystem, support="supported"):
        self.name = name
        self.version = version or ""
        self.ecosystem = ecosystem
        self.support = support
        self.license_str = None
        self.license_note = ""
        self.reason = "no local metadata found"

    def key(self):
        return (self.ecosystem, self.name.lower())


def add_dep(deps, dep):
    """Add dep, merging exact versions from lock-style sources."""
    k = dep.key()
    if k in deps:
        existing = deps[k]
        # Prefer a version that looks exact (no range characters) and
        # prefer a longer, more specific version string.
        if dep.version:
            old_exact = not any(c in existing.version for c in "^~<>=* ")
            new_exact = not any(c in dep.version for c in "^~<>=* ")
            if new_exact and not old_exact:
                existing.version = dep.version
            elif not existing.version:
                existing.version = dep.version
        return existing
    deps[k] = dep
    return dep


# ---------------------------------------------------------------- manifests

def read_package_json(project, deps, manifests):
    path = os.path.join(project, "package.json")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    manifests.append("package.json")
    for section in ("dependencies", "devDependencies"):
        entries = data.get(section)
        if isinstance(entries, dict):
            for name, spec in entries.items():
                add_dep(deps, Dep(str(name), str(spec), "npm"))


def read_package_lock(project, deps, manifests):
    path = os.path.join(project, "package-lock.json")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    manifests.append("package-lock.json")
    packages = data.get("packages")
    if isinstance(packages, dict):
        for key, entry in packages.items():
            if not key or not isinstance(entry, dict):
                continue  # the empty key is the root project itself
            if "node_modules/" not in key:
                continue
            name = key.rsplit("node_modules/", 1)[-1].strip("/")
            if not name:
                continue
            version = entry.get("version")
            add_dep(deps, Dep(name, str(version) if version else "", "npm"))
    # Older lockfile format: top-level "dependencies" object.
    legacy = data.get("dependencies")
    if isinstance(legacy, dict):
        for name, entry in legacy.items():
            if isinstance(entry, dict) and entry.get("version"):
                add_dep(deps, Dep(str(name), str(entry["version"]), "npm"))


def parse_requirement_name(line):
    """Extract a package name from a requirements.txt requirement line."""
    line = line.strip()
    # Strip environment markers and extras.
    line = line.split(";", 1)[0].strip()
    line = re.sub(r"\[.*?\]", "", line)
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", line)
    if not m:
        return None, ""
    name = m.group(1)
    rest = line[m.end():].strip()
    return name, rest


def read_requirements(project, deps, manifests, undetermined):
    path = os.path.join(project, "requirements.txt")
    if not os.path.isfile(path):
        return
    manifests.append("requirements.txt")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("--editable") or line.startswith("-e "):
            target = line.split(None, 1)[-1] if " " in line else line
            name = None
            m = re.search(r"[#&]egg=([A-Za-z0-9._-]+)", target)
            if m:
                name = m.group(1)
            else:
                base = target.rstrip("/").rsplit("/", 1)[-1]
                base = re.sub(r"\.git$", "", base)
                name = base or "editable-install"
            dep = add_dep(deps, Dep(name, "", "pip"))
            undetermined.add(dep.key())
            continue
        if line.startswith("-"):
            continue  # option lines such as -r, --index-url, --find-links
        if " #" in line:
            line = line.split(" #", 1)[0].strip()
        name, spec = parse_requirement_name(line)
        if not name:
            continue
        version = spec if spec else ""
        # Keep the spec as written after the name, trimmed.
        raw_spec = line[len(name):].strip() if line.lower().startswith(name.lower()) else spec
        raw_spec = re.sub(r"\[.*?\]", "", raw_spec).split(";", 1)[0].strip()
        add_dep(deps, Dep(name, raw_spec if raw_spec else version, "pip"))


def read_pipfile(project, deps, manifests):
    path = os.path.join(project, "Pipfile")
    if not os.path.isfile(path):
        return
    manifests.append("Pipfile")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    in_packages = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("["):
            in_packages = line.lower().startswith("[packages]")
            continue
        if not in_packages or not line or line.startswith("#"):
            continue
        m = re.match(r'^"?([A-Za-z0-9._-]+)"?\s*=\s*(.+)$', line)
        if m:
            name = m.group(1)
            spec = m.group(2).strip().strip('"').strip("'")
            if spec.startswith("{"):
                vm = re.search(r'version\s*=\s*"([^"]*)"', spec)
                spec = vm.group(1) if vm else spec
            add_dep(deps, Dep(name, spec, "pip"))


def read_pipfile_lock(project, deps, manifests):
    path = os.path.join(project, "Pipfile.lock")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    manifests.append("Pipfile.lock")
    for section in ("default", "develop"):
        entries = data.get(section)
        if isinstance(entries, dict):
            for name, entry in entries.items():
                version = ""
                if isinstance(entry, dict):
                    version = str(entry.get("version", "")).lstrip("=")
                add_dep(deps, Dep(str(name), version, "pip"))


def read_cargo_toml(project, deps, manifests):
    path = os.path.join(project, "Cargo.toml")
    if not os.path.isfile(path):
        return
    manifests.append("Cargo.toml (best-effort)")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    in_deps = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("["):
            in_deps = line.lower() in ("[dependencies]", "[dev-dependencies]",
                                       "[build-dependencies]")
            continue
        if not in_deps or not line or line.startswith("#"):
            continue
        m = re.match(r'^([A-Za-z0-9_-]+)\s*=\s*(.+)$', line)
        if m:
            name, spec = m.group(1), m.group(2).strip()
            vm = re.search(r'version\s*=\s*"([^"]*)"', spec)
            version = vm.group(1) if vm else spec.strip('"').strip("'")
            add_dep(deps, Dep(name, version, "cargo", support="best-effort"))


def read_go_mod(project, deps, manifests):
    path = os.path.join(project, "go.mod")
    if not os.path.isfile(path):
        return
    manifests.append("go.mod (best-effort)")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    in_require = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("require ("):
            in_require = True
            continue
        if in_require and line == ")":
            in_require = False
            continue
        candidate = None
        if in_require and line:
            candidate = line
        elif line.startswith("require ") and "(" not in line:
            candidate = line[len("require "):].strip()
        if candidate:
            candidate = candidate.split("//", 1)[0].strip()
            parts = candidate.split()
            if len(parts) >= 1:
                version = parts[1] if len(parts) >= 2 else ""
                add_dep(deps, Dep(parts[0], version, "go", support="best-effort"))


def read_pyproject(project, deps, manifests):
    path = os.path.join(project, "pyproject.toml")
    if not os.path.isfile(path) or tomllib is None:
        return
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    manifests.append("pyproject.toml")
    project_table = data.get("project")
    if isinstance(project_table, dict):
        entry_lists = []
        entries = project_table.get("dependencies")
        if isinstance(entries, list):
            entry_lists.append(entries)
        optional = project_table.get("optional-dependencies")
        if isinstance(optional, dict):
            for group in optional.values():
                if isinstance(group, list):
                    entry_lists.append(group)
        for entry_list in entry_lists:
            for entry in entry_list:
                if not isinstance(entry, str):
                    continue
                name, spec = parse_requirement_name(entry)
                if name:
                    add_dep(deps, Dep(name, spec.strip(), "pip"))
    tool = data.get("tool")
    poetry = tool.get("poetry") if isinstance(tool, dict) else None
    if isinstance(poetry, dict):
        for section in ("dependencies", "dev-dependencies"):
            entries = poetry.get(section)
            if isinstance(entries, dict):
                for name, spec in entries.items():
                    if str(name).lower() == "python":
                        continue  # the interpreter constraint, not a package
                    if isinstance(spec, dict):
                        version = str(spec.get("version", ""))
                    else:
                        version = str(spec)
                    add_dep(deps, Dep(str(name), version, "pip"))


def _yarn_key_name(key):
    """Package name from one yarn.lock entry key such as
    '"@scope/name@^1.0.0"', 'name@npm:^1.0.0', or 'name@^1.0.0'."""
    key = key.strip().strip('"').strip("'")
    at = key.rfind("@")
    if at > 0:
        return key[:at]
    return key


def read_yarn_lock(project, deps, manifests):
    path = os.path.join(project, "yarn.lock")
    if not os.path.isfile(path):
        return
    manifests.append("yarn.lock")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    names = []
    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "\t")) and raw.rstrip().endswith(":"):
            header = raw.rstrip()[:-1]
            if header.startswith("__metadata"):
                names = []
                continue
            names = [_yarn_key_name(part) for part in header.split(", ")]
            continue
        m = re.match(r'^\s+version[: ]+"?([^"\s]+)"?\s*$', raw)
        if m and names:
            for name in names:
                if name:
                    add_dep(deps, Dep(name, m.group(1), "npm"))
            names = []


def read_pnpm_lock(project, deps, manifests):
    path = os.path.join(project, "pnpm-lock.yaml")
    if not os.path.isfile(path):
        return
    manifests.append("pnpm-lock.yaml")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    in_packages = False
    for raw in lines:
        if raw.strip() == "packages:":
            in_packages = True
            continue
        if in_packages and raw and not raw.startswith((" ", "\t")):
            break  # the next top-level section (snapshots, importers done above)
        if not in_packages:
            continue
        m = re.match(r"^\s+/?(.+):\s*$", raw)
        if not m:
            continue
        key = m.group(1).strip().strip("'").strip('"')
        key = re.sub(r"\([^)]*\)$", "", key)  # peer-dependency suffix
        at = key.rfind("@")
        if at <= 0:
            continue
        name, version = key[:at], key[at + 1:]
        if name and version:
            add_dep(deps, Dep(name, version, "npm"))


def read_composer_json(project, deps, manifests):
    path = os.path.join(project, "composer.json")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    manifests.append("composer.json (best-effort)")
    for section in ("require", "require-dev"):
        entries = data.get(section)
        if isinstance(entries, dict):
            for name, spec in entries.items():
                lowered = str(name).lower()
                if lowered in ("php", "hhvm") or lowered.startswith(
                        ("ext-", "lib-")):
                    continue  # platform requirements, not packages
                add_dep(deps, Dep(str(name), str(spec), "composer",
                                  support="best-effort"))


def read_gemfile(project, deps, manifests):
    path = os.path.join(project, "Gemfile")
    if not os.path.isfile(path):
        return
    manifests.append("Gemfile (best-effort)")
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"""^gem\s+["']([^"']+)["']\s*(?:,\s*["']([^"']*)["'])?""",
                     line)
        if m:
            add_dep(deps, Dep(m.group(1), m.group(2) or "", "ruby",
                              support="best-effort"))


# ------------------------------------------------------------ license lookup

def npm_license(project, name):
    """Return (license_str_or_None, note, found_metadata_bool)."""
    pkg_dir = os.path.join(project, "node_modules", *name.split("/"))
    pkg_json = os.path.join(pkg_dir, "package.json")
    license_file = ""
    if os.path.isdir(pkg_dir):
        for candidate in os.listdir(pkg_dir):
            if candidate.upper().startswith(("LICENSE", "COPYING", "LICENCE")):
                license_file = candidate
                break
    if not os.path.isfile(pkg_json):
        return None, "", False
    try:
        with open(pkg_json, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None, "", True
    note = ""
    if license_file:
        note = "license file present: " + license_file
    lic = data.get("license")
    if isinstance(lic, str) and lic.strip():
        return lic.strip(), note, True
    if isinstance(lic, dict) and lic.get("type"):
        return str(lic["type"]).strip(), note, True
    licenses = data.get("licenses")
    if isinstance(licenses, list) and licenses:
        parts = []
        for item in licenses:
            if isinstance(item, dict) and item.get("type"):
                parts.append(str(item["type"]))
            elif isinstance(item, str):
                parts.append(item)
        if parts:
            return " OR ".join(parts), note, True
    return None, note, True


def normalize_name(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def find_site_packages(project, extra):
    found = []
    if extra:
        found.append(extra)
    for root, dirs, _files in os.walk(project):
        # Do not descend into node_modules while hunting for venvs.
        if "node_modules" in root.split(os.sep):
            dirs[:] = []
            continue
        base = os.path.basename(root)
        if base == "site-packages":
            found.append(root)
            dirs[:] = []
    # Also catch .venv / venv layouts even if walk order differs.
    for venv_name in (".venv", "venv"):
        venv_dir = os.path.join(project, venv_name)
        if os.path.isdir(venv_dir):
            for root, dirs, _files in os.walk(venv_dir):
                if os.path.basename(root) == "site-packages" and root not in found:
                    found.append(root)
                    dirs[:] = []
    return found


def parse_metadata(text):
    license_field = ""
    expression = ""
    classifiers = []
    current_key = None
    for line in text.splitlines():
        if line.startswith((" ", "\t")) and current_key == "classifier":
            continue
        if ":" not in line:
            current_key = None
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        current_key = key
        if key == "license":
            license_field = value
        elif key == "license-expression":
            expression = value
        elif key == "classifier" and "license :: osi approved ::" in value.lower():
            classifiers.append(value)
    if expression and expression.upper() != "UNKNOWN":
        return expression, "License-Expression"
    if license_field and license_field.upper() != "UNKNOWN":
        return license_field, "License"
    if classifiers:
        raw = classifiers[0]
        m = re.search(r"License :: OSI Approved ::\s*(.+)$", raw, re.IGNORECASE)
        if m:
            # Return the classifier text exactly as found; the bucket
            # rules are then applied to that string like any other.
            return m.group(1).strip(), "Classifier"
    if license_field:
        return license_field, "License"
    return None, ""


def pip_license(site_packages_dirs, name):
    """Return (license_str_or_None, note, found_metadata_bool)."""
    wanted = normalize_name(name)
    for sp in site_packages_dirs:
        if not os.path.isdir(sp):
            continue
        try:
            entries = os.listdir(sp)
        except OSError:
            continue
        for entry in entries:
            if not entry.lower().endswith(".dist-info"):
                continue
            dist_name = entry[: -len(".dist-info")].rsplit("-", 1)[0]
            if normalize_name(dist_name) != wanted:
                continue
            meta = os.path.join(sp, entry, "METADATA")
            if not os.path.isfile(meta):
                return None, "", True
            try:
                text = open(meta, encoding="utf-8", errors="replace").read()
            except OSError:
                return None, "", True
            value, source = parse_metadata(text)
            if value:
                return value, "from " + entry + "/METADATA (" + source + ")", True
            return None, "METADATA found in " + entry + " with no license field", True
    return None, "", False


# -------------------------------------------------------------------- main

def scan(project, extra_site_packages):
    deps = {}
    manifests = []
    undetermined = set()
    read_package_json(project, deps, manifests)
    read_package_lock(project, deps, manifests)
    read_requirements(project, deps, manifests, undetermined)
    read_pipfile(project, deps, manifests)
    read_pipfile_lock(project, deps, manifests)
    read_cargo_toml(project, deps, manifests)
    read_go_mod(project, deps, manifests)
    read_pyproject(project, deps, manifests)
    read_yarn_lock(project, deps, manifests)
    read_pnpm_lock(project, deps, manifests)
    read_composer_json(project, deps, manifests)
    read_gemfile(project, deps, manifests)
    if not manifests:
        return None, []
    site_packages = find_site_packages(project, extra_site_packages)
    dep_list = sorted(deps.values(), key=lambda d: (d.ecosystem, d.name.lower()))
    for dep in dep_list:
        if dep.key() in undetermined:
            dep.reason = "editable install in requirements.txt; version and license undetermined"
            continue
        if dep.ecosystem == "npm":
            lic, note, found = npm_license(project, dep.name)
            dep.license_note = note
            if lic:
                dep.license_str = lic
            elif found:
                dep.reason = "node_modules package found but no license field"
            else:
                dep.reason = "no local metadata found (no node_modules entry)"
        elif dep.ecosystem == "pip":
            lic, note, found = pip_license(site_packages, dep.name)
            dep.license_note = note
            if lic:
                dep.license_str = lic
            elif found:
                dep.reason = "dist-info METADATA found but no license field"
            else:
                dep.reason = "no local metadata found (no dist-info in local site-packages)"
        else:
            dep.reason = ("no local license lookup for best-effort ecosystem "
                          + dep.ecosystem)
    return dep_list, manifests


def main(argv):
    args = [a for a in argv[1:]]
    extra_site_packages = None
    positional = []
    i = 0
    while i < len(args):
        if args[i] == "--site-packages":
            if i + 1 >= len(args):
                print("error: --site-packages requires a path", file=sys.stderr)
                return 2
            extra_site_packages = args[i + 1]
            i += 2
        elif args[i] in ("-h", "--help"):
            print("usage: python3 license_lineup.py <project_dir> [--site-packages PATH]")
            return 0
        elif args[i].startswith("-"):
            print("error: unknown option: " + args[i], file=sys.stderr)
            return 2
        else:
            positional.append(args[i])
            i += 1
    if len(positional) != 1:
        print("error: usage: python3 license_lineup.py <project_dir> [--site-packages PATH]",
              file=sys.stderr)
        return 2
    project = positional[0]
    if not os.path.isdir(project):
        print("error: project directory not found: " + project, file=sys.stderr)
        return 2
    try:
        result, manifests = scan(project, extra_site_packages)
    except Exception as exc:  # keep errors clean, no traceback
        print("error: scan failed: " + str(exc), file=sys.stderr)
        return 2
    if result is None:
        print("error: no supported manifest found in: " + project, file=sys.stderr)
        return 2

    buckets = {"permissive": [], "copyleft": [], "unknown": []}
    for dep in result:
        bucket = classify(dep.license_str)
        if dep.license_str and bucket == "unknown":
            dep.reason = "found but unclassified"
        buckets[bucket].append((dep, bucket))

    found_count = sum(1 for d in result if d.license_str)
    total = len(result)

    out = []
    out.append("LicenseLineup report for: " + os.path.abspath(project))
    out.append(OFFLINE_LINE)
    out.append("Manifests found: " + ", ".join(manifests))
    out.append("Declared dependencies: " + str(total))
    out.append("")
    out.extend(BUCKET_RULES)
    out.append("")
    out.append("Coverage: %d of %d declared dependencies have a locally found license."
               % (found_count, total))
    out.append("")
    def dep_line(dep, bucket_name):
        version = dep.version if dep.version else "(version unknown)"
        eco = dep.ecosystem
        if dep.support == "best-effort":
            eco += ", best-effort"
        if dep.license_str:
            lic_text = dep.license_str
        else:
            lic_text = "(none found)"
        line = "  - %s | version: %s | ecosystem: %s | license: %s" % (
            dep.name, version, eco, lic_text)
        if dep.license_note:
            line += " | note: " + dep.license_note
        if bucket_name == "unknown":
            line += " | reason: " + dep.reason
        return line

    strong = [dep for dep, _b in buckets["copyleft"]
              if is_strong_copyleft(dep.license_str)]
    for bucket_name, title in (("permissive", "Permissive"),
                               ("copyleft", "Copyleft"),
                               ("unknown", "Unknown")):
        items = buckets[bucket_name]
        out.append("== %s (%d) ==" % (title, len(items)))
        if not items:
            out.append("  (none)")
        for dep, _b in items:
            out.append(dep_line(dep, bucket_name))
        out.append("")
        if bucket_name == "copyleft":
            out.append("== Strong copyleft (risk watch) (%d) ==" % len(strong))
            out.append("  Subset of the Copyleft section above: AGPL and GPL "
                       "family licenses, grouped on their own because their "
                       "source-disclosure terms reach your own code most "
                       "directly. LGPL and the weaker copyleft licenses are "
                       "not repeated here.")
            if not strong:
                out.append("  (none)")
            for dep in strong:
                out.append(dep_line(dep, "copyleft"))
            out.append("")
    out.append("Summary: permissive=%d copyleft=%d unknown=%d total=%d coverage=%d/%d"
               % (len(buckets["permissive"]), len(buckets["copyleft"]),
                  len(buckets["unknown"]), total, found_count, total))
    print("\n".join(out).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
