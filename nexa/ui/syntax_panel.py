"""Phase 2 page: Syntax Analysis for the parser chosen in the options row.

Tabs: Grammar | FIRST / FOLLOW | Parsing Table | LR States (LR methods) | Stack Trace | Parse Tree |
Conflicts (n). The AST and the symbol table are on the phase 3 page (nexa/ui/semantic_panel.py).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QStackedWidget, QTabWidget,
                               QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..grammar.grammar import EPSILON
from ..grammar.nexa_grammar import GRAMMAR_VERSION
from ..parsers.lr_driver import PREFER_SHIFT_NOTE
from ..tokens import END_MARKER
from . import theme
from .lr_states_view import LRStatesView
from .phase_pages import PhaseHeader, mark_tab
from .phases import phase
from .widgets import ERROR_BG, OK_BG, WARN_BG, SimpleTableModel, fit_columns, make_table_view, mono_font

PLACEHOLDER = "-- Select a parser --"
PLACEHOLDER_HINT = ("Choose a parser above to see its analysis: the grammar, FIRST / FOLLOW, the parsing table, "
                    "the LR states, the stack trace, the parse tree and the conflicts.")
PREFER_SHIFT_LABEL = "LR(0) demo: prefer shift on conflicts"
PREFER_SHIFT_BANNER = "Not a real LR(0) parse - conflicts were resolved by preferring shift."


def _big_label(text: str = "", size: int = 13) -> QLabel:
    lab = QLabel(text)
    lab.setFont(QFont(lab.font().family(), size, QFont.Bold))
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


def _page(*widgets, stretch_last: bool = True) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    for i, x in enumerate(widgets):
        lay.addWidget(x, 1 if stretch_last and i == len(widgets) - 1 else 0)
    return w


class SyntaxPanel(QWidget):
    method_changed = Signal(str)
    options_changed = Signal()          # the LR(0) prefer-shift checkbox was toggled
    jump_requested = Signal(int, int)
    open_lab = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.header_box = PhaseHeader(f"{phase(2).glyph}  Syntax Analysis", "Open Grammar Lab ▶",
                                      "Check left recursion, non-determinism and ambiguity of the grammar")
        self.lab_button = self.header_box.button
        self.lab_button.clicked.connect(self.open_lab)
        self.status_label = self.header_box.status

        # the selector is shown in the compiler page's options row (phases 2 and 3 share it)
        self.parser_box = QComboBox()
        self.parser_box.addItem(PLACEHOLDER)
        self.parser_box.addItems(wb.PARSER_METHODS)
        self.parser_box.currentIndexChanged.connect(self._on_method)

        # LR(0) teaching demo. Visible only for LR(0), unchecked by default.
        self.prefer_shift_box = QCheckBox(PREFER_SHIFT_LABEL)
        self.prefer_shift_box.setToolTip("Resolve every shift/reduce conflict cell by shifting. This is NOT "
                                         "LR(0) parsing; it shows what goes wrong when conflicts are ignored.")
        self.prefer_shift_box.setVisible(False)
        self.prefer_shift_box.toggled.connect(lambda _on: self.options_changed.emit())
        self.prefer_shift_banner = QLabel(PREFER_SHIFT_BANNER)
        self.prefer_shift_banner.setObjectName("warningBanner")
        self.prefer_shift_banner.setWordWrap(True)
        self.prefer_shift_banner.setVisible(False)

        # page 0: nothing selected
        self.placeholder = QLabel(PLACEHOLDER_HINT)
        self.placeholder.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.placeholder.setWordWrap(True)
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setFont(theme.ui_font(12))

        # page 1: lexical errors block parsing
        self.lexerr_title = _big_label("The parser only runs on a token stream without lexical errors. "
                                       "Click an error to jump to it.", size=11)
        self.lexerr_view = make_table_view()
        self.lexerr_view.setWordWrap(True)
        self.lexerr_view.clicked.connect(
            lambda i: self._jump(self.lexerr_view.model().rows[i.row()]))
        lexerr_page = _page(self.lexerr_title, self.lexerr_view)

        # page 2: the analysis
        self.detail_label = _big_label(size=10)
        self.detail_label.setFont(theme.ui_font(10))
        self.tabs = QTabWidget()
        self._build_tab_widgets()
        analysis_page = _page(self.detail_label, self.tabs)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(lexerr_page)
        self.stack.addWidget(analysis_page)
        # a stack's minimum is the largest of its pages: wide tables must not push the editor aside
        # (they scroll instead), so the page fits beside the code at 1366 x 768
        self.stack.setMinimumWidth(200)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.header_box)
        lay.addWidget(self.prefer_shift_box)
        lay.addWidget(self.prefer_shift_banner)
        lay.addWidget(self.stack, 1)
        self._models: dict[str, tuple] = {}

    def _build_tab_widgets(self) -> None:
        g = wb.grammar()
        self.grammar_text = QTextEdit(readOnly=True)
        self.grammar_text.setFont(mono_font())
        lines = [f"Nexa grammar v{GRAMMAR_VERSION}: {len(g.productions)} productions, "
                 f"{len(g.nonterminals)} non-terminals, {len(g.terminals)} terminals", ""]
        lines += [f"{p.index:>4}  {p}" for p in g.productions]
        self.grammar_text.setPlainText("\n".join(lines))

        self.firstfollow_view = make_table_view()
        rows = []
        for n in g.nonterminals:
            first = sorted(g.first[n], key=lambda s: (s == EPSILON, s))
            rows.append([n, "yes" if n in g.nullable else "no",
                         "{ " + ", ".join(first) + " }", "{ " + ", ".join(sorted(g.follow[n])) + " }"])
        self.firstfollow_view.setModel(SimpleTableModel(["Non-terminal", "Nullable", "FIRST", "FOLLOW"], rows))
        fit_columns(self.firstfollow_view)

        self.table_caption = QLabel()
        self.table_caption.setWordWrap(True)
        self.table_view = make_table_view(stretch_last=False, row_numbers=True)
        self.table_page = _page(self.table_caption, self.table_view)

        self.states_view = LRStatesView()

        self.trace_view = make_table_view()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Parse tree", "Line:Col"])
        self.tree.setColumnWidth(0, 480)

        self.conflict_caption = _big_label(size=11)
        self.conflict_view = make_table_view()
        self.conflict_view.setWordWrap(True)
        self.conflict_page = _page(self.conflict_caption, self.conflict_view)
        self.conflict_count = 0

    # ---------------------------------------------------------------- method
    @property
    def method(self) -> str | None:
        text = self.parser_box.currentText()
        return None if text == PLACEHOLDER else text

    @property
    def prefer_shift(self) -> bool:
        """True only when LR(0) is selected and the demo checkbox is ticked."""
        return self.method == wb.PREFER_SHIFT_METHOD and self.prefer_shift_box.isChecked()

    def tab_titles(self) -> list[str]:
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def _on_method(self, _index: int) -> None:
        method = self.method
        self.tabs.clear()
        self.prefer_shift_box.setVisible(method == wb.PREFER_SHIFT_METHOD)
        self._update_banner()
        if method is not None:
            self._setup_tabs(method)
        self.method_changed.emit(method or "")

    def _setup_tabs(self, method: str) -> None:
        """Grammar | FIRST/FOLLOW | LL(1) Table or ACTION/GOTO | LR States (LR only) | Trace | Parse Tree |
        Conflicts (n). Short titles so the seven LR tabs fit at 1366 x 768; the full name is the tooltip."""
        if method == "LL(1)":
            table = ("LL(1) Table", "LL(1) Parsing Table M[A, a]")
        else:
            table = ("ACTION/GOTO", f"{method} ACTION / GOTO Table")
        pages = [(self.grammar_text, "Grammar", f"Grammar v{GRAMMAR_VERSION} (productions)"),
                 (self.firstfollow_view, "FIRST/FOLLOW", "Nullable, FIRST and FOLLOW sets"),
                 (self.table_page, *table)]
        if method != "LL(1)":
            pages.append((self.states_view, "LR States", f"{method} item sets (states) and transitions"))
            self.states_view.set_method(method)
        pages += [(self.trace_view, "Trace", f"Stack Trace ({method} driver, step by step)"),
                  (self.tree, "Parse Tree", "Parse Tree"),
                  (self.conflict_page, "Conflicts", f"Conflicts of the {method} table")]
        self._fill_table(method)
        self._fill_conflicts(method)
        for w, title, tip in pages:
            i = self.tabs.addTab(w, title)
            self.tabs.setTabToolTip(i, tip)
        i = self.tabs.indexOf(self.conflict_page)
        mark_tab(self.tabs, i, "Conflicts", self.conflict_count, "error" if self.conflict_count else "")

    def _update_banner(self) -> None:
        self.prefer_shift_banner.setVisible(self.prefer_shift)

    def _fill_table(self, method: str) -> None:
        if method not in self._models:
            self._models[method] = self._build_table_model(method)
        caption, model = self._models[method]
        self.table_caption.setText(caption)
        self.table_view.setModel(model)
        fit_columns(self.table_view)

    @staticmethod
    def _build_table_model(method: str):
        g = wb.grammar()
        if method == "LL(1)":
            t = wb.ll1_table()
            cols = t.columns
            rows, colors = [], {}
            for r, n in enumerate(g.nonterminals):
                row = []
                for c, term in enumerate(cols):
                    ps = t.cells.get((n, term), [])
                    row.append(" | ".join(("→ " + (" ".join(p.rhs) or EPSILON)) for p in ps))
                    if len(ps) > 1:
                        colors[(r, c)] = ERROR_BG
                rows.append(row)
            caption = (f"LL(1) predictive table M[NonTerminal, Terminal]: {len(t.conflicts)} conflict "
                       f"cell(s). Conflicting cells are shown in red.")
            return caption, SimpleTableModel(cols, rows, row_headers=g.nonterminals, cell_colors=colors)
        t = wb.lr_tables()[method]
        terms = list(g.terminals) + [END_MARKER]
        nts = g.nonterminals
        rows, colors = [], {}
        for s in range(len(t.states)):
            row = []
            for c, term in enumerate(terms):
                acts = t.action.get((s, term), [])
                row.append(" / ".join(str(a) for a in acts))
                if len(acts) > 1:
                    colors[(s, c)] = ERROR_BG
            row += [str(t.goto[(s, n)]) if (s, n) in t.goto else "" for n in nts]
            rows.append(row)
        caption = (f"{method} ACTION / GOTO table: {len(t.states)} states, {len(t.conflicts)} conflict "
                   f"cell(s) in red. UPPERCASE columns = ACTION, CamelCase columns = GOTO. sN = shift to "
                   f"state N, rN = reduce by production N (Grammar tab numbering +1, because production 0 "
                   f"is Program' -> Program), acc = accept.")
        return caption, SimpleTableModel(terms + nts, rows,
                                         row_headers=[f"I{s}" for s in range(len(t.states))],
                                         cell_colors=colors)

    def _fill_conflicts(self, method: str) -> None:
        if method == "LL(1)":
            conflicts = wb.ll1_table().conflicts
            headers = ["Cell", "Competing productions"]
            rows = [[f"M[{c.nonterminal}, {c.lookahead}]", "  vs  ".join(str(p) for p in c.productions)]
                    for c in conflicts]
        else:
            conflicts = wb.lr_tables()[method].conflicts
            headers = ["Kind", "State", "Lookahead", "Actions", "Reduce productions"]
            rows = [[c.kind, f"I{c.state}", c.terminal, ", ".join(str(a) for a in c.actions),
                     "; ".join(str(p) for p in c.productions)] for c in conflicts]
        self.conflict_count = len(conflicts)
        if conflicts:
            self.conflict_caption.setText(
                f"{method}: {len(conflicts)} conflict(s). They are listed, not resolved: "
                f"this method cannot parse the grammar deterministically.")
            theme.set_state(self.conflict_caption, "error")
        else:
            self.conflict_caption.setText(f"{method}: no conflicts. The grammar is {method}.")
            theme.set_state(self.conflict_caption, "ok")
        key = f"conflicts:{method}"
        if key not in self._models:   # built once per method; fit_columns caches its widths on it
            self._models[key] = SimpleTableModel(headers, rows, row_colors={i: ERROR_BG for i in range(len(rows))})
        self.conflict_view.setModel(self._models[key])
        fit_columns(self.conflict_view)

    # ---------------------------------------------------------------- results
    def show_result(self, result: wb.RunResult | None) -> None:
        """result is None when no parser is selected."""
        self._update_banner()
        if result is None or self.method is None:
            self.stack.setCurrentIndex(0)
            self.header_box.set_status("No parser chosen", "muted")
            return
        if not result.lex.ok:
            rows = [[d.phase, str(d.line), str(d.column), d.message] for d in result.lex.errors]
            self.header_box.set_status(f"Not run: fix the {len(rows)} lexical error(s) first (phase 1)", "error")
            self.lexerr_view.setModel(SimpleTableModel(
                ["Phase", "Line", "Col", "Message"], rows,
                row_colors={i: ERROR_BG for i in range(len(rows))}))
            fit_columns(self.lexerr_view)
            self.stack.setCurrentIndex(1)
            return
        self.stack.setCurrentIndex(2)
        method = result.method
        self.tree.clear()
        parse = result.parse
        demo = " - prefer-shift demo" if result.prefer_shift else ""
        if result.accepted:
            self.header_box.set_status(f"ACCEPTED   ({method}{demo})", "warn" if demo else "ok")
            self.detail_label.setText(f"{len(result.lex.tokens)} tokens, {len(parse.steps)} parser steps, "
                                      f"{parse.tree.count()} parse tree nodes. "
                                      + ("Semantic analysis: phase 3." if not demo else
                                         "The prefer-shift demo is not a real parse: phase 3 does not run."))
        else:
            e = parse.error
            self.header_box.set_status(f"REJECTED   ({method}{demo})", "error")
            self.detail_label.setText(str(e))   # e.g. "SYNTAX ERROR at line 3, column 1: ..."
        rows = [[str(s.step), s.stack if len(s.stack) <= 60 else "… " + s.stack[-58:], s.input, s.action]
                for s in parse.steps]
        colors = {i: WARN_BG for i, s in enumerate(parse.steps) if PREFER_SHIFT_NOTE in s.action}
        colors[len(rows) - 1] = OK_BG if parse.accepted else ERROR_BG
        stack_title = "Stack (top at right)" if method == "LL(1)" else "Stack: states and symbols (top at right)"
        self.trace_view.setModel(SimpleTableModel(
            ["Step", stack_title, "Remaining input", "Action"], rows, row_colors=colors))
        for col, width in enumerate((48, 360, 280)):
            self.trace_view.setColumnWidth(col, width)
        if parse.tree is not None:
            self._fill_tree(parse.tree, partial=not parse.accepted)

    def _fill_tree(self, root, partial: bool) -> None:
        def add(parent_item, node):
            pos = f"{node.token.line}:{node.token.column}" if node.token else ""
            item = QTreeWidgetItem([node.label, pos])
            if node.token is not None:
                item.setForeground(0, QColor(theme.PRIMARY))
            elif node.is_epsilon:
                item.setForeground(0, QColor(theme.MUTED))
            parent_item.addChild(item)
            for c in node.children:
                add(item, c)
        top = QTreeWidgetItem([root.label + ("   (partial: parsing stopped at the error)" if partial else ""), ""])
        self.tree.addTopLevelItem(top)
        for c in root.children:
            add(top, c)
        self.tree.expandAll()

    def _jump(self, row) -> None:
        if row[1]:
            self.jump_requested.emit(int(row[1]), int(row[2] or 1))
