"""The only connection between the user interface and the migrations.

Old migrations stay in the add-on without being updated, so changes to this module must keep all of them working.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

ReportStatus = Literal["ok", "warn", "error", "info"]


@dataclass(frozen=True)
class ReportItem:
    status: ReportStatus
    title: str
    detail: str = ""
    details: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class StepReport:
    success: bool
    text: str
    # A summary for the user interface, which shows the text if there is none.
    items: list[ReportItem] = field(default_factory=list)


class Migration(Protocol):
    """Both functions run in the background, so they must not use Anki's windows."""

    name: str
    description: str

    def check(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        """Report whether the package can replace the deck, without changing anything."""
        ...

    def apply(self, *, apkg_path: str, deck_root: str, preset_name: str) -> StepReport:
        """Replace the deck by the package, transfer the learning progress, and verify the result."""
        ...
