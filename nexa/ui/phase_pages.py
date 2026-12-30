"""Pieces shared by the phase pages: the page header (title, status line, a big button),
tab counts with a coloured dot, and the "Coming soon" page of phases 4-6."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from . import theme
from .phases import COMING_SOON, Phase

TAB_DOT = {"error": theme.ERROR, "warn": theme.WARNING}


def page_title(text: str) -> QLabel:
    """Phase page title: 12 pt bold, wraps in a narrow window."""
    lab = QLabel(text)
    lab.setFont(theme.ui_font(12, bold=True))
    lab.setWordWrap(True)
    return lab


class PhaseHeader(QWidget):
    """[title ............ button]  and under it the page's one-line status (colour = state)."""

    def __init__(self, title: str, button_text: str = "", button_tip: str = "", parent=None):
        super().__init__(parent)
        self.title = page_title(title)
        self.status = QLabel()
        self.status.setObjectName("phaseStatus")
        self.status.setFont(theme.ui_font(11, bold=True))
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.button = None
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(self.title, 1)
        if button_text:
            self.button = QPushButton(button_text)
            self.button.setObjectName("primaryButton")
            self.button.setToolTip(button_tip)
            self.button.setCursor(Qt.PointingHandCursor)
            top.addWidget(self.button, 0, Qt.AlignTop)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addLayout(top)
        lay.addWidget(self.status)

    def set_status(self, text: str, state: str) -> None:
        """state: ok | error | warn | muted"""
        self.status.setText(text)
        theme.set_state(self.status, state)


_dot_cache: dict[str, QIcon] = {}


def _dot(color: str) -> QIcon:
    if color not in _dot_cache:
        pm = QPixmap(12, 12)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(1, 1, 10, 10))
        p.end()
        _dot_cache[color] = QIcon(pm)
    return _dot_cache[color]


def mark_tab(tabs: QTabWidget, index: int, title: str, count: int, state: str) -> None:
    """'Errors (2)' with a red dot (state error) or an amber one (warn); no dot when clean.
    A dot, not a text colour: style.qss colours every tab, which would override a per-tab colour."""
    tabs.setTabText(index, f"{title} ({count})")
    tabs.setTabIcon(index, _dot(TAB_DOT[state]) if state in TAB_DOT else QIcon())
    tabs.tabBar().setTabData(index, state)


def coming_soon_tab(name: str, phase: Phase) -> QWidget:
    w = QLabel(f"{name}: {COMING_SOON}.\n\n{phase.topics}")
    w.setAlignment(Qt.AlignCenter)
    w.setWordWrap(True)
    w.setFont(theme.ui_font(12))
    w.setObjectName("placeholder")
    return w


class ComingSoonPage(QWidget):
    """Phase N - name, 'Coming soon', and one line on what the phase will do."""

    def __init__(self, phase: Phase, parent=None):
        super().__init__(parent)
        self.phase = phase
        title = page_title(f"{phase.glyph}  Phase {phase.number}: {phase.name}")
        self.status = QLabel(COMING_SOON)
        self.status.setObjectName("comingSoon")
        self.status.setFont(theme.ui_font(16, bold=True))
        self.description = QLabel(phase.topics)
        self.description.setWordWrap(True)
        self.description.setAlignment(Qt.AlignHCenter)   # centred text, full width: a wrapped label
        self.description.setFont(theme.ui_font(11))      # given AlignHCenter in the layout is clipped
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        lay.addWidget(title)
        lay.addSpacing(32)
        lay.addWidget(self.status, 0, Qt.AlignHCenter)
        lay.addWidget(self.description)
        lay.addStretch(1)
