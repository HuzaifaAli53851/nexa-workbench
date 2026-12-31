"""Phase 3 page: Semantic Analysis & Intermediate Code.

Needs an ACCEPTED parse from the parser chosen in the options row; otherwise the page says why.
Tabs (short titles, full names as tooltips): AST | Symbols | Errors (n) | SDD | Annotated Tree | TAC.
Display only: the AST, the symbol table and the SEMANTIC diagnostics come from nexa/ast_builder.py
and nexa/semantic/ through workbench.run(); the SDD, the annotated parse tree and the TAC from
nexa/ir/ through workbench.annotate_program(). The last two need an error-free program; otherwise
their tab says why.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QStackedWidget, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .. import workbench as wb
from . import theme
from .ir_views import AnnotatedTreeView, Blockable, SddRulesView, TacView
from .phase_pages import PhaseHeader, coming_soon_tab, mark_tab
from .phases import COMING_SOON, phase
from .symbol_table_view import SymbolTableView
from .widgets import ERROR_BG, WARN_BG, SimpleTableModel, fit_columns, make_table_view

ERROR_HEADERS = ["Phase", "Line", "Col", "Message"]


class SemanticPanel(QWidget):
    jump_requested = Signal(int, int)
    symbol_picked = Signal(list)          # (line, col, length) spans to highlight in the editor

    line_picked = Signal(int)             # a TAC instruction was clicked: highlight its source line

    AST_TAB, SYMBOLS_TAB, ERRORS_TAB, SDD_TAB, ANNOTATED_TAB, TAC_TAB = range(6)
    FULL_NAMES = ("Abstract Syntax Tree (with the type of every expression)", "Symbol Table (with Width and Offset)",
                  "Semantic Errors (semantic and type errors, warnings)", "SDD Rules (syntax-directed definition)",
                  "Annotated Parse Tree", "Three-Address Code")

    def __init__(self, parent=None):
        super().__init__(parent)
        ph = phase(3)
        self.header = PhaseHeader(f"{ph.glyph}  {ph.name}")

        # page 0: why the phase did not run
        self.reason = QLabel()
        self.reason.setObjectName("placeholder")
        self.reason.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.reason.setWordWrap(True)
        self.reason.setFont(theme.ui_font(12))

        # page 1: the analysis
        self.ast_tree = QTreeWidget()
        self.ast_tree.setHeaderLabels(["Abstract syntax tree", "Type", "Line:Col"])
        self.ast_tree.setColumnWidth(0, 420)
        self.ast_tree.setToolTip("Click a node to jump to it in the code")
        self.ast_tree.itemClicked.connect(self._ast_jump)
        self.symbol_view = SymbolTableView()
        self.symbol_view.symbol_picked.connect(self.symbol_picked)
        self.errors_view = make_table_view()
        self.errors_view.setWordWrap(True)
        self.errors_view.setToolTip("Click an error to jump to it in the code")
        self.errors_view.clicked.connect(self._error_jump)
        self.diagnostics: list = []
        self.tabs = QTabWidget()
        self.tabs.addTab(self.ast_tree, "AST")
        self.tabs.addTab(self.symbol_view, "Symbols")
        self.tabs.addTab(self.errors_view, "Errors (0)")
        self.sdd_view = SddRulesView()
        self.annotated_view = AnnotatedTreeView()
        self.annotated_view.node_selected.connect(self._node_selected)
        self.tac_view = TacView()
        self.tac_view.line_picked.connect(self.line_picked)
        self.annotated_tab = Blockable(self.annotated_view)
        self.tac_tab = Blockable(self.tac_view)
        self.tabs.addTab(self.sdd_view, "SDD")
        self.tabs.addTab(self.annotated_tab, "Annotated Tree")
        self.tabs.addTab(self.tac_tab, "TAC")
        for i, full in enumerate(self.FULL_NAMES):       # short titles fit at 1366 x 768; the full name is the tooltip
            self.tabs.setTabToolTip(i, full)
        self.annotation = None
        self.source = ""
        for name in ph.coming_tabs:                      # not built yet: visible, greyed, not selectable
            i = self.tabs.addTab(coming_soon_tab(name, ph), f"{name} ({COMING_SOON})")
            self.tabs.setTabEnabled(i, False)
            self.tabs.setTabToolTip(i, f"{name}: {COMING_SOON}")

        self.stack = QStackedWidget()
        self.stack.addWidget(self.reason)
        self.stack.addWidget(self.tabs)
        self.stack.setMinimumWidth(200)                  # wide tables scroll; the page fits beside the code

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.header)
        lay.addWidget(self.stack, 1)
        self.show_result(None, wb.PhaseStatus("none", note="no parser chosen"))

    def tab_titles(self) -> list[str]:
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)

    # ---------------------------------------------------------------- results
    def show_result(self, result: wb.RunResult | None, status: wb.PhaseStatus, source: str = "",
                    title: str = "") -> None:
        """status: workbench.phase_status(result)[3] (the same text as the phase bar's tooltip);
        source: the editor text (the TAC tab shows each instruction's source line)."""
        self.source = source
        sem = result.semantic if result is not None else None
        if sem is None or result.ast is None:
            self.stack.setCurrentIndex(0)
            note = status.note
            hint = {"no parser chosen": "Choose a parser above: semantic analysis runs on its parse tree."}
            text = hint.get(note, note[:1].upper() + note[1:] + ".")
            if "rejected" in note:
                text += "\n\nFix the syntax error shown in phase 2 (Syntax Analysis); this page then fills in."
            elif "lexical" in note:
                text += "\n\nThe lexical errors are listed in phase 1 (Lexical Analysis)."
            self.reason.setText(text)
            self.header.set_status(note[:1].upper() + note[1:], "muted")   # "No parser chosen", "Not run: ..."
            self.ast_tree.clear()
            self.symbol_view.set_result(None)
            self.diagnostics = []
            self._show_ir(None, "", title)
            return
        self.stack.setCurrentIndex(1)
        self.header.set_status(f"{status.note}   ({result.method})",
                               "error" if sem.errors else ("warn" if sem.warnings else "ok"))
        self.ast_tree.clear()
        self._fill_ast(result.ast)
        self.symbol_view.set_result(sem)
        self.diagnostics = list(sem.diagnostics)
        rows = [[d.phase, str(d.line), str(d.column), ("Warning: " if d.is_warning else "") + d.message]
                for d in self.diagnostics]
        self.errors_view.setModel(SimpleTableModel(
            ERROR_HEADERS, rows,
            row_colors={i: WARN_BG if d.is_warning else ERROR_BG for i, d in enumerate(self.diagnostics)}))
        fit_columns(self.errors_view)
        n_err, n_warn = len(sem.errors), len(sem.warnings)
        mark_tab(self.tabs, self.ERRORS_TAB, "Errors", n_err + n_warn,
                 "error" if n_err else ("warn" if n_warn else ""))
        self._show_ir(result, source, title)
        if self.annotation is not None:
            prog = self.annotation.tac
            self.header.set_status(f"{status.note}; {prog.size} TAC instructions   ({result.method})",
                                   "warn" if sem.warnings else "ok")

    def _show_ir(self, result, source: str, title: str) -> None:
        why = wb.ir_blocker(result) if result is not None else "Not generated: the program was not analysed."
        self.annotation = wb.annotate_program(result) if why is None else None
        self.annotated_tab.block(why)
        self.tac_tab.block(why)
        self.annotated_view.set_annotation(self.annotation)
        self.tac_view.set_program(self.annotation.tac if self.annotation else None, source, title)
        self.sdd_view.highlight(None)
        for i in (self.ANNOTATED_TAB, self.TAC_TAB):
            full = self.FULL_NAMES[i]
            self.tabs.setTabToolTip(i, f"{full}\n{why}" if why else full)   # the tab itself also says why

    def _node_selected(self, node) -> None:
        """An annotated node was clicked: highlight its production in SDD Rules and its source line."""
        self.sdd_view.highlight(node.entry)
        if node.line:
            self.line_picked.emit(node.line)

    def cursor_line(self, line: int) -> None:
        """The editor cursor moved: select that line's instructions in the TAC tab."""
        if self.annotation is not None:
            self.tac_view.show_line(line)

    def _fill_ast(self, program) -> None:
        navy, muted = QColor(theme.PRIMARY), QColor(theme.MUTED)

        def add(parent, node, role: str):
            item = QTreeWidgetItem([(f"{role}: " if role else "") + node.summary(), node.etype or "",
                                    f"{node.line}:{node.col}"])
            item.setData(0, Qt.UserRole, (node.line, node.col))
            item.setForeground(0, navy)
            item.setForeground(1, QColor(theme.SUCCESS))
            item.setForeground(2, muted)
            if isinstance(parent, QTreeWidgetItem):
                parent.addChild(item)
            else:
                parent.addTopLevelItem(item)
            for r, c in node.children():
                add(item, c, r)

        add(self.ast_tree, program, "")
        self.ast_tree.expandAll()

    def _ast_jump(self, item, _col=0) -> None:
        line, col = item.data(0, Qt.UserRole)
        self.jump_requested.emit(line, col)

    def _error_jump(self, index) -> None:
        if index.isValid() and index.row() < len(self.diagnostics):
            d = self.diagnostics[index.row()]
            if d.line:
                self.jump_requested.emit(d.line, d.column or 1)
