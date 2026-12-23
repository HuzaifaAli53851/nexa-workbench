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


# --------------------------------------------------------------- dashboard
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QEnterEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from nexa.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def window(app):
    w = MainWindow()
    w.show()
    yield w
    w.close()
    w.deleteLater()


@pytest.fixture
def win(window):
    window.show_dashboard()
    return window


def test_splash_fades_into_dashboard(app):
    ctl, w = run_startup(app, MainWindow)
    assert w.current_page == "dashboard" and w.isVisible()
    assert w.dashboard.title.text() == "Nexa" and w.dashboard.subtitle.text() == "Compiler Workbench"
    w.close()


def test_dashboard_cards(win):
    d = win.dashboard
    assert [c.title.text() for c in d.cards] == ["Learn Nexa", "Open Compiler"]
    assert d.learn_card.description.text() == "Keywords, syntax and examples of the Nexa language"
    assert d.compiler_card.description.text() == "Write code, see tokens, DFA, parsers and parse trees"
    assert d.learn_card.geometry().right() < d.compiler_card.geometry().left()   # side by side


def test_cards_switch_pages_and_home_returns(win):
    QTest.mouseClick(win.dashboard.learn_card, Qt.LeftButton)
    assert win.current_page == "guide"
    QTest.mouseClick(win.guide.home_button, Qt.LeftButton)
    assert win.current_page == "dashboard"
    QTest.mouseClick(win.dashboard.compiler_card, Qt.LeftButton)
    assert win.current_page == "compiler"
    QTest.mouseClick(win.compiler_home_button, Qt.LeftButton)
    assert win.current_page == "dashboard"


def test_cards_work_from_keyboard(win):
    win.dashboard.compiler_card.setFocus()
    QTest.keyClick(win.dashboard.compiler_card, Qt.Key_Return)
    assert win.current_page == "compiler"


def test_every_page_but_dashboard_has_home_button(win):
    assert win.guide.home_button.text().endswith("Home")
    assert win.compiler_home_button.text().endswith("Home")
    assert not [b for b in win.dashboard.findChildren(type(win.guide.home_button)) if "Home" in b.text()]


def test_card_hover_effect(win):
    card = win.dashboard.learn_card
    assert not card.hovered
    QApplication.sendEvent(card, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    assert card.hovered and card.property("hover") is True
    QApplication.sendEvent(card, QEvent(QEvent.Leave))
    assert not card.hovered


def test_only_the_hovered_card_is_highlighted_on_start(app):
    w = MainWindow()
    w.show()
    app.processEvents()
    try:
        assert not any(c.hovered for c in w.dashboard.cards)   # initial focus is not a hover
    finally:
        w.close()


# ----------------------------------------------------------- language guide
from nexa.tokens import RESERVED_WORDS  # noqa: E402
from nexa.ui.guide_content import SECTIONS, all_examples, keywords_in_guide  # noqa: E402

GUIDE_SECTIONS = ["Program structure", "Data types", "Variables and assignment", "Input / Output",
                  "Arithmetic operators", "Relational operators", "Logical operators and TRUE / FALSE",
                  "Operator precedence", "Conditions", "Loops", "Functions", "Arrays", "Academic commands",
                  "Common mistakes"]


def test_guide_sections_in_order(win):
    assert [s.title for s in SECTIONS] == GUIDE_SECTIONS
    assert [win.guide.nav.item(i).text() for i in range(win.guide.nav.count())] == GUIDE_SECTIONS


def test_all_42_reserved_words_are_in_the_guide():
    assert len(RESERVED_WORDS) == 42
    assert RESERVED_WORDS <= keywords_in_guide()


def test_keyword_tables_have_the_four_columns():
    for s in SECTIONS:
        if s.key != "precedence":
            assert s.headers == ("Keyword", "Meaning", "Equivalent in C / Python", "Example"), s.key
            assert all(len(r) == 4 and all(r) for r in s.rows), s.key
    prec = next(s for s in SECTIONS if s.key == "precedence")
    assert [r[1] for r in prec.rows][-2:] == ["ALL", "ANY"] and prec.rows[0][1] == "( … )"


def test_every_section_has_a_try_it_example():
    for s in SECTIONS:
        assert any(e.runnable for e in s.examples), s.title


@pytest.mark.parametrize("section,example", all_examples(), ids=lambda x: getattr(x, "title", ""))
def test_guide_examples_have_the_stated_outcome(section, example):
    for method in ("LL(1)", "LALR(1)"):
        res = wb.run(example.code, method)
        if example.expect in ("ACCEPTED", "SEMANTIC"):    # SEMANTIC: parses; the type error comes later
            assert res.accepted, (method, res.diagnostics)
        else:
            assert not res.accepted and res.diagnostics[0].phase == example.expect, (method, res.diagnostics)


def test_try_it_opens_compiler_with_example(win):
    win.show_guide()
    box = win.guide.section_view("loops").examples[1]
    QTest.mouseClick(box.try_button, Qt.LeftButton)
    assert win.current_page == "compiler"
    assert win.editor.toPlainText() == box.example.code
    assert win.current_file is None and not win.editor.document().isModified()
    assert win.last_result.lex.ok and win.lexical.lex.ok        # the example was analysed


def test_every_try_it_button_loads_its_code(win):
    for view in win.guide.sections:
        for box in view.examples:
            assert (box.try_button is not None) == box.example.runnable
            if box.try_button:
                win.show_guide()
                box.try_button.click()
                assert win.current_page == "compiler" and win.editor.toPlainText() == box.example.code


def test_wrong_examples_are_labelled(win):
    boxes = [b for v in win.guide.sections for b in v.examples if not b.example.runnable]
    assert boxes and all(b.badge is not None and b.try_button is None for b in boxes)


def test_guide_search_filters_keywords(win):
    g = win.guide
    g.search.setText("COUNT")
    assert "COUNT" in g.visible_keywords()
    assert "SHOW" not in g.visible_keywords()
    assert not g.section_view("io").isVisibleTo(g) and g.nav.item(3).isHidden()
    g.search.setText("break")                         # matches the C/Python column
    assert g.visible_keywords() == ["EXIT"]
    g.search.setText("zzzz-no-such-thing")
    assert g.no_results.isVisibleTo(g) and "zzzz" in g.no_results.text()
    g.search.setText("")
    assert set(g.visible_keywords()) == keywords_in_guide() and not g.no_results.isVisibleTo(g)


def test_guide_nav_scrolls_to_section(win):
    win.show_guide()
    g = win.guide
    g.resize(1200, 700)
    QApplication.processEvents()
    g.show_section("arrays")
    assert g.scroll.verticalScrollBar().value() == min(g.section_view("arrays").y(),
                                                       g.scroll.verticalScrollBar().maximum())


def test_guide_is_built_on_first_use_and_by_the_startup_window(app):
    from nexa.ui.main_window import build_main_window
    w = MainWindow()
    try:
        assert not w.guide.built                       # cheap window when the guide is never opened
        w.show()
        w.show_guide()
        app.processEvents()
        assert w.guide.built and len(w.guide.sections) == len(SECTIONS)
    finally:
        w.close()
    w2 = build_main_window()
    try:
        assert w2.guide.built                          # what main.py builds behind the splash
    finally:
        w2.close()
