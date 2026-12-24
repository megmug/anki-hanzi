"""Render hanzi Meaning HTML from enriched lexicon state data."""

from __future__ import annotations

import html
import re

from anki_hanzi.lexicon.definitions import ErhuaVariantDefinition, split_definition_text
from anki_hanzi.lexicon import LexiconForm, LexiconWord
from anki_hanzi.pinyin import numbered_to_display, pinyin_syllables, tone_from_numbered_syllable
from colorize_pinyin import colorized_HTML_string_from_string


TONE_CLASSES = ["tone0", "tone1", "tone2", "tone3", "tone4"]

# CC-CEDICT notes measure words as "CL:條|条[tiao2],根[gen1]", either as a definition of their own right after the
# meanings they belong to, or in parentheses behind a single meaning.
MEASURE_WORD_PREFIX = "CL:"
INLINE_MEASURE_WORDS_RE = re.compile(r"\(CL:([^()]+)\)")
MEASURE_WORD_RE = re.compile(r"(?:[^\s,|\[\]]+\|)?(?P<simplified>[^\s,|\[\]]+)\[(?P<pinyin>[^\[\]]+)\]")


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


def colored_characters(value: str, pinyin: str) -> str:
    characters = list(value or "")
    syllables = pinyin_syllables(pinyin)
    if len(characters) == len(syllables):
        return "".join(
            f'<span class="{tone_class_from_numbered_syllable(syllable)}">{character}</span>'
            for character, syllable in zip(characters, syllables)
        )

    fallback_class = tone_class_from_numbered_syllable(syllables[0]) if syllables else "tone0"
    return "".join(f'<span class="{fallback_class}">{character}</span>' for character in characters)


def render_measure_words(value: str, label: str) -> str:
    # The card scripts hide .pinYinWrapper, so measure words use a class of their own.
    words = [
        f"{colored_characters(match['simplified'], match['pinyin'])} "
        f"{pinyin_html(match['pinyin'], 'measure-word-pinyin')}"
        for match in MEASURE_WORD_RE.finditer(value)
    ]
    return f"{label}{'s' if len(words) > 1 else ''}: {', '.join(words)}"


def render_definition_text(text: str) -> str:
    return INLINE_MEASURE_WORDS_RE.sub(
        lambda match: f'<span class="measure-word">({render_measure_words(match[1], "measure word")})</span>',
        html.escape(text, quote=False),
    )


def render_definition_list_item(text: str) -> str:
    if text.startswith(MEASURE_WORD_PREFIX):
        measure_words = render_measure_words(text.removeprefix(MEASURE_WORD_PREFIX), "Measure word")
        return f'<li class="measure-word">{measure_words}</li>'
    return f"<li>{render_definition_text(text)}</li>"


def render_erhua_list_item(item: ErhuaVariantDefinition) -> str:
    output = [
        f"<li>{html.escape(item.text, quote=False)}",
        ' <ul class="derived-definitions derived-definitions--erhua">',
    ]
    for child in item.resolved_definitions:
        for part in split_definition_text(child.text):
            output.append(f"  {render_definition_list_item(part)}")
    output.append(" </ul></li>")
    return "".join(output)


def render_definition_list_items(form: LexiconForm) -> list[str]:
    rendered: list[str] = []
    seen: set[str] = set()
    for item in form.definition_items:
        if isinstance(item, ErhuaVariantDefinition) and item.resolved_definitions:
            rendered.append(render_erhua_list_item(item))
            seen.update(split_definition_text(item.text))
            continue

        for part in split_definition_text(item.text):
            if part in seen:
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
    for list_item in render_definition_list_items(form):
        output.append(f"  {list_item}")
    output.append(" </ul>  ")
    return "".join(output)


def render_meaning_html(word: LexiconWord) -> str:
    return "".join(render_meaning_form(word, form) for form in word.forms_in_order())
