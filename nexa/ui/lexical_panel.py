"""Middle column: live Lexical Analysis (tokens, lexical errors, DFA diagram)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QSplitter, QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from .. import dfa_sim
from .. import workbench as wb
from ..lexer import LexResult, TokenTrace
from . import theme
from .dfa_sim_panel import LineSummaryView
from .dfa_view import DfaView
from .widgets import ERROR_BG, WARN_BG, ElidedLabel, SimpleTableModel, fit_columns, make_table_view, mono_font

TOKEN_HEADERS = ["#", "Line:Col", "Category", "Token type", "Lexeme"]
ERROR_HEADERS = ["Phase", "Line", "Col", "Message"]
TABLE_VIEW, STREAM_VIEW = "Table view", "Stream view"
PATH_HINT = "Click a token to see its exact path through the DFA."
NBSP = "\u00a0"   # keeps "<STR_LIT, "a b">" on one line when the stream view wraps


def _section(title: str) -> QLabel:
    lab = QLabel(title)
    lab.setFont(theme.ui_font(12, bold=True))          # section titles: 12 pt bold
    lab.setWordWrap(True)        # a narrow column wraps the title instead of being forced wider
    return lab


class LexicalPanel(QWidget):
    """Tabs instead of a long stack: Tokens (+ errors), DFA Diagram, Line Summary.
    Each tab uses the full panel height."""
    jump_requested = Signal(int, int)    # line, column
    open_simulator = Signal(int)         # open the DFA Simulator on this line (0 = the editor's line)

    TOKENS_TAB, DIAGRAM_TAB, SUMMARY_TAB = 0, 1, 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lex: LexResult | None = None
        self.run = None                  # dfa_sim.DfaRun of the current source
        self.source: str | None = None
        self._trace_at: dict[tuple[int, int], TokenTrace] = {}

        title = _section("Lexical Analysis  (live)")

        # ---- a) Tokens tab: Table / Stream toggle, the tokens, the error list under them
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
        tok_bar.setSpacing(8)
        tok_bar.addWidget(self.tokens_caption)
        tok_bar.addStretch(1)
        for i, name in enumerate((TABLE_VIEW, STREAM_VIEW)):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip("Tokens as a table" if i == 0 else "Tokens as the textbook stream <TYPE, lexeme>")
            self.view_buttons.addButton(b, i)
            tok_bar.addWidget(b)
        self.view_buttons.idClicked.connect(self.token_stack.setCurrentIndex)
        self.token_path_label = ElidedLabel(PATH_HINT, mode=Qt.ElideRight)
        self.token_path_label.setObjectName("sectionNote")
        self.token_path_label.setFont(mono_font())
        tok_box = QWidget()
        tl = QVBoxLayout(tok_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(8)
        tl.addLayout(tok_bar)
        tl.addWidget(self.token_stack, 1)
        tl.addWidget(self.token_path_label)

        self.errors_status = QLabel()
        self.errors_status.setFont(theme.ui_font(11, bold=True))
        self.errors_view = make_table_view()
        self.errors_view.setWordWrap(True)
        self.errors_view.doubleClicked.connect(self._jump)
        self.errors_view.setToolTip("Double-click to jump to the line; click a lexical error to show its DFA path")
        self.diagnostics = []       # rows of the error list: lexical errors, then SEMANTIC errors/warnings
        self.err_box = err_box = QWidget()
        el = QVBoxLayout(err_box)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(8)
        el.addWidget(_section("Errors  (lexical and semantic)"))
        el.addWidget(self.errors_status)
        el.addWidget(self.errors_view, 1)
        self.tokens_split = QSplitter(Qt.Vertical)
        self.tokens_split.addWidget(tok_box)
        self.tokens_split.addWidget(err_box)
        self.tokens_split.setChildrenCollapsible(False)
        self.tokens_split.setStretchFactor(0, 3)
        self.tokens_split.setStretchFactor(1, 2)

        # ---- b) DFA Diagram tab: the diagram fills the tab
        self.dfa = DfaView()
        self.fit_btn = QPushButton("Fit")
        self.fit_btn.setToolTip("Fit the whole diagram into the view")
        self.fit_btn.clicked.connect(self.dfa.fit)
        self.only_used_box = QCheckBox("Show only states used by this code")
        self.only_used_box.toggled.connect(self._only_used)
        self.sim_button = QPushButton("Open DFA Simulator ▶")
        self.sim_button.setObjectName("primaryButton")
        self.sim_button.setToolTip("Step through the DFA character by character, one line or the whole program")
        self.sim_button.clicked.connect(lambda: self.open_simulator.emit(0))
        self.path_label = ElidedLabel(PATH_HINT, mode=Qt.ElideRight)
        self.path_label.setFont(mono_font())
        legend = QLabel(f'<span style="color:{theme.PRIMARY}">■</span> used &nbsp;'
                        f'<span style="color:{theme.ACCENT}">■</span> selected token &nbsp;'
                        f'<span style="color:{theme.ERROR}">■</span> error &nbsp;'
                        '<span style="color:#CBD5E1">■</span> unused &nbsp;◎ accepting &nbsp;×n times taken')
        legend.setObjectName("sectionNote")
        legend.setWordWrap(True)
        legend.setToolTip("Ctrl + mouse wheel zooms, drag to pan, hover a state for its visit count "
                          "and an edge for its characters.")
        dfa_bar = QHBoxLayout()
        dfa_bar.setSpacing(8)
        dfa_bar.addWidget(_section("Lexer DFA"))
        dfa_bar.addStretch(1)
        dfa_bar.addWidget(self.fit_btn)
        dfa_bar.addWidget(self.sim_button)

        dfa_box = QWidget()
        dl = QVBoxLayout(dfa_box)
        dl.setContentsMargins(0, 8, 0, 0)
        dl.setSpacing(8)
        dl.addLayout(dfa_bar)
        dl.addWidget(self.dfa, 1)
        dl.addWidget(self.path_label)
        dl.addWidget(self.only_used_box)
        dl.addWidget(legend)

        # ---- c) Line Summary tab
        self.summary = LineSummaryView()
        self.summary.line_picked.connect(self.open_simulator.emit)
        sum_box = QWidget()
        su = QVBoxLayout(sum_box)
        su.setContentsMargins(0, 8, 0, 0)
        su.addWidget(self.summary, 1)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setObjectName("lexTabs")
        self.tabs.addTab(self.tokens_split, "Tokens")
        self.tabs.addTab(dfa_box, "DFA Diagram")
        self.tabs.addTab(sum_box, "Line Summary")
        self.tabs.setTabToolTip(self.SUMMARY_TAB, "Tokens, states and errors of every line; "
                                                  "click a line to step through it in the DFA Simulator")
        self.tabs.currentChanged.connect(self._tab_changed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(title)
        lay.addWidget(self.tabs, 1)

    # ------------------------------------------------------------ update
    def _tab_changed(self, index: int) -> None:
        if index == self.DIAGRAM_TAB:          # auto Fit on open (after the tab got its size)
            self.dfa.user_zoomed = False
            QTimer.singleShot(0, self.dfa.fit)

    def tab_titles(self) -> list[str]:
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)

    def set_source(self, source: str) -> None:
        """Feed the program text to the per-line summary (and the simulator, through the window)."""
        if source == self.source:
            return
        self.source = source
        self.run = dfa_sim.simulate(source)
        self.summary.set_run(self.run)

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
        # clean: only the status line, the tokens get the room; with errors: a real list (5+ rows)
        self.err_box.setMaximumHeight(16777215 if erows else 64)
        if erows:      # the list as tall as its rows need (header + up to 8 rows), the tokens keep the rest
            total = max(sum(self.tokens_split.sizes()), 500)
            want = 110 + self.errors_view.verticalHeader().defaultSectionSize() * min(len(erows), 8)
            err_h = max(200, min(want, int(total * 0.45)))
            self.tokens_split.setSizes([total - err_h, err_h])
        n_err = sum(1 for d in semantic if not d.is_warning)
        n_warn = len(semantic) - n_err
        parts = [f"{len(lex.errors)} lexical error(s)" if lex.errors else "No lexical errors"]
        if n_err:
            parts.append(f"{n_err} semantic error(s)")
        if n_warn:
            parts.append(f"{n_warn} semantic warning(s)")
        self.errors_status.setText(" · ".join(parts))
        theme.set_state(self.errors_status, "error" if (lex.errors or n_err) else ("warn" if n_warn else "ok"))
        errors = len(lex.errors) + n_err
        if errors:
            label, color = f"Tokens  ({errors} error{'s' if errors != 1 else ''})", theme.ERROR
        elif n_warn:
            label, color = f"Tokens  ({n_warn} warning{'s' if n_warn != 1 else ''})", theme.WARNING
        else:
            label, color = "Tokens", theme.PRIMARY
        self.tabs.setTabText(self.TOKENS_TAB, label)
        self.tabs.tabBar().setTabTextColor(self.TOKENS_TAB, QColor(color))
        # style.qss colours tabs, which wins over setTabTextColor: a property picks the red/amber rule
        theme.set_state(self.tabs.tabBar(), "error" if lex.errors or n_err else "warn" if n_warn else "")

        self.dfa.set_usage(wb.dfa_usage(lex))
        self.path_label.setText(PATH_HINT)
        self.token_path_label.setText(PATH_HINT)

    # ------------------------------------------------------------ slots
    def show_trace(self, trace: TokenTrace | None, fallback: str = "") -> None:
        if trace is None:
            self.dfa.set_path([])
            text = fallback
        else:
            self.dfa.set_path(trace.states)
            text = wb.dfa_path_text(trace)
        self.path_label.setText(text)
        self.token_path_label.setText(text + ("   (DFA Diagram tab)" if trace is not None else ""))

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
