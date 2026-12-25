"""Add BCT level tags to the CC-CEDICT lexicon state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from anki_hanzi.enrichment.bct.rules import RULES
from anki_hanzi.enrichment.bct.source import load_bct_terms
from anki_hanzi.enrichment.model import MAX_REPORTED_MATCHES, EnrichmentStageResult
from anki_hanzi.lexicon import LexiconState


def apply_bct_enrichment_to_state(state: LexiconState, bct_data_dir: Path) -> EnrichmentStageResult:
    tags_by_term = load_bct_terms(bct_data_dir)
    matches_by_rule: dict[str, list[dict[str, Any]]] = {rule.__name__: [] for rule in RULES}
    unmatched: list[str] = []

    for term, tags in tags_by_term.items():
        for rule in RULES:
            match = rule(state, term)
            if match is not None:
                break
        else:
            unmatched.append(term)
            continue

        for word, forms in match:
            for form in forms:
                form.add_tags(tags)
            if len(forms) == len(word.forms):
                word.add_tags(tags)
        matches_by_rule[rule.__name__].append(
            {
                "term": term,
                "readings": [
                    f"{word.simplified} {form.pinyin_reading_string}" for word, forms in match for form in forms
                ],
            }
        )

    if unmatched:
        raise ValueError("No rule matches these BCT terms:\n" + "\n".join(unmatched))

    return EnrichmentStageResult(
        name="bct_enrichment",
        summary={"bct_terms": len(tags_by_term)},
        report={
            "terms": len(tags_by_term),
            "terms_by_rule": {rule: len(matches) for rule, matches in matches_by_rule.items()},
            "rare_matches": {
                rule: matches for rule, matches in matches_by_rule.items() if len(matches) <= MAX_REPORTED_MATCHES
            },
        },
    )
