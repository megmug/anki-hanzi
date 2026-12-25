"""Source parsing for the xiehanzi New HSK TSV files."""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from anki_hanzi.enrichment.hsk.comparison import definitions_from_html

HSK_LEVELS = ("1", "2", "3", "4", "5", "6", "7-9")

MIN_COLUMNS = 8
SIMPLIFIED_COLUMN = 0
PINYIN_COLUMN = 2
LEVEL_COLUMN = 4
MEANING_HTML_COLUMN = 7


@dataclass(frozen=True)
class HskEntry:
    simplified: str
    pinyin: str
    tags: list[str]
    meaning_html: str
    definitions: list[str]

    def __str__(self) -> str:
        return f"{self.simplified} ({self.pinyin})"


def level_tags(file_level: str, listed_levels: str) -> list[str]:
    # The column lists further levels in parentheses, such as "1（2）（4）".
    levels = {file_level, *re.findall(r"7-9|[1-6]", listed_levels)}
    return [f"hsk:{level}" for level in sorted(levels)]


def read_level_file(path: Path, level: str) -> Iterator[HskEntry]:
    with path.open(encoding="utf-8", newline="") as handle:
        for row_number, row in enumerate(csv.reader(handle, delimiter="\t"), start=1):
            if not row or row[0].startswith("#"):
                continue
            if len(row) < MIN_COLUMNS:
                raise ValueError(f"Expected at least {MIN_COLUMNS} TSV columns in {path}:{row_number}, got {row!r}")
            yield HskEntry(
                simplified=row[SIMPLIFIED_COLUMN].strip(),
                pinyin=row[PINYIN_COLUMN],
                tags=level_tags(level, row[LEVEL_COLUMN]),
                meaning_html=row[MEANING_HTML_COLUMN],
                definitions=definitions_from_html(row[MEANING_HTML_COLUMN]),
            )


def load_hsk_entries(hsk_data_dir: Path) -> tuple[list[HskEntry], list[HskEntry]]:
    """Return the entries of all levels, and separately the ones that repeat the word and Pinyin of an earlier one."""
    entries: dict[tuple[str, str], HskEntry] = {}
    duplicates: list[HskEntry] = []
    for level in HSK_LEVELS:
        for entry in read_level_file(hsk_data_dir / f"HSK_Level_{level}.txt", level):
            if entries.setdefault((entry.simplified, entry.pinyin), entry) is not entry:
                duplicates.append(entry)
    return list(entries.values()), duplicates
