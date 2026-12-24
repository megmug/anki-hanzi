"""Render hanzi Meaning HTML from enriched lexicon state data."""

from __future__ import annotations

import html
import re

from colorize_pinyin import colorized_HTML_string_from_string

from anki_hanzi.lexicon import LexiconForm, LexiconWord
from anki_hanzi.lexicon.definitions import ErhuaVariantDefinition, split_definition_text
from anki_hanzi.pinyin import numbered_to_display, pinyin_syllables, tone_from_numbered_syllable

TONE_CLASSES = ["tone0", "tone1", "tone2", "tone3", "tone4"]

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


def tone_class_from_numbered_syllable(value: str) -> str:
    tone = tone_from_numbered_syllable(value)
    return "tone0" if tone == 5 else f"tone{tone}"


def pinyin_html(value: str, wrapper_class: str = "pinYinWrapper") -> str:
    display = numbered_to_display(value)
    colored = colorized_HTML_string_from_string(
        display,
        wrapper_class,
        TONE_CLASSES,
    )
    if colored is not None:
        return colored
    return f'<span class="{wrapper_class}"><span class="tone0">{display}</span></span>'


def colored_character(character: str, tone_class: str, reading: str) -> str:
    # The cards use the reading to look up the entry of a tapped character.
    return f'<span class="{tone_class}" data-pinyin="{reading}">{character}</span>'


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
                    tone_class_from_numbered_syllable(syllable),
                    numbered_to_display(syllable),
                )
            output.append(character)
        return "".join(output)

    fallback_class = tone_class_from_numbered_syllable(syllables[0]) if syllables else "tone0"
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
    primary_pinyin = form.pinyin
    pinyin = form.pinyin_reading_string

    output = [
        '<div class="char">  ',
        f'<span id="char-sim-id">{colored_characters(simplified, primary_pinyin)} </span>',
        " </div>",
    ]

    output.extend(
        [
            " ",
            pinyin_html(pinyin),
            " <ul>",
        ]
    )
    for list_item in render_definition_list_items(simplified, form):
        output.append(f"  {list_item}")
    output.append(" </ul>  ")
    return "".join(output)


def render_meaning_html(word: LexiconWord) -> str:
    return "".join(render_meaning_form(word, form) for form in word.forms_in_order())
