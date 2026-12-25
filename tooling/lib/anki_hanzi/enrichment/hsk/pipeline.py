"""Apply the xiehanzi New HSK word lists to the CC-CEDICT lexicon state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from anki_hanzi.enrichment.hsk.rules import RULES, HskMatch
from anki_hanzi.enrichment.hsk.source import HskEntry, load_hsk_entries
from anki_hanzi.enrichment.model import MAX_REPORTED_MATCHES, EnrichmentStageResult
from anki_hanzi.lexicon import LexiconForm, LexiconState, LexiconWord
from anki_hanzi.pinyin import numbered_pinyin_token_strings


def match_entries(state: LexiconState, entries: list[HskEntry]) -> dict[str, list[tuple[HskEntry, HskMatch]]]:
    """Group the entries and their matches by rule."""
    matches: dict[str, list[tuple[HskEntry, HskMatch]]] = {rule.__name__: [] for rule in RULES}
    unmatched: list[str] = []
    entry_by_form: dict[int, HskEntry] = {}

    for entry in entries:
        word = state.words.get(entry.simplified)
        forms = word.forms_in_order() if word else []
        for rule in RULES:
            match = rule(entry, forms)
            if match is not None:
                matches[rule.__name__].append((entry, match))
                break
        else:
            unmatched.append(f"{entry}, CC-CEDICT has {[form.pinyin_reading_string for form in forms]}")
            continue

        for form in match.forms:
            other_entry = entry_by_form.setdefault(id(form), entry)
            if other_entry is not entry:
                raise ValueError(f"HSK entries {other_entry} and {entry} match the same CC-CEDICT form")

    if unmatched:
        raise ValueError("No rule matches these HSK entries:\n" + "\n".join(unmatched))
    return matches


def add_word(state: LexiconState, entry: HskEntry) -> LexiconForm:
    word = state.words.setdefault(entry.simplified, LexiconWord(entry.simplified))
    # Separate the syllables like CC-CEDICT.
    pinyin, *other_readings = [" ".join(numbered_pinyin_token_strings(part)) for part in entry.pinyin.split("/")]
    word.add_entry(pinyin, entry.definitions)
    form = word.forms[pinyin]
    form.add_pinyin_readings(" / ".join(other_readings))
    return form


def apply_match(state: LexiconState, entry: HskEntry, match: HskMatch) -> list[LexiconForm]:
    forms = match.forms or [add_word(state, entry)]
    state.words[entry.simplified].add_tags(entry.tags)
    for form in forms:
        form.add_tags(entry.tags)
        form.add_pinyin_readings(" / ".join(match.added_readings))
    return forms


def apply_hsk_enrichment_to_state(state: LexiconState, hsk_data_dir: Path) -> EnrichmentStageResult:
    entries, duplicates = load_hsk_entries(hsk_data_dir)
    # Match all entries before changing any form, so that the result does not depend on their order.
    matches_by_rule = match_entries(state, entries)

    rare_matches: dict[str, list[dict[str, Any]]] = {}
    for rule, matches in matches_by_rule.items():
        reported = [
            {
                "entry": str(entry),
                "readings": [form.pinyin_reading_string for form in apply_match(state, entry, match)],
            }
            for entry, match in matches
        ]
        if len(reported) <= MAX_REPORTED_MATCHES:
            rare_matches[rule] = reported

    return EnrichmentStageResult(
        name="hsk_enrichment",
        summary={
            "hsk_entries": len(entries),
            "hsk_added_words": len(matches_by_rule["missing_word"]),
        },
        report={
            "entries": len(entries),
            "duplicate_entries": [str(entry) for entry in duplicates],
            "entries_by_rule": {rule: len(matches) for rule, matches in matches_by_rule.items()},
            "rare_matches": rare_matches,
        },
    )
