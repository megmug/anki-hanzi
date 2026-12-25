"""Rules that find the CC-CEDICT forms of an HSK entry and decide what the entry adds to them."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from anki_hanzi.enrichment.hsk.comparison import (
    is_spoken_variant,
    numbered_readings,
    pinyin_blocks_from_html,
    pinyin_difference,
    same_definitions,
    without_case,
)
from anki_hanzi.enrichment.hsk.source import HskEntry
from anki_hanzi.lexicon import LexiconForm
from anki_hanzi.pinyin import pinyin_reading_in_reference_spacing, source_pinyin_in_dictionary_format

ALSO_PRONOUNCED_RE = re.compile(r"also\s+pr\.\s*\[([^\]]+)\]", re.IGNORECASE)

# The HSK list has the wrong Pinyin for these words.
PINYIN_CORRECTIONS = {
    "标致": "biao1zhi5",
    "蹊跷": "qi1qiao1",
}


@dataclass(frozen=True)
class HskMatch:
    """The forms that get the HSK level. Without any, the word is added from the HSK list."""

    forms: list[LexiconForm]
    added_readings: list[str] = field(default_factory=list)
    corrected_pinyin: str | None = None


Rule = Callable[[HskEntry, list[LexiconForm]], HskMatch | None]


def only(matches: list[HskMatch]) -> HskMatch | None:
    """Reject ambiguous matches."""
    return matches[0] if len(matches) == 1 else None


def missing_word(_entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return None if forms else HskMatch([])


def same_pinyin(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return only(
        [HskMatch([form]) for form in forms if pinyin_difference(entry.pinyin, form.pinyin_reading_string) == "nothing"]
    )


def corrected_pinyin(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    pinyin = PINYIN_CORRECTIONS.get(entry.simplified)
    if pinyin is None:
        return None
    return only(
        [
            HskMatch([form], corrected_pinyin=pinyin)
            for form in forms
            if pinyin_difference(pinyin, form.pinyin_reading_string) in {"nothing", "spacing"}
        ]
    )


def different_spacing(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return only(
        [HskMatch([form]) for form in forms if pinyin_difference(entry.pinyin, form.pinyin_reading_string) == "spacing"]
    )


def spoken_tones(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    """Add spoken readings, such as bú dàn for 不但 (bù dàn)."""
    return only(
        [
            HskMatch([form], [source_pinyin_in_dictionary_format(entry.pinyin, form.pinyin_reading_string)])
            for form in forms
            if is_spoken_variant(entry.pinyin, form.pinyin_reading_string)
        ]
    )


def different_case_with_same_definitions(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return only(
        [
            HskMatch([form])
            for form in forms
            if pinyin_difference(entry.pinyin, form.pinyin_reading_string) == "case"
            and same_definitions(entry.definitions, form.definitions)
        ]
    )


def also_pronounced_readings(entry: HskEntry, form: LexiconForm) -> list[str]:
    """Return the readings of the entry that the form only mentions as "also pr.", unless there are unknown ones."""
    readings = {without_case(reading) for reading in numbered_readings(entry.pinyin)}
    form_readings = {without_case(reading) for reading in numbered_readings(form.pinyin_reading_string)}
    also_pronounced = {
        without_case(reading): reading
        for definition in form.definitions
        for pinyin in ALSO_PRONOUNCED_RE.findall(definition)
        for reading in numbered_readings(pinyin)
    }
    if not readings <= form_readings | also_pronounced.keys():
        return []
    return [
        pinyin_reading_in_reference_spacing(also_pronounced[reading], form.pinyin_reading_string)
        for reading in sorted(readings - form_readings)
    ]


def also_pronounced_with_same_definitions(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return only(
        [
            HskMatch([form], readings)
            for form in forms
            if same_definitions(entry.definitions, form.definitions)
            and (readings := also_pronounced_readings(entry, form))
        ]
    )


def same_definitions_only(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    return only([HskMatch([form]) for form in forms if same_definitions(entry.definitions, form.definitions)])


def also_pronounced_with_same_split_definitions(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    """Accept definitions that one source separates with semicolons and the other one as separate items."""
    return only(
        [
            HskMatch([form], readings)
            for form in forms
            if same_definitions(entry.definitions, form.definitions, split_semicolons=True)
            and (readings := also_pronounced_readings(entry, form))
        ]
    )


def all_forms_in_one_entry(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    """Match entries that contain one block for each form of the word."""
    matched: list[LexiconForm] = []
    for pinyin, definitions in pinyin_blocks_from_html(entry.meaning_html):
        match = only(
            [
                HskMatch([form])
                for form in forms
                if pinyin_difference(pinyin, form.pinyin_reading_string) == "nothing"
                and same_definitions(definitions, form.definitions, split_semicolons=True)
            ]
        )
        if match is None:
            return None
        matched.extend(match.forms)
    # Compared by identity, so that each form has exactly one block.
    return HskMatch(matched) if sorted(map(id, matched)) == sorted(map(id, forms)) else None


def colloquial_reference(entry: HskEntry, forms: list[LexiconForm]) -> HskMatch | None:
    """Add a reading that the entry explains as "see 血[xue4]" and CC-CEDICT as "colloquial pr. [xie3]"."""
    readings = numbered_readings(entry.pinyin)
    if len(forms) != 1 or len(readings) != 1:
        return None

    form, reading = forms[0], readings[0]
    reference = f"see {entry.simplified}[{form.pinyin_reading_string}]"
    is_reference = any(
        numbered_readings(pinyin) == [reading] and definitions == [reference]
        for pinyin, definitions in pinyin_blocks_from_html(entry.meaning_html)
    )
    is_colloquial = any(
        definition.startswith("colloquial pr. ") and f"[{reading}]" in definition for definition in form.definitions
    )
    return HskMatch([form], [reading]) if is_reference and is_colloquial else None


# The first rule that matches an entry decides.
RULES: tuple[Rule, ...] = (
    missing_word,
    same_pinyin,
    corrected_pinyin,
    different_spacing,
    spoken_tones,
    different_case_with_same_definitions,
    also_pronounced_with_same_definitions,
    same_definitions_only,
    also_pronounced_with_same_split_definitions,
    all_forms_in_one_entry,
    colloquial_reference,
)
