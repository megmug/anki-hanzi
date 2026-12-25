"""Corrections of single CC-CEDICT entries that CC-CEDICT itself does not contain yet."""

from __future__ import annotations

CORRECTIONS = {
    # 他们 has the same definition, so the Write cards of both would show the same.
    "它們 它们 [ta1 men5] /they; them/": "它們 它们 [ta1 men5] /they; them (animals and things)/",
}


def correct_entries(text: str) -> str:
    lines = text.splitlines()
    outdated = CORRECTIONS.keys() - set(lines)
    if outdated:
        raise ValueError(
            "CC-CEDICT no longer contains these entries, so check whether their corrections are still needed:\n"
            + "\n".join(sorted(outdated))
        )
    return "\n".join(CORRECTIONS.get(line, line) for line in lines)
