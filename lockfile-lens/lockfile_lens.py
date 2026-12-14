#!/usr/bin/env python3
"""LockfileLens: read an npm package-lock.json and print the physical picture.

LockfileLens reports how many packages a lockfile actually installs, how
many are direct versus transitive, which package names are pinned at more
than one version, and how deep the dependency chains run, with one example
chain by name.

Read-only. The lockfile is parsed as data with the json module; nothing is
installed, fetched, or executed. Python 3 standard library only.

Input: one npm package-lock.json file (lockfileVersion 1, 2, or 3).

Usage:
    python3 lockfile_lens.py <path-to-package-lock.json>

Example:
    python3 lockfile_lens.py sample-package-lock.json
"""

import json
import sys

DEP_FIELDS = ("dependencies", "optionalDependencies", "peerDependencies")
ROOT_DEP_FIELDS = (
    "dependencies",
    "devDependencies",
    "peerDependencies",
    "optionalDependencies",
)
SIZE_FIELDS = ("size", "unpackedSize")


class LockfileError(Exception):
    """A clean, one-line error for the user."""


def package_name(path, entry):
    """Package name for an install path.

    The name is the segment after the final "node_modules/" in the path,
    which handles scoped names (@scope/pkg) and nested copies
    (node_modules/a/node_modules/b -> b). Paths with no node_modules
    segment (workspace links) fall back to the entry's own name field.
    """
    if "node_modules/" in path:
        return path.rsplit("node_modules/", 1)[1]
    if isinstance(entry, dict) and entry.get("name"):
        return entry["name"]
    return path.rsplit("/", 1)[-1]


def declared_dep_names(entry):
    names = []
    for field in DEP_FIELDS:
        deps = entry.get(field)
        if isinstance(deps, dict):
            names.extend(deps.keys())
    return names


def ancestor_prefixes(path):
    """Install-path prefixes from the package itself up to the project root."""
    prefixes = []
    prefix = path
    while True:
        prefixes.append(prefix)
        idx = prefix.rfind("/node_modules/")
        if idx == -1:
            if prefix:
                prefixes.append("")
            break
        prefix = prefix[:idx]
    return prefixes


def resolve_dep(packages, from_path, dep_name):
    """Nearest installed copy of dep_name, walking up the node_modules scopes."""
    for prefix in ancestor_prefixes(from_path):
        if prefix:
            candidate = prefix + "/node_modules/" + dep_name
        else:
            candidate = "node_modules/" + dep_name
        if candidate in packages:
            return candidate
    return None


def longest_chain(edges):
    """Longest path in a directed graph given as {node: [node, ...]}.

    Returns (length_in_nodes, [node, ...], cycle_found). A visited set
    guards the walk: an edge back onto the current stack is recorded as a
    cycle and not followed, so cyclic graphs terminate.
    """
    sys.setrecursionlimit(100000)
    state = {}  # node -> 1 (on stack) or 2 (done)
    best_len = {}
    best_next = {}
    cycle = []

    def visit(node):
        state[node] = 1
        length = 1
        nxt = None
        for target in edges.get(node, []):
            if state.get(target) == 1:
                cycle.append((node, target))
                continue
            if state.get(target, 0) == 0:
                visit(target)
            cand = best_len[target] + 1
            if cand > length:
                length = cand
                nxt = target
        best_len[node] = length
        best_next[node] = nxt
        state[node] = 2

    for node in edges:
        if state.get(node, 0) == 0:
            visit(node)

    if not best_len:
        return 0, [], bool(cycle)
    start = max(best_len, key=lambda n: best_len[n])
    chain = []
    node = start
    seen = set()
    while node is not None and node not in seen:
        seen.add(node)
        chain.append(node)
        node = best_next[node]
    return best_len[start], chain, bool(cycle)


def size_scan(entries):
    """entries: list of (name, entry_dict). Returns (found, total, [(size, name)])."""
    found = []
    for name, entry in entries:
        if not isinstance(entry, dict):
            continue
        for field in SIZE_FIELDS:
            value = entry.get(field)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                found.append((value, name))
                break
    total = sum(size for size, _ in found)
    found.sort(reverse=True)
    return found, total


def analyze_packages_map(data):
    packages = data["packages"]
    root = packages.get("", {})
    entries = {p: e for p, e in packages.items() if p != ""}
    total = len(entries)

    names = {p: package_name(p, e) for p, e in entries.items()}

    # Duplicates: one name pinned at more than one distinct version.
    versions = {}
    for path, entry in entries.items():
        version = entry.get("version") if isinstance(entry, dict) else None
        versions.setdefault(names[path], {}).setdefault(version, 0)
        versions[names[path]][version] += 1
    duplicates = {
        name: vers for name, vers in versions.items() if len(vers) > 1
    }

    # Direct vs transitive from the root entry's declared dependencies.
    direct = None
    if isinstance(root, dict):
        declared = set()
        for field in ROOT_DEP_FIELDS:
            deps = root.get(field)
            if isinstance(deps, dict):
                declared.update(deps.keys())
        installed_direct = {
            name for name in declared if "node_modules/" + name in packages
        }
        direct = len(installed_direct)
    transitive = total - direct if direct is not None else None

    # Deepest chain from declared dependencies, resolved to nearest copy.
    edges = {}
    for path, entry in entries.items():
        targets = []
        if isinstance(entry, dict):
            for dep in declared_dep_names(entry):
                target = resolve_dep(packages, path, dep)
                if target is not None and target != path:
                    targets.append(target)
        edges[path] = targets
    chain_len, chain_paths, cycle = longest_chain(edges)
    chain_names = [names[p] for p in chain_paths]

    sizes, size_total = size_scan([(names[p], e) for p, e in entries.items()])

    return {
        "format": '"packages" map (lockfileVersion 2/3 style)',
        "total": total,
        "direct": direct,
        "transitive": transitive,
        "duplicates": duplicates,
        "chain_len": chain_len,
        "chain_names": chain_names,
        "cycle": cycle,
        "sizes": sizes,
        "size_total": size_total,
    }


def analyze_v1_tree(data):
    tree = data["dependencies"]
    versions = {}
    total = 0
    sizes = []
    deepest = [0, []]

    def walk(node_map, chain):
        nonlocal total
        for name, entry in node_map.items():
            if not isinstance(entry, dict):
                continue
            total += 1
            version = entry.get("version")
            versions.setdefault(name, {}).setdefault(version, 0)
            versions[name][version] += 1
            for field in SIZE_FIELDS:
                value = entry.get(field)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    sizes.append((value, name))
                    break
            new_chain = chain + [name]
            if len(new_chain) > deepest[0]:
                deepest[0] = len(new_chain)
                deepest[1] = new_chain
            nested = entry.get("dependencies")
            if isinstance(nested, dict):
                walk(nested, new_chain)

    walk(tree, [])
    sizes.sort(reverse=True)
    duplicates = {
        name: vers for name, vers in versions.items() if len(vers) > 1
    }
    return {
        "format": '"dependencies" tree (lockfileVersion 1 style)',
        "total": total,
        "direct": None,
        "transitive": None,
        "duplicates": duplicates,
        "chain_len": deepest[0],
        "chain_names": deepest[1],
        "cycle": False,
        "sizes": sizes,
        "size_total": sum(s for s, _ in sizes),
    }


def analyze(data):
    if not isinstance(data, dict):
        raise LockfileError("unrecognized lockfile shape: top level is not an object")
    if isinstance(data.get("packages"), dict):
        result = analyze_packages_map(data)
    elif isinstance(data.get("dependencies"), dict):
        result = analyze_v1_tree(data)
    else:
        raise LockfileError(
            "unrecognized lockfile shape: no \"packages\" map and no "
            "\"dependencies\" tree found"
        )
    result["lockfile_version"] = data.get("lockfileVersion")
    result["project"] = data.get("name")
    result["project_version"] = data.get("version")
    return result


def format_report(result, source):
    lines = []
    lines.append("LockfileLens report: %s" % source)
    if result["project"]:
        lines.append(
            "Project: %s %s" % (result["project"], result["project_version"] or "")
        )
    lines.append(
        "Lockfile format: lockfileVersion %s, %s"
        % (result["lockfile_version"], result["format"])
    )
    lines.append("Total packages: %d" % result["total"])
    if result["direct"] is not None:
        lines.append("Direct packages: %d" % result["direct"])
        lines.append("Transitive packages: %d" % result["transitive"])
    else:
        lines.append(
            "Direct vs transitive: this format does not support the split "
            "(the v1 \"dependencies\" tree records installed packages, not "
            "the project's declared dependencies), so no split is reported."
        )

    duplicates = result["duplicates"]
    lines.append(
        "Duplicate packages: %d package name(s) pinned at more than one version"
        % len(duplicates)
    )
    ordered = sorted(
        duplicates.items(),
        key=lambda kv: (-len(kv[1]), -sum(kv[1].values()), kv[0]),
    )
    for name, vers in ordered:
        parts = []
        for version in sorted(vers, key=lambda v: str(v)):
            count = vers[version]
            parts.append("%s x%d" % (version, count))
        lines.append("  %s: %s" % (name, ", ".join(parts)))

    lines.append("Deepest dependency chain: %d packages" % result["chain_len"])
    if result["chain_names"]:
        lines.append("  Example chain: %s" % " -> ".join(result["chain_names"]))
    if result["cycle"]:
        lines.append("  Cycle detected in the dependency graph (noted, not followed).")
    else:
        lines.append("  Cycles: none found.")

    if result["sizes"]:
        lines.append(
            "Sizes (partial: %d of %d entries carry a size field): total %s bytes"
            % (len(result["sizes"]), result["total"], result["size_total"])
        )
        for size, name in result["sizes"][:5]:
            lines.append("  %s: %s bytes" % (name, size))
    else:
        lines.append(
            "Sizes: this lockfile carries no size data, so this report "
            "covers counts and versions only."
        )
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) != 2:
        print("error: usage: lockfile_lens.py <path-to-package-lock.json>\n"
              "LockfileLens reads one npm package-lock.json (lockfileVersion 1, 2, or 3) "
              "and prints package counts, duplicate versions, and the deepest dependency chain.\n"
              "Example: python3 lockfile_lens.py sample-package-lock.json", file=sys.stderr)
        return 2
    path = argv[1]
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except FileNotFoundError:
        print("error: file not found: %s" % path, file=sys.stderr)
        return 1
    except OSError as exc:
        print("error: cannot read %s: %s" % (path, exc.strerror or exc), file=sys.stderr)
        return 1
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        print("error: invalid JSON in %s: %s" % (path, exc), file=sys.stderr)
        return 1
    try:
        result = analyze(data)
    except LockfileError as exc:
        print("error: %s: %s" % (path, exc), file=sys.stderr)
        return 1
    sys.stdout.write(format_report(result, path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
