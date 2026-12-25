"""Top-level lexicon enrichment orchestration."""

from __future__ import annotations

from typing import Any

from generator.enrichment.bct import apply_bct_enrichment_to_state
from generator.enrichment.erhua import apply_erhua_definition_enrichment_to_state
from generator.enrichment.form_order import sort_forms_by_relevance
from generator.enrichment.frequency import apply_frequency_enrichment_to_state
from generator.enrichment.hsk import apply_hsk_enrichment_to_state
from generator.enrichment.model import merge_stage_summaries, stage_reports_by_name
from generator.enrichment.yct import apply_yct_enrichment_to_state
from generator.lexicon import LexiconState
from generator.paths import BCT_DATA_DIR, FREQUENCY_LIST, HSK_DATA_DIR, YCT_DATA_DIR


def enrich_state(state: LexiconState) -> dict[str, Any]:
    """Apply all enrichment stages, and return their reports."""
    stages = (
        apply_hsk_enrichment_to_state(state, HSK_DATA_DIR),
        apply_frequency_enrichment_to_state(state, FREQUENCY_LIST),
        apply_yct_enrichment_to_state(state, YCT_DATA_DIR),
        apply_bct_enrichment_to_state(state, BCT_DATA_DIR),
        apply_erhua_definition_enrichment_to_state(state),
    )
    # Needs the tags of every stage above.
    sort_forms_by_relevance(state)

    return {
        "summary": merge_stage_summaries(stages),
        **stage_reports_by_name(stages),
    }


__all__ = [
    "enrich_state",
]
