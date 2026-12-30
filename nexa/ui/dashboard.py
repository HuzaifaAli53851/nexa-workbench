"""Home dashboard: "Nexa" / "Compiler Workbench" and two large cards (Learn Nexa, Open Compiler)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import theme

NAVY = QColor(theme.PRIMARY)
LEARN, COMPILER, LAB = "learn", "compiler", "lab"


class CardIcon(QWidget):
    """A small line icon painted with QPainter (no image files): an open book, </> or a tree."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(QSize(56, 56))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.SELECTION))
        p.drawRoundedRect(QRectF(0, 0, 56, 56), 12, 12)
        pen = QPen(NAVY, 2.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if self.kind == LEARN:            # open book
            left, right = QPainterPath(), QPainterPath()
            left.moveTo(28, 19)
            left.cubicTo(23, 15, 17, 15, 13, 17)
            left.lineTo(13, 39)
            left.cubicTo(17, 37, 23, 37, 28, 41)
            right.moveTo(28, 19)
            right.cubicTo(33, 15, 39, 15, 43, 17)
            right.lineTo(43, 39)
            right.cubicTo(39, 37, 33, 37, 28, 41)
            p.drawPath(left)
            p.drawPath(right)
            p.drawLine(QPointF(28, 19), QPointF(28, 41))
        elif self.kind == LAB:            # a small parse tree
            for a, b in [((28, 17), (17, 29)), ((28, 17), (39, 29)), ((17, 29), (12, 40)), ((17, 29), (22, 40))]:
                p.drawLine(QPointF(*a), QPointF(*b))
            p.setBrush(QColor(theme.SELECTION))
            for x, y in [(28, 17), (17, 29), (39, 29), (12, 40), (22, 40)]:
                p.drawEllipse(QPointF(x, y), 3.6, 3.6)
        else:                             # </>
            p.drawPolyline([QPointF(21, 19), QPointF(13, 28), QPointF(21, 37)])
            p.drawPolyline([QPointF(35, 19), QPointF(43, 28), QPointF(35, 37)])
            p.drawLine(QPointF(31, 16), QPointF(25, 40))
        p.end()


class DashboardCard(QFrame):
    """A large clickable card: icon, title, one-line description. Hover: navy border + shadow."""
    clicked = Signal()

    def __init__(self, kind: str, title: str, description: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName("dashCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)          # Tab to it, Enter/Space to open
        self.setMinimumSize(300, 200)        # three cards + the sidebar fit a 1366 px screen
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)

        self.icon = CardIcon(kind)
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        self.description = QLabel(description)
        self.description.setObjectName("cardText")
        self.description.setWordWrap(True)
        self.arrow = QLabel("→")
        self.arrow.setObjectName("cardArrow")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(8)
        lay.addWidget(self.icon)
        lay.addSpacing(8)
        lay.addWidget(self.title)
        lay.addWidget(self.description)
        lay.addStretch(1)
        lay.addWidget(self.arrow, 0, Qt.AlignRight)

        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(28)
        self.shadow.setOffset(0, 6)
        self.shadow.setColor(QColor(30, 58, 138, 60))
        self.shadow.setEnabled(False)
        self.setGraphicsEffect(self.shadow)

    @property
    def hovered(self) -> bool:
        return self.shadow.isEnabled()

    def _set_hover(self, on: bool) -> None:
        self.shadow.setEnabled(on)
        self.setProperty("hover", on)    # style.qss: #dashCard[hover="true"]
        self.style().unpolish(self)
        self.style().polish(self)

    def enterEvent(self, event) -> None:
        self._set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._set_hover(False)
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:
        # highlight only when the user tabbed here, not when the window hands out initial focus
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self._set_hover(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self._set_hover(False)
        super().focusOutEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class DashboardPage(QWidget):
    open_guide = Signal()
    open_compiler = Signal()
    open_lab = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dashboard")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.title = QLabel("Nexa")
        self.title.setObjectName("dashTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.subtitle = QLabel("Compiler Workbench")
        self.subtitle.setObjectName("dashSubtitle")
        self.subtitle.setAlignment(Qt.AlignCenter)

        self.learn_card = DashboardCard(LEARN, "Learn Nexa",
                                        "Keywords, syntax and examples of the Nexa language")
        self.compiler_card = DashboardCard(COMPILER, "Open Compiler",
                                           "Write code, see tokens, DFA, parsers and parse trees")
        self.lab_card = DashboardCard(LAB, "Grammar Lab",
                                      "Check left recursion, non-determinism and ambiguity")
        self.learn_card.clicked.connect(self.open_guide)
        self.compiler_card.clicked.connect(self.open_compiler)
        self.lab_card.clicked.connect(self.open_lab)

        cards = QHBoxLayout()
        cards.setSpacing(24)
        cards.addStretch(1)
        for card in self.cards:
            cards.addWidget(card, 4)
        cards.addStretch(1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 48, 48, 48)
        lay.addStretch(2)
        lay.addWidget(self.title)
        lay.addWidget(self.subtitle)
        lay.addSpacing(48)
        lay.addLayout(cards)
        lay.addStretch(3)

    @property
    def cards(self) -> list[DashboardCard]:
        return [self.learn_card, self.compiler_card, self.lab_card]


def make_top_bar(title: str, on_home) -> tuple[QWidget, QHBoxLayout, QPushButton]:
    """Top bar used by every page except the dashboard: [⌂ Home]  Title  ...extra widgets."""
    bar = QWidget()
    bar.setObjectName("topBar")
    bar.setAttribute(Qt.WA_StyledBackground, True)
    lay = QHBoxLayout(bar)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(8)
    home = QPushButton("⌂  Home")
    home.setObjectName("homeButton")
    home.setToolTip("Back to the start page")
    home.setCursor(Qt.PointingHandCursor)
    home.clicked.connect(on_home)
    label = QLabel(title)
    label.setObjectName("pageTitle")
    f = QFont(label.font())
    f.setPointSize(f.pointSize() + 3)
    f.setBold(True)
    label.setFont(f)
    lay.addWidget(home)
    lay.addSpacing(8)
    lay.addWidget(label)
    lay.addSpacing(16)
    return bar, lay, home
