"""Language guide page: section list on the left, scrollable content on the right.

All text comes from nexa/ui/guide_content.py; this module only lays it out. "Try it" emits the
example's code, and the main window opens the compiler with it.
"""
from __future__ import annotations

import html
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QTextBrowser,
                               QVBoxLayout, QWidget)

from .dashboard import make_top_bar
from .guide_content import SECTIONS, Example, Section
from .highlighter import NexaHighlighter
from .widgets import mono_font, tooltip_clear_button

EXPECT_BADGES = {
    "SYNTAX": ("SYNTAX error", "badgeError"),
    "LEXICAL": ("LEXICAL error", "badgeError"),
    "SEMANTIC": ("Type error (semantic analysis, later milestone)", "badgeWarn"),
}
MARK = '<span style="background-color:#DBE4FF;">{}</span>'


def _highlight(text: str, query: str) -> str:
    """HTML-escape text and mark every case-insensitive occurrence of query."""
    if not query:
        return html.escape(text)
    out, low, q, i = [], text.lower(), query.lower(), 0
    while (j := low.find(q, i)) >= 0:
        out += [html.escape(text[i:j]), MARK.format(html.escape(text[j:j + len(q)]))]
        i = j + len(q)
    return "".join(out + [html.escape(text[i:])])


def table_html(section: Section, rows, query: str = "") -> str:
    code_cols = {0, 3} if section.is_keyword_table else {0}
    head = "".join(f'<th align="left" style="color:#1E3A8A; padding:6px 10px;">{html.escape(h)}</th>'
                   for h in section.headers)
    body = []
    for n, row in enumerate(rows):
        bg = "#FFFFFF" if n % 2 == 0 else "#F8FAFC"
        cells = []
        for c, cell in enumerate(row):
            text = _highlight(cell, query)
            if c in code_cols:
                weight = "font-weight:600; color:#1E3A8A;" if c == 0 else "color:#1F2937;"
                text = f'<span style="font-family:Consolas,monospace; {weight}">{text}</span>'
            cells.append(f'<td style="padding:6px 10px; color:#1F2937;" valign="top">{text}</td>')
        body.append(f'<tr style="background-color:{bg};">{"".join(cells)}</tr>')
    return (f'<table width="100%" cellspacing="0" cellpadding="0">'
            f'<tr style="background-color:#F7F9FC;">{head}</tr>{"".join(body)}</table>')


class FitHeightText(QTextBrowser):
    """Read-only rich text whose height follows its content, without scrollbars.

    Used for the keyword tables instead of a word-wrapped QLabel: QLabel tries several widths
    to balance wrapped rich text, which made the first display of the guide take ~1.2 s."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setOpenLinks(False)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)

    def setText(self, text: str) -> None:
        self.setHtml(text)
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self.document().setTextWidth(self.viewport().width())
        h = math.ceil(self.document().size().height()) + 2 * self.frameWidth()
        if h != self.height():
            self.setFixedHeight(h)


class ExampleBox(QFrame):
    try_code = Signal(str)

    def __init__(self, example: Example, parent=None):
        super().__init__(parent)
        self.example = example
        self.setObjectName("codeBox")
        title = QLabel(example.title)
        title.setObjectName("exampleTitle")
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(title)
        self.badge = None
        if example.expect in EXPECT_BADGES:
            text, name = EXPECT_BADGES[example.expect]
            self.badge = QLabel(text)
            self.badge.setObjectName(name)
            top.addWidget(self.badge)
        top.addStretch(1)
        self.try_button = None
        if example.runnable:
            self.try_button = QPushButton("Try it  ▸")
            self.try_button.setObjectName("tryButton")
            self.try_button.setCursor(Qt.PointingHandCursor)
            self.try_button.setToolTip("Open the compiler with this example")
            self.try_button.clicked.connect(lambda: self.try_code.emit(example.code))
            top.addWidget(self.try_button)

        self.code = QPlainTextEdit(example.code)
        self.code.setObjectName("exampleCode")
        self.code.setReadOnly(True)
        self.code.setFont(mono_font())
        self.highlighter = NexaHighlighter(self.code.document())
        self.code.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.code.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lines = example.code.count("\n") + 1
        self.code.setFixedHeight(self.code.fontMetrics().lineSpacing() * lines + 22)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)
        lay.addLayout(top)
        lay.addWidget(self.code)
        if example.note:
            note = QLabel(example.note)
            note.setObjectName("exampleNote")
            note.setWordWrap(True)
            lay.addWidget(note)


class SectionView(QFrame):
    try_code = Signal(str)

    def __init__(self, section: Section, parent=None):
        super().__init__(parent)
        self.section = section
        self.setObjectName("guideSection")
        self.title = QLabel(section.title)
        self.title.setObjectName("sectionTitle")
        intro = QLabel(section.intro)
        intro.setObjectName("sectionIntro")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        self.table = FitHeightText()
        self.table.setObjectName("guideTable")
        self.visible_rows = list(section.rows)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(10)
        lay.addWidget(self.title)
        lay.addWidget(intro)
        lay.addWidget(self.table)
        for n in section.notes:
            note = QLabel(n)
            note.setObjectName("sectionNote")
            note.setWordWrap(True)
            lay.addWidget(note)
        self.examples = [ExampleBox(e) for e in section.examples]
        for box in self.examples:
            box.try_code.connect(self.try_code)
            lay.addWidget(box)
        self.apply_filter("")

    def apply_filter(self, query: str) -> bool:
        """Show only table rows containing query. Returns whether the section has a match."""
        q = query.strip().lower()
        title_match = bool(q) and q in self.section.title.lower()
        if not q or title_match:
            rows = list(self.section.rows)
        else:
            rows = [r for r in self.section.rows if any(q in cell.lower() for cell in r)]
        self.visible_rows = rows
        self.table.setText(table_html(self.section, rows, query.strip()))
        self.table.setVisible(bool(rows))
        return not q or title_match or bool(rows)


class GuidePage(QWidget):
    home_requested = Signal()
    try_code = Signal(str)          # "Try it": open the compiler with this code

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("guidePage")
        bar, bar_lay, self.home_button = make_top_bar("Learn Nexa", self.home_requested.emit)
        self.search = QLineEdit()
        self.search.setObjectName("guideSearch")
        self.search.setPlaceholderText("Search keywords, e.g. COUNT, loop, !=")
        self.search.setClearButtonEnabled(True)
        tooltip_clear_button(self.search)
        self.search.setFixedWidth(320)
        self.search.textChanged.connect(self.filter)
        bar_lay.addStretch(1)
        bar_lay.addWidget(self.search)

        self.nav = QListWidget()
        self.nav.setObjectName("guideNav")
        self.nav.setFixedWidth(250)
        for s in SECTIONS:
            item = QListWidgetItem(s.title)
            item.setData(Qt.UserRole, s.key)
            self.nav.addItem(item)
        self.sections: list[SectionView] = []     # built by ensure_built()
        self.no_results = QLabel()
        self.no_results.setObjectName("noResults")
        self.no_results.setAlignment(Qt.AlignCenter)
        self.no_results.hide()

        self.scroll = QScrollArea()
        self.scroll.setObjectName("guideScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.verticalScrollBar().valueChanged.connect(self._sync_nav)
        self.nav.currentRowChanged.connect(self._nav_clicked)
        self._syncing = False

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.nav)
        body.addWidget(self.scroll, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(bar)
        lay.addLayout(body, 1)

    # ------------------------------------------------------------- content
    @property
    def built(self) -> bool:
        return bool(self.sections)

    def ensure_built(self) -> None:
        """Create the section widgets. Laying out 14 rich-text tables and 24 code boxes takes
        ~0.6 s, so it is done once, on first use (the app's splash screen does it up front)."""
        if self.built:
            return
        content = QWidget()
        content.setObjectName("guideContent")
        col = QVBoxLayout(content)
        col.setContentsMargins(24, 16, 24, 24)
        col.setSpacing(16)
        for s in SECTIONS:
            view = SectionView(s)
            view.try_code.connect(self.try_code)
            self.sections.append(view)
            col.addWidget(view)
        col.addWidget(self.no_results)
        col.addStretch(1)
        self.scroll.setWidget(content)

    def showEvent(self, event) -> None:
        self.ensure_built()
        super().showEvent(event)

    # ------------------------------------------------------------ navigation
    def section_view(self, key: str) -> SectionView:
        self.ensure_built()
        return next(v for v in self.sections if v.section.key == key)

    def show_section(self, key: str) -> None:
        self.ensure_built()
        self.nav.setCurrentRow([s.key for s in SECTIONS].index(key))

    def _nav_clicked(self, row: int) -> None:
        if self._syncing or row < 0:
            return
        self.ensure_built()
        self.scroll.verticalScrollBar().setValue(self.sections[row].y())

    def _sync_nav(self, value: int) -> None:
        """Keep the list selection on the section at the top of the view."""
        current = None
        for i, v in enumerate(self.sections):
            if v.isVisible() and v.y() <= value + 24:
                current = i
        if current is not None and current != self.nav.currentRow():
            self._syncing = True
            self.nav.setCurrentRow(current)
            self._syncing = False

    # ---------------------------------------------------------------- search
    def filter(self, text: str) -> None:
        self.ensure_built()
        shown = 0
        for i, view in enumerate(self.sections):
            match = view.apply_filter(text)
            view.setVisible(match)
            self.nav.item(i).setHidden(not match)
            shown += match
        self.no_results.setText(f"No keyword matches “{text.strip()}”." if not shown else "")
        self.no_results.setVisible(not shown)
        self.scroll.verticalScrollBar().setValue(0)

    def visible_keywords(self) -> list[str]:
        self.ensure_built()
        return [r[0] for v in self.sections if v.isVisibleTo(self) and v.section.is_keyword_table
                for r in v.visible_rows]
