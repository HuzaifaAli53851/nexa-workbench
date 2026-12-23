"""Start-up splash: the word "Nexa" and a thin loading bar, nothing else.

While it is visible the compiler tables are built through the existing workbench caches
(grammar, LL(1) table, the four LR tables, the LR item-set texts), one step per event-loop
tick so the bar repaints between steps. After at least `min_ms` it fades into the window.
"""
from __future__ import annotations

import time
from functools import partial
from typing import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

from .. import workbench as wb

NAVY = "#1E3A8A"
MIN_DISPLAY_MS = 1500
FADE_MS = 400

# (description, function). The descriptions are not shown on the splash (it shows only "Nexa"
# and the bar); they are the bar's tooltip and make the steps testable.
STARTUP_STEPS: list[tuple[str, Callable[[], object]]] = [
    ("grammar, nullable, FIRST and FOLLOW", wb.grammar),
    ("LL(1) parsing table", wb.ll1_table),
    ("LR(0), SLR(1), CLR(1) and LALR(1) tables", wb.lr_tables),
] + [(f"{m} item sets", partial(wb.lr_states, m)) for m in wb.LR_METHODS]


class SplashScreen(QWidget):
    def __init__(self, total_steps: int):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("splash")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"#splash {{ background: #FFFFFF; border: 1px solid #E2E8F0; }}"
                           f"QProgressBar {{ background: #E2E8F0; border: none; border-radius: 2px; }}"
                           f"QProgressBar::chunk {{ background: {NAVY}; border-radius: 2px; }}")
        self.setFixedSize(520, 300)

        self.title = QLabel("Nexa")
        f = QFont("Segoe UI", 54)
        f.setBold(True)
        self.title.setFont(f)
        self.title.setStyleSheet(f"color: {NAVY}; background: transparent;")
        self.title.setAlignment(Qt.AlignCenter)

        self.bar = QProgressBar()
        self.bar.setRange(0, total_steps)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(240, 4)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 40, 40, 70)
        lay.addStretch(1)
        lay.addWidget(self.title, 0, Qt.AlignHCenter)
        lay.addSpacing(16)
        lay.addWidget(self.bar, 0, Qt.AlignHCenter)
        lay.addStretch(1)

    def center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)


class StartupController(QObject):
    """Shows the splash, runs the steps, builds the window, then fades over to it.

    make_window: builds the main window (also counted as a step, it is not free).
    show_window: how to show it (showMaximized in the app, show in tests).
    """
    finished = Signal(object)          # the main window

    def __init__(self, make_window: Callable[[], QWidget], show_window: Callable[[QWidget], None] | None = None,
                 min_ms: int = MIN_DISPLAY_MS, fade_ms: int = FADE_MS,
                 steps: list[tuple[str, Callable[[], object]]] | None = None):
        super().__init__()
        self.steps = list(STARTUP_STEPS if steps is None else steps) + [("main window", make_window)]
        self.show_window = show_window or (lambda w: w.show())
        self.min_ms, self.fade_ms = min_ms, fade_ms
        self.splash = SplashScreen(len(self.steps))
        self.window: QWidget | None = None
        self.done_steps: list[str] = []
        self._next = 0
        self._started = 0.0
        self._anims: list[QPropertyAnimation] = []

    def start(self) -> None:
        self._started = time.monotonic()
        self.splash.center_on_screen()
        self.splash.show()
        QTimer.singleShot(0, self._run_next)

    def _run_next(self) -> None:
        name, fn = self.steps[self._next]
        self.splash.bar.setToolTip(f"Building {name}")
        result = fn()
        if self._next == len(self.steps) - 1:
            self.window = result
        self.done_steps.append(name)
        self._next += 1
        self.splash.bar.setValue(self._next)
        if self._next < len(self.steps):
            QTimer.singleShot(0, self._run_next)
        else:
            waited = int((time.monotonic() - self._started) * 1000)
            QTimer.singleShot(max(0, self.min_ms - waited), self._fade)

    def _fade(self) -> None:
        win = self.window
        win.setWindowOpacity(0.0)
        self.show_window(win)
        out_anim = QPropertyAnimation(self.splash, b"windowOpacity", self)
        in_anim = QPropertyAnimation(win, b"windowOpacity", self)
        for anim, start, end in ((out_anim, 1.0, 0.0), (in_anim, 0.0, 1.0)):
            anim.setDuration(self.fade_ms)
            anim.setStartValue(start)
            anim.setEndValue(end)
            anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._anims = [out_anim, in_anim]
        in_anim.finished.connect(self._done)
        out_anim.start()
        in_anim.start()

    def _done(self) -> None:
        self.window.setWindowOpacity(1.0)
        self.splash.close()
        self.finished.emit(self.window)
