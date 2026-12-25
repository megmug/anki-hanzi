"""The migration for the decks of all releases before the one that contains build 0c27e4d, starting in May 2026.

They wrote the same Pinyin in several ways, such as "yìdiǎnr", "yì diǎn r5", and "yì diǎnr". Nothing else about their notes
matters for a migration, so all of them can be migrated at once.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .default import DefaultMigration, Record, match_notes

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


def with_uniform_pinyin(record: Record) -> Record:
    readings = [re.sub(r"[\s'’-]+", "", reading.replace("r5", "r")) for reading in record.pinyin.split("/")]
    corrected = [CORRECTIONS.get((record.simplified, reading), reading) for reading in readings]
    pinyin = "/".join(corrected)
    return replace(record, pinyin=pinyin.casefold() if record.simplified in RECASED_WORDS else pinyin)


def match_notes_of_2026(old: dict[str, Record], new: dict[str, Record]) -> dict[str, str]:
    return match_notes(
        {key: with_uniform_pinyin(record) for key, record in old.items()},
        {key: with_uniform_pinyin(record) for key, record in new.items()},
    )


DECKS_2026 = DefaultMigration(
    name="Decks of 2026",
    description="Also recognizes notes by the different ways in which the first releases wrote Pinyin.",
    match=match_notes_of_2026,
)
