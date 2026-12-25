"""Find the Hanzi decks of the collection, and the build that a deck or package belongs to."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aqt import mw

HANZI_NOTETYPE_PREFIXES = ("汉字 (Hànzì)::", "Basic - New HSK (2025) - ")


@dataclass(frozen=True)
class Build:
    build_id: str | None
    cards: int

    def __str__(self) -> str:
        return f"build {self.build_id or 'unknown'}, {self.cards} cards"


def read_build(notetypes: Iterable[dict[str, Any]], notes: Iterable[tuple[int, str]]) -> Build:
    """Return the BuildID that all notes have in common."""
    position_by_notetype = {
        int(notetype["id"]): field["ord"]
        for notetype in notetypes
        for field in notetype["flds"]
        if field["name"] == "BuildID"
    }
    builds: Counter[str | None] = Counter()
    for notetype_id, fields in notes:
        position = position_by_notetype.get(int(notetype_id))
        builds[None if position is None else fields.split("\x1f")[position] or None] += 1
    return Build(build_id=next(iter(builds)) if len(builds) == 1 else None, cards=builds.total())


def cards_under(root: str) -> str:
    ids = ",".join(
        str(int(deck.id))
        for deck in mw.col.decks.all_names_and_ids()
        if deck.name == root or deck.name.startswith(root + "::")
    )
    # A card in a filtered deck keeps its home deck in odid.
    return f"cards join notes on notes.id = cards.nid where cards.did in ({ids}) or cards.odid in ({ids})"


def hanzi_deck_roots() -> list[str]:
    hanzi_notetypes = {
        int(notetype.id)
        for notetype in mw.col.models.all_names_and_ids()
        if notetype.name.startswith(HANZI_NOTETYPE_PREFIXES)
    }
    roots = sorted({deck.name.split("::")[0] for deck in mw.col.decks.all_names_and_ids()})
    return [
        root
        for root in roots
        if hanzi_notetypes.intersection(mw.col.db.list(f"select distinct notes.mid from {cards_under(root)}"))
    ]


def read_deck_build(root: str) -> Build:
    return read_build(mw.col.models.all(), mw.col.db.all(f"select notes.mid, notes.flds from {cards_under(root)}"))


def read_package_build(path: str) -> Build:
    with tempfile.TemporaryDirectory(prefix="hanzi-migrator-") as directory:
        with zipfile.ZipFile(path) as archive:
            name = "collection.anki21" if "collection.anki21" in archive.namelist() else "collection.anki2"
            database = Path(directory) / name
            database.write_bytes(archive.read(name))
        connection = sqlite3.connect(database)
        try:
            notetypes = json.loads(connection.execute("select models from col").fetchone()[0])
            notes = connection.execute("select notes.mid, notes.flds from cards join notes on notes.id = cards.nid")
            return read_build(
                [{**notetype, "id": notetype_id} for notetype_id, notetype in notetypes.items()],
                notes.fetchall(),
            )
        finally:
            connection.close()


def preset_of(root: str) -> str:
    return mw.col.decks.config_dict_for_deck_id(mw.col.decks.id_for_name(root))["name"]
