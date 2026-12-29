"""The migration for all decks from the first release of May 27, 2026 until build 0c27e4d of December 25, 2026.

They wrote the same Pinyin in several ways, such as "yìdiǎnr", "yì diǎn r5", and "yì diǎnr". Nothing else about their notes
matters for a migration, so all of them can be migrated at once.
"""

import re

from ..shared.migration import DeckMigration
from .matching import match_notes

MIGRATION = DeckMigration(
    name="Migration for decks of 2026",
    description="Also recognizes notes by the different ways in which the first releases wrote Pinyin.",
    match=match_notes,
    # The first release wrote tags such as "hsk:1" and "source:xiehanzi".
    package_tags=re.compile("hanzi::|(hsk|source):(?!:)", re.IGNORECASE),
)
