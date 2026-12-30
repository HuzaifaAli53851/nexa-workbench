"""DFA Simulator: a full page of the main window (character-by-character replay of the lexer DFA).

Display only: steps, tokens, counts and the plain-English explanations come from nexa/dfa_sim.py.
The page keeps the stepper position (which step is shown) and paints it:

  [← Back to Compiler]  DFA Simulator  file
  [Line by line | Overall]  Line [n]  Step 124 / 306 - line 2   |< Reset  < Prev  Next >  ▶ Play  speed  >| End
  the current source line, large, with the current character highlighted
  What is happening: one or two plain sentences
  the DFA diagram (most of the space)            | step table  +  tokens found so far (collapsible)

Keyboard: Left / Right = Prev / Next, Space = Play / Pause, Home = Reset, End = End.
"""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QSpinBox, QSplitter, QTextEdit, QVBoxLayout, QWidget)

from .. import dfa_sim
from ..tokens import token_pair
from . import theme
from .dfa_view import DfaView, SimHighlight
from .widgets import ERROR_BG, OK_BG, ElidedLabel, SimpleTableModel, make_table_view, mono_font

LINE_MODE, OVERALL_MODE = "Line by line", "Overall"
DEFAULT_SPEED = 4            # steps per second
DIAGRAM_ZOOM = 0.9           # readable labels; the view follows the current state


def _caption(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setFont(theme.ui_font(12, bold=True))
    return lab


class DfaSimulatorPage(QWidget):
    back_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.source: str | None = None
        self.run: dfa_sim.DfaRun | None = None
        self.mode = LINE_MODE
        self.line = 1
        self.steps: list[dfa_sim.DfaStep] = []
        self.index = -1                     # last step executed; -1 = reset (nothing read yet)
        self._syncing = False
        self.tokens_found: list[str] = []          # "Tokens found so far", as <TYPE, lexeme> pairs

        # ---- top bar: back, title, file
        bar = QWidget()
        bar.setObjectName("topBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(12, 8, 12, 8)
        tb.setSpacing(8)
        self.back_btn = QPushButton("←  Back to Compiler")
        self.back_btn.setObjectName("homeButton")
        self.back_btn.setToolTip("Return to the compiler page (your code is kept)")
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self._back)
        title = QLabel("DFA Simulator")
        title.setObjectName("pageTitle")
        title.setFont(theme.ui_font(13, bold=True))
        self.file_label = ElidedLabel()
        self.file_label.setObjectName("sectionNote")
        tb.addWidget(self.back_btn)
        tb.addSpacing(8)
        tb.addWidget(title)
        tb.addSpacing(16)
        tb.addWidget(self.file_label, 1)

        # ---- controls: mode, line, progress, buttons
        self.mode_buttons = QButtonGroup(self)
        ctl = QHBoxLayout()
        ctl.setSpacing(8)
        for i, (name, tip) in enumerate(((LINE_MODE, "Step through one selected line"),
                                         (OVERALL_MODE, "Step through the whole program, first line to last, "
                                                        "without stopping between lines"))):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            self.mode_buttons.addButton(b, i)
            ctl.addWidget(b)
        self.mode_buttons.idClicked.connect(lambda i: self.set_mode((LINE_MODE, OVERALL_MODE)[i]))
        ctl.addSpacing(8)
        ctl.addWidget(QLabel("Line"))
        self.line_spin = QSpinBox()
        self.line_spin.setMinimum(1)
        self.line_spin.setMinimumWidth(64)
        self.line_spin.setToolTip("Line by line: the line to step through.\nOverall: jump to the first step of this line.")
        self.line_spin.valueChanged.connect(self._line_chosen)
        self.line_spin.editingFinished.connect(self.setFocus)      # arrow keys step again
        ctl.addWidget(self.line_spin)
        ctl.addSpacing(8)
        self.progress = QLabel()
        self.progress.setFont(theme.ui_font(12, bold=True))
        self.progress.setMinimumWidth(200)
        ctl.addWidget(self.progress)
        ctl.addStretch(1)
        # second row: the large stepping controls (one row would not fit 1366 px beside the sidebar)
        steps_row = QHBoxLayout()
        steps_row.setSpacing(8)
        self.reset_btn = QPushButton("|<  Reset")
        self.prev_btn = QPushButton("<  Prev")
        self.next_btn = QPushButton("Next  >")
        self.play_btn = QPushButton("▶  Play")
        self.end_btn = QPushButton("End  >|")
        for b, slot, tip in ((self.reset_btn, self.reset, "Back to the start: nothing read yet (Home)"),
                             (self.prev_btn, self.prev, "One character back (Left arrow)"),
                             (self.next_btn, self.next, "Read the next character (Right arrow)"),
                             (self.play_btn, self.toggle_play, "Step automatically at the chosen speed (Space)"),
                             (self.end_btn, self.end, "Jump to the last step (End)")):
            b.setObjectName("simButton")
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(slot)
        for b in (self.reset_btn, self.prev_btn, self.next_btn, self.play_btn):
            steps_row.addWidget(b)
        speed_label = QLabel("speed")
        speed_label.setObjectName("sectionNote")
        steps_row.addSpacing(8)
        steps_row.addWidget(speed_label)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 20)
        self.speed.setValue(DEFAULT_SPEED)
        self.speed.setFixedWidth(100)
        self.speed.setFocusPolicy(Qt.NoFocus)
        self.speed.setToolTip("Play speed (steps per second)")
        self.speed.valueChanged.connect(self._speed_changed)
        steps_row.addWidget(self.speed)
        steps_row.addSpacing(8)
        steps_row.addWidget(self.end_btn)
        steps_row.addStretch(1)
        self.steps_btn = QPushButton("Steps ◂")
        self.steps_btn.setCheckable(True)
        self.steps_btn.setChecked(True)
        self.steps_btn.setFocusPolicy(Qt.NoFocus)
        self.steps_btn.setToolTip("Show or hide the step table and the tokens on the right")
        self.steps_btn.toggled.connect(self.show_side_panel)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._speed_changed(self.speed.value())

        # ---- the source line, large
        self.line_view = QLabel()
        self.line_view.setTextFormat(Qt.RichText)
        self.line_view.setFont(mono_font(18))
        self.line_view.setObjectName("simLine")
        self.line_view.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.line_view.setWordWrap(True)        # a long line folds (between any two characters, see
                                                # _paint_line) instead of widening the window

        # ---- "What is happening"
        self.what = QLabel()
        self.what.setWordWrap(True)
        self.what.setFont(theme.ui_font(12))
        self.what.setMinimumHeight(56)
        self.what.setTextInteractionFlags(Qt.TextSelectableByMouse)
        what_box = QFrame()
        what_box.setObjectName("whatBox")
        wl = QVBoxLayout(what_box)
        wl.setContentsMargins(12, 8, 12, 8)
        wl.setSpacing(4)
        what_title = QLabel("What is happening")
        what_title.setObjectName("whatTitle")
        what_title.setFont(theme.ui_font(10, bold=True))
        wl.addWidget(what_title)
        wl.addWidget(self.what)

        # ---- middle: diagram | step table + tokens
        self.dfa = DfaView()
        self.follow_box = QCheckBox("Follow the current state")
        self.follow_box.setChecked(True)
        self.follow_box.setFocusPolicy(Qt.NoFocus)
        self.follow_box.setToolTip("Keep the current state in the middle of the view while stepping")
        fit_btn = QPushButton("Fit")
        fit_btn.setFocusPolicy(Qt.NoFocus)
        fit_btn.setToolTip("Show the whole diagram")
        fit_btn.clicked.connect(self._fit)
        zoom_btn = QPushButton("Zoom")
        zoom_btn.setFocusPolicy(Qt.NoFocus)
        zoom_btn.setToolTip("Readable zoom that follows the current state (Ctrl + mouse wheel also zooms)")
        zoom_btn.clicked.connect(self._zoom)
        legend = QLabel(f'<span style="color:{theme.ACCENT}">■</span> current state and the edge just taken &nbsp;'
                        '<span style="color:#FDBA74">■</span> visited &nbsp;'
                        f'<span style="color:{theme.ERROR}">■</span> error &nbsp;'
                        f'<span style="color:{theme.PRIMARY}">■</span> used by the program (×n times taken) &nbsp;◎ accepting')
        legend.setObjectName("sectionNote")
        legend.setWordWrap(True)
        dbar = QHBoxLayout()
        dbar.setSpacing(8)
        dbar.addWidget(_caption("Lexer DFA"))
        dbar.addStretch(1)
        dbar.addWidget(self.follow_box)
        dbar.addWidget(zoom_btn)
        dbar.addWidget(fit_btn)
        dbar.addWidget(self.steps_btn)
        diagram = QWidget()
        dl = QVBoxLayout(diagram)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(8)
        dl.addLayout(dbar)
        dl.addWidget(self.dfa, 1)
        dl.addWidget(legend)

        self.table = make_table_view(stretch_last=False)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setToolTip("Click a row to go to that step")
        self.tokens_view = QTextEdit(readOnly=True)
        self.tokens_view.setFocusPolicy(Qt.NoFocus)
        self.tokens_view.setMinimumHeight(70)
        self.tokens_view.setMaximumHeight(130)
        self.tokens_view.setFont(mono_font())
        self.side = QWidget()
        sl = QVBoxLayout(self.side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        sl.addWidget(_caption("Steps"))
        sl.addWidget(self.table, 1)
        sl.addWidget(_caption("Tokens found so far"))
        sl.addWidget(self.tokens_view)

        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(diagram)
        self.split.addWidget(self.side)
        self.split.setStretchFactor(0, 65)
        self.split.setStretchFactor(1, 35)
        self.split.setCollapsible(0, False)
        self._split_dragged = False
        self.split.splitterMoved.connect(lambda *_: setattr(self, "_split_dragged", True))

        body = QVBoxLayout()
        body.setContentsMargins(16, 8, 16, 8)
        body.setSpacing(8)
        body.addLayout(ctl)
        body.addLayout(steps_row)
        body.addWidget(self.line_view)
        body.addWidget(what_box)
        body.addWidget(self.split, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(bar)
        lay.addLayout(body, 1)

        self.keys = {Qt.Key_Right: self.next, Qt.Key_Left: self.prev, Qt.Key_Space: self.toggle_play,
                     Qt.Key_Home: self.reset, Qt.Key_End: self.end}
        self.dfa.setFocusPolicy(Qt.NoFocus)          # the page keeps the keyboard (arrows step, not scroll)
        self.dfa.zoom_to(DIAGRAM_ZOOM)

    # ------------------------------------------------------------------ input
    def set_source(self, source: str, name: str = "") -> None:
        """New program text (keeps mode and line; restarts the stepper when the text changed)."""
        if name:
            self.file_label.setText(name)
        if source == self.source:
            return
        self.pause()
        self.source = source
        self.run = dfa_sim.simulate(source)
        self.dfa.set_usage(_usage(self.run))
        n_lines = max(1, len(source.split("\n")))
        self._syncing = True
        self.line_spin.setMaximum(n_lines)
        self._syncing = False
        self.line = min(self.line, n_lines)
        self._load_steps()
        self.index = -1
        self._show()

    def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        here = self.current_step
        self.mode = mode
        self.mode_buttons.button((LINE_MODE, OVERALL_MODE).index(mode)).setChecked(True)
        if here is not None and not here.is_newline:
            self.line = here.line
        self._load_steps()
        # keep the same character when switching (the steps of a line are the same in both modes)
        self.index = -1
        if here is not None:
            for i, s in enumerate(self.steps):
                if (s.line, s.column) == (here.line, here.column):
                    self.index = i
                    break
        elif mode == OVERALL_MODE and self.line > 1:
            self.index = self._first_step_of(self.line)
        self._show()

    def show_line(self, line: int) -> None:
        """Line by line mode on `line`, reset (nothing read yet)."""
        self.pause()
        if self.mode != LINE_MODE:
            self.mode = LINE_MODE
            self.mode_buttons.button(0).setChecked(True)
        self.line = max(1, min(line, self.line_spin.maximum()))
        self._load_steps()
        self.index = -1
        self._show()

    def _line_chosen(self, line: int) -> None:
        if self._syncing or self.run is None:
            return
        self.pause()
        self.line = line
        if self.mode == LINE_MODE:
            self._load_steps()
            self.index = -1
        else:
            self.index = self._first_step_of(line)
        self._show()

    def _first_step_of(self, line: int) -> int:
        for i, s in enumerate(self.steps):
            if s.line >= line:
                return i
        return len(self.steps) - 1

    def _load_steps(self) -> None:
        if self.run is None:
            self.steps = []
        elif self.mode == LINE_MODE:
            self.steps = dfa_sim.dfa_steps_for_line(self.source, self.line)
        else:
            self.steps = self.run.steps
        with_line = self.mode == OVERALL_MODE
        rows = [dfa_sim.step_row(s, with_line) for s in self.steps]
        colors = {i: ERROR_BG if s.failed else OK_BG for i, s in enumerate(self.steps) if s.ends_lexeme}
        headers = dfa_sim.ALL_STEP_HEADERS if with_line else dfa_sim.STEP_HEADERS
        self.table.setModel(SimpleTableModel(headers, rows, row_colors=colors))
        for col, w in enumerate(([40] if with_line else []) + [40, 40, 80, 92, 100]):
            self.table.setColumnWidth(col, w)
        self.table.resizeColumnToContents(len(headers) - 1)        # Action in full (scroll sideways)
        self.table.selectionModel().currentRowChanged.connect(self._row_clicked)

    # ------------------------------------------------------------------ stepping
    @property
    def current_step(self) -> dfa_sim.DfaStep | None:
        return self.steps[self.index] if 0 <= self.index < len(self.steps) else None

    def go_to(self, index: int) -> None:
        self.index = max(-1, min(index, len(self.steps) - 1))
        self._show()

    def next(self) -> None:
        self.go_to(self.index + 1)

    def prev(self) -> None:
        self.go_to(self.index - 1)

    def reset(self) -> None:
        self.pause()
        self.go_to(-1)

    def end(self) -> None:
        self.pause()
        self.go_to(len(self.steps) - 1)

    def toggle_play(self) -> None:
        if self.timer.isActive():
            self.pause()
        else:
            if self.index >= len(self.steps) - 1:
                self.index = -1
            self.timer.start()
            self.play_btn.setText("❚❚  Pause")

    def pause(self) -> None:
        self.timer.stop()
        self.play_btn.setText("▶  Play")

    def _tick(self) -> None:
        if self.index >= len(self.steps) - 1:
            self.pause()
        else:
            self.next()

    def _speed_changed(self, v: int) -> None:
        self.timer.setInterval(int(1000 / max(1, v)))

    def _row_clicked(self, current, _previous=None) -> None:
        if not self._syncing and current.isValid() and current.row() != self.index:
            self.pause()
            self.go_to(current.row())

    def _back(self) -> None:
        self.pause()
        self.back_requested.emit()

    # ------------------------------------------------------------------ view
    def show_side_panel(self, on: bool) -> None:
        self.side.setVisible(on)
        self.steps_btn.setText("Steps ◂" if on else "Steps ▸")
        if self.steps_btn.isChecked() != on:
            self.steps_btn.setChecked(on)

    def _fit(self) -> None:
        self.follow_box.setChecked(False)
        self.dfa.fit()

    def _zoom(self) -> None:
        self.dfa.zoom_to(DIAGRAM_ZOOM)
        self.follow_box.setChecked(True)
        self._follow()

    def _follow(self) -> None:
        if self.follow_box.isChecked() and self.dfa.sim is not None:
            self.dfa.center_on_state(self.dfa.sim.current)

    def keyPressEvent(self, event) -> None:
        action = self.keys.get(event.key())
        if action is not None and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            action()
            event.accept()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        self.setFocus()                               # a click anywhere gives the keys back to the page
        super().mousePressEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.setFocus()
        QTimer.singleShot(0, self._layout_side)

    def _layout_side(self) -> None:
        """Diagram ~63%, steps ~37% (until the user drags the divider)."""
        total = self.split.width() - self.split.handleWidth()
        if not self._split_dragged and total > 400 and self.side.isVisible():
            self.split.setSizes([int(total * 0.63), total - int(total * 0.63)])
        self._follow()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible():
            QTimer.singleShot(0, self._layout_side)

    def visited_states(self) -> set[str]:
        seen = {"S0"}
        for s in self.steps[:self.index + 1]:
            if s.is_edge:
                seen.update((s.before, s.after))
        return seen

    def _show(self) -> None:
        if self.run is None:
            return
        s = self.current_step
        total = len(self.steps)
        line = s.line if s is not None else (self.line if self.mode == LINE_MODE else 1)
        if self.mode == OVERALL_MODE:
            self.progress.setText(f"Step {self.index + 1} / {total} - line {line}")
        else:
            self.progress.setText(f"Step {self.index + 1} / {total} - line {self.line}"
                                  + ("  (empty line)" if total == 0 else ""))
        self._syncing = True
        self.line_spin.setValue(line if self.mode == OVERALL_MODE else self.line)
        if s is None:
            self.table.clearSelection()
            self.table.scrollToTop()
        else:
            idx = self.table.model().index(self.index, 0)
            self.table.setCurrentIndex(idx)
            self.table.selectRow(self.index)
            self.table.scrollTo(idx, QAbstractItemView.PositionAtCenter)
        self._syncing = False

        self._paint_line(line, s)
        if s is None:
            self.what.setText("Nothing read yet: the DFA is in its start state S0. "
                              "Press Next > (or the Right arrow) to read the first character.")
            theme.set_state(self.what, "muted")
            self.dfa.set_sim(SimHighlight("S0"))
        else:
            self.what.setText(dfa_sim.explain(s))
            theme.set_state(self.what, "error" if s.failed else "")
            self.dfa.set_sim(SimHighlight(s.after, (s.before, s.after) if s.is_edge else None,
                                          self.visited_states() - {s.after}, stuck=s.kind == dfa_sim.ERROR))
        self._follow()
        if self.mode == LINE_MODE:
            toks = [x.token for x in self.steps[:self.index + 1] if x.token is not None]
        else:
            toks = self.run.tokens_until(self.index)
        self._paint_tokens(toks, newest=s.token if s is not None else None)

    def _paint_tokens(self, toks, newest) -> None:
        self.tokens_found = [token_pair(t) for t in toks]
        if not toks:
            self.tokens_view.setHtml(f'<span style="color:{theme.MUTED}">(none yet)</span>')
            return
        chips = []
        for t in toks:
            bg, fg = (theme.ACCENT_BG, "#9A3412") if t is newest else (theme.SELECTION, theme.PRIMARY)
            pair = html.escape(token_pair(t)).replace(" ", "&nbsp;")          # a chip never breaks
            chips.append(f'<span style="background:{bg}; color:{fg}">&nbsp;{pair}&nbsp;</span>')
        self.tokens_view.setHtml(" ".join(chips))
        self.tokens_view.verticalScrollBar().setValue(self.tokens_view.verticalScrollBar().maximum())

    def _paint_line(self, line: int, s: dfa_sim.DfaStep | None) -> None:
        lines = self.source.split("\n")
        text = lines[line - 1] if 1 <= line <= len(lines) else ""
        cur = s.column if s is not None and s.line == line else 0
        lex_from = s.lexeme_col if s is not None and s.lexeme and not s.ends_lexeme else 0
        parts = []
        for col, ch in enumerate(text + ("\n" if s is not None and s.is_newline else ""), start=1):
            shown = "↵" if ch == "\n" else ("→" if ch == "\t" else ch)
            cell = html.escape(shown).replace(" ", "&nbsp;")
            if col == cur:
                bg = theme.ERROR_BG if s.failed else theme.ACCENT_BG
                fg = theme.ERROR if s.failed else "#9A3412"
                cell = (f'<span style="background:{bg}; color:{fg}; font-weight:bold; '
                        f'text-decoration:underline">{cell}</span>')
            elif lex_from and lex_from <= col < cur:          # the lexeme being read
                cell = f'<span style="background:{theme.SELECTION}; color:{theme.PRIMARY}">{cell}</span>'
            elif col < cur:                                     # already read: greyed
                cell = f'<span style="color:#9CA3AF">{cell}</span>'
            parts.append(cell)
        self.line_view.setText(f'<span style="color:{theme.MUTED}">{line:>3}&nbsp;</span>'
                               + (ZWSP.join(parts) or "&nbsp;"))


ZWSP = "\u200b"      # zero-width space: lets a long line break between any two characters


def _usage(run: dfa_sim.DfaRun):
    """The replay's counts in the DfaView's form (identical to workbench.dfa_usage of the lexer)."""
    from ..workbench import DfaUsage
    return DfaUsage(dict(run.state_visits), dict(run.edge_counts), set(run.error_states))
