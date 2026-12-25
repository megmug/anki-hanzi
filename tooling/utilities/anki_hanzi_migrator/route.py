"""Plan the steps from the build of a deck to the build of a package."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .migrations import DECKS_2026, DEFAULT, Migration

# The migrations for older decks, oldest first. Each one handles all decks from the previous one up to the given build,
# and migrates them to the first release that contains it. The default migration handles all later decks.
OLD_MIGRATIONS: tuple[tuple[str, Migration], ...] = (("0c27e4d", DECKS_2026),)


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
    for change, migration in OLD_MIGRATIONS:
        if not position[source] < position[change] <= position[target]:
            continue
        if position[current] >= position[change]:
            return Route(problem=f"There is no release right before build {change}, so its migration cannot be used.")
        after = [build for build in releases if position[change] <= position[build] < position[target]]
        steps.append(Step(current, after[0] if after else target, migration))
        current = steps[-1].to_build
    if current != target or not steps:
        steps.append(Step(current, target, DEFAULT))
    return Route(steps)
