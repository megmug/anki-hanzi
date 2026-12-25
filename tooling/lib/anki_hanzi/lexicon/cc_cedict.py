"""CC-CEDICT parser for the internal lexicon state."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from anki_hanzi.lexicon.definitions import split_definition_text
from anki_hanzi.lexicon.state import LexiconSource, LexiconState, LexiconWord, ParseSummary
from anki_hanzi.pinyin import normalize_single_pinyin

LINE_RE = re.compile(r"^(?P<traditional>\S+)\s+(?P<simplified>\S+)\s+\[(?P<pinyin>.+?)\]\s+/(?P<definitions>.*)/$")
VARIANT_NOTE_RE = re.compile(r"^(?:\w+ )?variant of ", re.IGNORECASE)
MISSING_IDEOGRAPH_PLACEHOLDERS = frozenset({"□"})


@dataclass(frozen=True)
class SourceEntry:
    traditional: str
    definitions: list[str]


def parse_pinyin(value: str) -> str:
    return normalize_single_pinyin(value)


def split_definitions(definitions_blob: str) -> list[str]:
    return [part.strip() for part in definitions_blob.split("/") if part.strip()]


def has_missing_ideograph_placeholder(value: str) -> bool:
    return any(char in MISSING_IDEOGRAPH_PLACEHOLDERS for char in value or "")


def entry_order_key(simplified: str, entry: SourceEntry) -> tuple[int, bool]:
    """Put entries with more meanings first; on a tie, prefer the one whose Traditional form equals the Simplified."""
    meanings = {
        part
        for definition in entry.definitions
        if not VARIANT_NOTE_RE.match(definition)
        for part in split_definition_text(definition)
    }
    return -len(meanings), entry.traditional != simplified


def parse_cedict_text(
    text: str,
    *,
    source_path: Path,
) -> LexiconState:
    comments: list[str] = []
    entries_by_reading: dict[tuple[str, str], list[SourceEntry]] = {}
    parsed_entries = 0
    rejected_count = 0
    skipped_placeholder_count = 0

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            comments.append(line)
            continue

        match = LINE_RE.match(line)
        if not match:
            rejected_count += 1
            continue

        simplified = match.group("simplified")
        if has_missing_ideograph_placeholder(simplified):
            skipped_placeholder_count += 1
            continue

        parsed_entries += 1
        entries_by_reading.setdefault((simplified, parse_pinyin(match.group("pinyin"))), []).append(
            SourceEntry(
                traditional=match.group("traditional"),
                definitions=split_definitions(match.group("definitions")),
            )
        )

    # Traditional variants share one Simplified reading. The source sorts them by
    # Traditional code point, which says nothing about their importance.
    words: dict[str, LexiconWord] = {}
    for (simplified, pinyin), entries in entries_by_reading.items():
        word = words.setdefault(simplified, LexiconWord(simplified=simplified))
        for entry in sorted(entries, key=lambda entry: entry_order_key(simplified, entry)):
            word.add_entry(pinyin=pinyin, definitions=entry.definitions)

    return LexiconState(
        source=LexiconSource(
            name="CC-CEDICT",
            path=source_path,
            comment_header=tuple(comments),
        ),
        words=words,
        parse_summary=ParseSummary(
            source_entries=parsed_entries,
            comments=len(comments),
            rejected_lines=rejected_count,
            skipped_missing_ideograph_placeholder_entries=skipped_placeholder_count,
        ),
    )


def load_cedict_state(path: Path) -> LexiconState:
    return parse_cedict_text(path.read_text(encoding="utf-8-sig"), source_path=path)
