"""Corrections of single CC-CEDICT entries that CC-CEDICT itself does not contain yet."""

from __future__ import annotations

CORRECTIONS: dict[str, str] = {}


def correct_entries(text: str) -> str:
    lines = text.splitlines()
    outdated = CORRECTIONS.keys() - set(lines)
    if outdated:
        raise ValueError(
            "CC-CEDICT no longer contains these entries, so check whether their corrections are still needed:\n"
            + "\n".join(sorted(outdated))
        )
    return "\n".join(CORRECTIONS.get(line, line) for line in lines)
