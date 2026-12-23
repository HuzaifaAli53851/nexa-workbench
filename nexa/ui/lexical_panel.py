"""Middle column: live Lexical Analysis (tokens, lexical errors, DFA diagram)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QPushButton, QSplitter,
                               QVBoxLayout, QWidget)

from .. import workbench as wb
from ..lexer import LexResult, TokenTrace
from .dfa_view import DfaView
from .widgets import ERROR_BG, SimpleTableModel, fit_columns, make_table_view

TOKEN_HEADERS = ["#", "Line:Col", "Category", "Token type", "Lexeme"]
ERROR_HEADERS = ["Phase", "Line", "Col", "Message"]


def _section(title: str) -> QLabel:
    lab = QLabel(title)
    f = lab.font()
    f.setBold(True)
    lab.setFont(f)
    return lab


class LexicalPanel(QWidget):
    jump_requested = Signal(int, int)   # line, column

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lex: LexResult | None = None
        self._trace_at: dict[tuple[int, int], TokenTrace] = {}

        title = QLabel("Lexical Analysis  (live)")
        tf = title.font()
        tf.setPointSize(tf.pointSize() + 3)
        tf.setBold(True)
        title.setFont(tf)

        # a) tokens
        self.tokens_view = make_table_view()
        self.tokens_caption = _section("Tokens")
        tok_box = QWidget()
        tl = QVBoxLayout(tok_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.tokens_caption)
        tl.addWidget(self.tokens_view)

        # b) errors
        self.errors_status = QLabel()
        self.errors_status.setFont(QFont(self.font().family(), 10, QFont.Bold))
        self.errors_view = make_table_view()
        self.errors_view.setWordWrap(True)
        self.errors_view.doubleClicked.connect(self._jump)
        self.errors_view.setToolTip("Double-click to jump to the line; click to show its DFA path")
        self.err_box = err_box = QWidget()
        el = QVBoxLayout(err_box)
        el.setContentsMargins(0, 0, 0, 0)
        el.addWidget(_section("Lexical errors"))
        el.addWidget(self.errors_status)
        el.addWidget(self.errors_view)

        # c) DFA
        self.dfa = DfaView()
        self.fit_btn = QPushButton("Fit")
        self.fit_btn.clicked.connect(self.dfa.fit)
        self.only_used_box = QCheckBox("Show only states used by this code")
        self.only_used_box.toggled.connect(self._only_used)
        self.path_label = QLabel("Click a token to see its exact path through the DFA.")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.path_label.setFont(QFont("Consolas", 10))
        legend = QLabel('<span style="color:#2f6fdf">■</span> used by this code &nbsp; '
                        '<span style="color:#e8590c">■</span> selected token &nbsp; '
                        '<span style="color:#c62828">■</span> lexical error &nbsp; '
                        '<span style="color:#aaaaaa">■</span> unused &nbsp; ◎ accepting '
                        '&nbsp;·&nbsp; Ctrl+wheel zoom, drag to pan, hover for details')
        dfa_bar = QHBoxLayout()
        dfa_bar.addWidget(_section("Lexer DFA"))
        dfa_bar.addStretch(1)
        dfa_bar.addWidget(self.only_used_box)
        dfa_bar.addWidget(self.fit_btn)
        dfa_box = QWidget()
        dl = QVBoxLayout(dfa_box)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addLayout(dfa_bar)
        dl.addWidget(self.dfa, 1)
        dl.addWidget(self.path_label)
        dl.addWidget(legend)

        split = QSplitter(Qt.Vertical)
        split.addWidget(tok_box)
        split.addWidget(err_box)
        split.addWidget(dfa_box)
        split.setSizes([180, 90, 640])
        split.setStretchFactor(2, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(title)
        lay.addWidget(split, 1)

    # ------------------------------------------------------------ update
    def update_lex(self, lex: LexResult) -> None:
        self.lex = lex
        self._trace_at = {(tr.line, tr.column): tr for tr in lex.traces}
        rows = [[str(i + 1), f"{t.line}:{t.column}", t.category, t.type, t.lexeme]
                for i, t in enumerate(lex.tokens)]
        self.tokens_view.setModel(SimpleTableModel(TOKEN_HEADERS, rows))
        fit_columns(self.tokens_view)
        self.tokens_view.selectionModel().currentRowChanged.connect(self._token_picked)
        self.tokens_caption.setText(f"Tokens  ({len(lex.tokens)}, including EOF)")

        erows = [[d.phase, str(d.line), str(d.column), d.message] for d in lex.errors]
        self.errors_view.setModel(SimpleTableModel(
            ERROR_HEADERS, erows, row_colors={i: ERROR_BG for i in range(len(erows))}))
        fit_columns(self.errors_view)
        self.errors_view.selectionModel().currentRowChanged.connect(self._error_picked)
        self.errors_view.setVisible(bool(erows))
        self.err_box.setMaximumHeight(16777215 if erows else 44)   # give the DFA the room when clean
        if lex.ok:
            self.errors_status.setText("No lexical errors")
            self.errors_status.setStyleSheet("color: #1e7b34;")
        else:
            self.errors_status.setText(f"{len(lex.errors)} lexical error(s)")
            self.errors_status.setStyleSheet("color: #b42318;")

        self.dfa.set_usage(wb.dfa_usage(lex))
        self.dfa.set_path([])
        self.path_label.setText("Click a token to see its exact path through the DFA.")

    # ------------------------------------------------------------ slots
    def show_trace(self, trace: TokenTrace | None, fallback: str = "") -> None:
        if trace is None:
            self.dfa.set_path([])
            self.path_label.setText(fallback)
        else:
            self.dfa.set_path(trace.states)
            self.path_label.setText(wb.dfa_path_text(trace))

    def _token_picked(self, current, _previous=None) -> None:
        if self.lex is None or not current.isValid():
            return
        tok = self.lex.tokens[current.row()]
        self.show_trace(self._trace_at.get((tok.line, tok.column)),
                        "EOF: produced at the end of input (no DFA path).")

    def _error_picked(self, current, _previous=None) -> None:
        if self.lex is None or not current.isValid():
            return
        d = self.lex.errors[current.row()]
        self.show_trace(self._trace_at.get((d.line, d.column)), str(d))

    def _jump(self, index) -> None:
        d = self.lex.errors[index.row()]
        if d.line:
            self.jump_requested.emit(d.line, d.column or 1)

    def _only_used(self, on: bool) -> None:
        self.dfa.set_only_used(on)
        self.dfa.fit()
