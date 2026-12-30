"""Navigation: the left sidebar (every page) and the phase bar (compiler phase pages).

Both are built from the one list in nexa/ui/phases.py. NavButton is painted by hand so that a
narrow window elides its text instead of growing (the badge and the glyph always stay visible).
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import theme
from .phases import COMING_SOON, PHASES, TOOLS

# badge colours: state -> (background, text)
BADGE_COLORS = {
    "ok": (theme.SUCCESS_BG, theme.SUCCESS),
    "error": (theme.ERROR_BG, theme.ERROR),
    "none": ("#F1F5F9", theme.MUTED),
    "soon": ("#F1F5F9", "#9CA3AF"),
}
DISABLED_TEXT = "#A0A8B5"
GLYPH_WIDTH = 26
PAD = 10


class NavButton(QAbstractButton):
    """[glyph] text ............ [badge].  compact: only the glyph (and a dot for the badge)."""

    def __init__(self, key: str, glyph: str, text: str, tip: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self.glyph = glyph
        self.setText(text)
        self.setToolTip(tip or text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.badge = ""
        self.badge_state = ""
        self.compact = False
        self._hover = False
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    # ------------------------------------------------------------------ state
    def set_badge(self, text: str, state: str) -> None:
        self.badge, self.badge_state = text, state
        self.updateGeometry()
        self.update()

    def set_compact(self, on: bool) -> None:
        self.compact = on
        self.updateGeometry()
        self.update()

    def _badge_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(max(8.5, f.pointSizeF() - 1))
        f.setBold(True)
        return f

    def _badge_width(self) -> int:
        if not self.badge:
            return 0
        from PySide6.QtGui import QFontMetrics
        return QFontMetrics(self._badge_font()).horizontalAdvance(self.badge) + 14

    def sizeHint(self) -> QSize:
        h = max(34, self.fontMetrics().height() + 16)
        if self.compact:
            return QSize(PAD + GLYPH_WIDTH + PAD, h)
        bw = self._badge_width()
        bold = QFont(self.font())
        bold.setBold(True)                       # the current entry is painted bold: room for that
        from PySide6.QtGui import QFontMetrics
        text_w = QFontMetrics(bold).horizontalAdvance(self.text()) + 6
        return QSize(PAD + GLYPH_WIDTH + 6 + text_w + (bw + 8 if bw else 0) + PAD, h)

    def minimumSizeHint(self) -> QSize:
        h = self.sizeHint().height()
        if self.compact:
            return QSize(PAD + GLYPH_WIDTH + PAD, h)
        bw = self._badge_width()
        return QSize(PAD + GLYPH_WIDTH + 6 + 24 + (bw + 8 if bw else 0) + PAD, h)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    # ------------------------------------------------------------------ paint
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        enabled = self.isEnabled()
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.SELECTION))
            p.drawRoundedRect(r, 8, 8)
            p.setBrush(QColor(theme.PRIMARY))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 6, 3, r.height() - 12), 1.5, 1.5)
        elif self._hover and enabled:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EEF2F7"))
            p.drawRoundedRect(r, 8, 8)
        color = QColor(theme.PRIMARY if self.isChecked() else (theme.TEXT if enabled else DISABLED_TEXT))
        gf = QFont(self.font())
        gf.setPointSizeF(self.font().pointSizeF() + 3)
        p.setFont(gf)
        p.setPen(color)
        glyph_rect = QRectF(PAD, 0, GLYPH_WIDTH, self.height())
        p.drawText(glyph_rect, Qt.AlignCenter, self.glyph)
        bw = self._badge_width()
        if self.compact:
            if self.badge_state in ("ok", "error"):          # a dot keeps the status visible
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(BADGE_COLORS[self.badge_state][1]))
                p.drawEllipse(QRectF(PAD + GLYPH_WIDTH - 6, 6, 8, 8))
            p.end()
            return
        f = QFont(self.font())
        f.setBold(self.isChecked())
        p.setFont(f)
        p.setPen(color)
        text_left = PAD + GLYPH_WIDTH + 6
        text_w = self.width() - text_left - PAD - (bw + 8 if bw else 0)
        shown = p.fontMetrics().elidedText(self.text(), Qt.ElideRight, max(8, int(text_w)))
        p.drawText(QRectF(text_left, 0, max(8, text_w), self.height()), Qt.AlignVCenter | Qt.AlignLeft, shown)
        if bw:
            bg, fg = BADGE_COLORS.get(self.badge_state, BADGE_COLORS["none"])
            br = QRectF(self.width() - PAD - bw, (self.height() - 20) / 2, bw, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(br, 10, 10)
            p.setFont(self._badge_font())
            p.setPen(QColor(fg))
            p.drawText(br, Qt.AlignCenter, self.badge)
        p.end()


def _section_label(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setObjectName("navSection")
    f = theme.ui_font(8, bold=True)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 1)
    lab.setFont(f)
    return lab


class Sidebar(QFrame):
    """Home · Learn Nexa · COMPILER (the six phases) · TOOLS (Grammar Lab, DFA Simulator).
    Collapsible to icons; the current page is highlighted; coming-soon phases are disabled."""
    navigate = Signal(str)            # dashboard | guide | phase1..phase6 | lab | simulator

    EXPANDED_WIDTH = 240
    COMPACT_WIDTH = 58

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.buttons: dict[str, NavButton] = {}
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.sections: list[QLabel] = []

        self.toggle_btn = QPushButton("«")
        self.toggle_btn.setObjectName("navToggle")
        self.toggle_btn.setToolTip("Collapse the sidebar to icons")
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.clicked.connect(lambda: self.set_collapsed(not self.collapsed))
        self.title = QLabel("Nexa")
        self.title.setObjectName("navTitle")
        self.title.setFont(theme.ui_font(14, bold=True))
        head = QHBoxLayout()
        head.setContentsMargins(8, 0, 0, 0)
        head.addWidget(self.title, 1)
        head.addWidget(self.toggle_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 12, 8, 12)
        lay.setSpacing(2)
        lay.addLayout(head)
        lay.addSpacing(8)
        self._add(lay, NavButton("dashboard", "⌂", "Home", "The start page"))
        self._add(lay, NavButton("guide", "Aa", "Learn Nexa", "Keywords, syntax and examples of Nexa"))
        self._section(lay, "Compiler")
        for ph in PHASES:
            tip = f"Phase {ph.number}: {ph.name}\n{ph.topics}"
            b = NavButton(ph.key, ph.glyph, ph.name if len(ph.name) <= 22 else ph.short, tip)
            if not ph.available:
                b.setEnabled(False)
                b.set_badge("soon", "soon")
                b.setToolTip(f"Phase {ph.number}: {ph.name} - {COMING_SOON}\n{ph.topics}")
            self._add(lay, b)
        self._section(lay, "Tools")
        for tool in TOOLS:
            self._add(lay, NavButton(tool.key, tool.glyph, tool.name, tool.tip))
        lay.addStretch(1)
        self.collapsed = False
        self.setFixedWidth(self.EXPANDED_WIDTH)

    def _add(self, lay, button: NavButton) -> None:
        self.buttons[button.key] = button
        self.group.addButton(button)
        button.clicked.connect(lambda _=False, k=button.key: self.navigate.emit(k))
        lay.addWidget(button)

    def _section(self, lay, text: str) -> None:
        lay.addSpacing(10)
        lab = _section_label(text)
        self.sections.append(lab)
        lay.addWidget(lab)
        lay.addSpacing(2)

    def set_current(self, key: str | None) -> None:
        b = self.buttons.get(key or "")
        if b is None:
            checked = self.group.checkedButton()
            if checked is not None:
                self.group.setExclusive(False)
                checked.setChecked(False)
                self.group.setExclusive(True)
        else:
            b.setChecked(True)

    @property
    def current(self) -> str | None:
        b = self.group.checkedButton()
        return b.key if b is not None else None

    def set_collapsed(self, on: bool) -> None:
        self.collapsed = on
        for b in self.buttons.values():
            b.set_compact(on)
        for lab in self.sections:
            lab.setVisible(not on)
        self.title.setVisible(not on)
        self.toggle_btn.setText("»" if on else "«")
        self.toggle_btn.setToolTip("Expand the sidebar" if on else "Collapse the sidebar to icons")
        self.setFixedWidth(self.COMPACT_WIDTH if on else self.EXPANDED_WIDTH)

    def set_phase_badges(self, status: dict) -> None:
        """status: phase number -> workbench.PhaseStatus (the same badges as the phase bar)."""
        for ph in PHASES:
            if ph.available and ph.number in status:
                st = status[ph.number]
                self.buttons[ph.key].set_badge(st.badge, st.state)


class PhaseBar(QWidget):
    """① Lexical → ② Syntax → ③ Semantic & IC → ④ → ⑤ → ⑥, each with its status badge."""
    phase_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("phaseBar")
        self.steps: dict[int, NavButton] = {}
        self.group = QButtonGroup(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)
        for i, ph in enumerate(PHASES):
            if i:
                arrow = QLabel("→")
                arrow.setObjectName("phaseArrow")
                lay.addWidget(arrow)
            tip = f"Phase {ph.number}: {ph.name}\n{ph.topics}"
            if not ph.available:
                tip = f"Phase {ph.number}: {ph.name} - {COMING_SOON}\n{ph.topics}"
            b = NavButton(ph.key, ph.glyph, ph.short, tip)
            b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            if not ph.available:
                b.set_badge("soon", "soon")
            b.clicked.connect(lambda _=False, n=ph.number: self.phase_clicked.emit(n))
            self.group.addButton(b)
            self.steps[ph.number] = b
            lay.addWidget(b)
        lay.addStretch(1)

    def set_current(self, number: int) -> None:
        self.steps[number].setChecked(True)

    def set_status(self, status: dict) -> None:
        for n, st in status.items():
            if n in self.steps:
                self.steps[n].set_badge(st.badge, st.state)
                ph = PHASES[n - 1]
                self.steps[n].setToolTip(f"Phase {n}: {ph.name}\n{ph.topics}\nStatus: {st.badge}  {st.note}")

    def badge(self, number: int) -> str:
        return self.steps[number].badge
