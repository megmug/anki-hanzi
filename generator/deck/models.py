"""Assemble the note types from the files in cards."""

from __future__ import annotations

import re

import genanki

from generator.deck.common import DECK_ROOT
from generator.deck.config import DeckConfig
from generator.deck.identity import stable_id
from generator.paths import CARDS_DIR

FIELDS = ("Simplified", "Pinyin", "Meaning", "Audio", "NoteID", "BuildID")
INCLUDE_RE = re.compile(r"<!-- include (\S+) -->|/\* include (\S+) \*/")


def render(path: str, data: dict[str, str]) -> str:
    """Return a file with the contents of all files it includes.

    HTML files use lines such as "<!-- include parts/sidebar.html -->", and scripts "/* include scripts/sidebar.js */".
    Files in data/ do not exist in the repository, because the build generates them.
    """
    if path in data:
        return data[path]
    text = (CARDS_DIR / path).read_text(encoding="utf-8").rstrip("\n")
    return INCLUDE_RE.sub(lambda match: render(match[1] or match[2], data), text)


def create_models(config: DeckConfig, *, strokes: str, dictionary: str) -> dict[str, genanki.Model]:
    models: dict[str, genanki.Model] = {}
    for card_type in config.card_types:
        name = f"{DECK_ROOT}::{card_type}"
        data = {
            "data/settings.js": f"window.HANZI_CARD_SETTINGS = {config.card_settings_json(card_type)};",
            "data/strokes.js": strokes,
            "data/dictionary.js": dictionary,
        }
        models[card_type] = genanki.Model(
            model_id=stable_id(f"model:{name}"),
            name=name,
            fields=[{"name": field} for field in FIELDS],
            templates=[
                {
                    "name": f"Card 1 - {card_type}",
                    "qfmt": render(f"{card_type.lower()}_front.html", data),
                    "afmt": render(f"{card_type.lower()}_back.html", data),
                }
            ],
            css=render("style.css", data),
        )
    return models
