"""The migrations that the add-on can apply."""

from .decks_2026 import DECKS_2026
from .default import DefaultMigration
from .interface import Migration, ReportItem, StepReport

DEFAULT = DefaultMigration(
    name="Default migration",
    description="Transfers the learning progress to the note with the same NoteID, or the same word and reading.",
)

__all__ = [
    "DECKS_2026",
    "DEFAULT",
    "Migration",
    "ReportItem",
    "StepReport",
]
