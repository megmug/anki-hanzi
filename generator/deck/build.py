"""Build the customized hanzi APKG from the typed lexicon pipeline."""

from __future__ import annotations

import io
import os
import subprocess
import zipfile
from itertools import batched
from pathlib import Path
from typing import Any

import genanki

from generator.deck import common
from generator.deck.character_meanings import build_character_meanings
from generator.deck.config import load_deck_config
from generator.deck.entries import EnrichedWordEntry, build_entries_from_state
from generator.deck.hanzi_writer import build_hanzi_writer_data, is_writable_hanzi
from generator.deck.models import create_models
from generator.deck.reports import DeckBuildReportInput, build_deck_report
from generator.deck.updater_addon import build_updater_addon
from generator.enrichment import enrich_state
from generator.json_io import write_json
from generator.lexicon.cc_cedict import load_cedict_state
from generator.paths import CEDICT_FILE, UPDATER_DIR


def build_decks(
    models: dict[str, genanki.Model],
    entries_by_card_type: dict[str, list[EnrichedWordEntry]],
    build_id: str,
) -> list[genanki.Deck]:
    return [
        common.create_deck(
            deck_name=f"{common.DECK_ROOT}::{card_type}",
            card_type=card_type,
            model=models[card_type],
            entries=entries,
            build_id=build_id,
        )
        for card_type, entries in entries_by_card_type.items()
    ]


def git_values(variable: str, *arguments: str) -> list[str]:
    """Return the output of a Git command, which the Nix build passes in a variable because it runs without Git."""
    if variable in os.environ:
        return os.environ[variable].split()
    return subprocess.check_output(["git", *arguments], text=True).split()


def write_package(package: genanki.Package, output_path: Path, timestamp: int) -> None:
    """Write the APKG with the same date for every file, so that a commit always gives the same package."""
    buffer = io.BytesIO()
    package.write_to_file(buffer, timestamp=timestamp)
    with zipfile.ZipFile(buffer) as source, zipfile.ZipFile(output_path, "w") as output:
        for name in source.namelist():
            common.write_to_zip(output, name, source.read(name), timestamp)


def build_package(config_path: Path, output_dir: Path, timestamp: int) -> dict[str, Any]:
    config = load_deck_config(config_path)
    state = load_cedict_state(CEDICT_FILE)
    state.sort_forms_by_pinyin()
    source_summary = state.summary()
    enrichment_report = enrich_state(state)

    candidates, selection_report = build_entries_from_state(state, config.selection)
    entries_by_card_type = {kind: candidates[kind] for kind in config.card_types}
    if "Write" in entries_by_card_type:
        entries_by_card_type["Write"] = [entry for entry in candidates["Write"] if is_writable_hanzi(entry.simplified)]

    build_id = git_values("ANKI_HANZI_BUILD_ID", "rev-parse", "--short=7", "HEAD")[0]
    builds = git_values(
        "ANKI_HANZI_BUILDS", "log", "--first-parent", "--reverse", "--abbrev=7", "--format=%h %ct", "HEAD"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    build_updater_addon(
        source_dir=UPDATER_DIR,
        output_path=output_dir / f"anki-hanzi-updater-{build_id}.ankiaddon",
        build_id=build_id,
        builds={build: int(time) for build, time in batched(builds, 2, strict=True)},
        release_names=git_values("ANKI_HANZI_RELEASES", "tag", "--list", "anki-hanzi-*", "--merged", "HEAD"),
        timestamp=timestamp,
    )

    models = create_models(
        config,
        strokes=build_hanzi_writer_data(entries_by_card_type.get("Write", [])),
        dictionary=build_character_meanings(
            state,
            [entry for entries in entries_by_card_type.values() for entry in entries],
        ),
    )
    decks = build_decks(models, entries_by_card_type, build_id)
    package = genanki.Package(decks, media_files=common.MEDIA_FILES)
    write_package(package, output_dir / f"anki-hanzi-{build_id}.apkg", timestamp)

    report = build_deck_report(
        DeckBuildReportInput(
            source_summary=source_summary,
            enrichment_report=enrichment_report,
            selection_report=selection_report,
            build_id=build_id,
            card_types=config.card_types,
            card_settings=config.card_settings,
            entries_by_card_type=entries_by_card_type,
            total_cards=sum(len(deck.notes) for deck in decks),
            decks_count=len(decks),
            timestamp=timestamp,
        )
    )
    write_json(output_dir / "build_report.json", report)
    return report
