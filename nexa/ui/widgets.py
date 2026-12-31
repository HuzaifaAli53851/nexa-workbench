"""Reusable Qt widgets: a code editor with line numbers and a simple table model."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QTextCursor, QTextFormat
from PySide6.QtWidgets import QHeaderView, QLabel, QPlainTextEdit, QSizePolicy, QTableView, QTextEdit, QWidget

from . import theme
from .highlighter import NexaHighlighter

ERROR_BG = QColor(theme.ERROR_BG)
WARN_BG = QColor(theme.WARNING_BG)
OK_BG = QColor(theme.SUCCESS_BG)
SPAN_BG = QColor(theme.ACCENT_BG)   # symbol declaration + uses
HIGHLIGHT_TEXT = QColor(theme.TEXT)     # coloured rows always keep dark, readable text

# Qt enum attribute lookups cost ~25 µs each in PySide6. data() runs tens of thousands of times
# when a large table is sized (the LL(1) table has 51 x 59 cells), so look them up once here.
_DISPLAY, _TOOLTIP = Qt.DisplayRole, Qt.ToolTipRole
_BACKGROUND, _FOREGROUND = Qt.BackgroundRole, Qt.ForegroundRole
_HORIZONTAL = Qt.Horizontal


def mono_font(size: int = theme.CODE_FONT_SIZE) -> QFont:
    return theme.code_font(size)


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.paint_line_numbers(event)


class ElidedLabel(QLabel):
    """A one-line label that shortens its text in the middle ('D:\\...\\01_basic.nx') instead of
    forcing its column wider; the full text is in the tooltip."""

    def __init__(self, text: str = "", parent=None, mode=Qt.ElideMiddle):
        super().__init__(parent)
        self.elide_mode = mode
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.full_text = ""
        self.setText(text)

    def setText(self, text: str) -> None:            # noqa: N802 (Qt name)
        self.full_text = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide()

    def minimumSizeHint(self) -> QSize:          # noqa: N802
        return QSize(40, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:                 # noqa: N802
        return QSize(40, super().sizeHint().height())

    def _elide(self) -> None:
        shown = self.fontMetrics().elidedText(self.full_text, self.elide_mode, max(10, self.width()))
        super().setText(shown)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("codeEditor")
        self.setFont(mono_font(theme.EDITOR_FONT_SIZE))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.highlighter = NexaHighlighter(self.document())
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self._numbers = _LineNumberArea(self)
        self.blockCountChanged.connect(lambda _: self._update_margin())
        self.updateRequest.connect(self._on_update_request)
        self._update_margin()

    def line_number_width(self) -> int:
        digits = max(3, len(str(self.blockCount())))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_margin(self) -> None:
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _on_update_request(self, rect, dy) -> None:
        if dy:
            self._numbers.scroll(0, dy)
        else:
            self._numbers.update(0, rect.y(), self._numbers.width(), rect.height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._numbers.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self._numbers)
        painter.fillRect(event.rect(), QColor(theme.PANEL))
        painter.setPen(QColor(theme.MUTED))
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible():
                painter.drawText(0, top, self._numbers.width() - 6, height,
                                 Qt.AlignRight, str(block.blockNumber() + 1))
            top += round(self.blockBoundingRect(block).height())
            block = block.next()

    def highlight_lines(self, lines: list[int], warn_lines: list[int] = ()) -> None:
        """Whole-line backgrounds: red for error lines, yellow for warning-only lines."""
        self._line_selections = []
        for colour, group in ((WARN_BG, [n for n in warn_lines if n not in lines]), (ERROR_BG, lines)):
            for line in group:
                block = self.document().findBlockByNumber(line - 1)
                if not block.isValid():
                    continue
                sel = QTextEdit.ExtraSelection()
                sel.format.setBackground(colour)
                sel.format.setProperty(QTextFormat.FullWidthSelection, True)
                sel.cursor = QTextCursor(block)
                self._line_selections.append(sel)
        self._apply_selections()

    def highlight_spans(self, spans: list[tuple[int, int, int]]) -> None:
        """Mark (line, col, length) spans, e.g. a symbol's declaration and uses; [] clears them."""
        self._span_selections = []
        for line, col, length in spans:
            block = self.document().findBlockByNumber(line - 1)
            if not block.isValid():
                continue
            cur = QTextCursor(block)
            cur.movePosition(QTextCursor.Right, n=max(0, col - 1))
            cur.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, length)
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(SPAN_BG)
            sel.format.setFontWeight(QFont.Bold)
            sel.cursor = cur
            self._span_selections.append(sel)
        self._apply_selections()

    def highlighted_spans(self) -> list[tuple[int, int, str]]:
        """(line, col, text) of the marked spans (for tests)."""
        return [(s.cursor.block().blockNumber() + 1, s.cursor.selectionStart() - s.cursor.block().position() + 1,
                 s.cursor.selectedText()) for s in getattr(self, "_span_selections", [])]

    def highlight_char(self, line: int, col: int) -> None:
        """Mark the character the DFA simulation is reading; (0, 0) clears it."""
        self._char_selections = []
        block = self.document().findBlockByNumber(line - 1)
        if line > 0 and block.isValid():
            cur = QTextCursor(block)
            cur.movePosition(QTextCursor.Right, n=max(0, min(col - 1, block.length() - 1)))
            if col <= block.length() - 1:            # past the end (the newline): an empty mark
                cur.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 1)
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor(theme.ACCENT))
            sel.format.setForeground(QColor("white"))
            sel.cursor = cur
            self._char_selections.append(sel)
        self._apply_selections()

    def highlighted_char(self) -> tuple[int, int] | None:
        """(line, col) of the simulation mark (for tests)."""
        sels = getattr(self, "_char_selections", [])
        if not sels:
            return None
        c = sels[0].cursor
        return c.block().blockNumber() + 1, c.selectionStart() - c.block().position() + 1

    def _apply_selections(self) -> None:
        self.setExtraSelections(getattr(self, "_line_selections", []) + getattr(self, "_span_selections", [])
                                + getattr(self, "_char_selections", []))

    def go_to(self, line: int, column: int) -> None:
        block = self.document().findBlockByNumber(max(0, line - 1))
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.Right, n=max(0, column - 1))
        self.setTextCursor(cursor)
        self.setFocus()


class SimpleTableModel(QAbstractTableModel):
    """Rows of strings plus optional per-cell / per-row background colours."""

    def __init__(self, headers, rows, row_headers=None, cell_colors=None, row_colors=None):
        super().__init__()
        self.headers = list(headers)
        self.rows = [list(r) for r in rows]
        self.row_headers = row_headers
        self.cell_colors = cell_colors or {}   # (row, col) -> QColor
        self.row_colors = row_colors or {}     # row -> QColor

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def data(self, index, role=_DISPLAY):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role == _DISPLAY or role == _TOOLTIP:
            return self.rows[r][c]
        if role == _BACKGROUND:
            return self.cell_colors.get((r, c)) or self.row_colors.get(r)
        if role == _FOREGROUND and (self.cell_colors.get((r, c)) or self.row_colors.get(r)):
            return HIGHLIGHT_TEXT   # light highlight colours need dark text in the dark theme
        return None

    def headerData(self, section, orientation, role=_DISPLAY):
        if role != _DISPLAY:
            return None
        if orientation == _HORIZONTAL:
            return self.headers[section]
        return self.row_headers[section] if self.row_headers else str(section + 1)


def make_table_view(stretch_last: bool = True, row_numbers: bool = False) -> QTableView:
    view = QTableView()           # UI font (from the theme); code areas use mono_font()
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QTableView.SelectRows)
    view.setEditTriggers(QTableView.NoEditTriggers)
    header = view.horizontalHeader()
    header.setStretchLastSection(stretch_last)
    head_font = QFont(header.font())
    head_font.setWeight(QFont.DemiBold)   # set here, not in style.qss, so column_widths() measures it
    header.setFont(head_font)
    view.verticalHeader().setDefaultSectionSize(26)
    if not row_numbers:
        view.verticalHeader().hide()
    return view


CELL_PADDING = 24      # room for the style's cell margins (windows11 draws wider ones than Fusion)
MAX_COLUMN_WIDTH = 420


def column_widths(view: QTableView, model: "SimpleTableModel", longest_only: int = 0) -> list[int]:
    """Width of each column = its widest header or cell text, in the view's own font, plus padding.

    Measured directly with QFontMetrics instead of resizeColumnsToContents(): that is ~50x faster
    (it runs on every keystroke for the tokens table) and it never elides text, because the
    padding does not depend on what the current style reports as its cell margin."""
    cell_fm = view.fontMetrics()
    head_fm = view.horizontalHeader().fontMetrics()
    widths = []
    for c, title in enumerate(model.headers):
        need = head_fm.horizontalAdvance(title)
        cells = [row[c] for row in model.rows]
        if longest_only:                 # a long table: measure only the longest texts of the column
            cells = sorted(cells, key=len, reverse=True)[:longest_only]
        for text in cells:
            need = max(need, cell_fm.horizontalAdvance(text))
        widths.append(min(need + CELL_PADDING, MAX_COLUMN_WIDTH))
    return widths


def fit_columns(view: QTableView, max_rows_sampled: int = 200, max_columns_fitted: int = 16) -> None:
    """Size columns to their contents. A long table with very many columns (ACTION/GOTO) gets a fixed
    narrow width; a long table with few columns (a big program's tokens) measures each column's
    longest texts only."""
    header = view.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.Interactive)
    model = view.model()
    if model is None:
        return
    widths = getattr(model, "fitted_widths", None)   # cached: the same model is shown again and again
    if widths is None:
        if model.rowCount() <= max_rows_sampled:
            widths = column_widths(view, model)
        elif model.columnCount() > max_columns_fitted:
            widths = [72] * model.columnCount()
        else:
            widths = column_widths(view, model, longest_only=12)
        model.fitted_widths = widths
    for c, w in enumerate(widths):
        view.setColumnWidth(c, w)


def tooltip_clear_button(edit) -> None:
    """The (x) that setClearButtonEnabled adds is an icon button: give it a tooltip too."""
    from PySide6.QtWidgets import QToolButton
    for b in edit.findChildren(QToolButton):
        b.setToolTip("Clear the search")
