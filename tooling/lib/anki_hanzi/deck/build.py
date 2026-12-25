"""Build the customized hanzi APKG from the typed lexicon pipeline."""

from __future__ import annotations

import io
import os
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import genanki

from anki_hanzi.deck import common
from anki_hanzi.deck.character_meanings import build_character_meanings
from anki_hanzi.deck.config import load_deck_config
from anki_hanzi.deck.entries import EnrichedWordEntry, build_entries_from_state
from anki_hanzi.deck.hanzi_writer import build_hanzi_writer_data, is_writable_hanzi
from anki_hanzi.deck.migrator_addon import build_migrator_addon
from anki_hanzi.deck.models import create_models
from anki_hanzi.deck.reports import DeckBuildReportInput, build_deck_report
from anki_hanzi.deck.template_generation import HanziTemplateGenerator
from anki_hanzi.enrichment import enrich_state
from anki_hanzi.json_io import write_json
from anki_hanzi.lexicon.cc_cedict import load_cedict_state
from anki_hanzi.paths import CEDICT_FILE

MIGRATOR_ADDON_SOURCE = Path("tooling/utilities/anki_hanzi_migrator")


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


def resolve_build_id() -> str:
    env_build_id = os.environ.get("ANKI_HANZI_BUILD_ID", "").strip()
    if env_build_id:
        return env_build_id
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short=7", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def resolve_known_build_ids(current_build_id: str) -> list[str]:
    env_build_ids = os.environ.get("ANKI_HANZI_KNOWN_BUILD_IDS", "").strip()
    if env_build_ids:
        build_ids = [item.strip() for item in env_build_ids.replace(",", "\n").splitlines() if item.strip()]
    else:
        try:
            output = subprocess.check_output(
                ["git", "rev-list", "--first-parent", "--reverse", "--abbrev-commit", "--abbrev=7", "HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            build_ids = [line.strip() for line in output.splitlines() if line.strip()]
        except (OSError, subprocess.CalledProcessError):
            build_ids = []

    if current_build_id and current_build_id not in build_ids:
        build_ids.append(current_build_id)
    return list(dict.fromkeys(build_ids))


def write_package(package: genanki.Package, output_path: Path, timestamp: int) -> None:
    """Write the APKG with the same date for every file, so that a commit always gives the same package."""
    buffer = io.BytesIO()
    package.write_to_file(buffer, timestamp=timestamp)
    with zipfile.ZipFile(buffer) as source, zipfile.ZipFile(output_path, "w") as output:
        for name in source.namelist():
            output.writestr(common.dated_zip_info(name, timestamp), source.read(name))


def build_package(config_path: Path, output_dir: Path, timestamp: int) -> dict[str, Any]:
    config = load_deck_config(config_path)
    state = load_cedict_state(CEDICT_FILE)
    state.sort_forms_by_pinyin()
    source_summary = state.summary()
    enrichment = enrich_state(state)

    candidates, selection_report = build_entries_from_state(state, config.selection)
    entries_by_card_type = {kind: candidates[kind] for kind in config.card_types}
    if "Write" in entries_by_card_type:
        entries_by_card_type["Write"] = [entry for entry in candidates["Write"] if is_writable_hanzi(entry.simplified)]

    build_id = resolve_build_id()
    output_dir.mkdir(parents=True, exist_ok=True)
    build_migrator_addon(
        source_dir=MIGRATOR_ADDON_SOURCE,
        output_path=output_dir / f"anki-hanzi-migrator-{build_id}.ankiaddon",
        build_id=build_id,
        known_build_ids=resolve_known_build_ids(build_id),
        timestamp=timestamp,
    )

    models = create_models(
        config,
        hanzi_writer_data=build_hanzi_writer_data(entries_by_card_type.get("Write", [])),
        character_meanings=build_character_meanings(
            state,
            [entry for entries in entries_by_card_type.values() for entry in entries],
        ),
    )
    decks = build_decks(models, entries_by_card_type, build_id)
    package = genanki.Package(decks, media_files=HanziTemplateGenerator().static_media())
    write_package(package, output_dir / f"anki-hanzi-{build_id}.apkg", timestamp)

    report = build_deck_report(
        DeckBuildReportInput(
            source_summary=source_summary,
            enrichment_report=enrichment.enrichment_report,
            matching_report=enrichment.matching_report,
            selection_report=selection_report,
            build_id=build_id,
            card_types=config.card_types,
            card_settings=config.card_settings,
            entries_by_card_type=entries_by_card_type,
            total_cards=sum(len(deck.notes) for deck in decks),
            decks_count=len(decks),
            timestamp=timestamp,
            dropped_duplicates=state.hanzi_dropped_duplicates,
        )
    )
    write_json(output_dir / "build_report.json", report)
    return report
