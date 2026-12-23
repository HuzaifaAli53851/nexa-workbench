"""Language guide page (filled in by part 3)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .dashboard import make_top_bar


class GuidePage(QWidget):
    home_requested = Signal()
    try_code = Signal(str)          # "Try it": open the compiler with this code

    def __init__(self, parent=None):
        super().__init__(parent)
        bar, _lay, self.home_button = make_top_bar("Learn Nexa", self.home_requested.emit)
        body = QLabel("Language guide")
        body.setAlignment(Qt.AlignCenter)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(bar)
        lay.addWidget(body, 1)
