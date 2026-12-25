"""Top-level lexicon enrichment orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from anki_hanzi.enrichment.bct import apply_bct_enrichment_to_state
from anki_hanzi.enrichment.erhua import apply_erhua_definition_enrichment_to_state
from anki_hanzi.enrichment.form_order import sort_forms_by_relevance
from anki_hanzi.enrichment.frequency import apply_frequency_enrichment_to_state
from anki_hanzi.enrichment.hsk import apply_hsk_enrichment_to_state
from anki_hanzi.enrichment.model import merge_stage_summaries, stage_reports_by_name
from anki_hanzi.enrichment.yct import apply_yct_enrichment_to_state
from anki_hanzi.lexicon import LexiconState
from anki_hanzi.paths import BCT_DATA_DIR, FREQUENCY_LIST, HSK_DATA_DIR, YCT_DATA_DIR


@dataclass(frozen=True)
class LexiconEnrichmentResult:
    enrichment_report: dict[str, Any]
    matching_report: dict[str, Any]


def enrich_state(state: LexiconState) -> LexiconEnrichmentResult:
    hsk_result = apply_hsk_enrichment_to_state(state, HSK_DATA_DIR)
    stages = (
        hsk_result.stage,
        apply_frequency_enrichment_to_state(state, FREQUENCY_LIST),
        apply_yct_enrichment_to_state(state, YCT_DATA_DIR),
        apply_bct_enrichment_to_state(state, BCT_DATA_DIR),
        apply_erhua_definition_enrichment_to_state(state),
    )
    # Needs the tags of every stage above.
    sort_forms_by_relevance(state)

    stage_reports = stage_reports_by_name(stages)
    return LexiconEnrichmentResult(
        enrichment_report={
            "schema": "hanzi-enrichment-report-v1",
            "summary": merge_stage_summaries(stages),
            **stage_reports,
            "samples": stage_reports["hsk_enrichment"]["samples"],
        },
        matching_report=hsk_result.matching_report,
    )


__all__ = [
    "LexiconEnrichmentResult",
    "enrich_state",
]
