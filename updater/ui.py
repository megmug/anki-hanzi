"""The menu of the add-on."""

from __future__ import annotations

from aqt import mw
from aqt.qt import QAction, QMenu, QMessageBox

from .addon_update import update_addon
from .deck_update import update_deck
from .releases import format_date
from .route import build_info


def show_about() -> None:
    info = build_info()
    QMessageBox.information(
        mw,
        "About Anki Hanzi Updater",
        f"Build: {info.build_id}\nDate: {format_date(info.builds[info.build_id])}",
    )


def register_menu_action() -> None:
    menu = QMenu("Anki Hanzi Updater", mw)
    mw.form.menuTools.addMenu(menu)

    for label, action in (
        ("Update Deck...", update_deck),
        ("Update Add-on...", update_addon),
        ("About...", show_about),
    ):
        menu_action = QAction(label, mw)
        menu_action.triggered.connect(lambda _, action=action: action())
        menu.addAction(menu_action)
