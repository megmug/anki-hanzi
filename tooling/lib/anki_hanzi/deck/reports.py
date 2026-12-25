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
    matching_report: dict[str, Any]
    selection_report: dict[str, Any]
    build_id: str
    card_types: tuple[str, ...]
    card_settings: dict[str, dict[str, Any]]
    entries_by_card_type: Mapping[str, Sequence[EnrichedWordEntry]]
    total_cards: int
    decks_count: int
    timestamp: int
    dropped_duplicates: Sequence[dict[str, Any]]


def selected_enrichment_samples(samples: Mapping[str, Any]) -> dict[str, Any]:
    diagnostic_sample_keys = (
        "missing_raw_entries",
        "missing_deck_entries",
        "synthetic_words",
        "manual_pinyin_override_entries",
        "exact_definition_also_pr_added_readings",
        "semicolon_split_exact_definition_also_pr_added_readings",
        "html_subform_definition_cover_targets",
        "source_see_colloquial_pr_added_readings",
        "hanzi_non_exact_definition_mismatches",
        "hanzi_non_exact_definition_mismatches_by_type",
        "dropped_duplicates",
    )
    return {key: samples[key] for key in diagnostic_sample_keys if key in samples}


def build_deck_report(data: DeckBuildReportInput) -> dict[str, Any]:
    matching_summary = data.matching_report["summary"]
    enrichment_summary = data.enrichment_report["summary"]
    hsk_report = data.enrichment_report["hsk_enrichment"]
    entries_by_card_type = {card_type: len(entries) for card_type, entries in data.entries_by_card_type.items()}
    emitted_words = {entry.simplified for entries in data.entries_by_card_type.values() for entry in entries}
    individual_words = set(data.selection_report["individual_simplified"])

    return {
        "schema": "hanzi-build-report-v2",
        "summary": {
            "build_id": data.build_id,
            "deck_root": common.DECK_ROOT,
            "total_words": len(emitted_words),
            "total_cards": data.total_cards,
            "entries_by_card_type": entries_by_card_type,
            "decks": data.decks_count,
            "dropped_duplicate_occurrences": len(data.dropped_duplicates),
            "unresolved_source_forms": matching_summary["unresolved_source_forms"],
            "default_unresolved_matching_pair_count": matching_summary["default_unresolved_matching_pair_count"],
        },
        "stages": {
            "source_database": data.source_summary,
            "lexicon_enrichment": {
                "schema": data.enrichment_report["schema"],
                "summary": enrichment_summary,
                "hsk_enrichment": {
                    "schema": hsk_report["schema"],
                    "summary": hsk_report["summary"],
                    "matching": {
                        "schema": data.matching_report["schema"],
                        "description": data.matching_report["description"],
                        "summary": matching_summary,
                        "bucket_summary": data.matching_report["bucket_summary"],
                        "pair_materialization": data.matching_report["pair_materialization"],
                        "candidate_generation": data.matching_report["candidate_generation"],
                        "detailed_buckets": data.matching_report["buckets"],
                    },
                    "pipeline_enrichment": hsk_report["pipeline_enrichment"],
                },
                "frequency_enrichment": data.enrichment_report["frequency_enrichment"],
                "yct_enrichment": data.enrichment_report["yct_enrichment"],
                "bct_enrichment": data.enrichment_report["bct_enrichment"],
                "erhua_definition_enrichment": data.enrichment_report["erhua_definition_enrichment"],
                "samples": selected_enrichment_samples(data.enrichment_report["samples"]),
            },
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
