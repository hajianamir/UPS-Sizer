"""PSNavRail: the module navigation rail (a themed QTreeWidget).

Subclassing QTreeWidget preserves the shell contract the suite pins
(``topLevelItemCount() == 4``, ``setCurrentItem`` navigation, item roles)
while the module icons come from the bundled Lucide set, tinted with the
per-module accent tokens.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QWidget

from ..icons import module_icon


class PSNavRail(QTreeWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("NavRail")
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setMinimumWidth(210)
        self.setMaximumWidth(300)
        self.setIconSize(QSize(20, 20))
        self.setFocusPolicy(Qt.StrongFocus)

    def add_module_item(self, key: str, title: str, tip: str = "") -> QTreeWidgetItem:
        """Append a module entry; the Lucide glyph follows the module accent."""
        item = QTreeWidgetItem([title])
        item.setData(0, Qt.UserRole, key)
        if tip:
            item.setToolTip(0, tip)
        item.setIcon(0, module_icon(key, 20))
        self.addTopLevelItem(item)
        return item

    def refresh_icons(self) -> None:
        """Re-tint every module icon (called after theme changes)."""
        for index in range(self.topLevelItemCount()):
            item = self.topLevelItem(index)
            key = item.data(0, Qt.UserRole)
            if key:
                item.setIcon(0, module_icon(key, 20))

    def select_module(self, key: str) -> bool:
        """Select the entry for ``key``; returns False when unknown."""
        for index in range(self.topLevelItemCount()):
            item = self.topLevelItem(index)
            if item.data(0, Qt.UserRole) == key:
                self.setCurrentItem(item)
                return True
        return False
