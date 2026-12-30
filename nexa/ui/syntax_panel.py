"""Right column: Syntax Analysis for the parser the user selects."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QBoxLayout, QCheckBox, QComboBox, QHBoxLayout, QLabel, QStackedWidget, QTabWidget,
                               QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..grammar.grammar import EPSILON
from ..grammar.nexa_grammar import GRAMMAR_VERSION
from ..parsers.lr_driver import PREFER_SHIFT_NOTE
from ..tokens import END_MARKER
from . import theme
from .lr_states_view import LRStatesView
from .symbol_table_view import SymbolTableView
from .widgets import ERROR_BG, OK_BG, WARN_BG, SimpleTableModel, fit_columns, make_table_view, mono_font

PLACEHOLDER = "-- Select a parser --"
PLACEHOLDER_HINT = ("Select a parser to see its analysis: the parsing table, the stack trace, the parse tree, "
                    "the AST and the symbol table.")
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
    symbol_picked = Signal(list)             # (line, col, length) spans to highlight in the editor

    def __init__(self, parent=None):
        super().__init__(parent)
        title = QLabel("Syntax Analysis")
        tf = title.font()
        tf.setPointSize(tf.pointSize() + 3)
        tf.setBold(True)
        title.setFont(tf)
        title.setWordWrap(True)          # the compact (260 px) column wraps it instead of growing

        self.parser_box = QComboBox()
        self.parser_box.addItem(PLACEHOLDER)
        self.parser_box.addItems(wb.PARSER_METHODS)
        self.parser_box.currentIndexChanged.connect(self._on_method)
        # one row when the panel is wide; title above the selector while it is a narrow column
        self.header = QBoxLayout(QBoxLayout.LeftToRight)
        self.header.addWidget(title)
        self.header.addStretch(1)
        pick = QHBoxLayout()
        pick.addWidget(QLabel("Parser:"))
        pick.addWidget(self.parser_box, 1)
        self.header.addLayout(pick)
        bar = self.header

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
        self.placeholder.setFont(theme.ui_font(11))

        # page 1: lexical errors block parsing
        self.lexerr_title = _big_label("Fix the lexical errors first")
        theme.set_state(self.lexerr_title, "error")
        self.lexerr_view = make_table_view()
        self.lexerr_view.setWordWrap(True)
        self.lexerr_view.doubleClicked.connect(
            lambda i: self._jump(self.lexerr_view.model().rows[i.row()]))
        lexerr_page = _page(self.lexerr_title,
                            QLabel("The parser only runs on a token stream without lexical errors."),
                            self.lexerr_view)

        # page 2: the analysis
        self.status_label = _big_label(size=16)
        self.detail_label = _big_label(size=10)
        self.tabs = QTabWidget()
        self._build_tab_widgets()
        analysis_page = _page(self.status_label, self.detail_label, self.tabs)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(lexerr_page)
        self.stack.addWidget(analysis_page)
        # a stack's minimum is the largest of its pages; the narrow no-parser column must not inherit
        # the analysis tabs' minimum (tables scroll instead)
        self.stack.setMinimumWidth(200)
        self.setMinimumWidth(220)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addLayout(bar)
        lay.addWidget(self.prefer_shift_box)
        lay.addWidget(self.prefer_shift_banner)
        lay.addWidget(self.stack, 1)
        self._models: dict[str, tuple] = {}
        self._set_compact_header()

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

        # AST: only shown after an ACCEPTED parse (see _set_result_tabs)
        self.ast_tree = QTreeWidget()
        self.ast_tree.setHeaderLabels(["Abstract syntax tree", "Line:Col"])
        self.ast_tree.setColumnWidth(0, 420)
        self.ast_tree.setToolTip("Double-click a node to jump to it in the editor")
        self.ast_tree.itemDoubleClicked.connect(self._ast_jump)
        self.symbol_view = SymbolTableView()
        self.symbol_view.symbol_picked.connect(self.symbol_picked)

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

    @property
    def compact(self) -> bool:
        """No parser selected: the panel is a narrow column (selector + hint)."""
        return self.method is None

    def _set_compact_header(self) -> None:
        self.header.setDirection(QBoxLayout.TopToBottom if self.compact else QBoxLayout.LeftToRight)

    def tab_titles(self) -> list[str]:
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def _on_method(self, _index: int) -> None:
        method = self.method
        self._set_compact_header()
        self.tabs.clear()
        self.prefer_shift_box.setVisible(method == wb.PREFER_SHIFT_METHOD)
        self._update_banner()
        if method is not None:
            self._setup_tabs(method)
        self.method_changed.emit(method or "")

    def _setup_tabs(self, method: str) -> None:
        if method == "LL(1)":
            pages = [(self.grammar_text, "Grammar"), (self.firstfollow_view, "FIRST / FOLLOW"),
                     (self.table_page, "LL(1) Parsing Table"), (self.trace_view, "Stack Trace"),
                     (self.tree, "Parse Tree"), (self.conflict_page, "Conflicts")]
        else:
            pages = [(self.grammar_text, "Grammar")]
            if method == "SLR(1)":
                pages.append((self.firstfollow_view, "FIRST / FOLLOW"))
            pages += [(self.states_view, "LR States"), (self.table_page, "ACTION / GOTO Table"),
                      (self.trace_view, "Stack Trace"), (self.tree, "Parse Tree"),
                      (self.conflict_page, "Conflicts")]
            self.states_view.set_method(method)
        self._fill_table(method)
        self._fill_conflicts(method)
        for w, title in pages:
            if w is self.conflict_page:
                title = f"Conflicts ({self.conflict_count})"
            self.tabs.addTab(w, title)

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
            return
        if not result.lex.ok:
            rows = [[d.phase, str(d.line), str(d.column), d.message] for d in result.lex.errors]
            self.lexerr_title.setText(f"Fix the lexical errors first  ({len(rows)})")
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
            sem = result.semantic
            if sem is None:                       # prefer-shift demo: not a real parse, not analysed
                self.status_label.setText(f"ACCEPTED   ({method}{demo})")
                theme.set_state(self.status_label, "ok")
            else:
                self.status_label.setText(f"{wb.semantic_status(result)}   ({method})")
                theme.set_state(self.status_label, "error" if sem.errors else ("warn" if sem.warnings else "ok"))
            details = (f"{len(result.lex.tokens)} tokens, {len(parse.steps)} parser steps, "
                       f"{parse.tree.count()} parse tree nodes")
            if sem is not None:
                details += (f", {len(sem.table.symbols())} symbols in {len(sem.table.scopes)} scopes"
                            f" - see the error list for the {len(sem.diagnostics)} SEMANTIC diagnostic(s)"
                            if sem.diagnostics else f", {len(sem.table.symbols())} symbols in "
                                                    f"{len(sem.table.scopes)} scopes")
            self.detail_label.setText(details + ".")
        else:
            e = parse.error
            self.status_label.setText(f"REJECTED   ({method}{demo})")
            theme.set_state(self.status_label, "error")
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
        self._set_result_tabs(result)

    # tabs that exist only after an ACCEPTED parse, inserted after "Parse Tree"
    def _result_tabs(self) -> list[tuple[QWidget, str]]:
        return [(self.ast_tree, "AST"), (self.symbol_view, "Symbol Table")]

    def _set_result_tabs(self, result: wb.RunResult) -> None:
        show = result.ast is not None
        for w, title in self._result_tabs():
            i = self.tabs.indexOf(w)
            if show and i < 0:
                titles = self.tab_titles()
                after = max(titles.index("Parse Tree"),
                            *(self.tabs.indexOf(x) for x, _ in self._result_tabs()))
                self.tabs.insertTab(after + 1, w, title)
            elif not show and i >= 0:
                self.tabs.removeTab(i)
        self.ast_tree.clear()
        if show:
            self._fill_ast(result.ast)
        self.symbol_view.set_result(result.semantic)

    def _fill_ast(self, program) -> None:
        navy, muted = QColor(theme.PRIMARY), QColor(theme.MUTED)

        def add(parent, node, role: str):
            item = QTreeWidgetItem([(f"{role}: " if role else "") + node.summary(), f"{node.line}:{node.col}"])
            item.setData(0, Qt.UserRole, (node.line, node.col))
            item.setForeground(0, navy)
            item.setForeground(1, muted)
            if isinstance(parent, QTreeWidgetItem):
                parent.addChild(item)
            else:
                parent.addTopLevelItem(item)
            for r, c in node.children():
                add(item, c, r)

        add(self.ast_tree, program, "")
        self.ast_tree.expandAll()

    def _ast_jump(self, item, _col) -> None:
        line, col = item.data(0, Qt.UserRole)
        self.jump_requested.emit(line, col)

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
