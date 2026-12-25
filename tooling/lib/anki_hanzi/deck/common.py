"""Shared paths and deck assembly helpers."""

from __future__ import annotations

import time
import zipfile
from pathlib import Path
from typing import Protocol

import genanki

from anki_hanzi.deck import identity

DECK_ROOT = "汉字 (Hànzì)"
TEMPLATE_RESOURCES_DIR = Path("tooling/lib/anki_hanzi/deck/template_resources")
# The Nix build downloads these and puts them next to the committed resources.
HANZI_WRITER_PACKAGE_JSON = TEMPLATE_RESOURCES_DIR / "hanzi-writer/package.json"
HANZI_WRITER_DATA_DIR = TEMPLATE_RESOURCES_DIR / "hanzi-writer-data"
# The leading underscore keeps Anki from deleting files that only the templates use.
MEDIA_FILES = [
    str(TEMPLATE_RESOURCES_DIR / "fonts/_MaterialSymbolsOutlined.woff2"),
    *map(str, sorted(TEMPLATE_RESOURCES_DIR.glob("files/_*"))),
]

CARD_TYPES = ["Meaning", "Pinyin", "Write"]


class NoteEntry(Protocol):
    def fields(self, card_type: str, build_id: str) -> list[str]: ...

    @property
    def tags(self) -> tuple[str, ...]: ...


def create_deck(
    deck_name: str,
    card_type: str,
    model: genanki.Model,
    entries: list[NoteEntry],
    build_id: str,
) -> genanki.Deck:
    deck = genanki.Deck(identity.stable_id(f"deck:{deck_name}"), deck_name)
    for entry in entries:
        fields = entry.fields(card_type, build_id)
        note_id = fields[-2]
        deck.add_note(
            genanki.Note(
                model=model,
                fields=fields,
                tags=identity.anki_tag_names(entry.tags),
                guid=identity.stable_note_guid(note_id),
            )
        )
    return deck


def write_to_zip(archive: zipfile.ZipFile, filename: str, data: bytes, timestamp: int) -> None:
    info = zipfile.ZipInfo(filename, time.gmtime(timestamp)[:6])
    archive.writestr(info, data, zipfile.ZIP_DEFLATED)
