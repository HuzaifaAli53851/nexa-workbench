"""Reusable Qt widgets: a code editor with line numbers and a simple table model."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QTextCursor, QTextFormat
from PySide6.QtWidgets import QHeaderView, QPlainTextEdit, QTableView, QTextEdit, QWidget

ERROR_BG = QColor("#ffd7d7")
WARN_BG = QColor("#fff1c2")
OK_BG = QColor("#d9f5dd")
HIGHLIGHT_TEXT = QColor("#1a1a1a")


def mono_font(size: int = 11) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPointSize(size)
    return f


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(mono_font(12))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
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
        painter.fillRect(event.rect(), QColor("#f0f0f0"))
        painter.setPen(QColor("#888888"))
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible():
                painter.drawText(0, top, self._numbers.width() - 6, height,
                                 Qt.AlignRight, str(block.blockNumber() + 1))
            top += round(self.blockBoundingRect(block).height())
            block = block.next()

    def highlight_lines(self, lines: list[int]) -> None:
        selections = []
        for line in lines:
            block = self.document().findBlockByNumber(line - 1)
            if not block.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(ERROR_BG)
            sel.format.setProperty(QTextFormat.FullWidthSelection, True)
            sel.cursor = QTextCursor(block)
            selections.append(sel)
        self.setExtraSelections(selections)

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

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.rows[r][c]
        if role == Qt.BackgroundRole:
            return self.cell_colors.get((r, c)) or self.row_colors.get(r)
        if role == Qt.ForegroundRole and (self.cell_colors.get((r, c)) or self.row_colors.get(r)):
            return HIGHLIGHT_TEXT   # light highlight colours need dark text in the dark theme
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.headers[section]
        return self.row_headers[section] if self.row_headers else str(section + 1)


def make_table_view(stretch_last: bool = True, row_numbers: bool = False) -> QTableView:
    view = QTableView()
    view.setFont(mono_font(10))
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QTableView.SelectRows)
    view.setEditTriggers(QTableView.NoEditTriggers)
    view.horizontalHeader().setStretchLastSection(stretch_last)
    view.verticalHeader().setDefaultSectionSize(22)
    if not row_numbers:
        view.verticalHeader().hide()
    return view


def fit_columns(view: QTableView, max_rows_sampled: int = 200) -> None:
    """resizeColumnsToContents but cheap on big tables."""
    header = view.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.Interactive)
    model = view.model()
    if model is None:
        return
    if model.rowCount() <= max_rows_sampled:
        view.resizeColumnsToContents()
        for c in range(model.columnCount()):
            view.setColumnWidth(c, min(view.columnWidth(c), 420))
    else:
        for c in range(model.columnCount()):
            view.setColumnWidth(c, 72)
