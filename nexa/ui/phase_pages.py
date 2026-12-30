"""Phase pages that are not a panel of their own yet: "Coming soon" (phases 4-6)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .phases import COMING_SOON, Phase


def page_title(text: str) -> QLabel:
    """Phase page title: 12 pt bold, wraps in a narrow window."""
    lab = QLabel(text)
    lab.setFont(theme.ui_font(12, bold=True))
    lab.setWordWrap(True)
    return lab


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
        self.description.setFont(theme.ui_font(11))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        lay.addWidget(title)
        lay.addSpacing(32)
        lay.addWidget(self.status, 0, Qt.AlignHCenter)
        lay.addWidget(self.description, 0, Qt.AlignHCenter)
        lay.addStretch(1)
