"""Plan the steps from the build of a deck to the build of a package."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .migrations import DEFAULT, ERHUA_R5, Migration

# Changes that the default migration cannot handle, oldest first, with the build that introduced them.
# A step can only end at a release. If there is none between two changes, one migration has to handle both.
SPECIAL_MIGRATIONS: tuple[tuple[str, Migration], ...] = (("fd6ecb0", ERHUA_R5),)


@dataclass(frozen=True)
class BuildInfo:
    build_id: str
    builds: list[str]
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
    """Return the build of this add-on, all builds up to it, oldest first, and the names of the released ones."""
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

    releases = [build for build in info.builds if build in info.releases]
    steps: list[Step] = []
    current = source
    for change, migration in SPECIAL_MIGRATIONS:
        if not position[source] < position[change] <= position[target]:
            continue
        if position[current] >= position[change]:
            return Route(problem=f"There is no release right before build {change}, which needs a step of its own.")
        before = [build for build in releases if position[current] < position[build] < position[change]]
        if before:
            steps.append(Step(current, before[-1], DEFAULT))
            current = before[-1]
        after = [build for build in releases if position[change] <= position[build] < position[target]]
        steps.append(Step(current, after[0] if after else target, migration))
        current = steps[-1].to_build
    if current != target or not steps:
        steps.append(Step(current, target, DEFAULT))
    return Route(steps)
