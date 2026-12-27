"""Assign the notes of an old deck to the notes of a new package."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

from ..shared.records import Record


def without_inner_case(reading: str) -> str:
    # The first letter tells proper names apart, which have a note of their own.
    return reading[:1] + reading[1:].casefold()


def readings(record: Record, normalize: Callable[[str], str]) -> set[str]:
    return {normalize(reading.strip()) for reading in record.pinyin.split("/")}


def match_notes(old: dict[str, Record], new: dict[str, Record]) -> dict[str, str]:
    """Return the key of the new note for the key of each old one that has a clear counterpart.

    The NoteID changes if the readings of a word do. Such notes are recognized by the readings that stayed the same.
    """
    new_by_word: dict[tuple[str, str], list[Record]] = defaultdict(list)
    for record in new.values():
        new_by_word[record.kind, record.simplified].append(record)

    matches: dict[str, str] = {}
    for key, record in old.items():
        if key in new:
            matches[key] = key
            continue
        for normalize in (str, without_inner_case):
            candidates = [
                candidate
                for candidate in new_by_word[record.kind, record.simplified]
                if readings(record, normalize) & readings(candidate, normalize)
            ]
            if candidates:
                break
        if len(candidates) == 1:
            matches[key] = candidates[0].key
    return matches
