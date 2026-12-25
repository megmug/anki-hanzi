"""Hanzi-writer data helpers for the Write deck."""

from __future__ import annotations

import json

from anki_hanzi.deck import common
from anki_hanzi.deck.entries import EnrichedWordEntry


def read_hanzi_writer_version() -> str:
    return json.loads(common.HANZI_WRITER_PACKAGE_JSON.read_text(encoding="utf-8"))["version"]


def _is_hanzi_char(char: str) -> bool:
    code = ord(char)
    return (0x4E00 <= code <= 0x9FFF) or (0x3400 <= code <= 0x4DBF) or (0x20000 <= code <= 0x2EBEF)


def has_hanzi_writer_data(char: str) -> bool:
    if not _is_hanzi_char(char):
        return False
    data_file = common.HANZI_WRITER_DATA_DIR / f"{char}.json"
    return data_file.exists()


def is_writable_hanzi(text: str) -> bool:
    if not text:
        return False
    return all(has_hanzi_writer_data(char) for char in text)


def build_hanzi_writer_data(write_entries: list[EnrichedWordEntry]) -> str:
    """Build the script with the stroke data of every character that the Write cards need."""
    characters = {char for entry in write_entries for char in entry.simplified if has_hanzi_writer_data(char)}
    data = {
        char: json.loads((common.HANZI_WRITER_DATA_DIR / f"{char}.json").read_text(encoding="utf-8"))
        for char in sorted(characters)
    }
    return "window.hanziWriterData = " + json.dumps(data, ensure_ascii=False) + ";\n"
