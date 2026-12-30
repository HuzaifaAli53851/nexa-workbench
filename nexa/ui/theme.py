"""White professional theme: palette, fonts and the application stylesheet (style.qss).

apply_theme(app) forces a light look even when Windows is in dark mode: Fusion style, an
explicit light QPalette, the light colour scheme hint and nexa/ui/style.qss.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# ---------------------------------------------------------------- palette
BACKGROUND = "#FFFFFF"
PANEL = "#F7F9FC"
BORDER = "#E2E8F0"
PRIMARY = "#1E3A8A"        # navy
PRIMARY_HOVER = "#2747A8"
SELECTION = "#DBE4FF"
TEXT = "#1F2937"
MUTED = "#6B7280"
ALT_ROW = "#F8FAFC"
SUCCESS, SUCCESS_BG = "#15803D", "#DCFCE7"
ERROR, ERROR_BG = "#B91C1C", "#FEE2E2"
WARNING, WARNING_BG = "#B45309", "#FEF3C7"
ACCENT, ACCENT_BG = "#EA580C", "#FFEDD5"   # highlights: selected token path in the DFA

UI_FONT_FAMILY = "Segoe UI"
UI_FONT_SIZE = 10
TABLE_FONT_SIZE = 10           # readability rule: tables >= 10 pt, explanations >= 11 pt, titles 12 pt bold
EXPLAIN_FONT_SIZE = 11
TITLE_FONT_SIZE = 12
CODE_FONT_SIZE = 11
EDITOR_FONT_SIZE = 12

STYLE_FILE = Path(__file__).with_name("style.qss")


def code_font(size: int = CODE_FONT_SIZE) -> QFont:
    """Consolas on Windows, otherwise the system's fixed-width font."""
    if "Consolas" in QFontDatabase.families():
        f = QFont("Consolas")
    else:
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPointSize(size)
    f.setStyleHint(QFont.Monospace)
    return f


def ui_font(size: int = UI_FONT_SIZE, bold: bool = False) -> QFont:
    f = QFont(UI_FONT_FAMILY, size)
    f.setBold(bold)
    return f


def light_palette() -> QPalette:
    p = QPalette()
    roles = {
        QPalette.Window: BACKGROUND, QPalette.WindowText: TEXT,
        QPalette.Base: BACKGROUND, QPalette.AlternateBase: ALT_ROW,
        QPalette.Text: TEXT, QPalette.PlaceholderText: MUTED,
        QPalette.Button: BACKGROUND, QPalette.ButtonText: TEXT, QPalette.BrightText: ERROR,
        QPalette.Highlight: SELECTION, QPalette.HighlightedText: TEXT,
        QPalette.ToolTipBase: BACKGROUND, QPalette.ToolTipText: TEXT,
        QPalette.Link: PRIMARY, QPalette.LinkVisited: PRIMARY,
        QPalette.Light: BACKGROUND, QPalette.Midlight: PANEL, QPalette.Mid: BORDER,
        QPalette.Dark: "#CBD5E1", QPalette.Shadow: "#94A3B8",
    }
    for group in (QPalette.Active, QPalette.Inactive):
        for role, color in roles.items():
            p.setColor(group, role, QColor(color))
    for role, color in roles.items():
        p.setColor(QPalette.Disabled, role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor("#9CA3AF"))
    return p


def apply_theme(app: QApplication) -> None:
    """Idempotent: safe to call more than once (tests share one QApplication)."""
    base = app.setStyle("Fusion")
    # once a stylesheet is set Qt wraps the style, so remember which one is underneath
    app.setProperty("nexa_base_style", base.name() if base is not None else "")
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):           # Qt 6.8+: ignore Windows dark mode
        hints.setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(light_palette())
    app.setFont(ui_font())
    app.setStyleSheet(STYLE_FILE.read_text(encoding="utf-8"))


def set_state(widget: QWidget, state: str) -> None:
    """Colour a status label through style.qss: state = ok | error | warn | muted | ''."""
    widget.setProperty("state", state)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
