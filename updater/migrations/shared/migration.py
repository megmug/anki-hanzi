"""Check, apply, and verify a migration.

Used by: from_0c27e4d, to_0c27e4d
"""

from __future__ import annotations

import traceback
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..interface import ReportItem, StepReport
from .records import (
    KINDS,
    MigrationError,
    Record,
    collection,
    database,
    deck_ids_under,
    id_list,
    read_deck,
    read_package,
)
from .transfer import (
    deck_id_by_name,
    delete_reviews,
    import_package,
    preset_id_by_name,
    read_reviews,
    remove_deck,
    remove_notetypes,
    schedule_of,
    set_preset,
    suspend_cards,
    write_reviews,
    write_schedule,
)

# All packages use this deck name. The migrated deck keeps the name of the old one.
PACKAGE_ROOT = "汉字 (Hànzì)"
MAX_EXAMPLES = 20

Matcher = Callable[[dict[str, Record], dict[str, Record]], dict[str, str]]


def examples(values: Iterable[object]) -> list[str]:
    lines = [str(value) for value in values]
    return lines[:MAX_EXAMPLES] + [f"... and {len(lines) - MAX_EXAMPLES} more"] * (len(lines) > MAX_EXAMPLES)


def kind_counts(records: list[Record]) -> str:
    counts = Counter(record.kind for record in records)
    return ", ".join(f"{counts[kind]} {kind}" for kind in KINDS)


def index_by_key(records: Iterable[Record], description: str, problems: list[str]) -> dict[str, Record]:
    by_key: dict[str, Record] = {}
    for record in records:
        if by_key.setdefault(record.key, record) is not record:
            problems.append(f"{description} exists several times: {record}")
    return by_key


@dataclass(frozen=True)
class Plan:
    old_records: list[Record]
    learned: dict[str, Record]
    new: dict[str, Record]
    matches: dict[str, str]
    # Learned cards whose progress is lost, because the new package does not contain them or merges them with another one.
    removed: list[str]
    merged: list[str]
    problems: list[str]

    @property
    def changed_matches(self) -> list[str]:
        return [f"{self.learned[old]} -> {self.new[new]}" for old, new in sorted(self.matches.items()) if old != new]

    @property
    def lost_progress_items(self) -> list[ReportItem]:
        items = [
            (
                self.removed,
                "Removed cards",
                "learned cards are no longer in the new package. Their progress and reviews are deleted.",
            ),
            (
                self.merged,
                "Merged cards",
                "learned cards are now one card with another learned card, whose longer interval is kept.",
            ),
        ]
        return [
            ReportItem("warn", title, f"{len(cards)} {explanation}", examples(cards))
            for cards, title, explanation in items
            if cards
        ]


def notetype_problems(records: list[Record], root: str) -> list[str]:
    problems: list[str] = []
    card_ids = id_list(record.card["id"] for record in records)
    for notetype_id, name in sorted({(record.notetype_id, record.notetype_name) for record in records}):
        if database().scalar(
            "select count(*) from notes left join cards on cards.nid = notes.id "
            f"where notes.mid = ? and (cards.id is null or cards.id not in {card_ids})",
            notetype_id,
        ):
            problems.append(f"The note type {name} is also used outside of {root}")
    return problems


def keep_best_progress(learned: dict[str, Record], matches: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """If several cards became one, transfer the progress of the one with the longest interval."""
    old_by_new: dict[str, list[str]] = defaultdict(list)
    for old, new in matches.items():
        old_by_new[new].append(old)

    best_matches: dict[str, str] = {}
    merged: list[str] = []
    for new, candidates in old_by_new.items():
        best, *others = sorted(
            candidates, key=lambda old: (learned[old].card["ivl"], learned[old].card["reps"]), reverse=True
        )
        best_matches[best] = new
        merged += [f"{learned[old]} is replaced by {learned[best]}" for old in others]
    return best_matches, merged


def plan_migration(apkg_path: str, deck_root: str, match: Matcher) -> Plan:
    old_records = read_deck(deck_root)
    new_records = read_package(apkg_path)
    problems: list[str] = []

    if deck_root != PACKAGE_ROOT and deck_ids_under(PACKAGE_ROOT):
        problems.append(f"There is another deck named {PACKAGE_ROOT}")
    for description, records in (("deck", old_records), ("package", new_records)):
        builds = Counter(record.build_id for record in records)
        if len(builds) != 1:
            problems.append(f"The cards of the {description} do not have the same BuildID: {dict(builds)}")
    other_decks = {record.deck_name for record in new_records if record.deck_name.split("::")[0] != PACKAGE_ROOT}
    if other_decks:
        problems.append(f"The package contains cards outside of {PACKAGE_ROOT}: {', '.join(sorted(other_decks))}")
    filtered_decks = {record.deck_name for record in old_records if record.card["odid"]}
    if filtered_decks:
        problems.append(
            f"There are cards in filtered decks: {', '.join(sorted(filtered_decks))}. "
            "Empty these decks in Anki to return the cards to their original decks before migrating."
        )
    problems.extend(notetype_problems(old_records, deck_root))

    learned = index_by_key((record for record in old_records if record.is_learned), "Learned card", problems)
    new = index_by_key(new_records, "New card", problems)
    matches = match(learned, new)
    removed = sorted(str(learned[key]) for key in learned.keys() - matches.keys())
    best_matches, merged = keep_best_progress(learned, matches)
    return Plan(old_records, learned, new, best_matches, removed, merged, problems)


def replace_deck(apkg_path: str, deck_root: str, plan: Plan) -> dict[str, Record]:
    remove_deck(deck_root)
    remove_notetypes({record.notetype_id: record.notetype_name for record in plan.old_records})
    import_package(apkg_path)

    problems: list[str] = []
    imported = index_by_key(read_deck(PACKAGE_ROOT), "Imported card", problems)
    if imported.keys() != plan.new.keys():
        problems.append("The imported cards differ from those of the package")
    if problems:
        raise MigrationError("The import failed:\n" + "\n".join(examples(problems)))
    return imported


def verify(plan: Plan, deck_root: str, preset_id: int, reviews: dict[str, list[Sequence[Any]]]) -> list[str]:
    problems: list[str] = []
    final = index_by_key(read_deck(deck_root), "Migrated card", problems)
    if final.keys() != plan.new.keys():
        problems.append("The migrated cards differ from those of the package")
        return problems

    old_key_by_new = {new: old for old, new in plan.matches.items()}
    for key, record in final.items():
        old_key = old_key_by_new.get(key)
        if old_key is None:
            if record.card["queue"] != -1:
                problems.append(f"New card is not suspended: {record}")
        elif schedule_of(record) != schedule_of(plan.learned[old_key]):
            problems.append(f"The schedule differs: {record}")
        elif read_reviews(record.card["id"]) != reviews[old_key]:
            problems.append(f"The review history differs: {record}")
        if record.notetype_name.endswith("+"):
            problems.append(f"The note type was renamed during the import: {record.notetype_name}")

    if sum(record.review_count for record in final.values()) != sum(map(len, reviews.values())):
        problems.append("Cards without learning progress have reviews")
    if any(
        int(collection().decks.config_dict_for_deck_id(deck_id)["id"]) != preset_id
        for deck_id in deck_ids_under(deck_root)
    ):
        problems.append("The deck does not use the selected preset")
    return problems


class DeckMigration:
    """A migration that only differs from others in how it assigns the old notes to the new ones."""

    def __init__(self, *, name: str, description: str, match: Matcher) -> None:
        self.name = name
        self.description = description
        self.match = match

    def check(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        try:
            preset_id_by_name(preset_name)
            plan = plan_migration(apkg_path, deck_root, self.match)
        except MigrationError as error:
            return StepReport(success=False, text=str(error))

        changed = plan.changed_matches
        items = [
            *plan.lost_progress_items,
            ReportItem("ok", "Current deck", f"{deck_root}: {kind_counts(plan.old_records)}, preset {preset_name}"),
            ReportItem("ok", "New package", f"{Path(apkg_path).name}: {kind_counts(list(plan.new.values()))}"),
            ReportItem(
                "warn" if changed else "ok",
                "Learned cards",
                f"{len(plan.matches)} of {len(plan.learned)} learned cards are in the new package, "
                f"{len(changed)} of them with a new NoteID.",
                examples(changed),
            ),
            ReportItem(
                "error" if plan.problems else "ok",
                "Result",
                "The migration is not possible." if plan.problems else "The migration is possible.",
                examples(plan.problems),
            ),
        ]
        return report(items, success=not plan.problems, details=[*plan.removed, *plan.merged, *changed, *plan.problems])

    def apply(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        savepoint = False
        try:
            preset_id = preset_id_by_name(preset_name)
            plan = plan_migration(apkg_path, deck_root, self.match)
            if plan.problems:
                raise MigrationError("The migration is not possible:\n" + "\n".join(plan.problems))
            reviews = {key: read_reviews(plan.learned[key].card["id"]) for key in plan.matches}

            imported = replace_deck(apkg_path, deck_root, plan)

            database().execute("savepoint hanzi_migration")
            savepoint = True
            suspend_cards(record.card["id"] for record in imported.values())
            # Anki keeps the reviews of removed cards, and new cards can get the IDs of old ones.
            delete_reviews(record.card["id"] for record in [*plan.old_records, *imported.values()])
            for old_key, new_key in plan.matches.items():
                card_id = imported[new_key].card["id"]
                write_schedule(card_id, schedule_of(plan.learned[old_key]))
                write_reviews(card_id, reviews[old_key])
            set_preset(PACKAGE_ROOT, preset_id)
            if deck_root != PACKAGE_ROOT:
                collection().decks.rename(deck_id_by_name(PACKAGE_ROOT), deck_root)
            database().execute("release savepoint hanzi_migration")
            savepoint = False

            problems = verify(plan, deck_root, preset_id, reviews)
        # Whatever goes wrong, undo what is possible and report the error.
        except Exception:  # noqa: BLE001
            error = traceback.format_exc()
            if savepoint:
                database().execute("rollback to savepoint hanzi_migration")
                database().execute("release savepoint hanzi_migration")
            return StepReport(success=False, text="The migration failed.\n\n" + error)

        changed = plan.changed_matches
        items = [
            ReportItem(
                "error" if problems else "ok",
                "Verification",
                "The migrated deck needs attention." if problems else "The migrated deck is complete.",
                examples(problems),
            ),
            ReportItem(
                "warn" if changed else "ok",
                "Learned cards",
                f"The progress of {len(plan.matches)} cards was transferred, {len(changed)} of them have a new NoteID.",
                examples(changed),
            ),
            *plan.lost_progress_items,
            ReportItem("ok", "Review history", f"{sum(map(len, reviews.values()))} reviews were transferred."),
            ReportItem("ok", "New cards", f"{len(plan.new) - len(plan.matches)} cards are new or not learned."),
        ]
        return report(items, success=not problems, details=[*plan.removed, *plan.merged, *changed, *problems])


def report(items: list[ReportItem], *, success: bool, details: list[str]) -> StepReport:
    lines = [f"{item.title}: {item.detail}" for item in items]
    if details:
        lines += ["", "Details:", *details]
    return StepReport(success=success, text="\n".join(lines), items=items)
