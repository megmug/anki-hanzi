"""Update this add-on to the latest release."""

from __future__ import annotations

import io

from aqt import mw
from aqt.addons import InstallError
from aqt.operations import QueryOp
from aqt.qt import QMessageBox
from aqt.utils import showInfo, showWarning

from .releases import Release, download, read_releases


def _show_error(exc: Exception) -> None:
    showWarning(f"The update failed. Check your internet connection, and try again.\n\n{exc}")


def update_addon() -> None:
    QueryOp(parent=mw, op=lambda _: read_releases()[0], success=_offer_release).failure(
        _show_error
    ).without_collection().with_progress("Looking for a new release...").run_in_background()


def _offer_release(release: Release) -> None:
    if not release.is_newer_than_addon:
        showInfo("This add-on is up to date.")
        return
    answer = showInfo(
        f"There is a new release:\n\n{release.notes}\n\n"
        "Update the add-on now? Your deck stays the same until you update it, too.",
        title="Update Add-on",
        textFormat="markdown",
        customBtns=[QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No],
    )
    if answer == QMessageBox.StandardButton.Yes:
        install_release(release)


def install_release(release: Release) -> None:
    QueryOp(parent=mw, op=lambda _: download(release.addon), success=_install).failure(
        _show_error
    ).without_collection().with_progress("Downloading...").run_in_background()


def _install(addon: bytes) -> None:
    # Anki replaces the files of this add-on, but the loaded code stays the same until a restart.
    result = mw.addonManager.install(io.BytesIO(addon))
    if isinstance(result, InstallError):
        showWarning(f"The update failed:\n\n{result.errmsg}")
        return
    showInfo(
        "The add-on was updated. **Restart Anki** to use it.\n\n"
        "To update your deck too, choose *Tools → Anki Hanzi Updater → Update Deck...* after the restart.",
        title="Update Add-on",
        textFormat="markdown",
    )
