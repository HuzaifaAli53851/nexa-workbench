"""Middle column: live Lexical Analysis (tokens, lexical errors, DFA diagram)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..lexer import LexResult, TokenTrace
from . import theme
from .dfa_sim_panel import DfaSimulator, LineSummaryView
from .dfa_view import DfaView
from .widgets import ERROR_BG, WARN_BG, SimpleTableModel, fit_columns, make_table_view, mono_font

TOKEN_HEADERS = ["#", "Line:Col", "Category", "Token type", "Lexeme"]
ERROR_HEADERS = ["Phase", "Line", "Col", "Message"]
TABLE_VIEW, STREAM_VIEW = "Table view", "Stream view"
NBSP = "\u00a0"   # keeps "<STR_LIT, "a b">" on one line when the stream view wraps


def _section(title: str) -> QLabel:
    lab = QLabel(title)
    f = lab.font()
    f.setBold(True)
    lab.setFont(f)
    return lab


class LexicalPanel(QWidget):
    jump_requested = Signal(int, int)   # line, column
    focus_changed = Signal(bool)        # Focus DFA on/off (the window hides/shows the syntax column)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lex: LexResult | None = None
        self._trace_at: dict[tuple[int, int], TokenTrace] = {}

        title = QLabel("Lexical Analysis  (live)")
        tf = title.font()
        tf.setPointSize(tf.pointSize() + 3)
        tf.setBold(True)
        title.setFont(tf)

        # a) tokens: a table, or the textbook stream  <NUM> <ID, marks> <ASSIGN> ...
        self.tokens_view = make_table_view()
        self.tokens_caption = _section("Tokens")
        self.stream_view = QPlainTextEdit(readOnly=True)
        self.stream_view.setFont(mono_font())
        self.stream_view.setToolTip("One source line per row: <TYPE> for keywords and symbols, <TYPE, lexeme> for "
                                    "identifiers and literals. "
                                    "Click a token to see its DFA path.")
        self.stream_view.cursorPositionChanged.connect(self._stream_clicked)
        self._stream_spans: list[wb.StreamSpan] = []
        self.token_stack = QStackedWidget()
        self.token_stack.addWidget(self.tokens_view)
        self.token_stack.addWidget(self.stream_view)
        self.view_buttons = QButtonGroup(self)
        tok_bar = QHBoxLayout()
        tok_bar.addWidget(self.tokens_caption)
        tok_bar.addStretch(1)
        for i, name in enumerate((TABLE_VIEW, STREAM_VIEW)):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.view_buttons.addButton(b, i)
            tok_bar.addWidget(b)
        self.view_buttons.idClicked.connect(self.token_stack.setCurrentIndex)
        tok_box = QWidget()
        tl = QVBoxLayout(tok_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addLayout(tok_bar)
        tl.addWidget(self.token_stack)

        # b) errors
        self.errors_status = QLabel()
        self.errors_status.setFont(QFont(self.font().family(), 10, QFont.Bold))
        self.errors_view = make_table_view()
        self.errors_view.setWordWrap(True)
        self.errors_view.doubleClicked.connect(self._jump)
        self.errors_view.setToolTip("Double-click to jump to the line; click a lexical error to show its DFA path")
        self.diagnostics = []       # rows of the error list: lexical errors, then SEMANTIC errors/warnings
        self.err_box = err_box = QWidget()
        el = QVBoxLayout(err_box)
        el.setContentsMargins(0, 0, 0, 0)
        el.addWidget(_section("Errors  (lexical and semantic)"))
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
        self.path_label.setFont(mono_font())
        legend = QLabel(f'<span style="color:{theme.PRIMARY}">■</span> used by this code (×n = times taken) &nbsp; '
                        f'<span style="color:{theme.ACCENT}">■</span> current state / selected token &nbsp; '
                        '<span style="color:#FDBA74">■</span> visited so far &nbsp; '
                        f'<span style="color:{theme.ERROR}">■</span> lexical error &nbsp; '
                        '<span style="color:#CBD5E1">■</span> unused &nbsp; ◎ accepting '
                        '&nbsp;·&nbsp; Ctrl+wheel zoom, drag to pan, hover for visit counts')
        legend.setWordWrap(True)
        dfa_bar = QHBoxLayout()
        dfa_bar.addWidget(_section("Lexer DFA"))
        dfa_bar.addStretch(1)
        dfa_bar.addWidget(self.only_used_box)
        dfa_bar.addWidget(self.fit_btn)
        self.focus_btn = QPushButton("Focus DFA")
        self.focus_btn.setCheckable(True)
        self.focus_btn.setToolTip("Hide the tokens and errors so the diagram, the summary and the simulation "
                                  "get the whole column (click again to bring them back)")
        self.focus_btn.toggled.connect(self.set_dfa_focus)
        dfa_bar.addWidget(self.focus_btn)
        dfa_box = QWidget()
        dl = QVBoxLayout(dfa_box)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addLayout(dfa_bar)
        dl.addWidget(self.dfa, 1)
        dl.addWidget(self.path_label)
        dl.addWidget(legend)

        # d) step-by-step simulation (Line by line / Overall) and e) the per-line summary
        self.sim = DfaSimulator(self.dfa)
        self.summary = LineSummaryView()
        self.summary.line_picked.connect(self.sim.show_line)
        sim_box = QWidget()
        sl = QVBoxLayout(sim_box)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(_section("DFA simulation  (character by character)"))
        sl.addWidget(self.sim, 1)
        sum_box = QWidget()
        su = QVBoxLayout(sum_box)
        su.setContentsMargins(0, 0, 0, 0)
        su.addWidget(_section("Overall summary  (per line)"))
        su.addWidget(self.summary, 1)
        # normal layout: diagram, summary and simulation stacked; Focus DFA: simulation on the right
        self.diagram_split = QSplitter(Qt.Vertical)
        self.diagram_split.addWidget(dfa_box)
        self.diagram_split.addWidget(sum_box)
        self.diagram_split.setChildrenCollapsible(False)
        self.dfa_split = QSplitter(Qt.Vertical)
        self.dfa_split.addWidget(self.diagram_split)
        self.dfa_split.addWidget(sim_box)
        self.dfa_split.setChildrenCollapsible(False)
        self.diagram_split.setSizes([330, 130])
        self.dfa_split.setSizes([460, 360])

        self.split = split = QSplitter(Qt.Vertical)
        split.addWidget(tok_box)
        split.addWidget(err_box)
        split.addWidget(self.dfa_split)
        split.setSizes([160, 90, 790])
        self._sizes_before_focus: list[int] | None = None
        split.setStretchFactor(2, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(title)
        lay.addWidget(split, 1)

    # ------------------------------------------------------------ update
    def set_dfa_focus(self, on: bool) -> None:
        """Give the DFA area the whole column (tokens and errors collapsed), or restore the layout."""
        if self.focus_btn.isChecked() != on:
            self.focus_btn.setChecked(on)          # re-enters through toggled
            return
        self.focus_changed.emit(on)               # first, so the window can widen this column
        if on:
            self._sizes_before_focus = self.split.sizes()
            self.split.setSizes([0, 0, sum(self._sizes_before_focus)])
            self.dfa_split.setOrientation(Qt.Horizontal)
            self.dfa_split.setSizes([500, 500])     # proportions: the splitter scales them
            self.diagram_split.setSizes([600, 400])
        else:
            self.dfa_split.setOrientation(Qt.Vertical)
            if self._sizes_before_focus:
                self.split.setSizes(self._sizes_before_focus)
            self.diagram_split.setSizes([330, 130])
            self.dfa_split.setSizes([460, 360])

    @property
    def dfa_focused(self) -> bool:
        return self.focus_btn.isChecked()

    def set_source(self, source: str) -> None:
        """Feed the program text to the DFA simulation and the per-line summary."""
        self.sim.set_source(source)
        self.summary.set_run(self.sim.run)

    def update_lex(self, lex: LexResult, semantic: list | None = None) -> None:
        """semantic: SEMANTIC diagnostics of an accepted program; they share the error list."""
        self.lex = lex
        self._trace_at = {(tr.line, tr.column): tr for tr in lex.traces}
        rows = [[str(i + 1), f"{t.line}:{t.column}", t.category, t.type, t.lexeme]
                for i, t in enumerate(lex.tokens)]
        self.tokens_view.setModel(SimpleTableModel(TOKEN_HEADERS, rows))
        fit_columns(self.tokens_view)
        self.tokens_view.selectionModel().currentRowChanged.connect(self._token_picked)
        self.tokens_caption.setText(f"Tokens  ({len(lex.tokens)}, including EOF)")
        text, self._stream_spans = wb.token_stream_layout(lex.tokens)
        self.stream_view.blockSignals(True)
        self.stream_view.setPlainText(_keep_pairs_together(text, self._stream_spans))
        self.stream_view.blockSignals(False)

        semantic = list(semantic or [])
        self.diagnostics = list(lex.errors) + semantic
        erows = [[d.phase, str(d.line), str(d.column), ("Warning: " if d.is_warning else "") + d.message]
                 for d in self.diagnostics]
        self.errors_view.setModel(SimpleTableModel(
            ERROR_HEADERS, erows,
            row_colors={i: WARN_BG if d.is_warning else ERROR_BG for i, d in enumerate(self.diagnostics)}))
        fit_columns(self.errors_view)
        self.errors_view.selectionModel().currentRowChanged.connect(self._error_picked)
        self.errors_view.setVisible(bool(erows))
        self.err_box.setMaximumHeight(16777215 if erows else 44)   # give the DFA the room when clean
        n_err = sum(1 for d in semantic if not d.is_warning)
        n_warn = len(semantic) - n_err
        parts = [f"{len(lex.errors)} lexical error(s)" if lex.errors else "No lexical errors"]
        if n_err:
            parts.append(f"{n_err} semantic error(s)")
        if n_warn:
            parts.append(f"{n_warn} semantic warning(s)")
        self.errors_status.setText(" · ".join(parts))
        theme.set_state(self.errors_status, "error" if (lex.errors or n_err) else ("warn" if n_warn else "ok"))

        self.dfa.set_usage(wb.dfa_usage(lex))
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

    @property
    def token_view_mode(self) -> str:
        return (TABLE_VIEW, STREAM_VIEW)[self.token_stack.currentIndex()]

    def set_token_view(self, mode: str) -> None:
        i = (TABLE_VIEW, STREAM_VIEW).index(mode)
        self.view_buttons.button(i).setChecked(True)
        self.token_stack.setCurrentIndex(i)

    def stream_text(self) -> str:
        """The stream exactly as shown, with ordinary spaces."""
        return self.stream_view.toPlainText().replace(NBSP, " ")

    def _stream_clicked(self) -> None:
        cur = self.stream_view.textCursor()
        row, col = cur.blockNumber(), cur.positionInBlock()
        for sp in self._stream_spans:
            if sp.row == row and sp.start <= col <= sp.end:
                # select the same token in the (hidden) table: that shows its DFA path
                self.tokens_view.setCurrentIndex(self.tokens_view.model().index(sp.token_index, 0))
                return

    def _error_picked(self, current, _previous=None) -> None:
        if self.lex is None or not current.isValid():
            return
        d = self.diagnostics[current.row()]
        trace = self._trace_at.get((d.line, d.column)) if d.phase == "LEXICAL" else None
        self.show_trace(trace, str(d))

    def _jump(self, index) -> None:
        d = self.diagnostics[index.row()]
        if d.line:
            self.jump_requested.emit(d.line, d.column or 1)

    def _only_used(self, on: bool) -> None:
        self.dfa.set_only_used(on)
        self.dfa.fit()


def _keep_pairs_together(text: str, spans) -> str:
    """Replace the spaces inside each <TYPE, lexeme> with non-breaking ones (1 char for 1 char)."""
    rows = text.split("\n")
    chars = [list(r) for r in rows]
    for sp in spans:
        for i in range(sp.start, sp.end):
            if chars[sp.row][i] == " ":
                chars[sp.row][i] = NBSP
    return "\n".join("".join(c) for c in chars)
