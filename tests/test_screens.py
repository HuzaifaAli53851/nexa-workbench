"""Start-up and navigation screens: splash, dashboard, language guide (offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from nexa import workbench as wb  # noqa: E402
from nexa.ui.splash import STARTUP_STEPS, StartupController  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait_until(app, cond, timeout_s: float = 20.0) -> None:
    end = time.monotonic() + timeout_s
    while not cond():
        assert time.monotonic() < end, "timed out"
        app.processEvents()
        time.sleep(0.005)


def run_startup(app, make_window, min_ms=0, fade_ms=0):
    got = []
    ctl = StartupController(make_window, min_ms=min_ms, fade_ms=fade_ms)
    ctl.finished.connect(got.append)
    ctl.start()
    wait_until(app, lambda: got)
    return ctl, got[0]


# ------------------------------------------------------------------ splash
def test_splash_shows_only_title_and_bar(app):
    ctl = StartupController(QWidget)
    s = ctl.splash
    assert s.title.text() == "Nexa"
    labels = [w for w in s.findChildren(QWidget) if w.isWindow() is False]
    assert set(labels) == {s.title, s.bar}                  # nothing else on it
    assert not s.bar.isTextVisible() and s.bar.height() <= 6
    assert s.windowFlags() & s.windowFlags().FramelessWindowHint
    s.close()


def test_splash_builds_tables_then_shows_window(app):
    ctl, win = run_startup(app, QWidget)
    assert ctl.done_steps == [name for name, _ in STARTUP_STEPS] + ["main window"]
    assert ctl.splash.bar.value() == ctl.splash.bar.maximum() == len(STARTUP_STEPS) + 1
    assert win is ctl.window and win.isVisible() and not ctl.splash.isVisible()
    # the caches the compiler uses are now warm
    assert "ll1" in wb._cache and "lr" in wb._cache
    assert all(f"states:{m}" in wb._cache for m in wb.LR_METHODS)
    win.close()


def test_splash_minimum_display_time(app):
    t0 = time.monotonic()
    _, win = run_startup(app, QWidget, min_ms=300, fade_ms=50)
    assert time.monotonic() - t0 >= 0.3
    win.close()
