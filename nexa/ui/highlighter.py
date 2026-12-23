"""Syntax highlighting for Nexa code, driven by the real lexer.

Each line is tokenized with nexa.lexer.tokenize, so the colours always agree with what the
compiler sees (keywords come from nexa/tokens.py, `//` beats `/`, 12abc is an error, ...).
This works line by line because no Nexa token spans lines: strings cannot, and comments
end at the end of the line.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from ..lexer import tokenize
from ..tokens import category_of

# keyword groups (display categories from nexa/tokens.py) -> (colour, bold)
GROUP_STYLES: dict[str, tuple[str, bool]] = {
    "PROGRAM": ("#1E3A8A", True),         # navy: program and function structure
    "FUNCTION": ("#1E3A8A", True),
    "ACADEMIC": ("#2747A8", False),       # navy (lighter): domain commands
    "DATA_TYPE": ("#0F766E", True),       # teal: types
    "VOID_TYPE": ("#0F766E", True),
    "ARRAY": ("#0F766E", True),
    "CONDITION": ("#7C3AED", True),       # purple: control flow and I/O
    "LOOP": ("#7C3AED", True),
    "IO": ("#7C3AED", True),
    "ARITHMETIC_OP": ("#C2410C", False),  # orange: operator words
    "RELATIONAL_OP": ("#C2410C", False),
    "LOGICAL_OP": ("#C2410C", False),
    "BOOLEAN": ("#B45309", False),        # amber: literal values
    "INTEGER": ("#B45309", False),
    "DECIMAL": ("#B45309", False),
    "STRING": ("#15803D", False),         # green
    "CHARACTER": ("#15803D", False),
}
COMMENT_COLOR = "#6B7280"
ERROR_COLOR = "#B91C1C"


def _fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.DemiBold)
    f.setFontItalic(italic)
    return f


class NexaHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.formats = {cat: _fmt(color, bold) for cat, (color, bold) in GROUP_STYLES.items()}
        self.comment_format = _fmt(COMMENT_COLOR, italic=True)
        self.error_format = _fmt(ERROR_COLOR)
        self.error_format.setUnderlineStyle(QTextCharFormat.WaveUnderline)
        self.error_format.setUnderlineColor(QColor(ERROR_COLOR))

    def format_for(self, result: str) -> QTextCharFormat | None:
        """result: a token type, 'COMMENT' or 'ERROR' (as in nexa.lexer.TokenTrace)."""
        if result == "COMMENT":
            return self.comment_format
        if result == "ERROR":
            return self.error_format
        return self.formats.get(category_of(result))

    def highlightBlock(self, text: str) -> None:
        for tr in tokenize(text).traces:
            fmt = self.format_for(tr.result)
            if fmt is not None and tr.line == 1:
                self.setFormat(tr.column - 1, max(1, len(tr.lexeme)), fmt)
