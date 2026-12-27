"""Replace a deck and write the learning progress to its new cards.

Used by: from_0c27e4d, to_0c27e4d
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from typing import Any

from anki.decks import DeckConfigId, DeckId
from anki.models import NotetypeId
from aqt import mw

from .records import MigrationError, Record, collection, database, deck_ids_under, id_list

SCHEDULE_COLUMNS = (
    *("type", "queue", "due", "ivl", "factor", "reps", "lapses", "left"),
    *("odue", "odid", "flags", "data"),
)
REVIEW_COLUMNS = ("id", "ease", "ivl", "lastIvl", "factor", "time", "type")


def deck_id_by_name(name: str) -> DeckId:
    deck_id = collection().decks.id_for_name(name)
    if deck_id is None:
        raise MigrationError(f"There is no deck named {name!r}")
    return deck_id


def preset_id_by_name(name: str) -> DeckConfigId:
    ids = [DeckConfigId(int(preset["id"])) for preset in collection().decks.all_config() if preset["name"] == name]
    if len(ids) != 1:
        raise MigrationError(f"Expected exactly one deck preset named {name!r}, found {len(ids)}")
    return ids[0]


def read_reviews(card_id: int) -> list[Sequence[Any]]:
    return [*database().all(f"select {', '.join(REVIEW_COLUMNS)} from revlog where cid = ? order by id", card_id)]


def remove_deck(root: str) -> None:
    mw.progress.start(label="Deleting old Hanzi deck...", immediate=True)
    try:
        collection().decks.remove([deck_id_by_name(root)])
    finally:
        mw.progress.finish()


def remove_notetypes(names_by_id: dict[int, str]) -> None:
    for notetype_id, name in names_by_id.items():
        if database().scalar("select count(*) from notes where mid = ?", notetype_id):
            raise MigrationError(f"The old note type {name!r} still has notes")
        collection().models.remove(NotetypeId(notetype_id))


def import_package(apkg_path: str) -> None:
    from anki.import_export_pb2 import ImportAnkiPackageOptions, ImportAnkiPackageRequest
    from aqt.operations import on_op_finished

    options = ImportAnkiPackageOptions(with_scheduling=False, with_deck_configs=False)
    mw.progress.start(label="Importing Hanzi package...", immediate=True)
    try:
        result = collection().import_anki_package(ImportAnkiPackageRequest(package_path=apkg_path, options=options))
    finally:
        mw.progress.finish()

    try:
        on_op_finished(mw, result, None)
    # The import is done at this point. Failing to refresh the window must not stop the migration.
    except Exception:  # noqa: BLE001, S110
        pass


def suspend_cards(card_ids: Iterable[int]) -> None:
    database().execute(
        f"update cards set queue = -1, mod = ?, usn = -1 where id in {id_list(card_ids)}", int(time.time())
    )


def write_schedule(card_id: int, schedule: list[Any]) -> None:
    assignments = ", ".join(f"{column} = ?" for column in SCHEDULE_COLUMNS)
    database().execute(
        f"update cards set {assignments}, mod = ?, usn = -1 where id = ?", *schedule, int(time.time()), card_id
    )


def delete_reviews(card_ids: Iterable[int]) -> None:
    database().execute(f"delete from revlog where cid in {id_list(card_ids)}")


def write_reviews(card_id: int, reviews: list[Sequence[Any]]) -> None:
    for review in reviews:
        database().execute(
            f"insert into revlog (cid, usn, {', '.join(REVIEW_COLUMNS)}) values (?, -1, ?, ?, ?, ?, ?, ?, ?)",
            card_id,
            *review,
        )


def set_preset(root: str, preset_id: DeckConfigId) -> None:
    for deck_id in deck_ids_under(root):
        deck = collection().decks.get(deck_id)
        if deck is None:
            raise MigrationError(f"There is no deck with the ID {deck_id}")
        collection().decks.set_config_id_for_deck_dict(deck, preset_id)
        collection().decks.update(deck, preserve_usn=False)


def schedule_of(record: Record) -> list[Any]:
    return [record.card[column] for column in SCHEDULE_COLUMNS]
