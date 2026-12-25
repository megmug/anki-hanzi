"""Read the cards of a deck or a package."""

from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import tempfile
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aqt import mw

KINDS = ("Meaning", "Pinyin", "Write")
CARD_COLUMNS = (
    *("id", "nid", "did", "ord", "type", "queue", "due", "ivl", "factor", "reps", "lapses", "left"),
    *("odue", "odid", "flags", "data"),
)


class MigrationError(Exception):
    """The collection or package is not in the state that the migration expects."""


def plain_text(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(value))).strip()


@dataclass(frozen=True)
class Record:
    """A card with its note. Every Hanzi note has exactly one card."""

    kind: str | None
    fields: dict[str, str]
    notetype_id: int
    notetype_name: str
    deck_name: str
    card: dict[str, Any]
    review_count: int

    def __str__(self) -> str:
        return f"{self.simplified} / {self.pinyin} / {self.kind}"

    @property
    def simplified(self) -> str:
        return plain_text(self.fields.get("Simplified", ""))

    @property
    def pinyin(self) -> str:
        return plain_text(self.fields.get("Pinyin", ""))

    @property
    def build_id(self) -> str:
        return self.fields.get("BuildID", "") or "<missing>"

    @property
    def key(self) -> str | None:
        note_id = self.fields.get("NoteID", "").strip()
        if note_id:
            return note_id
        if not self.kind or not self.simplified or not self.pinyin:
            return None
        return hashlib.sha256(f"{self.kind}\0{self.simplified}\0{self.pinyin.casefold()}".encode()).hexdigest()

    @property
    def is_learned(self) -> bool:
        if self.card["reps"] or self.card["lapses"] or self.card["data"].strip() not in {"", "{}"}:
            return True
        # Anki keeps the reviews of cards that were reset. If they are suspended as well, there is nothing to transfer.
        is_suspended_new_card = self.card["type"] == 0 and self.card["queue"] == -1
        return self.review_count > 0 and not is_suspended_new_card


def is_hanzi_notetype(name: str) -> bool:
    return name.startswith(("汉字 (Hànzì)::", "Basic - New HSK (2025) - "))


def id_list(ids: Iterable[int]) -> str:
    return "(" + ",".join(str(int(value)) for value in ids) + ")"


def infer_kind(*names: str) -> str | None:
    for name in names:
        for kind in KINDS:
            if re.search(rf"(?<![a-z]){kind.lower()}(?![a-z])", name.lower()):
                return kind
    return None


def read_records(
    query: Callable[[str], Iterable[Any]],
    notetypes: dict[int, dict[str, Any]],
    deck_names: dict[int, str],
    condition: str,
) -> list[Record]:
    records: list[Record] = []
    columns = ", ".join(f"cards.{column}" for column in CARD_COLUMNS)
    for *card_values, notetype_id, field_text, review_count in query(
        f"select {columns}, notes.mid, notes.flds, (select count(*) from revlog where cid = cards.id) "
        f"from cards left join notes on notes.id = cards.nid where {condition} order by cards.id"
    ):
        card = dict(zip(CARD_COLUMNS, card_values))
        if notetype_id is None:
            raise MigrationError(f"Card {card['id']} references the missing note {card['nid']}")
        notetype = notetypes.get(int(notetype_id))
        if notetype is None:
            raise MigrationError(f"Card {card['id']} references the missing note type {notetype_id}")

        templates = notetype["tmpls"]
        template_name = templates[card["ord"]]["name"] if card["ord"] < len(templates) else ""
        deck_name = deck_names.get(int(card["did"]), str(card["did"]))
        records.append(
            Record(
                kind=infer_kind(notetype["name"], template_name, deck_name),
                fields=dict(zip((field["name"] for field in notetype["flds"]), field_text.split("\x1f"))),
                notetype_id=int(notetype_id),
                notetype_name=notetype["name"],
                deck_name=deck_name,
                card=card,
                review_count=int(review_count),
            )
        )
    return records


def deck_names() -> dict[int, str]:
    return {int(deck.id): deck.name for deck in mw.col.decks.all_names_and_ids()}


def deck_ids_under(root: str) -> list[int]:
    return [deck_id for deck_id, name in deck_names().items() if name == root or name.startswith(root + "::")]


def read_deck(root: str) -> list[Record]:
    deck_ids = deck_ids_under(root)
    if not deck_ids:
        raise MigrationError(f"There is no deck named {root!r}")
    # A card in a filtered deck keeps its home deck in odid.
    condition = f"cards.did in {id_list(deck_ids)} or cards.odid in {id_list(deck_ids)}"
    notetypes = {int(notetype["id"]): notetype for notetype in mw.col.models.all()}
    return read_records(mw.col.db.all, notetypes, deck_names(), condition)


def read_package(apkg_path: str) -> list[Record]:
    with tempfile.TemporaryDirectory(prefix="hanzi-migration-") as directory:
        with zipfile.ZipFile(apkg_path) as archive:
            names = [name for name in ("collection.anki21", "collection.anki2") if name in archive.namelist()]
            if not names:
                raise MigrationError("The package contains no collection.anki2 or collection.anki21")
            path = Path(directory) / names[0]
            path.write_bytes(archive.read(names[0]))

        connection = sqlite3.connect(path)
        try:
            notetypes, decks = map(json.loads, connection.execute("select models, decks from col").fetchone())
            return read_records(
                connection.execute,
                {int(notetype_id): notetype for notetype_id, notetype in notetypes.items()},
                {int(deck_id): deck["name"] for deck_id, deck in decks.items()},
                "true",
            )
        finally:
            connection.close()
