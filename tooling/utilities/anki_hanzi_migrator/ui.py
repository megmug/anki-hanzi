"""Minimal Anki UI for the stateful Hanzi deck migrator."""

from __future__ import annotations

import hashlib
import html
import json
import traceback
from dataclasses import replace
from pathlib import Path
from typing import Any

from aqt import mw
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
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from aqt.utils import showCritical, showInfo, showWarning

from . import decks, registry
from .collection_guard import compare_unrelated_database, snapshot_unrelated_database
from .decks import Build
from .migrations import ReportItem, StepReport
from .routing import MigrationRoute, PlannedMigrationStep


def _json_text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def _copy_text(text: str) -> None:
    QApplication.clipboard().setText(text)


def _top_level_window():
    return mw if mw is not None else None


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
    frame.setStyleSheet(
        "QFrame { border: 1px solid #d0d0d0; border-radius: 6px; padding: 8px; } QLabel { border: none; }"
    )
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
    layout.addWidget(body)
    return frame


def _text_widget(text: str) -> QPlainTextEdit:
    widget = QPlainTextEdit(text)
    widget.setReadOnly(True)
    return widget


class RawReportDialog(QDialog):
    def __init__(self, *, title: str, report_text: str) -> None:
        super().__init__(_top_level_window())
        self.setWindowTitle(title)
        self.setMinimumSize(760, 560)
        self._report_text = report_text

        layout = QVBoxLayout(self)
        layout.addWidget(_text_widget(report_text))

        buttons = QDialogButtonBox()
        copy_report = QPushButton("Copy Report")
        buttons.addButton(copy_report, QDialogButtonBox.ButtonRole.ActionRole)
        close_button = buttons.addButton(QDialogButtonBox.StandardButton.Close)
        copy_report.clicked.connect(lambda: _copy_text(self._report_text))
        close_button.clicked.connect(self.accept)
        layout.addWidget(buttons)


class ReportDialog(QDialog):
    def __init__(
        self,
        *,
        title: str,
        message: str,
        shell_items: list[ReportItem],
        report: StepReport,
        primary_button_label: str | None = None,
    ) -> None:
        super().__init__(_top_level_window())
        self.setWindowTitle(title)
        self.setMinimumSize(760, 560)
        self._accepted_for_apply = False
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

        buttons = QDialogButtonBox()
        copy_report = QPushButton("Copy Report")
        show_report = QPushButton("View Report...")
        buttons.addButton(copy_report, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(show_report, QDialogButtonBox.ButtonRole.ActionRole)

        if primary_button_label:
            apply_button = QPushButton(primary_button_label)
            buttons.addButton(apply_button, QDialogButtonBox.ButtonRole.AcceptRole)
            apply_button.clicked.connect(self._apply)
            close_button = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        else:
            close_button = buttons.addButton(QDialogButtonBox.StandardButton.Ok)

        close_button.clicked.connect(self.reject)
        copy_report.clicked.connect(lambda: _copy_text(self._report_text))
        show_report.clicked.connect(self._show_report)
        layout.addWidget(buttons)

    @property
    def accepted_for_apply(self) -> bool:
        return self._accepted_for_apply

    def _apply(self) -> None:
        self._accepted_for_apply = True
        self.accept()

    def _show_report(self) -> None:
        dialog = RawReportDialog(title=f"{self.windowTitle()} Report", report_text=self._report_text)
        dialog.exec()


def _select_deck_root() -> str | None:
    roots = decks.hanzi_deck_roots()
    if not roots:
        showWarning("No Hanzi deck was found.")
        return None

    labels = [f"{root} ({decks.read_deck_build(root)})" for root in roots]
    label, ok = QInputDialog.getItem(_top_level_window(), "Select Hanzi Deck", "Deck to migrate:", labels, 0, False)
    return roots[labels.index(label)] if ok and label else None


def _select_apkg() -> str | None:
    QMessageBox.information(
        _top_level_window(),
        "Select Target APKG",
        (
            "Select the Anki Hanzi APKG you want to migrate to.\n\n"
            "This is the target deck package, not the migrator add-on package."
        ),
    )
    path, _ = QFileDialog.getOpenFileName(
        _top_level_window(),
        "Select Target Anki Hanzi APKG",
        str(Path.home() / "Downloads"),
        "Anki Packages (*.apkg)",
    )
    return path or None


def _browse_apkg_for_build(build_id: str) -> str | None:
    while True:
        path, _ = QFileDialog.getOpenFileName(
            _top_level_window(),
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
        _top_level_window(),
        "Confirm Full Collection Backup",
        message,
        QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
        QMessageBox.StandardButton.Cancel,
    )
    return result == QMessageBox.StandardButton.Ok


def _required_intermediate_builds(route: MigrationRoute) -> list[str]:
    required = []
    for step in route.steps:
        if step.to_build == route.target_build:
            continue
        if step.to_build not in required:
            required.append(step.to_build)
    return required


def _required_apkg_builds(route: MigrationRoute) -> list[str]:
    required = []
    for step in route.steps:
        if step.to_build not in required:
            required.append(step.to_build)
    return required


def _missing_intermediate_builds(route: MigrationRoute, apkg_paths: dict[str, str] | None) -> list[str]:
    selected = apkg_paths or {}
    return [build_id for build_id in _required_intermediate_builds(route) if build_id not in selected]


def _missing_apkg_builds(route: MigrationRoute, apkg_paths: dict[str, str] | None) -> list[str]:
    selected = apkg_paths or {}
    return [build_id for build_id in _required_apkg_builds(route) if build_id not in selected]


def _route_report_text(route: MigrationRoute, source: Build, target: Build) -> str:
    lines = [
        f"Current deck: {source}",
        f"Target package: {target}",
        *(f"Problem: {problem}" for problem in route.problems),
        *(f"Step {number}: {_step_text(step)}" for number, step in enumerate(route.steps, 1)),
    ]
    return "\n".join(lines)


def _step_text(step: PlannedMigrationStep) -> str:
    return f"{step.from_build} -> {step.to_build}, {step.name}"


def _route_overview_items(route: MigrationRoute, source: Build, target: Build) -> list[ReportItem]:
    items = [
        ReportItem("ok" if source.build_id else "error", "Current deck", str(source)),
        ReportItem(
            "ok" if target.build_id and not route.target_is_unknown_future else "warn",
            "Target package",
            str(target),
            ["This package is newer than the add-on."] if route.target_is_unknown_future else [],
        ),
    ]
    if route.problems:
        items.append(ReportItem("error", "Migration route", "The migration is not possible.", list(route.problems)))
    else:
        items.append(
            ReportItem(
                "ok", "Migration route", f"{len(route.steps)} step(s)", [_step_text(step) for step in route.steps]
            )
        )
    return items


class PackageRequirementsDialog(QDialog):
    def __init__(
        self,
        *,
        route: MigrationRoute,
        source: Build,
        target: Build,
        apkg_paths: dict[str, str],
    ) -> None:
        super().__init__(_top_level_window())
        self.setWindowTitle("Anki Hanzi Migration Packages")
        self.setMinimumSize(860, 620)
        self._route = route
        self._report_text = _route_report_text(route, source, target)
        self._apkg_paths = dict(apkg_paths)
        self._accepted_for_apply = False
        self._status_labels: dict[str, QLabel] = {}
        self._path_labels: dict[str, QLabel] = {}
        self._continue_button: QPushButton | None = None

        layout = QVBoxLayout(self)
        message = QLabel(
            "Review the planned route and select every APKG required by the migration before any preflight runs."
        )
        message.setWordWrap(True)
        layout.addWidget(message)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        for item in _route_overview_items(route, source, target):
            content_layout.addWidget(_item_widget(item))

        package_title = QLabel("<b>Required APKG packages</b>")
        content_layout.addWidget(package_title)
        for build_id in _required_apkg_builds(route):
            content_layout.addWidget(self._package_row(build_id))
        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox()
        copy_report = QPushButton("Copy Report")
        show_report = QPushButton("View Report...")
        buttons.addButton(copy_report, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(show_report, QDialogButtonBox.ButtonRole.ActionRole)
        if route.can_apply:
            self._continue_button = QPushButton("Continue")
            buttons.addButton(self._continue_button, QDialogButtonBox.ButtonRole.AcceptRole)
            self._continue_button.clicked.connect(self._continue)
            close_button = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        else:
            close_button = buttons.addButton(QDialogButtonBox.StandardButton.Ok)
        close_button.clicked.connect(self.reject)
        copy_report.clicked.connect(lambda: _copy_text(self._report_text))
        show_report.clicked.connect(self._show_report)
        layout.addWidget(buttons)
        self._refresh_rows()

    @property
    def accepted_for_apply(self) -> bool:
        return self._accepted_for_apply

    @property
    def apkg_paths(self) -> dict[str, str]:
        return dict(self._apkg_paths)

    def _package_row(self, build_id: str) -> QWidget:
        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { border: 1px solid #d0d0d0; border-radius: 6px; padding: 8px; } QLabel { border: none; }"
        )
        layout = QHBoxLayout(frame)

        status = QLabel()
        status.setMinimumWidth(72)
        layout.addWidget(status)
        self._status_labels[build_id] = status

        role = "Final target" if build_id == self._route.target_build else "Intermediate target"
        build = QLabel(f"<b>{html.escape(build_id)}</b><br>{role}")
        build.setMinimumWidth(180)
        layout.addWidget(build)

        path_label = QLabel()
        path_label.setWordWrap(True)
        layout.addWidget(path_label, 1)
        self._path_labels[build_id] = path_label

        browse = QPushButton("Browse...")
        browse.clicked.connect(lambda _checked=False, selected_build=build_id: self._browse(selected_build))
        layout.addWidget(browse)
        return frame

    def _browse(self, build_id: str) -> None:
        path = _browse_apkg_for_build(build_id)
        if path is None:
            return
        self._apkg_paths[build_id] = path
        self._refresh_rows()

    def _refresh_rows(self) -> None:
        for build_id in _required_apkg_builds(self._route):
            path = self._apkg_paths.get(build_id)
            self._status_labels[build_id].setText(_badge_html("ok" if path else "warn"))
            self._path_labels[build_id].setText(html.escape(str(Path(path).name if path else "No APKG selected yet.")))
        if self._continue_button is not None:
            self._continue_button.setEnabled(not _missing_apkg_builds(self._route, self._apkg_paths))

    def _show_report(self) -> None:
        dialog = RawReportDialog(title=f"{self.windowTitle()} Report", report_text=self._report_text)
        dialog.exec()

    def _continue(self) -> None:
        if _missing_apkg_builds(self._route, self._apkg_paths):
            showWarning("Select every required APKG before continuing.")
            return
        self._accepted_for_apply = True
        self.accept()


def _collect_required_apkgs(
    route: MigrationRoute, final_apkg_path: str, source: Build, target: Build
) -> dict[str, str] | None:
    dialog = PackageRequirementsDialog(
        route=route,
        source=source,
        target=target,
        apkg_paths={route.target_build: final_apkg_path},
    )
    dialog.exec()
    if not dialog.accepted_for_apply:
        return None
    return dialog.apkg_paths


def _validate_step(step: PlannedMigrationStep, deck_root: str, apkg_path: str) -> None:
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


def _check_step(step: PlannedMigrationStep, deck_root: str, preset_name: str, apkg_path: str) -> StepReport:
    try:
        _validate_step(step, deck_root, apkg_path)
        return step.handler.check(apkg_path=apkg_path, deck_root=deck_root, preset_name=preset_name)
    # Nothing has changed in this step yet. Show the reason and stop.
    except Exception:  # noqa: BLE001
        return StepReport(success=False, text="The check failed.\n\n" + traceback.format_exc())


def _apply_step(
    step: PlannedMigrationStep, deck_root: str, preset_name: str, apkg_path: str
) -> tuple[StepReport, dict[str, Any]]:
    """Apply a step, and check that it did not change anything outside of the deck."""
    before = snapshot_unrelated_database(mw.col, deck_root)
    try:
        report = step.handler.apply(apkg_path=apkg_path, deck_root=deck_root, preset_name=preset_name)
    # The database check must follow even after a crash.
    except Exception:  # noqa: BLE001
        report = StepReport(success=False, text="The migration crashed.\n\n" + traceback.format_exc())

    # Check even failed steps: a partial migration may already have written data.
    try:
        database_check = compare_unrelated_database(before, snapshot_unrelated_database(mw.col, deck_root))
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

    route = registry.plan_migration_route(source.build_id or "<unknown>", target.build_id or "<unknown>")
    apkg_paths = _collect_required_apkgs(route, target_path, source, target)
    if apkg_paths is None:
        showInfo("Migration cancelled. No changes were applied.")
        return

    for number, step in enumerate(route.steps, 1):
        apkg_path = apkg_paths[step.to_build]
        title = f"Anki Hanzi Migration Step {number}/{len(route.steps)}"
        step_item = ReportItem("ok", f"Step {number}/{len(route.steps)}", _step_text(step), [step.description])

        digest = _apkg_digest(apkg_path)
        check = _check_step(step, deck_root, preset_name, apkg_path)
        dialog = ReportDialog(
            title=f"{title} Check",
            message="Nothing has been changed yet. Review the report before applying this step.",
            shell_items=[step_item],
            report=check,
            primary_button_label="Apply Step" if check.success else None,
        )
        dialog.exec()
        if not dialog.accepted_for_apply:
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


def show_about() -> None:
    build_info = registry.read_build_info()
    build_id = build_info.get("build_id") or "unknown"
    known_build_ids = build_info.get("known_build_ids")
    known_count = len(known_build_ids) if isinstance(known_build_ids, list) else 0
    latest_known = known_build_ids[-1] if known_count else "unknown"
    lines = [
        "Anki Hanzi Migrator",
        "",
        f"Build ID: {build_id}",
        f"Known migration builds: {known_count}",
        f"Latest known build: {latest_known}",
    ]
    QMessageBox.information(_top_level_window(), "About Anki Hanzi Migrator", "\n".join(lines))


def register_menu_action() -> None:
    menu = mw.form.menuTools.addMenu("Anki Hanzi Migrator")

    migrate_action = QAction("Migrate Deck...", mw)
    migrate_action.triggered.connect(run_migration)
    menu.addAction(migrate_action)

    about_action = QAction("About...", mw)
    about_action.triggered.connect(show_about)
    menu.addAction(about_action)
