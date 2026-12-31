"""Nexa Compiler Workbench: PySide6 main window (spec sections 16 and 19).

Pages (a QStackedWidget): Dashboard -> Language Guide, Compiler or Grammar Lab; every page
but the dashboard has a Home button.

Compiler page flow (as the instructor asked):
  1. pick a sample program (editable) or write your own code       -> left column
  2. tokens, lexical errors and the DFA update live while typing   -> middle column
  3. pick a parser                                                 -> right column
  4. everything about that parser is shown                         -> right column

The window holds NO compiler logic; it calls nexa.workbench and displays the results.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..grammar.nexa_grammar import GRAMMAR_VERSION
from ..lexer import tokenize
from .dashboard import DashboardPage
from .grammar_lab_page import GrammarLabPage
from .guide_page import GuidePage
from .dfa_sim_page import DfaSimulatorPage
from .lexical_panel import LexicalPanel
from . import theme
from .nav import PhaseBar, Sidebar
from .phase_pages import ComingSoonPage
from .semantic_panel import SemanticPanel
from .phases import PHASES
from .syntax_panel import SyntaxPanel
from .widgets import CodeEditor, ElidedLabel

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"
DEBOUNCE_MS = 300
OWN_CODE = "(your own code)"
EDITOR_MIN_WIDTH = 300
EDITOR_DEFAULT_WIDTH = 420

DEFAULT_SOURCE = """// Write your own Nexa program, or pick a sample program above.
// Tokens, lexical errors and the DFA update while you type.
BEGIN
NUM marks := 85/
NUM bonus := 5/
NUM total := marks ADD bonus/
CHECK (total GE 90 ALL marks GT 0)
{
    SHOW("High score")/
}
OTHERWISE
{
    SHOW("Keep improving")/
}
FINISH
"""


def build_main_window() -> "MainWindow":
    """The window with every page ready (used behind the splash screen, so the first
    visit to the language guide is instant)."""
    window = MainWindow()
    window.guide.ensure_built()
    return window


def example_files() -> list[Path]:
    return sorted(EXAMPLES_DIR.glob("*.nx")) + sorted((EXAMPLES_DIR / "invalid").glob("*.nx"))


class PageStack(QStackedWidget):
    """A QStackedWidget sizes itself for its largest page; here only the page on screen counts,
    so a wide Grammar Lab table cannot keep the compiler page from fitting a 1366 x 768 screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.currentChanged.connect(lambda _i: self.updateGeometry())

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.minimumSizeHint().expandedTo(page.minimumSize()) if page is not None else QSize(0, 0)

    def sizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.sizeHint() if page is not None else super().sizeHint()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_file: Path | None = None
        self.last_result: wb.RunResult | None = None
        self.resize(1600, 900)
        self._build_compiler_page()
        self.dashboard = DashboardPage()
        self.guide = GuidePage()
        self.lab = GrammarLabPage()
        self.pages = PageStack()
        self.simulator = DfaSimulatorPage()
        self.simulator.back_requested.connect(self.show_compiler)
        for page in (self.dashboard, self.guide, self.compiler_page, self.lab, self.simulator):
            self.pages.addWidget(page)
        # the sidebar is on every page (the splash screen is a separate window)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.navigate)
        self.pages.currentChanged.connect(lambda _i: self._sync_sidebar())
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.sidebar)
        cl.addWidget(self.pages, 1)
        self.setCentralWidget(central)
        self._sync_sidebar()
        self.dashboard.open_guide.connect(self.show_guide)
        self.dashboard.open_compiler.connect(lambda: self.show_phase(1))
        self.dashboard.open_lab.connect(self.show_lab)
        self.lab.home_requested.connect(self.show_dashboard)
        self.guide.home_requested.connect(self.show_dashboard)
        self.guide.try_code.connect(self.try_code)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(DEBOUNCE_MS)
        self._debounce.timeout.connect(self.refresh)
        self.editor.textChanged.connect(self._debounce.start)

        self.parser_row.setVisible(False)          # phase 1 first: the parser selector is for phases 2-3
        self.phase_bar.set_current(1)
        self.editor.setPlainText(DEFAULT_SOURCE)
        self._update_title()
        self.refresh()

    # ------------------------------------------------------------------- pages
    @property
    def current_page(self) -> str:
        return {self.dashboard: "dashboard", self.guide: "guide",
                self.compiler_page: "compiler", self.lab: "lab",
                self.simulator: "simulator"}[self.pages.currentWidget()]

    def navigate(self, key: str) -> None:
        """A sidebar entry: dashboard | guide | phase1..phase6 | lab | simulator."""
        if key == "dashboard":
            self.show_dashboard()
        elif key == "guide":
            self.show_guide()
        elif key == "lab":
            self.show_lab()
        elif key == "simulator":
            self.open_simulator(0)
        elif key.startswith("phase"):
            self.show_phase(int(key[5:]))
        self._sync_sidebar()

    def show_phase(self, number: int) -> None:
        """The compiler page with phase `number` beside the shared editor."""
        self.current_phase = number
        self.phase_stack.setCurrentWidget(self.phase_pages[number])
        self.phase_bar.set_current(number)
        self.parser_row.setVisible(number in (2, 3))
        if self.pages.currentWidget() is not self.compiler_page:
            self.pages.setCurrentWidget(self.compiler_page)
        self._sync_sidebar()

    @property
    def page_key(self) -> str:
        """The sidebar key of the page on screen."""
        page = self.current_page
        return f"phase{self.current_phase}" if page == "compiler" else page

    def _sync_sidebar(self) -> None:
        self.sidebar.set_current(self.page_key)

    def show_dashboard(self) -> None:
        self.pages.setCurrentWidget(self.dashboard)

    def show_guide(self) -> None:
        self.pages.setCurrentWidget(self.guide)

    def show_compiler(self) -> None:
        """The compiler page on the phase shown last (phase 1 at first)."""
        self.show_phase(self.current_phase)
        self.editor.setFocus()

    def open_simulator(self, line: int = 0) -> None:
        """The DFA Simulator page on the editor's code, Line by line on `line`
        (0: the line the editor's cursor is on)."""
        self.simulator.set_source(self.editor.toPlainText(), self.file_label.full_text)
        self.simulator.show_line(line or self.editor.textCursor().blockNumber() + 1)
        self.pages.setCurrentWidget(self.simulator)
        self.simulator.setFocus()

    def show_lab(self) -> None:
        self.pages.setCurrentWidget(self.lab)

    def try_code(self, code: str) -> None:
        """'Try it' in the guide: open the compiler with this example as unsaved code."""
        if not self._confirm_discard():
            return
        self.editor.setPlainText(code)
        self.editor.document().setModified(False)
        self.current_file = None
        self.example_box.setCurrentIndex(0)
        self._update_title()
        self.refresh()
        self.show_compiler()

    # ------------------------------------------------------------------ layout
    def _build_compiler_page(self) -> None:
        """Phase bar, one options row, then [shared editor | the page of the current phase]."""
        self._build_body()
        self.phase_bar = PhaseBar()
        self.phase_bar.phase_clicked.connect(self.show_phase)
        self._build_toolbar()
        self.compiler_page = QWidget()
        lay = QVBoxLayout(self.compiler_page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.phase_bar)
        lay.addWidget(self.compiler_bar)
        lay.addWidget(self.splitter, 1)

    def _build_toolbar(self) -> None:
        """Example, Open, Save, the parser (phases 2 and 3 share it) and Hide / Show code."""
        bar = QWidget()
        bar.setObjectName("optionsBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(12, 6, 12, 6)
        tb.setSpacing(8)
        self.compiler_bar = bar
        sample_label = QLabel("Example:")
        sample_label.setToolTip("Load one of the sample programs (examples/*.nx)")
        tb.addWidget(sample_label)
        self.example_box = QComboBox()
        self.example_box.setMinimumWidth(200)
        # long example names must not widen the toolbar (and so the window): the list itself is wider
        self.example_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.example_box.setMinimumContentsLength(14)
        self.example_box.view().setMinimumWidth(300)
        self.example_box.addItem(OWN_CODE, None)
        for p in example_files():
            label = p.name if p.parent == EXAMPLES_DIR else f"invalid/{p.name}"
            self.example_box.addItem(label, str(p))
        self.example_box.activated.connect(self._example_chosen)
        tb.addWidget(self.example_box)
        for text, shortcut, slot in [("Open…", QKeySequence.Open, self.open_file),
                                     ("Save", QKeySequence.Save, self.save_file)]:
            act = QAction(text, self)
            act.setShortcut(shortcut)
            act.triggered.connect(slot)
            self.addAction(act)                  # shortcut works on every page
            btn = QPushButton(text)
            btn.setToolTip(f"{text.rstrip('…')} ({act.shortcut().toString()})")
            btn.clicked.connect(act.trigger)
            tb.addWidget(btn)
        # the selector is the syntax panel's, placed here: phases 2 and 3 share one parser
        self.parser_row = QWidget()
        pr = QHBoxLayout(self.parser_row)
        pr.setContentsMargins(16, 0, 0, 0)
        pr.setSpacing(8)
        parser_label = QLabel("Parser:")
        parser_label.setFont(theme.ui_font(10, bold=True))
        pr.addWidget(parser_label)
        self.syntax.parser_box.setMinimumWidth(180)
        self.syntax.parser_box.setToolTip("The parser used by Syntax Analysis and by Semantic Analysis")
        pr.addWidget(self.syntax.parser_box)
        tb.addWidget(self.parser_row)
        tb.addStretch(1)
        self.code_action = QAction("Hide code", self)
        self.code_action.setShortcut(QKeySequence("Ctrl+E"))
        self.code_action.triggered.connect(lambda: self.set_code_visible(not self.code_visible))
        self.addAction(self.code_action)
        self.code_button = QPushButton("Hide code")
        self.code_button.setToolTip("Hide or show the source code panel (Ctrl+E)")
        self.code_button.clicked.connect(self.code_action.trigger)
        tb.addWidget(self.code_button)

    def _build_body(self) -> None:
        self.editor = CodeEditor()            # the ONE editor: every phase page shows this widget
        self.file_label = ElidedLabel()
        self.code_panel = left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 8, 4, 8)
        title = QLabel("Source code")
        title.setFont(theme.ui_font(12, bold=True))
        lv.addWidget(title)
        lv.addWidget(self.file_label)
        lv.addWidget(self.editor, 1)
        left.setMinimumWidth(EDITOR_MIN_WIDTH)

        self.lexical = LexicalPanel()
        self.lexical.jump_requested.connect(self.go_to_source)
        self.lexical.open_simulator.connect(self.open_simulator)
        self.syntax = SyntaxPanel()
        self.syntax.jump_requested.connect(self.go_to_source)
        self.syntax.method_changed.connect(self._method_changed)
        self.syntax.options_changed.connect(self.refresh)
        self.syntax.open_lab.connect(self.show_lab)
        self.semantic = SemanticPanel()
        self.semantic.jump_requested.connect(self.go_to_source)
        self.semantic.symbol_picked.connect(self._symbol_picked)
        self.semantic.line_picked.connect(self.go_to_source)
        self.editor.cursorPositionChanged.connect(
            lambda: self.semantic.cursor_line(self.editor.textCursor().blockNumber() + 1))
        self.phase_pages: dict[int, QWidget] = {1: self.lexical, 2: self.syntax, 3: self.semantic}
        for ph in PHASES[3:]:
            self.phase_pages[ph.number] = ComingSoonPage(ph)
        self.phase_stack = PageStack()
        for n in sorted(self.phase_pages):
            self.phase_stack.addWidget(self.phase_pages[n])
        self.current_phase = 1

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(left)
        self.splitter.addWidget(self.phase_stack)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([EDITOR_DEFAULT_WIDTH, 900])
        self.code_visible = True
        self._code_width = EDITOR_DEFAULT_WIDTH

    # ------------------------------------------------------------- code panel
    def set_code_visible(self, on: bool) -> None:
        """Hide code / Show code (Ctrl+E): the editor keeps its text and its width."""
        if on == self.code_visible:
            return
        if not on:
            self._code_width = self.splitter.sizes()[0]
        self.code_visible = on
        self.code_panel.setVisible(on)
        if on:
            self._restore_code_width()
            QTimer.singleShot(0, self._restore_code_width)     # again once the splitter has shown it
        text = "Hide code" if on else "Show code"
        self.code_button.setText(text)
        self.code_action.setText(text)

    def _restore_code_width(self) -> None:
        if self.code_visible:
            total = sum(self.splitter.sizes())
            self.splitter.setSizes([self._code_width, max(200, total - self._code_width)])

    def go_to_source(self, line: int, col: int = 1) -> None:
        """Every error and node click lands here: show the code if hidden, then jump to it."""
        self.set_code_visible(True)
        self.editor.go_to(line, col)

    # ------------------------------------------------------------- analysis
    def refresh(self) -> None:
        """Re-run the lexer (and the selected parser) on the editor text."""
        self._debounce.stop()
        source = self.editor.toPlainText()
        method = self.syntax.method
        if method is None:
            result = wb.RunResult("", tokenize(source))
        else:
            result = wb.run(source, method, prefer_shift=self.syntax.prefer_shift)
        self.last_result = result
        self.phase_status = wb.phase_status(result)
        semantic = result.semantic.diagnostics if result.semantic else []
        self.lexical.update_lex(result.lex)
        self.lexical.set_source(source)
        self.syntax.show_result(result if method else None)
        self.semantic.show_result(result if method else None, self.phase_status[3], source,
                                  self.file_label.full_text)
        lines = [d.line for d in result.lex.errors if d.line]
        if result.parse is not None and result.parse.error is not None:
            lines.append(result.parse.error.line)
        lines += [d.line for d in semantic if not d.is_warning and d.line]
        self.editor.highlight_spans([])
        self.editor.highlight_lines(lines, [d.line for d in semantic if d.is_warning and d.line])
        self.sidebar.set_phase_badges(self.phase_status)
        self.phase_bar.set_status(self.phase_status)

    def _symbol_picked(self, spans: list) -> None:
        """Symbol Table row clicked: mark its declaration and every use, and show the declaration."""
        self.editor.highlight_spans(spans)
        if spans:
            line, col, _ = spans[0]
            self.go_to_source(line, col)

    def _method_changed(self, _method: str) -> None:
        QApplication.setOverrideCursor(Qt.WaitCursor)   # first LR selection builds the tables
        try:
            self.refresh()
        finally:
            QApplication.restoreOverrideCursor()

    # ------------------------------------------------------------------ files
    def _example_chosen(self, idx: int) -> None:
        path = self.example_box.itemData(idx)
        if path and self._confirm_discard():
            self.load_file(Path(path))

    def _confirm_discard(self) -> bool:
        if not self.editor.document().isModified():
            return True
        answer = QMessageBox.question(self, "Discard changes?",
                                      "Your edits in the editor are not saved. Replace them?")
        return answer == QMessageBox.Yes

    def load_file(self, path: Path) -> None:
        path = Path(path).resolve()
        self.editor.setPlainText(path.read_text(encoding="utf-8"))
        self.editor.document().setModified(False)
        self.current_file = path
        idx = self.example_box.findData(str(path))
        self.example_box.setCurrentIndex(idx if idx >= 0 else 0)
        self._update_title()
        self.refresh()   # no need to wait for the debounce

    def _update_title(self) -> None:
        name = self.current_file.name if self.current_file else "unsaved program"
        self.file_label.setText(f"File: {self.current_file or name}")
        self.setWindowTitle(f"Nexa Compiler Workbench (grammar v{GRAMMAR_VERSION}): {name}")

    def open_file(self) -> None:
        if not self._confirm_discard():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Open Nexa program", str(EXAMPLES_DIR),
                                              "Nexa programs (*.nx);;All files (*)")
        if name:
            self.load_file(Path(name))
            self.show_compiler()

    def save_file(self) -> None:
        is_sample = self.current_file is not None and EXAMPLES_DIR in self.current_file.resolve().parents
        if self.current_file is None or is_sample:   # never overwrite the sample programs
            name, _ = QFileDialog.getSaveFileName(self, "Save Nexa program", "program.nx",
                                                  "Nexa programs (*.nx)")
            if not name:
                return
            self.current_file = Path(name)
        try:
            self.current_file.write_text(self.editor.toPlainText(), encoding="utf-8")
            self.editor.document().setModified(False)
            self._update_title()
        except OSError as e:
            QMessageBox.warning(self, "Save failed", str(e))
