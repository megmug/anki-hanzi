"""Assign the notes of an old deck to the notes of a new package, regardless of how the Pinyin was written."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable

from ..shared.records import Record

# Notes whose Pinyin was corrected, or replaced by the closest of several readings.
CORRECTIONS = {
    ("一晃", "yíhuàng"): "yīhuǎng",
    ("任性", "rénxìng"): "rènxìng",
    ("嗯", "ǹg"): "èn",
    ("标致", "biāozhì"): "biāozhi",
    ("每个", "měigè"): "měige",
    ("温差", "wēnchà"): "wēnchā",
    ("线上", "xiàshàng"): "xiànshàng",
    ("脚踏实地", "jiǎotāshídì"): "jiǎotàshídì",
    ("起来", "qǐlái"): "qǐlai",
    ("蹊跷", "qīqiao"): "qīqiāo",
}
# Words that the first releases wrote in lower case like the HSK list, or in upper case unlike CC-CEDICT.
RECASED_WORDS = {
    *("互联网", "京剧", "佛", "华人", "华侨", "华裔", "国务院", "国庆", "太极"),
    *("戈壁", "摄氏度", "星期天", "星期日", "正月", "汉字", "腊月", "西方", "除夕"),
}


def without_inner_case(reading: str) -> str:
    # The first letter tells proper names apart, which have a note of their own.
    return reading[:1] + reading[1:].casefold()


def uniform_readings(record: Record, normalize: Callable[[str], str]) -> set[str]:
    readings = [re.sub(r"[\s'’-]+", "", reading.replace("r5", "r")) for reading in record.pinyin.split("/")]
    corrected = [CORRECTIONS.get((record.simplified, reading), reading) for reading in readings]
    return set(map(str.casefold if record.simplified in RECASED_WORDS else normalize, corrected))


def match_notes(old: dict[str, Record], new: dict[str, Record]) -> dict[str, str]:
    """Return the key of the new note for the key of each old one that has a clear counterpart."""
    new_by_word: dict[tuple[str, str], list[Record]] = defaultdict(list)
    for record in new.values():
        new_by_word[record.kind, record.simplified].append(record)

    matches: dict[str, str] = {}
    for key, record in old.items():
        if key in new:
            matches[key] = key
            continue
        for normalize in (str, without_inner_case):
            readings = uniform_readings(record, normalize)
            candidates = [
                candidate
                for candidate in new_by_word[record.kind, record.simplified]
                if readings & uniform_readings(candidate, normalize)
            ]
            if candidates:
                break
        if len(candidates) == 1:
            matches[key] = candidates[0].key
    return matches
