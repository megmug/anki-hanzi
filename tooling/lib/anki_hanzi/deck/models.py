"""genanki model construction for the hanzi deck."""

from __future__ import annotations

import genanki

from anki_hanzi.deck.config import DeckConfig
from anki_hanzi.deck.template_generation import HanziTemplateGenerator


def create_models(config: DeckConfig, *, hanzi_writer_data: str, character_meanings: str) -> dict[str, genanki.Model]:
    specs = HanziTemplateGenerator().model_specs(config, hanzi_writer_data, character_meanings)
    return {card_type: spec.to_genanki_model() for card_type, spec in specs.items()}
