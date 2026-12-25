"""Compare the Pinyin and definitions of HSK entries with CC-CEDICT."""

from __future__ import annotations

import html
import re
import unicodedata

from anki_hanzi.pinyin import PINYIN_SEPARATOR_RE, numbered_pinyin_token_pairs, strict_numbered_preserve_case

LIST_ITEM_RE = re.compile(r"<li>(.*?)</li>", re.IGNORECASE | re.DOTALL)
PINYIN_BLOCK_RE = re.compile(
    r'<span\s+class="pinYinWrapper"[^>]*>(?P<pinyin>.*?)</span>\s*<ul>(?P<definitions>.*?)</ul>',
    re.IGNORECASE | re.DOTALL,
)


def numbered_readings(pinyin: str) -> list[str]:
    """Split readings such as "bú dàn / bù dàn" and write them with tone numbers."""
    return [numbered for part in pinyin.split("/") if (numbered := strict_numbered_preserve_case(part))]


def without_spacing(reading: str) -> str:
    return PINYIN_SEPARATOR_RE.sub("", reading)


def without_case(reading: str) -> str:
    return without_spacing(reading).casefold()


def without_tones(reading: str) -> str:
    return re.sub(r"\d", "", without_case(reading))


def pinyin_difference(pinyin: str, other: str) -> str | None:
    """Name what has to be ignored to make both equal: nothing, spacing, case, or tones, each including the previous."""
    readings, other_readings = numbered_readings(pinyin), numbered_readings(other)
    if not readings or not other_readings:
        return None
    if readings == other_readings:
        return "nothing"
    for difference, normalize in (("spacing", without_spacing), ("case", without_case), ("tones", without_tones)):
        if [*map(normalize, readings)] == [*map(normalize, other_readings)]:
            return difference
    return None


def is_spoken_variant(spoken: str, dictionary: str) -> bool:
    """Check if all tone differences come from neutral tones or the tone changes of 一 and 不."""
    if pinyin_difference(spoken, dictionary) != "tones":
        return False

    for spoken_reading, dictionary_reading in zip(numbered_readings(spoken), numbered_readings(dictionary)):
        spoken_syllables = numbered_pinyin_token_pairs(spoken_reading)
        dictionary_syllables = numbered_pinyin_token_pairs(dictionary_reading)
        if [base for base, _ in spoken_syllables] != [base for base, _ in dictionary_syllables]:
            return False
        for (base, spoken_tone), (_, dictionary_tone) in zip(spoken_syllables, dictionary_syllables):
            if (
                spoken_tone != dictionary_tone
                and "5" not in {spoken_tone, dictionary_tone}
                and (base, dictionary_tone, spoken_tone) not in {("yi", "1", "2"), ("yi", "1", "4"), ("bu", "4", "2")}
            ):
                return False
    return True


def html_text(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(value))).strip()


def definitions_from_html(value: str) -> list[str]:
    texts = map(html_text, LIST_ITEM_RE.findall(value) or [value])
    return list(dict.fromkeys(text for text in texts if text))


def pinyin_blocks_from_html(value: str) -> list[tuple[str, list[str]]]:
    """Return the Pinyin and definitions of each reading that the HTML of an entry contains."""
    return [
        (html_text(match["pinyin"]), definitions_from_html(match["definitions"]))
        for match in PINYIN_BLOCK_RE.finditer(value)
    ]


def comparable_definitions(definitions: list[str], *, split_semicolons: bool) -> set[str]:
    texts = [part for text in definitions for part in (text.split(";") if split_semicolons else [text])]
    return {unicodedata.normalize("NFC", html_text(text)).casefold() for text in texts} - {""}


def same_definitions(definitions: list[str], other: list[str], *, split_semicolons: bool = False) -> bool:
    comparable = comparable_definitions(definitions, split_semicolons=split_semicolons)
    return bool(comparable) and comparable == comparable_definitions(other, split_semicolons=split_semicolons)
