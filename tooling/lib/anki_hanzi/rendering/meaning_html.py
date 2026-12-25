"""Render hanzi Meaning HTML from enriched lexicon state data."""

from __future__ import annotations

import html
import re

from anki_hanzi.lexicon import LexiconForm, LexiconWord
from anki_hanzi.lexicon.definitions import ErhuaVariantDefinition, split_definition_text
from anki_hanzi.pinyin import PINYIN_NUMBERED_TOKEN_RE, numbered_to_display, pinyin_syllables

# CC-CEDICT refers to other words as 書經|书经[Shu1 jing1], 年[nian2], or 衛生|卫生, and to a reading alone as [xue4].
REFERENCE_WORD = r"[^\s()\[\]|,;\"“”]+"
REFERENCE_RE = re.compile(
    rf"(?:{REFERENCE_WORD}\|)?(?P<simplified>{REFERENCE_WORD})?\[(?P<pinyin>[A-Za-z: ]+[1-5][A-Za-z1-5:, -]*)\]"
    rf"|{REFERENCE_WORD}\|(?P<simplified_without_pinyin>{REFERENCE_WORD})"
)
# Entries for other Traditional spellings point to the main one, which is often the same Simplified word.
SPELLING_NOTE_RE = re.compile(
    rf"\(?(?:\w+ )?(?:variant of|also written) (?:{REFERENCE_WORD}\|)?(?P<simplified>{REFERENCE_WORD})"
    r"(?: ?\[(?P<pinyin>[^\[\]]+)\])?\)?"
)
# Measure words are listed as "CL:條|条[tiao2],根[gen1]", either as a definition of their own right after the meanings
# they belong to, or in parentheses behind a single meaning.
MEASURE_WORD_PREFIX = "CL:"
INLINE_MEASURE_WORDS_RE = re.compile(r"\(CL:([^()]+)\)")


def tone_class(syllable: str) -> str:
    # Neutral tones are written as 5, and letters such as the K in "K ren2" have no number.
    return f"tone{syllable[-1]}" if syllable[-1] in "1234" else "tone0"


def colored_syllable(match: re.Match[str]) -> str:
    return f'<span class="{tone_class(match[0])}">{numbered_to_display(match[0])}</span>'


def pinyin_html(value: str, wrapper_class: str = "pinYinWrapper") -> str:
    # The erhua ending joins the syllable before it: "yi1 dian3 r5" is displayed as "yī diǎnr".
    value = re.sub(r"\s+(?=r5\b)", "", value)
    return f'<span class="{wrapper_class}">{PINYIN_NUMBERED_TOKEN_RE.sub(colored_syllable, value)}</span>'


def colored_character(character: str, css_class: str, reading: str) -> str:
    # The cards use the reading to look up the entry of a tapped character.
    return f'<span class="{css_class}" data-pinyin="{reading}">{character}</span>'


def colored_characters(value: str, pinyin: str) -> str:
    characters = list(value or "")
    syllables = pinyin_syllables(pinyin)
    if sum(character.isalnum() for character in characters) == len(syllables):
        remaining_syllables = iter(syllables)
        output: list[str] = []
        for character in characters:
            if character.isalnum():
                syllable = next(remaining_syllables)
                character = colored_character(
                    character,
                    tone_class(syllable),
                    numbered_to_display(syllable),
                )
            output.append(character)
        return "".join(output)

    fallback_class = tone_class(syllables[0]) if syllables else "tone0"
    return "".join(colored_character(character, fallback_class, "") for character in characters)


def reference_pinyin(value: str) -> str:
    """Normalize spellings such as "nu : 3", "ta1 , shei2", and "qi3lai5"."""
    value = re.sub(r"\s*:\s*", ":", value)
    value = re.sub(r"\s+,", ",", value)
    return re.sub(r"(?<=[1-5])(?=[A-Za-z])", " ", value)


def render_reference(match: re.Match[str]) -> str:
    if match["pinyin"] is None:
        return match["simplified_without_pinyin"]

    pinyin = reference_pinyin(match["pinyin"])
    # The card scripts hide .pinYinWrapper, so Pinyin inside definitions uses a class of its own.
    reading = pinyin_html(pinyin, "definition-pinyin")
    if match["simplified"] is None:
        return reading
    return f"{colored_characters(match['simplified'], pinyin)} {reading}"


def render_measure_words(value: str, label: str) -> str:
    words = [render_reference(match) for match in REFERENCE_RE.finditer(value)]
    return f"{label}{'s' if len(words) > 1 else ''}: {', '.join(words)}"


def render_definition_text(text: str) -> str:
    rendered = INLINE_MEASURE_WORDS_RE.sub(
        lambda match: f'<span class="measure-word">({render_measure_words(match[1], "measure word")})</span>',
        html.escape(text, quote=False),
    )
    return REFERENCE_RE.sub(render_reference, rendered)


def render_definition_list_item(text: str) -> str:
    if text.startswith(MEASURE_WORD_PREFIX):
        measure_words = render_measure_words(text.removeprefix(MEASURE_WORD_PREFIX), "Measure word")
        return f'<li class="measure-word">{measure_words}</li>'
    return f"<li>{render_definition_text(text)}</li>"


def render_erhua_list_item(item: ErhuaVariantDefinition) -> str:
    output = [
        f"<li>{render_definition_text(item.text)}",
        ' <ul class="derived-definitions derived-definitions--erhua">',
    ]
    for child in item.resolved_definitions:
        for part in split_definition_text(child.text):
            output.append(f"  {render_definition_list_item(part)}")
    output.append(" </ul></li>")
    return "".join(output)


def refers_to_itself(text: str, simplified: str, form: LexiconForm) -> bool:
    match = SPELLING_NOTE_RE.fullmatch(text)
    if match is None or match["simplified"] != simplified:
        return False
    if match["pinyin"] is None:
        return True
    return reference_pinyin(match["pinyin"]).casefold() in {reading.casefold() for reading in form.pinyin_readings}


def render_definition_list_items(simplified: str, form: LexiconForm) -> list[str]:
    rendered: list[str] = []
    seen: set[str] = set()
    for item in form.definition_items:
        if isinstance(item, ErhuaVariantDefinition) and item.resolved_definitions:
            rendered.append(render_erhua_list_item(item))
            seen.update(split_definition_text(item.text))
            continue

        for part in split_definition_text(item.text):
            if part in seen or refers_to_itself(part, simplified, form):
                continue
            seen.add(part)
            rendered.append(render_definition_list_item(part))
    return rendered


def render_meaning_form(word: LexiconWord, form: LexiconForm) -> str:
    simplified = word.simplified
    # The first reading determines the colors of the characters, also of the ones drawn on Write cards.
    first_reading = form.displayed_readings[0]

    output = [
        '<div class="char">  ',
        f'<span id="char-sim-id">{colored_characters(simplified, first_reading)} </span>',
        " </div>",
    ]

    output.extend(
        [
            " ",
            pinyin_html(" / ".join(form.displayed_readings)),
            " <ul>",
        ]
    )
    for list_item in render_definition_list_items(simplified, form):
        output.append(f"  {list_item}")
    output.append(" </ul>  ")
    return "".join(output)


def render_meaning_html(word: LexiconWord) -> str:
    return "".join(render_meaning_form(word, form) for form in word.forms_in_order())
