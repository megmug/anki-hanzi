"""Check that the migration packages of the add-on stay independent of each other."""

from __future__ import annotations

import ast
import re
from itertools import pairwise
from pathlib import Path

PACKAGE_NAME_RE = re.compile(r"(?:from_(?P<start>[0-9a-f]{7}))?_?(?:to_(?P<end>[0-9a-f]{7}))?")
SHARED = "shared"
INTERFACE = "interface"


def imported_modules(path: Path, root: Path) -> set[str]:
    """Return the modules inside the root directory that a file imports, such as "shared.records"."""
    package = path.relative_to(root).parent.parts
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            parent = package[: len(package) - node.level + 1]
            targets = [node.module] if node.module else [alias.name for alias in node.names]
            modules.update(".".join([*parent, target]) for target in targets)
    return modules


def check_package_ranges(packages: list[str], ordered_packages: list[str], builds: list[str]) -> None:
    """Check that the packages are listed in order and cover all builds without a gap, such as to_X, from_X_to_Y, from_Y."""
    if sorted(ordered_packages) != packages:
        raise ValueError(f"PACKAGES must list the migration packages {packages}, but lists {ordered_packages}")
    ranges: list[tuple[str | None, str | None]] = []
    for package in ordered_packages:
        match = PACKAGE_NAME_RE.fullmatch(package)
        if match is None or package.startswith("_"):
            raise ValueError(f"The name of the migration package {package} does not tell its builds")
        ranges.append((match["start"], match["end"]))
    if ranges[0][0] or ranges[-1][1] or any(end is None or end != start for (_, end), (start, _) in pairwise(ranges)):
        raise ValueError(f"The migration packages do not cover all builds one after the other: {ordered_packages}")

    ends = [end for _, end in ranges if end]
    if ends != [build for build in builds if build in ends]:
        raise ValueError(
            f"The builds that end the migration packages are missing in the Git history or not in order: {ends}"
        )


def check_migrations(root: Path, builds: list[str]) -> None:
    files = {path: imported_modules(path, root) for path in sorted(root.glob("*/*.py"))}
    packages = sorted({path.parent.name for path in files} - {SHARED})
    listed = re.search(
        r"^PACKAGES = \((.*?)\)$", (root / "__init__.py").read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL
    )
    check_package_ranges(packages, re.findall(r"\w+", listed[1]) if listed else [], builds)

    for path, modules in files.items():
        for module in modules:
            if module.split(".")[0] not in {path.parent.name, SHARED, INTERFACE}:
                raise ValueError(f"{path.relative_to(root)} must not use {module} of another migration package")

    shared_modules = {f"{SHARED}.{path.stem}": path for path in files if path.parent.name == SHARED}
    users: dict[str, set[str]] = {module: set() for module in shared_modules}
    for package in packages:
        pending = {module for path, modules in files.items() if path.parent.name == package for module in modules}
        while pending:
            module = pending.pop()
            if module in users and package not in users[module]:
                users[module].add(package)
                pending |= files[shared_modules[module]]

    for module, path in shared_modules.items():
        if path.stem == "__init__":
            continue
        if len(users[module]) < 2:
            raise ValueError(f"{path.relative_to(root)} is not shared, move it to the migration package that uses it")
        expected = f"Used by: {', '.join(sorted(users[module]))}"
        if expected not in path.read_text(encoding="utf-8").splitlines():
            raise ValueError(f'{path.relative_to(root)} must contain the line "{expected}"')
