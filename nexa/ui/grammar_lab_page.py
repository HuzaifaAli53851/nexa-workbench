"""Grammar Lab page: left recursion, non-determinism and ambiguity checks on a grammar.

Display only: every result comes from nexa.workbench.lab_report (nexa/grammar/analysis.py).
The same report is printed by `python -m nexa analyze`.
"""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter,
                               QStackedWidget, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..grammar.analysis import (AMBIGUOUS, DEFAULT_MAX_LENGTH, POSSIBLY, UNAMBIGUOUS, GrammarTextError,
                                LabReport, differing_nodes)
from ..grammar.grammar import EPSILON
from ..grammar.presets import ORIGINAL
from . import theme
from .dashboard import make_top_bar
from .widgets import ElidedLabel, SimpleTableModel, fit_columns, make_table_view, mono_font

OWN_GRAMMAR = "(your own grammar)"
TAB_TITLES = ["Summary", "Left Recursion", "Left Factoring", "Ambiguity", "Transformed"]
STATUS_TEXT = {"ok": "OK", "problem": "PROBLEM", "possible": "POSSIBLY"}
VERDICT_STATE = {UNAMBIGUOUS: "ok", AMBIGUOUS: "error", POSSIBLY: "warn"}


# ------------------------------------------------------------------ small HTML helpers
def _e(text: str) -> str:
    return html.escape(text)


def _code(text: str) -> str:
    return f'<code style="font-family:Consolas,monospace; color:{theme.PRIMARY};">{_e(text)}</code>'


def _pre(text: str) -> str:
    return (f'<pre style="font-family:Consolas,monospace; font-size:11pt; background:{theme.PANEL}; '
            f'color:{theme.TEXT};">{_e(text)}</pre>')


def _h(text: str) -> str:
    return f'<h3 style="color:{theme.PRIMARY}; margin-top:14px;">{_e(text)}</h3>'


def _note(text: str) -> str:
    return f'<p style="color:{theme.WARNING};">Note: {_e(text)}</p>'


def _ol(items: list[str]) -> str:
    return "<ol>" + "".join(f'<li style="margin-bottom:6px;">{i}</li>' for i in items) + "</ol>"


def left_recursion_html(r: LabReport) -> str:
    lr = r.left_recursion
    parts = [_h("Cycles found")]
    if not lr.cycles:
        parts.append("<p>None: no non-terminal can derive itself as its leftmost symbol.</p>")
    else:
        parts.append(_ol([f"<b>{_e(str(c))}</b><br>" + "<br>".join(_code(p) for p in c.productions)
                          for c in lr.cycles]))
    parts.append(_h("Elimination steps"))
    parts.append(_ol([_e(s) for s in lr.steps]))
    parts.extend(_note(n) for n in lr.notes)
    parts.append(_h("Resulting grammar"))
    parts.append(_pre(lr.grammar.to_text()) if lr.found else "<p>Unchanged.</p>")
    return "".join(parts)


def left_factoring_html(r: LabReport) -> str:
    nd = r.nondeterminism
    parts = [_h("Common prefixes (original grammar)")]
    parts.append(_ol([_e(str(p)) for p in nd.prefixes]) if nd.prefixes else "<p>None.</p>")
    parts.append(_h("FIRST/FIRST clashes without a visible common prefix"))
    parts.append(_ol([_e(str(c)) for c in nd.clashes]) if nd.clashes else "<p>None.</p>")
    parts.append(_h("Factoring steps (applied after left-recursion removal)"))
    parts.append(_ol([_e(s) for s in r.factoring.steps]))
    parts.extend(_note(n) for n in r.factoring.notes)
    parts.append(_h("Resulting grammar"))
    parts.append(_pre(r.factoring.grammar.to_text()))
    return "".join(parts)


# ------------------------------------------------------------------ widgets
class CheckCard(QFrame):
    """One summary check: name, OK / PROBLEM / POSSIBLY and a one-line reason."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("checkCard")
        self.title = QLabel(name)
        self.title.setObjectName("checkTitle")
        self.badge = QLabel()
        self.badge.setObjectName("checkBadge")
        self.reason = QLabel()
        self.reason.setObjectName("checkReason")
        self.reason.setWordWrap(True)
        self.reason.setTextInteractionFlags(Qt.TextSelectableByMouse)
        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.badge)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        lay.addLayout(head)
        lay.addWidget(self.reason)

    @property
    def status(self) -> str:
        return self.property("state") or ""

    def set_check(self, status: str, reason: str) -> None:
        self.badge.setText(STATUS_TEXT[status])
        self.reason.setText(reason)
        for w in (self, self.badge):
            w.setProperty("state", status)
            w.style().unpolish(w)
            w.style().polish(w)


class GrammarLabPage(QWidget):
    home_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("labPage")
        self.report: LabReport | None = None
        self._loading = False
        bar, bar_lay, self.home_button = make_top_bar("Grammar Lab", self.home_requested.emit)
        subtitle = ElidedLabel("Check left recursion, non-determinism and ambiguity of a grammar", mode=Qt.ElideRight)
        subtitle.setMinimumWidth(60)            # elides (full text in the tooltip) instead of widening the window
        bar_lay.addWidget(subtitle, 1)

        # ---------------- left: preset + grammar text + Analyze
        self.preset_box = QComboBox()
        for p in wb.lab_presets():
            self.preset_box.addItem(p.name)
        self.preset_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.preset_box.setMinimumContentsLength(14)     # long preset names scroll in the list, not widen the page
        self.preset_box.addItem(OWN_GRAMMAR)
        self.preset_box.activated.connect(self._preset_chosen)
        self.preset_desc = QLabel()
        self.preset_desc.setObjectName("sectionNote")
        self.preset_desc.setWordWrap(True)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("labEditor")
        self.editor.setFont(mono_font())
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.editor.setPlaceholderText("A -> x B | ε\nB -> y")
        self.editor.textChanged.connect(self._text_edited)
        self.length_box = QSpinBox()
        self.length_box.setRange(1, 30)
        self.length_box.setValue(DEFAULT_MAX_LENGTH)
        self.length_box.setToolTip("Longest sentence (in terminals) the ambiguity search tries")
        self.analyze_button = QPushButton("Analyze")
        self.analyze_button.setObjectName("tryButton")
        self.analyze_button.setCursor(Qt.PointingHandCursor)
        self.analyze_button.clicked.connect(self.analyze)
        self.error_label = QLabel()
        self.error_label.setObjectName("labError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 12, 8, 12)
        lv.setSpacing(8)
        lv.addWidget(QLabel("Preset grammar"))
        lv.addWidget(self.preset_box)
        lv.addWidget(self.preset_desc)
        notation = QLabel("Notation as in nexa_grammar.py: <code>A -&gt; x B | ε</code>, a new line may "
                          "start with <code>|</code>, <code>#</code> starts a comment. The first "
                          "non-terminal is the start symbol; symbols without a production are terminals.")
        notation.setObjectName("sectionNote")
        notation.setWordWrap(True)
        lv.addWidget(notation)
        lv.addWidget(self.editor, 1)
        lv.addWidget(self.error_label)
        row = QHBoxLayout()
        row.addWidget(QLabel("Ambiguity search up to"))
        row.addWidget(self.length_box)
        row.addWidget(QLabel("terminals"))
        row.addStretch(1)
        lv.addLayout(row)
        go = QHBoxLayout()                      # its own row: the pane fits beside the sidebar at 1366 x 768
        go.addStretch(1)
        go.addWidget(self.analyze_button)
        lv.addLayout(go)

        # ---------------- right: tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_summary(), TAB_TITLES[0])
        self.lr_view = self._browser("lrView")
        self.tabs.addTab(self.lr_view, TAB_TITLES[1])
        self.factoring_view = self._browser("factoringView")
        self.tabs.addTab(self.factoring_view, TAB_TITLES[2])
        self.tabs.addTab(self._build_ambiguity(), TAB_TITLES[3])
        self.tabs.addTab(self._build_transformed(), TAB_TITLES[4])

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(left)
        # while the grammar text has an error, results of an older grammar must not stay visible
        self.error_page = QLabel("The grammar text has an error (shown on the left).\n"
                                 "Fix it and press Analyze to see the results.")
        self.error_page.setObjectName("placeholder")
        self.error_page.setAlignment(Qt.AlignCenter)
        self.error_page.setWordWrap(True)
        self.error_page.setFont(theme.ui_font(13))
        self.right_stack = QStackedWidget()
        self.right_stack.addWidget(self.tabs)
        self.right_stack.addWidget(self.error_page)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 12, 12, 12)
        rv.addWidget(self.right_stack)
        self.splitter.addWidget(right)
        self.splitter.setSizes([480, 1100])
        self.splitter.setStretchFactor(1, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(bar)
        lay.addWidget(self.splitter, 1)
        self.load_preset(self.preset_box.itemText(0), analyze=False)

    # ------------------------------------------------------------------ building
    @staticmethod
    def _browser(name: str) -> QTextBrowser:
        b = QTextBrowser()
        b.setObjectName(name)
        b.setOpenLinks(False)
        return b

    def _build_summary(self) -> QWidget:
        content = QWidget()
        content.setObjectName("labSummary")
        v = QVBoxLayout(content)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(12)
        self.summary_title = QLabel()
        self.summary_title.setObjectName("sectionTitle")
        self.summary_title.setWordWrap(True)
        v.addWidget(self.summary_title)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.check_cards: dict[str, CheckCard] = {}
        names = ["Left recursion", "Non-determinism", "Ambiguity", "LL(1)", "LR(0)", "SLR(1)", "LALR(1)", "CLR(1)"]
        for i, name in enumerate(names):
            card = CheckCard(name)
            self.check_cards[name] = card
            grid.addWidget(card, i // 2, i % 2)
        v.addLayout(grid)
        self.notes_label = QLabel()
        self.notes_label.setObjectName("sectionNote")
        self.notes_label.setWordWrap(True)
        v.addWidget(self.notes_label)
        self.compare_box = QFrame()
        self.compare_box.setObjectName("compareBox")
        cv = QVBoxLayout(self.compare_box)
        cv.setContentsMargins(16, 12, 16, 12)
        heading = QLabel("Original spec → v2.1")
        heading.setObjectName("exampleTitle")
        self.compare_label = QLabel()
        self.compare_label.setWordWrap(True)
        self.compare_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cv.addWidget(heading)
        cv.addWidget(self.compare_label)
        self.compare_box.hide()
        v.addWidget(self.compare_box)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("guideScroll")
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _build_ambiguity(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        self.amb_verdict = QLabel()
        self.amb_verdict.setObjectName("labVerdict")
        self.amb_verdict.setFont(theme.ui_font(15, bold=True))
        self.amb_verdict.setWordWrap(True)
        self.amb_explanation = QLabel()
        self.amb_explanation.setWordWrap(True)
        self.amb_explanation.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.amb_sentence = QLabel()
        self.amb_sentence.setObjectName("labSentence")
        self.amb_sentence.setFont(mono_font(12))
        self.amb_sentence.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.amb_legend = QLabel("Highlighted: the nodes that group the sentence differently in the two trees.")
        self.amb_legend.setObjectName("sectionNote")
        v.addWidget(self.amb_verdict)
        v.addWidget(self.amb_explanation)
        v.addWidget(self.amb_sentence)
        v.addWidget(self.amb_legend)
        trees = QHBoxLayout()
        trees.setSpacing(12)
        self.tree_views: list[QTreeWidget] = []
        self.tree_titles: list[QLabel] = []
        for k in (1, 2):
            col = QVBoxLayout()
            title = QLabel(f"Parse tree {k}")
            title.setObjectName("exampleTitle")
            tree = QTreeWidget()
            tree.setHeaderHidden(True)
            tree.setFont(mono_font())
            col.addWidget(title)
            col.addWidget(tree, 1)
            trees.addLayout(col, 1)
            self.tree_views.append(tree)
            self.tree_titles.append(title)
        self.trees_box = QWidget()
        self.trees_box.setLayout(trees)
        v.addWidget(self.trees_box, 1)
        self.amb_stretch = QWidget()
        v.addWidget(self.amb_stretch, 1)
        return page

    def _build_transformed(self) -> QWidget:
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(12, 12, 12, 12)
        h.setSpacing(12)
        left = QVBoxLayout()
        head = QHBoxLayout()
        t = QLabel("Grammar after removing left recursion and left factoring")
        t.setObjectName("exampleTitle")
        t.setWordWrap(True)                     # titles wrap: the Lab fits beside the sidebar at 1366 x 768
        self.copy_button = QPushButton("Copy grammar")
        self.copy_button.clicked.connect(self.copy_grammar)
        head.addWidget(t, 1)
        head.addWidget(self.copy_button, 0, Qt.AlignTop)
        self.transformed_text = QPlainTextEdit()
        self.transformed_text.setObjectName("labTransformed")
        self.transformed_text.setReadOnly(True)
        self.transformed_text.setFont(mono_font())
        self.transformed_text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.ll1_status = QLabel()
        self.ll1_status.setFont(theme.ui_font(11, bold=True))
        self.ll1_status.setWordWrap(True)
        self.ll1_conflicts = QPlainTextEdit()
        self.ll1_conflicts.setReadOnly(True)
        self.ll1_conflicts.setFont(mono_font(10))
        self.ll1_conflicts.setMaximumHeight(150)
        left.addLayout(head)
        left.addWidget(self.transformed_text, 1)
        left.addWidget(self.ll1_status)
        left.addWidget(self.ll1_conflicts)
        right = QVBoxLayout()
        ff = QLabel("FIRST / FOLLOW of the transformed grammar")
        ff.setObjectName("exampleTitle")
        ff.setWordWrap(True)
        self.first_follow_view = make_table_view()
        self.first_follow_view.setWordWrap(True)
        right.addWidget(ff)
        right.addWidget(self.first_follow_view, 1)
        h.addLayout(left, 5)
        h.addLayout(right, 6)
        return page

    # ------------------------------------------------------------------ actions
    @property
    def showing_error(self) -> bool:
        return self.right_stack.currentWidget() is self.error_page

    @property
    def tab_titles(self) -> list[str]:
        return [self.tabs.tabText(i) for i in range(self.tabs.count())]

    def show_tab(self, title: str) -> None:
        self.tabs.setCurrentIndex(self.tab_titles.index(title))

    def load_preset(self, name: str, analyze: bool = True) -> None:
        preset = next(p for p in wb.lab_presets() if p.name == name)
        self._loading = True
        self.editor.setPlainText(preset.text)
        self._loading = False
        self.preset_box.setCurrentText(name)
        self.preset_desc.setText(preset.description)
        if analyze:
            self.analyze()

    def _preset_chosen(self, index: int) -> None:
        name = self.preset_box.itemText(index)
        if name != OWN_GRAMMAR:
            self.load_preset(name)

    def _text_edited(self) -> None:
        if not self._loading:
            self.preset_box.setCurrentText(OWN_GRAMMAR)
            self.preset_desc.setText("Edited grammar: press Analyze to check it.")

    def _current_preset(self):
        name = self.preset_box.currentText()
        return next((p for p in wb.lab_presets() if p.name == name), None)

    def analyze(self) -> None:
        text = self.editor.toPlainText()
        preset = self._current_preset()
        name, notes = (preset.name, preset.notes) if preset else ("your own grammar", ())
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            report = wb.lab_report(text, name, self.length_box.value(), notes=notes)
        except GrammarTextError as e:
            self.show_error(e)
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.error_label.hide()
        self.right_stack.setCurrentWidget(self.tabs)
        self.show_report(report)

    def show_error(self, e: GrammarTextError) -> None:
        self.error_label.setText(str(e))
        theme.set_state(self.error_label, "error")
        self.error_label.show()
        self.report = None
        self.right_stack.setCurrentWidget(self.error_page)
        if e.line:
            block = self.editor.document().findBlockByNumber(e.line - 1)
            cursor = self.editor.textCursor()
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + block.length() - 1, QTextCursor.KeepAnchor)
            self.editor.setTextCursor(cursor)

    def show_report(self, r: LabReport) -> None:
        self.report = r
        g = r.grammar
        self.summary_title.setText(f"{r.name}: start {g.start}, {len(g.rules)} non-terminals, "
                                   f"{len(g.terminals)} terminals, {g.production_count()} productions")
        for check in r.checks:
            self.check_cards[check.name].set_check(check.status, check.reason)
        self.notes_label.setText("\n".join(f"Note: {n}" for n in r.notes))
        self.notes_label.setVisible(bool(r.notes))
        if r.name == ORIGINAL:
            lines = wb.lab_original_vs_current(self.length_box.value())
            self.compare_label.setText("\n".join(lines))
            self.compare_box.show()
        else:
            self.compare_box.hide()
        self.lr_view.setHtml(left_recursion_html(r))
        self.factoring_view.setHtml(left_factoring_html(r))
        self._show_ambiguity(r)
        self._show_transformed(r)

    def _show_ambiguity(self, r: LabReport) -> None:
        a = r.ambiguity
        self.amb_verdict.setText(a.headline)
        theme.set_state(self.amb_verdict, VERDICT_STATE[a.verdict])
        self.amb_explanation.setText("\n".join(a.explanation))
        has_trees = a.verdict == AMBIGUOUS
        self.amb_sentence.setText("Sentence:  " + (" ".join(a.sentence) if a.sentence else EPSILON)
                                  if has_trees else "")
        self.amb_sentence.setVisible(has_trees)
        self.amb_legend.setVisible(has_trees)
        self.trees_box.setVisible(has_trees)
        self.amb_stretch.setVisible(not has_trees)
        for view in self.tree_views:
            view.clear()
        if has_trees:
            diff = differing_nodes(*a.trees)
            for view, tree, marked in zip(self.tree_views, a.trees, diff):
                self._fill_tree(view, tree, marked)

    @staticmethod
    def _fill_tree(view: QTreeWidget, tree, marked: set[int]) -> None:
        accent, accent_bg = QColor(theme.ACCENT), QColor(theme.ACCENT_BG)
        muted, navy = QColor(theme.MUTED), QColor(theme.PRIMARY)
        bold = QFont(view.font())
        bold.setBold(True)

        def add(parent, node):
            item = QTreeWidgetItem([node.symbol])
            if node.children is None:
                item.setForeground(0, navy)
            elif id(node) in marked:
                item.setForeground(0, accent)
                item.setBackground(0, accent_bg)
                item.setFont(0, bold)
            if isinstance(parent, QTreeWidgetItem):
                parent.addChild(item)
            else:
                parent.addTopLevelItem(item)
            if node.children == []:
                eps = QTreeWidgetItem([EPSILON])
                eps.setForeground(0, muted)
                item.addChild(eps)
            for c in node.children or []:
                add(item, c)

        add(view, tree)
        view.expandAll()

    def _show_transformed(self, r: LabReport) -> None:
        t = r.transformed
        self.transformed_text.setPlainText(t.grammar.to_text())
        if t.is_ll1:
            self.ll1_status.setText("LL(1) table: 0 conflicts. The transformed grammar is LL(1).")
            theme.set_state(self.ll1_status, "ok")
        else:
            self.ll1_status.setText(f"LL(1) table: {len(t.ll1_conflicts)} conflict(s) remain. "
                                    "Left factoring and removing left recursion were not enough.")
            theme.set_state(self.ll1_status, "error")
        self.ll1_conflicts.setPlainText("\n".join(t.ll1_conflicts))
        self.ll1_conflicts.setVisible(bool(t.ll1_conflicts))
        rows = [[n, "{ " + ", ".join(t.first[n]) + " }", "{ " + ", ".join(t.follow[n]) + " }"]
                for n in t.grammar.nonterminals]
        self.first_follow_view.setModel(SimpleTableModel(["Non-terminal", "FIRST", "FOLLOW"], rows))
        fit_columns(self.first_follow_view)
        self.first_follow_view.resizeRowsToContents()

    def copy_grammar(self) -> None:
        QGuiApplication.clipboard().setText(self.transformed_text.toPlainText())

    def showEvent(self, event) -> None:
        if self.report is None and not self.showing_error:
            self.analyze()                      # first visit: analyse the preset shown
        super().showEvent(event)
