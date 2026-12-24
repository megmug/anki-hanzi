"""Dictionary entries for the characters that can be tapped inside definitions."""

from __future__ import annotations

import json
import re

from anki_hanzi.deck.entries import EnrichedWordEntry
from anki_hanzi.lexicon import LexiconState
from anki_hanzi.pinyin import numbered_to_display
from anki_hanzi.rendering.meaning_html import render_meaning_form


TAPPABLE_CHARACTER_RE = re.compile(r' data-pinyin="[^"]*">([^<])</span>')


def build_character_meanings(state: LexiconState, entries: list[EnrichedWordEntry]) -> str:
    """Build the script that gives the cards every entry they can show, with one item per reading."""
    characters = {character for entry in entries for character in TAPPABLE_CHARACTER_RE.findall(entry.meaning_html)}
    meanings = {
        character: [
            {
                "readings": [numbered_to_display(reading) for reading in form.pinyin_readings],
                "html": render_meaning_form(state.words[character], form),
            }
            for form in state.words[character].forms_in_order()
        ]
        for character in sorted(characters)
        if character in state.words
    }
    # "</" could end the surrounding script element early.
    data = json.dumps(meanings, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"window.hanziCharacterMeanings = {data};\n"
