"""The window that updates a deck, from the search for a new version to the result."""

from __future__ import annotations

import hashlib
import html
import json
import tempfile
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, TypeVar

from aqt import mw
from aqt.operations import QueryOp
from aqt.qt import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    Qt,
    QVBoxLayout,
    QWidget,
)
from aqt.utils import showText, showWarning

from . import decks
from .addon_update import install_addon
from .collection_guard import compare_unrelated_database, snapshot_unrelated_database
from .migrations import ReportItem, StepReport
from .releases import (
    File,
    GitHubError,
    Release,
    download,
    read_release,
    read_releases,
    releases_between,
    version_of,
)
from .route import Route, Step, build_info, plan_route

T = TypeVar("T")
Button = tuple[str, Callable[[], Any]]
MAX_OPEN_DETAILS = 5
SYMBOLS = {"ok": ("✓", "#2e9e5b"), "warn": ("!", "#d08700"), "error": ("✕", "#d9453d"), "info": ("•", "gray")}


@dataclass(frozen=True)
class Update:
    source: str | None
    target: str | None
    route: Route
    # The packages that are not on this computer yet, by their build.
    downloads: dict[str, File]
    # The releases on GitHub, newest first, or none if the user selected a package without internet.
    releases: list[Release]


def _plan_update(source: str | None, target: str | None, releases: list[Release]) -> Update:
    route = plan_route(source, target)
    names = {step.to_build: build_info().releases[step.to_build] for step in route.steps if step.to_build != target}
    downloads = {build: read_release(name).deck for build, name in names.items()}
    return Update(source, target, route, downloads, releases)


def _digest(path: str) -> str:
    with open(path, "rb") as package:
        return hashlib.file_digest(package, "sha256").hexdigest()


def _check_step(step: Step, deck_root: str, path: str) -> StepReport:
    deck, package = decks.read_deck_build(deck_root), decks.read_package_build(path)
    if (deck.build_id, package.build_id) != (step.from_build, step.to_build):
        raise ValueError(f"The deck has {deck}, and the package has {package}, but this step is {step}.")
    return step.migration.check(apkg_path=path, deck_root=deck_root, preset_name=decks.preset_of(deck_root))


def _apply_step(step: Step, deck_root: str, path: str) -> StepReport:
    """Apply a step, and check that it did not change anything outside of the deck."""
    preset_name = decks.preset_of(deck_root)
    before = snapshot_unrelated_database(decks.collection(), deck_root)
    try:
        report = step.migration.apply(apkg_path=path, deck_root=deck_root, preset_name=preset_name)
    # The check of the other decks must follow even after a crash.
    except Exception:  # noqa: BLE001
        report = StepReport(success=False, text="The update crashed.\n\n" + traceback.format_exc())

    # Check even failed steps: a partial update may already have written data.
    try:
        others = compare_unrelated_database(before, snapshot_unrelated_database(decks.collection(), deck_root))
    # A check that cannot run counts as failed.
    except Exception as exc:  # noqa: BLE001
        others = {"success": False, "tables": {}, "problems": [f"The check failed: {exc}"]}
    item = (
        ReportItem("ok", "Your other decks are unchanged")
        if others["success"]
        else ReportItem("error", "Your other decks may have changed", details=others["problems"])
    )
    return replace(
        report,
        success=report.success and others["success"],
        text=f"{report.text}\n\nOther decks:\n{json.dumps(others, ensure_ascii=False, indent=2, sort_keys=True)}",
        items=[*(report.items or [ReportItem("error", "Your deck may be incomplete")]), item],
    )


def _item_widget(item: ReportItem) -> QWidget:
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 4, 0, 4)
    symbol, color = SYMBOLS[item.status]
    badge = QLabel(f'<b style="color: {color}; font-size: large">{symbol}</b>')
    badge.setFixedWidth(24)
    layout.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)

    text = QLabel()
    text.setWordWrap(True)
    layout.addWidget(text, 1)

    def show(link: str) -> None:
        lines = [html.escape(item.title)]
        if item.detail:
            lines.append(f'<span style="color: gray">{html.escape(item.detail)}</span>')
        if item.details:
            lines.append(f'<a href="{"hide" if link == "show" else "show"}">{"Hide" if link == "show" else "Show"}</a>')
        details = [html.escape(detail).replace("\n", "<br>") for detail in item.details] if link == "show" else []
        entries = "".join(f"<li>{detail}</li>" for detail in details)
        text.setText("<br>".join(lines) + (f"<ul>{entries}</ul>" if entries else ""))

    text.linkActivated.connect(show)
    # The details of errors are technical.
    show("hide" if item.status == "error" or len(item.details) > MAX_OPEN_DETAILS else "show")
    return widget


def _changelog_widget(release: Release) -> QWidget:
    # The first line is the title.
    title, _, changes = release.notes.partition("\n")
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 4, 0, 4)
    layout.addWidget(QLabel(f"<b>{html.escape(title.lstrip('# '))}</b>"))
    text = QLabel(changes)
    text.setTextFormat(Qt.TextFormat.MarkdownText)
    text.setWordWrap(True)
    layout.addWidget(text)
    return widget


class UpdateDeckWindow(QDialog):
    def __init__(self, deck_root: str) -> None:
        super().__init__(mw)
        self.setWindowTitle("Update Deck")
        self.resize(600, 560)
        self._deck_root = deck_root
        self._folder = tempfile.TemporaryDirectory(prefix="hanzi-updater-", ignore_cleanup_errors=True)
        self._is_open = True
        # While the deck changes, the window cannot be closed.
        self._is_locked = False
        self._syncs = mw.pm.sync_auth() is not None
        self._steps: list[Step] = []
        self._applied_steps = 0
        self._packages: dict[str, str] = {}
        self._reports: list[str] = []

        self._page = QWidget()
        layout = QVBoxLayout(self)
        layout.addWidget(self._page)
        self._look_for_release()

    def done(self, a0: int) -> None:
        if self._is_locked:
            return
        self._is_open = False
        self._folder.cleanup()
        super().done(a0)

    def _show(
        self,
        title: str,
        items: Sequence[ReportItem] = (),
        *,
        changelogs: Sequence[Release] = (),
        left: Sequence[Button] = (),
        right: Sequence[Button] = (),
        progress: QProgressBar | None = None,
    ) -> None:
        """Replace the content of the window. The last button on the right is the default."""
        self._is_locked = False
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(f"<h2>{html.escape(title)}</h2>"))
        if progress:
            layout.addWidget(progress)

        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 0, 0)
        for item in items:
            rows.addWidget(_item_widget(item))
        if changelogs:
            rows.addWidget(QLabel("<h3>What's new</h3>"))
        for release in changelogs:
            rows.addWidget(_changelog_widget(release))
        rows.addStretch(1)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        footer = QHBoxLayout()
        for buttons in (left, right):
            for label, action in buttons:
                button = QPushButton(label)
                button.setAutoDefault(False)
                button.clicked.connect(lambda _, action=action: action())
                footer.addWidget(button)
                if buttons is right and label == right[-1][0]:
                    button.setDefault(True)
            if buttons is left:
                footer.addStretch(1)
        layout.addLayout(footer)

        window_layout = self.layout()
        assert window_layout is not None
        window_layout.replaceWidget(self._page, page)
        self._page.deleteLater()
        self._page = page

    def _show_progress(self, title: str, maximum: int = 0, *, can_cancel: bool = True) -> QProgressBar:
        progress = QProgressBar()
        progress.setTextVisible(False)
        progress.setMaximum(maximum)
        self._show(title, right=[("Cancel", self.reject)] if can_cancel else [], progress=progress)
        self._is_locked = not can_cancel
        return progress

    def _run(self, op: Callable[[], T], success: Callable[[T], None]) -> None:
        """Run a function in the background, and ignore its result if the window was closed in the meantime."""

        def if_open(action: Callable[[Any], None]) -> Callable[[Any], None]:
            return lambda result: action(result) if self._is_open else None

        QueryOp(parent=self, op=lambda _: op(), success=if_open(success)).failure(
            if_open(self._show_error)
        ).run_in_background()

    def _show_error(self, exc: Exception) -> None:
        item = ReportItem("error", str(exc))
        if isinstance(exc, GitHubError):
            item = ReportItem(
                "error", "GitHub cannot be reached", "Check your internet connection, and try again.", [str(exc)]
            )
        self._show(
            "The update did not work",
            [item, *(self._finished_steps() or [ReportItem("info", "Your deck has not changed")])],
            left=[("Use a File...", self._select_file)] if not self._applied_steps else [],
            right=[("Close", self.reject)],
        )

    def _show_report(self) -> None:
        showText("\n\n".join(self._reports), parent=self, title="Report", copyBtn=True)

    # Before the update

    def _look_for_release(self) -> None:
        self._show_progress("Looking for a new version...")
        self._run(self._plan_release, self._offer_update)

    def _plan_release(self) -> Update:
        source, releases = decks.read_deck_build(self._deck_root).build_id, read_releases()
        release = releases[0]
        if release.is_newer_than_addon or not releases_between(source, release.build_id, releases):
            return Update(source, release.build_id, Route(), {}, releases)
        update = _plan_update(source, release.build_id, releases)
        return replace(update, downloads={**update.downloads, release.build_id: release.deck})

    def _offer_update(self, update: Update) -> None:
        if update.route.problem:
            self._show_problem(update.route.problem)
            return
        assert update.target is not None
        use_file = ("Use a File...", self._select_file)
        current = ReportItem("info", f"Your deck: {self._deck_root}", version_of(update.source, update.releases))
        new = ReportItem("info", "New version", version_of(update.target, update.releases))
        new_releases = releases_between(update.source, update.target, update.releases)
        if update.route.steps:
            size = sum(file.size for file in update.downloads.values())
            check = f"Download and Check ({size / 1e6:.0f} MB)" if size else "Check"
            is_same = update.source == update.target
            items = [current] if is_same else [current, new]
            if self._syncs:
                items.append(
                    ReportItem(
                        "warn",
                        "Sync all your devices first",
                        "Otherwise, you lose the reviews that are not synced yet.",
                    )
                )
            self._show(
                "Your deck already has this version" if is_same else "There is a new version of your deck",
                items,
                changelogs=[release for release in new_releases if release.notes],
                left=[use_file],
                right=[("Cancel", self.reject), (check, lambda: self._download(update))],
            )
        elif new_releases:
            self._update_addon(update.releases[0])
        else:
            self._show(
                "Your deck is up to date",
                [replace(current, status="ok")],
                left=[use_file],
                right=[("Close", self.reject)],
            )

    def _update_addon(self, release: Release) -> None:
        """Install the add-on of the release, which knows how to update to its deck."""

        def install(addon: bytes) -> None:
            self._show_progress("Updating the add-on...", can_cancel=False)
            self._run(lambda: install_addon(addon), lambda _: show_success())

        def show_success() -> None:
            self._show(
                "Restart Anki to continue",
                [
                    ReportItem("ok", "The add-on was updated", version_of(release.build_id, [release])),
                    ReportItem(
                        "info", 'Choose "Update Deck..." again after the restart', "Your deck has not changed yet."
                    ),
                ],
                right=[("Close", self.accept)],
            )

        self._show_progress("Downloading the new version of the add-on...")
        self._run(lambda: download(release.addon), install)

    def _show_problem(self, problem: str) -> None:
        self._show(
            "The update is not possible",
            [ReportItem("error", problem)],
            left=[("Use a File...", self._select_file)],
            right=[("Close", self.reject)],
        )

    def _select_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Anki Hanzi Package", str(Path.home() / "Downloads"), "Anki Packages (*.apkg)"
        )
        if not path:
            return

        def plan() -> Update:
            source, target = decks.read_deck_build(self._deck_root).build_id, decks.read_package_build(path).build_id
            try:
                releases = read_releases()
            # Only the changelogs are missing then, so that a package can be used without internet.
            except GitHubError:
                releases = []
            return _plan_update(source, target, releases)

        def offer(update: Update) -> None:
            self._packages = {str(update.target): path}
            self._offer_update(update)

        self._show_progress("Reading the package...")
        self._run(plan, offer)

    def _download(self, update: Update) -> None:
        self._steps = list(update.route.steps)
        progress = self._show_progress("Downloading...", sum(file.size for file in update.downloads.values()))

        def report_progress(received: int) -> None:
            if not self._is_open:
                raise InterruptedError
            mw.taskman.run_on_main(lambda: progress.setValue(progress.value() + received) if self._is_open else None)

        def download_packages() -> dict[str, str]:
            paths = {}
            for build, file in update.downloads.items():
                path = Path(self._folder.name) / f"anki-hanzi-{build}.apkg"
                path.write_bytes(download(file, report_progress))
                paths[build] = str(path)
            return paths

        def check(paths: dict[str, str]) -> None:
            self._packages.update(paths)
            self._check()

        self._run(download_packages, check)

    # The update

    def _check(self) -> None:
        step = self._steps[0]
        path = self._packages[step.to_build]
        self._show_progress("Checking the new version...")
        self._run(
            lambda: (_digest(path), _check_step(step, self._deck_root, path)), lambda result: self._confirm(*result)
        )

    def _confirm(self, digest: str, report: StepReport) -> None:
        self._reports.append(f"Check of {self._steps[0]}\n{report.text}")
        show_report = ("Show Report", self._show_report)
        if not report.success:
            self._show(
                "The update is not possible",
                [*(report.items or [ReportItem("error", report.text)]), *self._finished_steps()],
                left=[show_report],
                right=[("Close", self.reject)],
            )
            return
        # The user already confirmed the first step, so only ask again if something is lost.
        if self._applied_steps and all(item.status != "warn" for item in report.items):
            self._apply(digest)
            return
        items = [*report.items, *self._finished_steps()]
        if not self._applied_steps:
            items.append(ReportItem("info", "Anki creates a backup first"))
        self._show(
            "Ready to update",
            items,
            left=[show_report],
            right=[("Cancel", self.reject), ("Update Deck", lambda: self._back_up(digest))],
        )

    def _finished_steps(self) -> list[ReportItem]:
        if self._applied_steps:
            return [
                ReportItem(
                    "info",
                    f"Your deck now has the version of {version_of(self._steps[0].from_build)}",
                    "That was a step in between, because your deck was much older. You can also stop here.",
                )
            ]
        return []

    def _back_up(self, digest: str) -> None:
        if self._applied_steps:
            self._apply(digest)
        else:
            self._show_progress("Creating a backup...", can_cancel=False)
            self._run(mw.create_backup_now, lambda _: self._apply(digest))

    def _apply(self, digest: str) -> None:
        step = self._steps[0]
        path = self._packages[step.to_build]

        def apply() -> StepReport:
            if _digest(path) != digest:
                raise ValueError("The package changed after the check.")
            return _apply_step(step, self._deck_root, path)

        self._show_progress("Updating your deck...", can_cancel=False)
        self._run(apply, self._finish_step)

    def _finish_step(self, report: StepReport) -> None:
        mw.reset()
        step = self._steps.pop(0)
        self._applied_steps += 1
        self._reports.append(f"Update {step}\n{report.text}")
        show_report = ("Show Report", self._show_report)
        if not report.success:
            self._show(
                "The update failed",
                [
                    *report.items,
                    ReportItem(
                        "warn",
                        "Restore the backup from before the update",
                        "Choose File → Switch Profile → Open Backup, and select the newest file.",
                    ),
                ],
                left=[show_report],
                right=[("Close", self.reject)],
            )
        elif self._steps:
            self._check()
        else:
            items = [*report.items]
            if self._syncs:
                items.append(
                    ReportItem(
                        "warn",
                        'Sync now, and choose "Upload to AnkiWeb"',
                        'Then sync your other devices, and choose "Download from AnkiWeb" there.',
                    )
                )
            self._show("Your deck is up to date", items, left=[show_report], right=[("Close", self.accept)])


def update_deck() -> None:
    roots = decks.hanzi_deck_roots()
    if not roots:
        showWarning("No Hanzi deck was found.")
        return
    root = roots[0]
    if len(roots) > 1:
        root, ok = QInputDialog.getItem(mw, "Update Deck", "Deck to update:", roots, 0, False)
        if not ok:
            return
    UpdateDeckWindow(root).exec()
