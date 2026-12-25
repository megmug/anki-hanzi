"""Build report assembly for the customized hanzi APKG."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from anki_hanzi.deck import common
from anki_hanzi.deck.entries import EnrichedWordEntry
from anki_hanzi.deck.templates import read_hanzi_writer_package_version


@dataclass(frozen=True)
class DeckBuildReportInput:
    source_summary: dict[str, int]
    enrichment_report: dict[str, Any]
    selection_report: dict[str, Any]
    build_id: str
    card_types: tuple[str, ...]
    card_settings: dict[str, dict[str, Any]]
    entries_by_card_type: Mapping[str, Sequence[EnrichedWordEntry]]
    total_cards: int
    decks_count: int
    timestamp: int


def build_deck_report(data: DeckBuildReportInput) -> dict[str, Any]:
    entries_by_card_type = {card_type: len(entries) for card_type, entries in data.entries_by_card_type.items()}
    emitted_words = {entry.simplified for entries in data.entries_by_card_type.values() for entry in entries}
    individual_words = set(data.selection_report["individual_simplified"])

    return {
        "schema": "hanzi-build-report-v3",
        "summary": {
            "build_id": data.build_id,
            "deck_root": common.DECK_ROOT,
            "total_words": len(emitted_words),
            "total_cards": data.total_cards,
            "entries_by_card_type": entries_by_card_type,
            "decks": data.decks_count,
        },
        "stages": {
            "source_database": data.source_summary,
            "lexicon_enrichment": data.enrichment_report,
            "deck_selection": {
                **data.selection_report,
                "matched_individual_simplified": sorted(individual_words & emitted_words),
                "unmatched_individual_simplified": sorted(individual_words - emitted_words),
                "card_types": list(data.card_types),
                "card_settings": data.card_settings,
                "entries_by_card_type": entries_by_card_type,
                "total_words": len(emitted_words),
                "total_cards": data.total_cards,
            },
            "hanzi_writer": {
                "version": read_hanzi_writer_package_version(),
                "bundle": str(common.HANZI_WRITER_BUNDLE),
            },
            "package": {
                "timestamp": data.timestamp,
            },
        },
    }
