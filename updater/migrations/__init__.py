"""The migrations that the add-on can apply, with one package for each range of builds.

- `to_X` migrates the decks from before build X.
- `from_X_to_Y` migrates the decks since build X and before build Y.
- `from_X` migrates all decks since build X, and is the default migration.

X and Y are the commits of changes that need a migration of their own. A migration leads to the first release that contains
the commit it ends with, or to the selected package if that is older.

Packages only use their own code, `shared`, and `interface`. The build checks this and the ranges.
"""

from . import from_0c27e4d, to_0c27e4d
from .interface import Migration, ReportItem, StepReport

# Oldest first.
PACKAGES = (to_0c27e4d, from_0c27e4d)

__all__ = [
    "PACKAGES",
    "Migration",
    "ReportItem",
    "StepReport",
]
