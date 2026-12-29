"""The default migration, for all decks since December 25, 2026."""

import re

from ..shared.migration import DeckMigration
from .matching import match_notes

MIGRATION = DeckMigration(
    name="Default migration",
    description="Transfers the learning progress to the note with the same NoteID, or the same word and reading.",
    match=match_notes,
    package_tags=re.compile("hanzi::", re.IGNORECASE),
)
