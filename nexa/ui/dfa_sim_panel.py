"""Step-by-step DFA simulation (Line by line / Overall) and the per-line summary.

Display only: every step, token, count and summary comes from nexa/dfa_sim.py. This module
only keeps the position of the stepper (which step is shown) and paints it.
"""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QSlider, QSpinBox, QVBoxLayout, QWidget)

from .. import dfa_sim
from . import theme
from .dfa_view import DfaView, SimHighlight
from .widgets import ERROR_BG, OK_BG, SimpleTableModel, make_table_view, mono_font

LINE_MODE, OVERALL_MODE = "Line by line", "Overall"
DEFAULT_SPEED = 6          # steps per second


class DfaSimulator(QWidget):
    char_stepped = Signal(int, int)        # line, column of the current character (0, 0: none)

    def __init__(self, dfa: DfaView, parent=None):
        super().__init__(parent)
        self.dfa = dfa
        self.source: str | None = None
        self.run: dfa_sim.DfaRun | None = None
        self.mode = LINE_MODE
        self.line = 1
        self.steps: list[dfa_sim.DfaStep] = []
        self.index = -1                     # last step executed; -1 = reset (nothing read yet)
        self._syncing = False

        # row 1: mode switch, line selector, progress
        self.mode_buttons = QButtonGroup(self)
        row1 = QHBoxLayout()
        for i, name in enumerate((LINE_MODE, OVERALL_MODE)):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip("Step through one selected line" if i == 0 else
                         "Step through the whole program, first line to last, without stopping between lines")
            self.mode_buttons.addButton(b, i)
            row1.addWidget(b)
        self.mode_buttons.idClicked.connect(lambda i: self.set_mode((LINE_MODE, OVERALL_MODE)[i]))
        row1.addSpacing(10)
        row1.addWidget(QLabel("Line"))
        self.line_spin = QSpinBox()
        self.line_spin.setMinimum(1)
        self.line_spin.setToolTip("Line by line: the line to step through (follows the editor's cursor).\n"
                                  "Overall: jump to the first step of this line.")
        self.line_spin.valueChanged.connect(self._line_chosen)
        row1.addWidget(self.line_spin)
        row1.addSpacing(10)
        self.progress = QLabel()
        self.progress.setFont(QFont(self.font().family(), 9, QFont.Bold))
        row1.addWidget(self.progress, 1)

        # row 2: |< Reset  < Prev  Next >  > Play / Pause  (speed)  >| End
        row2 = QHBoxLayout()
        self.reset_btn = QPushButton("|< Reset")
        self.prev_btn = QPushButton("< Prev")
        self.next_btn = QPushButton("Next >")
        self.play_btn = QPushButton("> Play")
        self.end_btn = QPushButton(">| End")
        for b, slot, tip in ((self.reset_btn, self.reset, "Back to the start: nothing read yet"),
                             (self.prev_btn, self.prev, "One character back"),
                             (self.next_btn, self.next, "Read the next character"),
                             (self.play_btn, self.toggle_play, "Step automatically at the chosen speed"),
                             (self.end_btn, self.end, "Jump to the last step")):
            b.clicked.connect(slot)
            b.setToolTip(tip)
        for b in (self.reset_btn, self.prev_btn, self.next_btn, self.play_btn):
            row2.addWidget(b)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 30)
        self.speed.setValue(DEFAULT_SPEED)
        self.speed.setFixedWidth(90)
        self.speed.setToolTip("Play speed (steps per second)")
        self.speed.valueChanged.connect(self._speed_changed)
        row2.addWidget(QLabel("speed"))
        row2.addWidget(self.speed)
        row2.addWidget(self.end_btn)
        row2.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._speed_changed(self.speed.value())

        # the line being read, large, with the current character highlighted
        self.line_view = QLabel()
        self.line_view.setTextFormat(Qt.RichText)
        self.line_view.setFont(mono_font(15))
        self.line_view.setObjectName("dfaLine")
        self.line_view.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.explain = QLabel()
        self.explain.setWordWrap(True)
        self.explain.setObjectName("sectionNote")

        self.table = make_table_view()
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setToolTip("Click a row to go to that step")

        self.tokens_caption = QLabel("Tokens recognized so far")
        self.tokens_caption.setObjectName("sectionNote")
        self.tokens_view = QPlainTextEdit(readOnly=True)
        self.tokens_view.setFont(mono_font())
        self.tokens_view.setMaximumHeight(46)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addLayout(row1)
        lay.addLayout(row2)
        lay.addWidget(self.line_view)
        lay.addWidget(self.explain)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.tokens_caption)
        lay.addWidget(self.tokens_view)

    # ------------------------------------------------------------------ input
    def set_source(self, source: str) -> None:
        """New program text: replay it (keeps mode and line; the stepper restarts when the text changed)."""
        if source == self.source:
            return
        self.pause()
        self.source = source
        self.run = dfa_sim.simulate(source)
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
        self._show()

    def show_line(self, line: int) -> None:
        """Line by line mode on `line` (per-line summary row clicked)."""
        self.pause()
        if self.mode != LINE_MODE:
            self.mode = LINE_MODE
            self.mode_buttons.button(0).setChecked(True)
        self.line = line
        self._load_steps()
        self.index = -1
        self._show()

    def follow_editor_line(self, line: int) -> None:
        """The editor's cursor moved: in Line by line mode the selector follows it."""
        if self.mode == LINE_MODE and line != self.line and not self.timer.isActive() and self.run is not None:
            self.line = min(line, self.line_spin.maximum())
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
        widths = ([40] if with_line else []) + [40, 40, 82, 92, 102]      # Action takes the rest
        for col, w in enumerate(widths):
            self.table.setColumnWidth(col, w)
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
            self.play_btn.setText("|| Pause")

    def pause(self) -> None:
        self.timer.stop()
        self.play_btn.setText("> Play")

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

    # ------------------------------------------------------------------ painting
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
            self.progress.setText(f"Step {self.index + 1} / {total} on line {self.line}"
                                  + ("  (empty line)" if total == 0 else ""))
        # line selector shows the current line (without triggering a jump)
        self._syncing = True
        self.line_spin.setValue(line if self.mode == OVERALL_MODE else self.line)
        if s is None:
            self.table.clearSelection()
            self.table.setCurrentIndex(self.table.model().index(-1, -1))
        else:
            idx = self.table.model().index(self.index, 0)
            self.table.setCurrentIndex(idx)
            self.table.selectRow(self.index)
            self.table.scrollTo(idx, QAbstractItemView.PositionAtCenter)
        self._syncing = False

        self._paint_line(line, s)
        if s is None:
            self.explain.setText("Reset: nothing read yet, the DFA is in S0. Press Next > to read the first character.")
            theme.set_state(self.explain, "muted")
            self.dfa.set_sim(SimHighlight("S0"))
            self.char_stepped.emit(0, 0)
        else:
            text = (f"'{s.shown}' ({s.cls}): {s.before} → {s.after}.  {s.action}"
                    + (f"  ({s.note})" if s.note else ""))
            self.explain.setText(text)
            theme.set_state(self.explain, "error" if s.failed else "muted")
            self.dfa.set_sim(SimHighlight(s.after, (s.before, s.after) if s.is_edge else None,
                                          self.visited_states() - {s.after}, stuck=s.kind == dfa_sim.ERROR))
            self.char_stepped.emit(s.line, s.column)
        if self.mode == LINE_MODE:
            toks = [x.token for x in self.steps[:self.index + 1] if x.token is not None]
        else:
            toks = self.run.tokens_until(self.index)
        self.tokens_view.setPlainText(" ".join(dfa_sim.token_text(t) for t in toks) or "(none yet)")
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
            elif lex_from and lex_from <= col < cur:
                cell = f'<span style="background:{theme.SELECTION}">{cell}</span>'
            parts.append(cell)
        self.line_view.setText(f'<span style="color:{theme.MUTED}">{line:>3} </span>' + ("".join(parts) or "&nbsp;"))


class LineSummaryView(QWidget):
    """Per-line summary of the whole program; clicking a row asks for Line by line mode on it."""
    line_picked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.run: dfa_sim.DfaRun | None = None
        self.caption = QLabel()
        self.caption.setObjectName("sectionNote")
        self.table = make_table_view()
        self.table.setWordWrap(True)
        self.table.setToolTip("Click a line to step through it in Line by line mode")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(self.caption)
        lay.addWidget(self.table, 1)
        self.table.clicked.connect(lambda idx: self.pick_row(idx.row()))

    def set_run(self, run: dfa_sim.DfaRun) -> None:
        self.run = run
        rows = [dfa_sim.summary_row(ls) for ls in run.lines]
        colors = {i: ERROR_BG for i, ls in enumerate(run.lines) if ls.errors}
        self.table.setModel(SimpleTableModel(dfa_sim.SUMMARY_HEADERS, rows, row_colors=colors))
        for col, w in enumerate((40, 270, 180)):                           # Errors takes the rest
            self.table.setColumnWidth(col, w)
        self.table.resizeRowsToContents()
        used = sum(1 for v in run.state_visits.values() if v)
        self.caption.setText(f"Whole program: {len(run.steps)} steps, {len(run.tokens) - 1} tokens, "
                             f"{len(run.errors)} lexical error(s), {used} states and {len(run.edge_counts)} "
                             f"edges used. Click a line to step through it.")

    def pick_row(self, row: int) -> None:
        if self.run is not None and 0 <= row < len(self.run.lines):
            self.line_picked.emit(self.run.lines[row].line)
