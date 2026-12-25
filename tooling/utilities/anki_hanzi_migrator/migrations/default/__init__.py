"""The migration for all packages since June 2026.

If a new package can no longer be read by this code, keep a copy of this directory for the migrations up to that package.
"""

from .matching import match_notes
from .migration import DefaultMigration
from .records import Record

__all__ = [
    "DefaultMigration",
    "Record",
    "match_notes",
]
