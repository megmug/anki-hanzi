"""Plan the steps from the build of a deck to the build of a package."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .migrations import PACKAGES, Migration


@dataclass(frozen=True)
class BuildInfo:
    build_id: str
    # The commit times by build, oldest first.
    builds: dict[str, int]
    releases: dict[str, str]


@dataclass(frozen=True)
class Step:
    from_build: str
    to_build: str
    migration: Migration

    def __str__(self) -> str:
        return f"{self.from_build} -> {self.to_build}, {self.migration.name}"


@dataclass(frozen=True)
class Route:
    steps: list[Step] = field(default_factory=list)
    problem: str | None = None


@cache
def build_info() -> BuildInfo:
    """Return the build of this add-on, all builds up to it, and the names of the released ones."""
    return BuildInfo(**json.loads((Path(__file__).parent / "build_info.json").read_text(encoding="utf-8")))


def plan_route(source: str | None, target: str | None) -> Route:
    info = build_info()
    position = {build: index for index, build in enumerate(info.builds)}
    if source not in position:
        return Route(problem="The deck has no BuildID that this add-on knows.")
    if target not in position:
        return Route(problem="The package has no BuildID that this add-on knows. Use the add-on of the same release.")
    if position[target] < position[source]:
        return Route(problem="The package is older than the deck.")

    # The packages are ordered by the builds they apply to, and their names end with the first one they do not apply to.
    names = [package.__name__.rpartition(".")[2] for package in PACKAGES]
    ends = [name.partition("to_")[2] for name in names]
    steps: list[Step] = []
    current = source
    while current != target or not steps:
        passed_ends = [end for end in ends if end and position[end] <= position[current]]
        package, end = PACKAGES[len(passed_ends)], ends[len(passed_ends)]
        releases = [
            build
            for build in info.builds
            if build in info.releases and end and position[end] <= position[build] < position[target]
        ]
        step_target = releases[0] if releases else target
        next_ends = ends[len(passed_ends) + 1 :]
        if any(next_end and position[next_end] <= position[step_target] for next_end in next_ends):
            return Route(problem=f"There is no release between build {end} and the next change that needs a migration.")
        steps.append(Step(current, step_target, package.MIGRATION))
        current = step_target
    return Route(steps)
