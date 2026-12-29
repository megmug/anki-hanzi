"""Find the learned words whose definitions change.

Used by: from_0c27e4d, to_0c27e4d
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from collections.abc import Iterable

from .records import Record

# A definition can contain a list of further ones, which count on their own.
DEFINITION_RE = re.compile(r"<li[^>]*>(.*?)(?=<li|</li>|<ul)", re.DOTALL)


def read_definitions(record: Record) -> list[str]:
    texts = (html.unescape(re.sub(r"<[^>]+>", "", text)) for text in DEFINITION_RE.findall(record.meaning))
    return [" ".join(text.split()) for text in texts]


def changed_definitions(learned_cards: Iterable[tuple[Record, Record]]) -> list[str]:
    """Describe the changes of each word, from pairs of its old and new cards.

    The same definitions in a different order or with other HTML are no change.
    """
    cards_by_word: dict[str, list[tuple[Record, Record]]] = defaultdict(list)
    for old_card, new_card in learned_cards:
        cards_by_word[new_card.simplified].append((old_card, new_card))

    changes: list[str] = []
    for word, word_cards in sorted(cards_by_word.items()):
        # The cards of a word share many definitions. As dictionaries, these lists contain each of them only once.
        readings: dict[str, None] = {}
        removed: dict[str, None] = {}
        added: dict[str, None] = {}
        for old_card, new_card in word_cards:
            old, new = read_definitions(old_card), read_definitions(new_card)
            if set(old) != set(new):
                readings |= dict.fromkeys(new_card.pinyin.split(" / "))
                removed |= dict.fromkeys(text for text in old if text not in new)
                added |= dict.fromkeys(text for text in new if text not in old)
        if readings:
            lines = [f"{word} / {' / '.join(readings)}"]
            lines += [f"{sign} {'; '.join(texts)}" for sign, texts in (("−", removed), ("+", added)) if texts]
            changes.append("\n".join(lines))
    return changes
