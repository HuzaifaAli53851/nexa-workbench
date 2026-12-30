"""LR States tab: item sets I0, I1, ... with items and outgoing transitions."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QSplitter, QVBoxLayout, QWidget)

from .. import workbench as wb
from .widgets import mono_font, tooltip_clear_button

_USER_ROLE = Qt.UserRole   # PySide6 enum lookups are slow; CLR(1) has 813 list items


class LRStatesView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.infos: list[wb.LRStateInfo] = []
        self._search_text: list[str] = []

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search states: I12, an item such as 'Expr -> •', or a symbol …")
        self.search.setClearButtonEnabled(True)
        tooltip_clear_button(self.search)
        self.search.textChanged.connect(self._filter)
        self.count_label = QLabel()

        self.state_list = QListWidget()
        self.state_list.setFont(mono_font())
        self.state_list.currentItemChanged.connect(self._show_state)

        self.items_text = QPlainTextEdit(readOnly=True)
        self.items_text.setFont(mono_font())
        self.items_text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.trans_list = QListWidget()
        self.trans_list.setFont(mono_font())
        self.trans_list.setToolTip("Double-click a transition to go to its target state")
        self.trans_list.itemDoubleClicked.connect(self._follow)

        right = QSplitter(Qt.Vertical)
        right.addWidget(self._titled("Items  (+ = added by closure)", self.items_text))
        right.addWidget(self._titled("Outgoing transitions (double-click to follow)", self.trans_list))
        right.setSizes([420, 180])
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.state_list)
        split.addWidget(right)
        self.state_list.setMinimumWidth(64)
        split.setSizes([80, 640])

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.count_label)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(split, 1)

    @staticmethod
    def _titled(title: str, w: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(title))
        lay.addWidget(w)
        return box

    def set_method(self, method: str) -> None:
        infos = wb.lr_states(method)
        if infos is self.infos and self.state_list.count():
            return   # same method shown again: the list and the selection are still valid
        self.infos = infos
        self._search_text = [i.text().lower() for i in self.infos]
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        q = text.strip().lower()
        by_number = q[:1] == "i" and q[1:].isdigit()   # "I12" finds exactly state 12
        self.state_list.clear()
        for info, body in zip(self.infos, self._search_text):
            if q and not (q == f"i{info.index}" if by_number else q in body):
                continue
            item = QListWidgetItem(f"I{info.index}")
            item.setToolTip(f"I{info.index}: {len(info.kernel)} kernel item(s), {len(info.closure)} "
                            f"closure item(s), {len(info.transitions)} transition(s)")
            item.setData(_USER_ROLE, info.index)
            self.state_list.addItem(item)
        self.count_label.setText(f"showing {self.state_list.count()} of {len(self.infos)} states")
        if self.state_list.count():
            self.state_list.setCurrentRow(0)
        else:
            self.items_text.setPlainText("No state matches the search.")
            self.trans_list.clear()

    def _show_state(self, item, _prev=None) -> None:
        if item is None:
            return
        info = self.infos[item.data(_USER_ROLE)]
        lines = [f"I{info.index}   ({len(info.kernel)} kernel, {len(info.closure)} closure items)", ""]
        lines += [f"    {i}" for i in info.kernel] + [f"  + {i}" for i in info.closure]
        self.items_text.setPlainText("\n".join(lines))
        self.trans_list.clear()
        for sym, tgt in info.transitions:
            t = QListWidgetItem(f"on {sym:<18} goto I{tgt}")
            t.setData(_USER_ROLE, tgt)
            self.trans_list.addItem(t)
        if not info.transitions:
            self.trans_list.addItem("(no transitions: only reduce / accept items)")

    def select_state(self, index: int) -> None:
        for row in range(self.state_list.count()):
            if self.state_list.item(row).data(_USER_ROLE) == index:
                self.state_list.setCurrentRow(row)
                return
        self.search.setText(f"I{index}")   # not in the filtered list: show it alone

    def _follow(self, item) -> None:
        tgt = item.data(_USER_ROLE)
        if tgt is not None:
            self.select_state(tgt)
