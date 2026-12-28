"""Update this add-on to the latest release."""

from __future__ import annotations

import io

from aqt import mw
from aqt.addons import InstallError
from aqt.operations import QueryOp
from aqt.qt import QMessageBox
from aqt.utils import showInfo, showWarning

from .releases import GitHubError, Release, download, read_releases, version_of
from .route import build_info


def install_addon(addon: bytes) -> None:
    """Replace the files of this add-on. The loaded code stays the same until Anki restarts."""
    result = mw.addonManager.install(io.BytesIO(addon))
    if isinstance(result, InstallError):
        raise ValueError(f"Anki cannot install the add-on: {result.errmsg}")  # noqa: TRY004


def _show_error(exc: Exception) -> None:
    hint = " Check your internet connection, and try again." if isinstance(exc, GitHubError) else ""
    showWarning(f"The update failed.{hint}\n\n{exc}")


def update_addon() -> None:
    QueryOp(parent=mw, op=lambda _: read_releases()[0], success=_offer_release).failure(
        _show_error
    ).without_collection().with_progress("Looking for a new release...").run_in_background()


def _offer_release(release: Release) -> None:
    if not release.is_newer_than_addon:
        showInfo("This add-on is up to date.")
        return
    answer = showInfo(
        "There is a new version of this add-on.\n\n"
        f"Your add-on: {version_of(build_info().build_id)}\n"
        f"New version: {version_of(release.build_id, [release])}\n\n"
        "Update it now? Your deck stays the same until you update it, too.",
        title="Update Add-on",
        customBtns=[QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No],
    )
    if answer == QMessageBox.StandardButton.Yes:
        _install_release(release)


def _install_release(release: Release) -> None:
    QueryOp(parent=mw, op=lambda _: install_addon(download(release.addon)), success=lambda _: _show_success()).failure(
        _show_error
    ).without_collection().with_progress("Downloading...").run_in_background()


def _show_success() -> None:
    showInfo(
        "The add-on was updated. **Restart Anki** to use it.\n\n"
        "To update your deck too, choose *Tools → Anki Hanzi Updater → Update Deck...* after the restart.",
        title="Update Add-on",
        textFormat="markdown",
    )
