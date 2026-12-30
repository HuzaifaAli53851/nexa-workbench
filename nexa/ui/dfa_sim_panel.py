"""Per-line summary of the DFA replay (Lexical Analysis panel, "Line Summary" tab).

Display only: every row comes from nexa/dfa_sim.py. The step-by-step simulator is its own page
(nexa/ui/dfa_sim_page.py).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QLabel, QVBoxLayout, QWidget

from .. import dfa_sim
from .widgets import ERROR_BG, SimpleTableModel, make_table_view


class LineSummaryView(QWidget):
    """Per-line summary of the whole program; clicking a row asks for Line by line mode on it."""
    line_picked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.run: dfa_sim.DfaRun | None = None
        self.caption = QLabel()
        self.caption.setObjectName("sectionNote")
        self.caption.setWordWrap(True)
        self.table = make_table_view()
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)   # wrapped rows fit
        self.table.setToolTip("Click a line to step through it in Line by line mode")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self.caption)
        lay.addWidget(self.table, 1)
        self.table.clicked.connect(lambda idx: self.pick_row(idx.row()))

    def set_run(self, run: dfa_sim.DfaRun) -> None:
        self.run = run
        rows = [dfa_sim.summary_row(ls) for ls in run.lines]
        colors = {i: ERROR_BG for i, ls in enumerate(run.lines) if ls.errors}
        self.table.setModel(SimpleTableModel(dfa_sim.SUMMARY_HEADERS, rows, row_colors=colors))
        # Tokens and Errors share the width (wrapped), so nothing is cut off in a narrow column
        head = self.table.horizontalHeader()
        head.setStretchLastSection(False)
        for col, mode in enumerate((QHeaderView.ResizeToContents, QHeaderView.Stretch,
                                    QHeaderView.Interactive, QHeaderView.Interactive)):
            head.setSectionResizeMode(col, mode)
        self.table.setColumnWidth(2, 150)
        self.table.setColumnWidth(3, 120 if any(ls.errors for ls in run.lines) else 64)
        used = sum(1 for v in run.state_visits.values() if v)
        self.caption.setText(f"Whole program: {len(run.steps)} steps, {len(run.tokens) - 1} tokens, "
                             f"{len(run.errors)} lexical error(s), {used} states and {len(run.edge_counts)} "
                             f"edges used. Click a line to step through it in the DFA Simulator.")

    def pick_row(self, row: int) -> None:
        if self.run is not None and 0 <= row < len(self.run.lines):
            self.line_picked.emit(self.run.lines[row].line)
