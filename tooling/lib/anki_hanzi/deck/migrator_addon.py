"""Package the Anki Hanzi Migrator add-on."""

from __future__ import annotations

import json
import zipfile
from collections.abc import Sequence
from pathlib import Path

from anki_hanzi.deck import common

EXCLUDED_PARTS = {"__pycache__"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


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


def build_migrator_addon(
    *,
    source_dir: Path,
    output_path: Path,
    build_id: str,
    known_build_ids: Sequence[str],
    timestamp: int,
) -> None:
    build_info = {
        "build_id": build_id,
        "known_build_ids": list(dict.fromkeys(known_build_ids)),
        "schema": "anki-hanzi-migrator-build-info-v1",
    }

    with zipfile.ZipFile(output_path, "w") as archive:
        for path in _iter_addon_files(source_dir):
            arcname = path.relative_to(source_dir).as_posix()
            common.write_to_zip(archive, arcname, path.read_bytes(), timestamp)
        common.write_to_zip(
            archive,
            "build_info.json",
            (json.dumps(build_info, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            timestamp,
        )
