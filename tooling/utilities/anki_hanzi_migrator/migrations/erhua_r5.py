"""Since build fd6ecb0, the erhua ending is displayed as "yī diǎnr" instead of "yī diǎn r5"."""

from __future__ import annotations

import re
from dataclasses import replace

from .default import DefaultMigration, Record, match_notes


def with_attached_ending(record: Record) -> Record:
    pinyin = re.sub(r"\s*\br5\b", "r", record.fields.get("Pinyin", ""))
    return replace(record, fields={**record.fields, "Pinyin": pinyin})


def match_erhua_notes(old: dict[str, Record], new: dict[str, Record]) -> dict[str, str]:
    return match_notes({key: with_attached_ending(record) for key, record in old.items()}, new)


ERHUA_R5 = DefaultMigration(
    name="Erhua display migration",
    description='Also matches notes whose Pinyin changed from "yī diǎn r5" to "yī diǎnr".',
    match=match_erhua_notes,
)
