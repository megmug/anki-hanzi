"""Check, apply, and verify a migration.

Used by: from_0c27e4d, to_0c27e4d
"""

from __future__ import annotations

import re
import traceback
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..interface import ReportItem, StepReport
from .definitions import changed_definitions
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
    add_tag,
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


def cards(count: int, kind: str = "") -> str:
    return f"{count:,} {kind}card{'' if count == 1 else 's'}"


def learned_cards(count: int) -> str:
    return cards(count, "learned ")


def definitions_item(changes: list[str]) -> ReportItem:
    words = f"{len(changes):,} learned word{'' if len(changes) == 1 else 's'}"
    return ReportItem("info", f"Changed definitions: {words}", details=changes)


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
    # The new cards for each tag that the user or Anki added, whether the cards are learned or not.
    tags: dict[str, set[str]]
    # Cards with such tags that the new package does not contain.
    removed_tags: list[str]
    # The old and new definitions of the learned words for which they differ.
    changed_definitions: list[str]
    problems: list[str]

    @property
    def changed_matches(self) -> list[str]:
        return [f"{self.learned[old]} -> {self.new[new]}" for old, new in sorted(self.matches.items()) if old != new]

    @property
    def report_items(self) -> list[ReportItem]:
        items = [ReportItem("ok", f"The progress of {learned_cards(len(self.matches))} is kept")]
        if self.tags:
            items.append(ReportItem("ok", f"Your tags on {cards(self.tagged_count)} are kept", self.tag_summary))
        if self.removed:
            items.append(
                ReportItem(
                    "warn",
                    f"No longer in the deck: {learned_cards(len(self.removed))}",
                    "Their progress and reviews will be deleted.",
                    examples(self.removed),
                )
            )
        if self.merged:
            items.append(
                ReportItem(
                    "warn",
                    f"Merged with another card: {learned_cards(len(self.merged))}",
                    "The longer interval is kept, and the other progress will be deleted.",
                    examples(self.merged),
                )
            )
        if self.removed_tags:
            items.append(
                ReportItem(
                    "warn",
                    f"No longer in the deck: {cards(len(self.removed_tags))} with your tags",
                    "These tags will be deleted.",
                    examples(self.removed_tags),
                )
            )
        if self.changed_definitions:
            items.append(definitions_item(self.changed_definitions))
        return items

    @property
    def tagged_count(self) -> int:
        return len(set[str]().union(*self.tags.values()))

    @property
    def tag_summary(self) -> str:
        return ", ".join(examples(f"{tag} ({len(keys):,})" for tag, keys in sorted(self.tags.items())))

    @property
    def details(self) -> list[str]:
        """The full lists for the text of the report."""
        lists = {
            "Removed learned cards, whose progress is deleted": self.removed,
            "Merged learned cards, of which the longer interval is kept": self.merged,
            "Learned cards with a new NoteID": self.changed_matches,
            "Transferred tags": [f"{tag}: {cards(len(keys))}" for tag, keys in sorted(self.tags.items())],
            "Removed cards with tags": self.removed_tags,
            "Learned words with changed definitions": self.changed_definitions,
        }
        return [line for title, entries in lists.items() for line in (f"{title}: {len(entries)}", *entries)]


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


def assign_tags(
    old_records: list[Record], new: dict[str, Record], match: Matcher, package_tags: re.Pattern[str]
) -> tuple[dict[str, set[str]], list[str]]:
    """Return the new cards for each tag of the user, and the cards with such tags that the new package does not contain."""
    tagged = [
        (record, own_tags)
        for record in old_records
        if (own_tags := sorted(tag for tag in record.tags if not package_tags.match(tag)))
    ]
    matches = match({record.key: record for record, _ in tagged}, new)
    tags: dict[str, set[str]] = defaultdict(set)
    removed: list[str] = []
    for record, own_tags in tagged:
        if record.key in matches:
            for tag in own_tags:
                tags[tag].add(matches[record.key])
        else:
            removed.append(f"{record}: {', '.join(own_tags)}")
    return dict(tags), sorted(removed)


def plan_migration(apkg_path: str, deck_root: str, match: Matcher, package_tags: re.Pattern[str]) -> Plan:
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
            "Empty these decks in Anki to return the cards to their original decks before updating."
        )
    problems.extend(notetype_problems(old_records, deck_root))

    learned = index_by_key((record for record in old_records if record.is_learned), "Learned card", problems)
    new = index_by_key(new_records, "New card", problems)
    matches = match(learned, new)
    removed = sorted(str(learned[key]) for key in learned.keys() - matches.keys())
    best_matches, merged = keep_best_progress(learned, matches)
    tags, removed_tags = assign_tags(old_records, new, match, package_tags)
    definitions = changed_definitions((learned[old_key], new[new_key]) for old_key, new_key in best_matches.items())
    return Plan(old_records, learned, new, best_matches, removed, merged, tags, removed_tags, definitions, problems)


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
    final = index_by_key(read_deck(deck_root), "Updated card", problems)
    if final.keys() != plan.new.keys():
        problems.append("The updated cards differ from those of the package")
        return problems

    old_key_by_new = {new: old for old, new in plan.matches.items()}
    expected_tags = {key: set(record.tags) for key, record in plan.new.items()}
    for tag, keys in plan.tags.items():
        for key in keys:
            expected_tags[key].add(tag)
    for key, record in final.items():
        old_key = old_key_by_new.get(key)
        if old_key is None:
            if record.card["queue"] != -1:
                problems.append(f"New card is not suspended: {record}")
        elif schedule_of(record) != schedule_of(plan.learned[old_key]):
            problems.append(f"The schedule differs: {record}")
        elif read_reviews(record.card["id"]) != reviews[old_key]:
            problems.append(f"The review history differs: {record}")
        # Anki writes a tag the same way everywhere, even if the notes had it in upper and lower case.
        if set(map(str.casefold, record.tags)) != set(map(str.casefold, expected_tags[key])):
            problems.append(f"The tags differ: {record}")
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
    """A migration that only differs from others in how it reads the old notes and assigns them to the new ones.

    All tags that do not match package_tags come from the user or from Anki.
    """

    def __init__(self, *, name: str, description: str, match: Matcher, package_tags: re.Pattern[str]) -> None:
        self.name = name
        self.description = description
        self.match = match
        self.package_tags = package_tags

    def check(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        try:
            preset_id_by_name(preset_name)
            plan = plan_migration(apkg_path, deck_root, self.match, self.package_tags)
        except MigrationError as error:
            return StepReport(success=False, text=str(error), items=[ReportItem("error", str(error))])

        lines = [
            self.description,
            f"Current deck: {deck_root}, {kind_counts(plan.old_records)}, preset {preset_name}",
            f"New package: {Path(apkg_path).name}, {kind_counts(list(plan.new.values()))}",
            f"Learned cards: {len(plan.learned)}, {len(plan.matches)} of them keep their progress",
            *plan.details,
            f"Problems: {len(plan.problems)}",
            *plan.problems,
        ]
        items = [ReportItem("error", problem) for problem in plan.problems[:MAX_EXAMPLES]] or plan.report_items
        return StepReport(success=not plan.problems, text="\n".join(lines), items=items)

    def apply(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        savepoint = False
        try:
            preset_id = preset_id_by_name(preset_name)
            plan = plan_migration(apkg_path, deck_root, self.match, self.package_tags)
            if plan.problems:
                raise MigrationError("The update is not possible:\n" + "\n".join(plan.problems))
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
            for tag, keys in plan.tags.items():
                add_tag(tag, (imported[key].card["nid"] for key in keys))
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
            return StepReport(success=False, text="The update failed.\n\n" + error)

        lines = [
            f"Transferred cards: {len(plan.matches)}",
            f"Transferred reviews: {sum(map(len, reviews.values()))}",
            f"New or not learned cards: {len(plan.new) - len(plan.matches)}",
            *plan.details,
            f"Problems: {len(problems)}",
            *problems,
        ]
        if problems:
            items = [ReportItem("error", "The updated deck is not complete", details=examples(problems))]
        else:
            items = [
                ReportItem("ok", f"The progress of {learned_cards(len(plan.matches))} was transferred and verified")
            ]
            if plan.tags:
                title = f"Your tags on {cards(plan.tagged_count)} were transferred and verified"
                items.append(ReportItem("ok", title, plan.tag_summary))
            if plan.changed_definitions:
                items.append(definitions_item(plan.changed_definitions))
        return StepReport(success=not problems, text="\n".join(lines), items=items)
