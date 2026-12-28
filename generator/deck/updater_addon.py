"""Package the Anki Hanzi Updater add-on."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from generator.deck import common
from generator.deck.migration_checks import check_migrations

EXCLUDED_PARTS = {"__pycache__"}
EXCLUDED_SUFFIXES = {".md", ".pyc", ".pyo"}


def _iter_addon_files(source_dir: Path) -> list[Path]:
    files = []
    for path in source_dir.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_PARTS for part in path.parts):
            continue
        if path.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append(path)
    return sorted(files)


def build_updater_addon(
    *,
    source_dir: Path,
    output_path: Path,
    build_id: str,
    builds: dict[str, int],
    release_names: list[str],
    timestamp: int,
) -> None:
    check_migrations(source_dir / "migrations", list(builds))
    build_info = {
        "build_id": build_id,
        # The commit time of each build, oldest first.
        "builds": builds,
        # A release is named after the date and hash of its commit.
        "releases": {name.rsplit("-", 1)[-1]: name for name in release_names},
    }

    with zipfile.ZipFile(output_path, "w") as archive:
        for path in _iter_addon_files(source_dir):
            arcname = path.relative_to(source_dir).as_posix()
            common.write_to_zip(archive, arcname, path.read_bytes(), timestamp)
        common.write_to_zip(
            archive,
            "build_info.json",
            (json.dumps(build_info, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            timestamp,
        )
