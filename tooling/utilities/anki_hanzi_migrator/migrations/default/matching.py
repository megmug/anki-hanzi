"""Assign the notes of an old deck to the notes of a new package."""

from __future__ import annotations

import re
from collections import defaultdict

from .records import Record


def comparable_text(value: str) -> str:
    # Older packages separated syllables in several ways, such as téng'ài, jīngcǎi-fēnchéng, and qīqiāo.
    return re.sub(r"[\s'’-]+", "", value).lower()


def comparable_keys(record: Record) -> set[str]:
    """Identify a note by its word, and Meaning notes also by each of their readings."""
    if not record.kind or not record.simplified:
        return set()
    if record.kind != "Meaning":
        return {f"{record.kind}::{record.simplified}"}
    readings = [record.pinyin, *record.pinyin.split("/")]
    return {f"{record.kind}::{record.simplified}::{key}" for reading in readings if (key := comparable_text(reading))}


def match_notes(old: dict[str, Record], new: dict[str, Record]) -> dict[str, str]:
    """Return the key of the new note for the key of each old one that has exactly one possible counterpart."""
    matches = {key: key for key in old if key in new}

    new_by_comparable_key: dict[str, set[str]] = defaultdict(set)
    for key in new.keys() - matches.keys():
        for comparable_key in comparable_keys(new[key]):
            new_by_comparable_key[comparable_key].add(key)

    assigned: set[str] = set()
    for key in sorted(old.keys() - matches.keys()):
        candidates = set().union(*(new_by_comparable_key[item] for item in comparable_keys(old[key]))) - assigned
        if len(candidates) == 1:
            matches[key] = candidates.pop()
            assigned.add(matches[key])
    return matches
