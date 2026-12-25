"""Internal lexicon state used by the deck build pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from anki_hanzi.lexicon.definitions import (
    DefinitionItem,
    parse_definitions,
)
from anki_hanzi.pinyin import normalize_single_pinyin, sorted_pinyin_readings, split_pinyin_readings


def normalized_tags(values: list[str]) -> list[str]:
    return sorted({tag for value in values if (tag := str(value).strip()) and not tag.startswith("source:")})


@dataclass(frozen=True)
class ParseSummary:
    source_entries: int
    comments: int
    rejected_lines: int
    skipped_missing_ideograph_placeholder_entries: int


@dataclass
class LexiconForm:
    pinyin: str
    pinyin_readings: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    definition_items: list[DefinitionItem] = field(default_factory=list)

    def __post_init__(self) -> None:
        primary_reading = normalize_single_pinyin(self.pinyin)
        extra_readings = split_pinyin_readings(self.pinyin_readings)
        all_readings = ([primary_reading] if primary_reading else []) + extra_readings
        self.pinyin = primary_reading or (extra_readings[0] if extra_readings else "")
        self.pinyin_readings = sorted_pinyin_readings(all_readings)
        self.definition_items = list(self.definition_items)
        self.tags = normalized_tags(self.tags)

    @property
    def definitions(self) -> list[str]:
        return [item.text for item in self.definition_items]

    def replace_pinyin(self, value: str) -> None:
        reading = normalize_single_pinyin(value)
        self.pinyin = reading
        self.pinyin_readings = [reading] if reading else []

    def add_pinyin_readings(self, value: str) -> list[str]:
        added: list[str] = []
        readings = list(self.pinyin_readings)
        for reading in split_pinyin_readings(value):
            if reading in readings:
                continue
            readings.append(reading)
            added.append(reading)
        self.pinyin_readings = sorted_pinyin_readings(readings)
        if not self.pinyin and self.pinyin_readings:
            self.pinyin = self.pinyin_readings[0]
        return added

    def pinyin_sort_key(self) -> tuple[list[str], str]:
        return (list(self.pinyin_readings), self.pinyin)

    @property
    def displayed_readings(self) -> list[str]:
        """The reading from CC-CEDICT, followed by the ones that the word lists added."""
        return [self.pinyin, *(reading for reading in self.pinyin_readings if reading != self.pinyin)]

    @property
    def pinyin_reading_string(self) -> str:
        return " / ".join(self.pinyin_readings or [self.pinyin])

    def append_definitions(self, definitions: list[str]) -> None:
        seen = set(self.definitions)
        for definition in definitions:
            if definition in seen:
                continue
            self.definition_items.extend(parse_definitions([definition]))
            seen.add(definition)

    def add_tags(self, tags: list[str]) -> None:
        self.tags = normalized_tags(self.tags + tags)


@dataclass
class LexiconWord:
    simplified: str
    forms: dict[str, LexiconForm] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.tags = normalized_tags(self.tags)

    def add_entry(self, pinyin: str, definitions: list[str]) -> None:
        form = self.forms.get(pinyin)
        if form is None:
            form = LexiconForm(pinyin=pinyin)
            self.forms[pinyin] = form

        form.append_definitions(definitions)

    def add_tags(self, tags: list[str]) -> None:
        self.tags = normalized_tags(self.tags + tags)

    def forms_in_order(self) -> list[LexiconForm]:
        return list(self.forms.values())

    def sort_forms_by_pinyin(self) -> None:
        self.forms = dict(sorted(self.forms.items(), key=lambda item: item[1].pinyin_sort_key()))


@dataclass
class LexiconState:
    words: dict[str, LexiconWord]
    parse_summary: ParseSummary
    hanzi_dropped_duplicates: list[dict[str, Any]] = field(default_factory=list)

    def sorted_words(self) -> list[LexiconWord]:
        return [self.words[key] for key in sorted(self.words)]

    def sort_forms_by_pinyin(self) -> None:
        for word in self.words.values():
            word.sort_forms_by_pinyin()

    def summary(self) -> dict[str, int]:
        words = self.sorted_words()
        forms_count = sum(len(word.forms) for word in words)
        return {
            "comments": self.parse_summary.comments,
            "entries": self.parse_summary.source_entries,
            "forms": forms_count,
            "max_forms_per_word": max((len(word.forms) for word in words), default=0),
            "rejected_lines": self.parse_summary.rejected_lines,
            "skipped_missing_ideograph_placeholder_entries": (
                self.parse_summary.skipped_missing_ideograph_placeholder_entries
            ),
            "words": len(words),
            "words_with_multiple_forms": sum(1 for word in words if len(word.forms) > 1),
        }
