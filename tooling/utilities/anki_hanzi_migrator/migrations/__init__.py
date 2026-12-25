"""The migrations that the add-on can apply."""

from .default import DefaultMigration
from .erhua_r5 import ERHUA_R5
from .interface import Migration, ReportItem, StepReport

DEFAULT = DefaultMigration(
    name="Default migration",
    description="Transfers the learning progress to the note with the same NoteID, or the same word and Pinyin.",
)

__all__ = [
    "DEFAULT",
    "ERHUA_R5",
    "Migration",
    "ReportItem",
    "StepReport",
]
