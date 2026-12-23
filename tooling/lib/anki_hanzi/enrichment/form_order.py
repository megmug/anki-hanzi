"""Order the forms of each word by learning relevance."""

from __future__ import annotations

from anki_hanzi.enrichment.bct import BCT_LEVELS
from anki_hanzi.enrichment.hsk.source import LEVELS as HSK_LEVELS
from anki_hanzi.enrichment.yct import YCT_LEVELS
from anki_hanzi.lexicon import LexiconForm, LexiconState


# Frequency tags are left out: they apply to the whole word, not to one reading.
COURSE_TAG_RANKS = {
    tag: rank
    for rank, tag in enumerate(
        [
            *(f"hsk:{level}" for level in HSK_LEVELS),
            *(f"yct:{level}" for level in YCT_LEVELS),
            *(f"bct:{level}" for level in BCT_LEVELS),
        ]
    )
}


def form_order_key(form: LexiconForm) -> tuple[int, list[str], bool]:
    # CC-CEDICT capitalizes the Pinyin of proper names.
    is_proper_name = form.pinyin[:1].isupper()
    # Without a course tag, proper names follow all other readings.
    untagged_rank = len(COURSE_TAG_RANKS) + is_proper_name
    rank = min((COURSE_TAG_RANKS[tag] for tag in form.tags if tag in COURSE_TAG_RANKS), default=untagged_rank)
    return rank, [reading.casefold() for reading in form.pinyin_readings], is_proper_name


def sort_forms_by_relevance(state: LexiconState) -> None:
    """Sort by course level, then untagged readings, then untagged proper names; alphabetically within each."""
    for word in state.words.values():
        word.forms = dict(sorted(word.forms.items(), key=lambda item: form_order_key(item[1])))
