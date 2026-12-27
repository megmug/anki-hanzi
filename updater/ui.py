"""Menu and dialogs of the add-on."""

from __future__ import annotations

import hashlib
import html
import io
import json
import traceback
from dataclasses import replace
from pathlib import Path
from typing import Any

from aqt import mw
from aqt.addons import InstallError
from aqt.operations import QueryOp
from aqt.qt import (
    QAction,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from aqt.utils import openLink, showCritical, showInfo, showWarning

from . import decks
from .collection_guard import compare_unrelated_database, snapshot_unrelated_database
from .decks import Build
from .migrations import ReportItem, StepReport
from .route import Route, Step, build_info, plan_route
from .updates import Release, download_addon, find_update

RELEASE_URL = "https://github.com/megmug/anki-hanzi/releases/tag/"
FRAME_STYLE = "QFrame { border: 1px solid #d0d0d0; border-radius: 6px; padding: 8px; } QLabel { border: none; }"


def _json_text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def _copy_text(text: str) -> None:
    clipboard = QApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(text)


def _badge_html(status: str) -> str:
    styles = {
        "ok": ("&#10003;", "#1b7f3b", "#dff5e5"),
        "warn": ("!", "#9a6700", "#fff4ce"),
        "error": ("&#10005;", "#b42318", "#fde7e9"),
        "info": ("i", "#2457a6", "#e7f0ff"),
    }
    symbol, color, background = styles.get(status, styles["info"])
    return (
        f'<span style="color:{color}; background:{background}; border-radius:9px; '
        f'font-size:18px; font-weight:700; padding:1px 7px;">{symbol}</span>'
    )


def _item_widget(item: ReportItem) -> QWidget:
    frame = QFrame()
    frame.setStyleSheet(FRAME_STYLE)
    layout = QHBoxLayout(frame)
    badge = QLabel(_badge_html(item.status))
    badge.setMinimumWidth(44)
    layout.addWidget(badge)

    body = QLabel()
    body.setWordWrap(True)
    details = "".join(f"<li>{html.escape(detail)}</li>" for detail in item.details)
    details_html = f"<ul>{details}</ul>" if details else ""
    body.setText(
        f"<div><b>{html.escape(item.title)}</b><br><span>{html.escape(item.detail)}</span>{details_html}</div>"
    )
    layout.addWidget(body, 1)
    return frame


def _text_widget(text: str) -> QPlainTextEdit:
    widget = QPlainTextEdit(text)
    widget.setReadOnly(True)
    return widget


class RawReportDialog(QDialog):
    def __init__(self, *, title: str, report_text: str) -> None:
        super().__init__(mw)
        self.setWindowTitle(title)
        self.setMinimumSize(760, 560)
        self._report_text = report_text

        layout = QVBoxLayout(self)
        layout.addWidget(_text_widget(report_text))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy_report = QPushButton("Copy Report")
        buttons.addButton(copy_report, QDialogButtonBox.ButtonRole.ActionRole)
        copy_report.clicked.connect(lambda: _copy_text(self._report_text))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ReportDialog(QDialog):
    """Show a report. The dialog is only accepted with the primary button."""

    def __init__(
        self,
        *,
        title: str,
        message: str,
        shell_items: list[ReportItem],
        report: StepReport,
        primary_button_label: str | None = None,
    ) -> None:
        super().__init__(mw)
        self.setWindowTitle(title)
        self.setMinimumSize(760, 560)
        self._report_text = report.text

        layout = QVBoxLayout(self)
        label = QLabel(message)
        label.setWordWrap(True)
        layout.addWidget(label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        item_layout = QVBoxLayout(content)
        for item in [*shell_items, *report.items]:
            item_layout.addWidget(_item_widget(item))
        if report.items:
            item_layout.addStretch(1)
        else:
            item_layout.addWidget(_text_widget(report.text), 1)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel if primary_button_label else QDialogButtonBox.StandardButton.Close
        )
        copy_report = QPushButton("Copy Report")
        show_report = QPushButton("View Report...")
        buttons.addButton(copy_report, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(show_report, QDialogButtonBox.ButtonRole.ActionRole)

        if primary_button_label:
            buttons.addButton(primary_button_label, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        copy_report.clicked.connect(lambda: _copy_text(self._report_text))
        show_report.clicked.connect(self._show_report)
        layout.addWidget(buttons)

    def _show_report(self) -> None:
        dialog = RawReportDialog(title=f"{self.windowTitle()} Report", report_text=self._report_text)
        dialog.exec()


def _select_deck_root() -> str | None:
    roots = decks.hanzi_deck_roots()
    if not roots:
        showWarning("No Hanzi deck was found.")
        return None

    labels = [f"{root} ({decks.read_deck_build(root)})" for root in roots]
    label, ok = QInputDialog.getItem(mw, "Select Hanzi Deck", "Deck to update:", labels, 0, False)
    return roots[labels.index(label)] if ok and label else None


def _select_apkg() -> str | None:
    QMessageBox.information(
        mw,
        "Select Target APKG",
        (
            "Select the Anki Hanzi APKG you want to update to.\n\n"
            "This is the target deck package, not the add-on package."
        ),
    )
    path, _ = QFileDialog.getOpenFileName(
        mw,
        "Select Target Anki Hanzi APKG",
        str(Path.home() / "Downloads"),
        "Anki Packages (*.apkg)",
    )
    return path or None


def _browse_apkg_for_build(build_id: str) -> str | None:
    while True:
        path, _ = QFileDialog.getOpenFileName(
            mw,
            f"Select APKG for Build {build_id}",
            str(Path.home() / "Downloads"),
            "Anki Packages (*.apkg)",
        )
        if not path:
            return None
        try:
            build = decks.read_package_build(path)
        # Any file can be selected, so any error means that it is not a usable package.
        except Exception as exc:  # noqa: BLE001
            showWarning(f"Could not read APKG build information:\n\n{exc}")
            continue
        if build.build_id == build_id:
            return path
        showWarning(f"Selected APKG has {build}, but this step requires build {build_id}.")


def _confirm_backup() -> bool:
    message = (
        "Before applying this destructive migration, make sure you have exported a full Anki collection backup "
        "including media. The add-on does not create an automatic backup in this first version.\n\n"
        "Continue only after you have a usable backup."
    )
    result = QMessageBox.warning(
        mw,
        "Confirm Full Collection Backup",
        message,
        QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
        QMessageBox.StandardButton.Cancel,
    )
    return result == QMessageBox.StandardButton.Ok


def _route_items(route: Route, source: Build, target: Build) -> list[ReportItem]:
    items = [ReportItem("ok", "Current deck", str(source)), ReportItem("ok", "Target package", str(target))]
    if route.problem:
        items.append(ReportItem("error", "Migration not possible", route.problem))
    else:
        items.append(
            ReportItem("ok", "Migration steps", f"{len(route.steps)} step(s)", [str(step) for step in route.steps])
        )
    return items


class PackagesDialog(QDialog):
    """Show the steps of the migration, and ask for the package of each step."""

    def __init__(self, route: Route, source: Build, target: Build, target_path: str) -> None:
        super().__init__(mw)
        self.setWindowTitle("Anki Hanzi Migration Packages")
        self.setMinimumSize(860, 520)
        self.paths = {target.build_id: target_path}
        self._builds = [step.to_build for step in route.steps]
        self._status_labels: dict[str, QLabel] = {}
        self._path_labels: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        for item in _route_items(route, source, target):
            content_layout.addWidget(_item_widget(item))
        if self._builds:
            content_layout.addWidget(QLabel("<b>Required packages</b>"))
        for build_id in self._builds:
            content_layout.addWidget(self._package_row(build_id))
        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self._continue_button = QPushButton("Continue")
        buttons.addButton(self._continue_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh()

    def _package_row(self, build_id: str) -> QWidget:
        frame = QFrame()
        frame.setStyleSheet(FRAME_STYLE)
        layout = QHBoxLayout(frame)
        self._status_labels[build_id] = QLabel()
        layout.addWidget(self._status_labels[build_id])
        layout.addWidget(QLabel(f"<b>{html.escape(build_id)}</b>"))
        self._path_labels[build_id] = QLabel()
        layout.addWidget(self._path_labels[build_id], 1)

        release = build_info().releases.get(build_id)
        if release:
            download = QPushButton("Open Download Page")
            download.clicked.connect(lambda: openLink(RELEASE_URL + release))
            layout.addWidget(download)
        select = QPushButton("Select File...")
        select.clicked.connect(lambda: self._select(build_id))
        layout.addWidget(select)
        return frame

    def _select(self, build_id: str) -> None:
        path = _browse_apkg_for_build(build_id)
        if path is not None:
            self.paths[build_id] = path
            self._refresh()

    def _refresh(self) -> None:
        for build_id in self._builds:
            path = self.paths.get(build_id)
            self._status_labels[build_id].setText(_badge_html("ok" if path else "warn"))
            self._path_labels[build_id].setText(html.escape(Path(path).name) if path else "No file selected yet.")
        self._continue_button.setEnabled(bool(self._builds) and all(build in self.paths for build in self._builds))


def _validate_step(step: Step, deck_root: str, apkg_path: str) -> None:
    deck_build = decks.read_deck_build(deck_root)
    if deck_build.build_id != step.from_build:
        raise ValueError(f"The current deck has {deck_build}, but this step requires build {step.from_build}.")
    package_build = decks.read_package_build(apkg_path)
    if package_build.build_id != step.to_build:
        raise ValueError(f"The package has {package_build}, but this step requires build {step.to_build}.")


def _apkg_digest(apkg_path: str) -> str:
    with open(apkg_path, "rb") as package:
        return hashlib.file_digest(package, "sha256").hexdigest()


def _database_check_item(check: dict[str, Any]) -> ReportItem:
    if check["success"]:
        counts = check["tables"]
        return ReportItem(
            "ok",
            "Other decks unchanged",
            f"{counts['cards']['before_count']} cards, {counts['notes']['before_count']} notes, "
            f"and {counts['revlog']['before_count']} review-history rows outside the migrated deck verified unchanged.",
            ["Deck records, note types, fields, templates, and all presets also verified. Media not checked."],
        )
    return ReportItem(
        "error",
        "Other decks could not be verified unchanged",
        "Migration stopped. Restore the full collection backup before continuing.",
        check["problems"],
    )


def _check_step(step: Step, deck_root: str, preset_name: str, apkg_path: str) -> StepReport:
    try:
        _validate_step(step, deck_root, apkg_path)
        return step.migration.check(apkg_path=apkg_path, deck_root=deck_root, preset_name=preset_name)
    # Nothing has changed in this step yet. Show the reason and stop.
    except Exception:  # noqa: BLE001
        return StepReport(success=False, text="The check failed.\n\n" + traceback.format_exc())


def _apply_step(step: Step, deck_root: str, preset_name: str, apkg_path: str) -> tuple[StepReport, dict[str, Any]]:
    """Apply a step, and check that it did not change anything outside of the deck."""
    before = snapshot_unrelated_database(decks.collection(), deck_root)
    try:
        report = step.migration.apply(apkg_path=apkg_path, deck_root=deck_root, preset_name=preset_name)
    # The database check must follow even after a crash.
    except Exception:  # noqa: BLE001
        report = StepReport(success=False, text="The migration crashed.\n\n" + traceback.format_exc())

    # Check even failed steps: a partial migration may already have written data.
    try:
        database_check = compare_unrelated_database(before, snapshot_unrelated_database(decks.collection(), deck_root))
    # A check that cannot run counts as failed.
    except Exception as exc:  # noqa: BLE001
        database_check = {"success": False, "tables": {}, "problems": [f"The check failed: {exc}"]}
    mw.reset()
    return report, database_check


def run_migration() -> None:
    if not _confirm_backup():
        return
    deck_root = _select_deck_root()
    if not deck_root:
        return
    target_path = _select_apkg()
    if not target_path:
        return

    try:
        source, target = decks.read_deck_build(deck_root), decks.read_package_build(target_path)
        preset_name = decks.preset_of(deck_root)
    # Any file can be selected. Show the reason and stop.
    except Exception as exc:  # noqa: BLE001
        showCritical(f"The deck or package could not be read:\n\n{exc}")
        return

    route = plan_route(source.build_id, target.build_id)
    packages = PackagesDialog(route, source, target, target_path)
    if packages.exec() != QDialog.DialogCode.Accepted:
        return

    for number, step in enumerate(route.steps, 1):
        apkg_path = packages.paths[step.to_build]
        title = f"Anki Hanzi Migration Step {number}/{len(route.steps)}"
        step_item = ReportItem("ok", f"Step {number}/{len(route.steps)}", str(step), [step.migration.description])

        digest = _apkg_digest(apkg_path)
        check = _check_step(step, deck_root, preset_name, apkg_path)
        dialog = ReportDialog(
            title=f"{title} Check",
            message="Nothing has been changed yet. Review the report before applying this step.",
            shell_items=[step_item],
            report=check,
            primary_button_label="Apply Step" if check.success else None,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if _apkg_digest(apkg_path) != digest:
            showCritical("The package changed after the check. Start the migration again.")
            return

        report, database_check = _apply_step(step, deck_root, preset_name, apkg_path)
        success = report.success and database_check["success"]
        report = replace(report, text=f"{report.text}\n\nOther decks:\n{_json_text(database_check)}")
        _copy_text(report.text)
        ReportDialog(
            title=f"{title} Result",
            message=(
                "The step was applied. Review the report before continuing."
                if success
                else "The step failed. Restore the collection backup before continuing."
            ),
            shell_items=[step_item, _database_check_item(database_check)],
            report=report,
        ).exec()
        if not success:
            return

    showInfo("All migration steps were completed.")


def _show_update_error(exc: Exception) -> None:
    showWarning(f"The update failed. Check your internet connection, and try again.\n\n{exc}")


def update_addon() -> None:
    QueryOp(parent=mw, op=lambda _: find_update(), success=_offer_update).failure(
        _show_update_error
    ).without_collection().with_progress("Looking for a new release...").run_in_background()


def _offer_update(release: Release | None) -> None:
    if release is None:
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
        QueryOp(
            parent=mw,
            op=lambda _: download_addon(release),
            success=lambda addon: _install_update(release, addon),
        ).failure(_show_update_error).without_collection().with_progress("Downloading...").run_in_background()


def _install_update(release: Release, addon: bytes) -> None:
    # Anki replaces the files of this add-on, but the loaded code stays the same until a restart.
    result = mw.addonManager.install(io.BytesIO(addon))
    if isinstance(result, InstallError):
        showWarning(f"The update failed:\n\n{result.errmsg}")
        return
    showInfo(
        "The add-on was updated. **Restart Anki** to use it.\n\n"
        f"To update your deck too, download the APKG of the [same release]({release.page}), and choose *Update Deck...*.",
        title="Update Add-on",
        textFormat="markdown",
    )


def show_about() -> None:
    info = build_info()
    QMessageBox.information(
        mw,
        "About Anki Hanzi Updater",
        f"Build: {info.build_id}\nKnown builds: {len(info.builds)}, {len(info.releases)} of them released",
    )


def register_menu_action() -> None:
    menu = QMenu("Anki Hanzi Updater", mw)
    mw.form.menuTools.addMenu(menu)

    update_deck_action = QAction("Update Deck...", mw)
    update_deck_action.triggered.connect(run_migration)
    menu.addAction(update_deck_action)

    update_addon_action = QAction("Update Add-on...", mw)
    update_addon_action.triggered.connect(update_addon)
    menu.addAction(update_addon_action)

    about_action = QAction("About...", mw)
    about_action.triggered.connect(show_about)
    menu.addAction(about_action)
