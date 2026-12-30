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
    from nexa.ui.theme import apply_theme
    application = QApplication.instance() or QApplication([])
    apply_theme(application)          # test with the real look: Fusion, light palette, style.qss
    return application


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


def test_splash_fades_into_dashboard(app, window):
    window.hide()
    window.show_dashboard()
    ctl, w = run_startup(app, lambda: window)          # the module's window, as main.py's would be
    assert w is window and w.current_page == "dashboard" and w.isVisible()
    assert w.windowOpacity() == 1.0 and not ctl.splash.isVisible()
    assert w.dashboard.title.text() == "Nexa" and w.dashboard.subtitle.text() == "Compiler Workbench"


def test_dashboard_cards(win):
    d = win.dashboard
    assert [c.title.text() for c in d.cards] == ["Learn Nexa", "Open Compiler", "Grammar Lab"]
    assert d.learn_card.description.text() == "Keywords, syntax and examples of the Nexa language"
    assert d.compiler_card.description.text() == "Write code, see tokens, DFA, parsers and parse trees"
    assert d.lab_card.description.text() == "Check left recursion, non-determinism and ambiguity"
    assert d.learn_card.geometry().right() < d.compiler_card.geometry().left()   # side by side
    assert d.compiler_card.geometry().right() < d.lab_card.geometry().left()


def test_cards_switch_pages_and_home_returns(win):
    QTest.mouseClick(win.dashboard.learn_card, Qt.LeftButton)
    assert win.current_page == "guide"
    QTest.mouseClick(win.guide.home_button, Qt.LeftButton)
    assert win.current_page == "dashboard"
    QTest.mouseClick(win.dashboard.compiler_card, Qt.LeftButton)
    assert win.current_page == "compiler"
    QTest.mouseClick(win.sidebar.buttons["dashboard"], Qt.LeftButton)     # Home is in the sidebar
    assert win.current_page == "dashboard"
    QTest.mouseClick(win.dashboard.lab_card, Qt.LeftButton)
    assert win.current_page == "lab"
    QTest.mouseClick(win.lab.home_button, Qt.LeftButton)
    assert win.current_page == "dashboard"
    win.show_compiler()
    QTest.mouseClick(win.sidebar.buttons["lab"], Qt.LeftButton)  # from the compiler page
    assert win.current_page == "lab"


def test_cards_work_from_keyboard(win):
    win.dashboard.compiler_card.setFocus()
    QTest.keyClick(win.dashboard.compiler_card, Qt.Key_Return)
    assert win.current_page == "compiler"


def test_every_page_but_dashboard_has_home_button(win):
    assert win.guide.home_button.text().endswith("Home")
    assert win.lab.home_button.text().endswith("Home")
    # the compiler page has no top bar of its own: Home is the sidebar's first entry, on every page
    for show in (win.show_compiler, win.show_guide, win.show_lab, win.show_dashboard):
        show()
        assert win.sidebar.isVisibleTo(win) and win.sidebar.buttons["dashboard"].text() == "Home"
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


def test_guide_is_built_on_first_use_and_by_the_startup_window(app, monkeypatch):
    from nexa.ui import main_window
    from nexa.ui.guide_page import GuidePage
    page = GuidePage()
    try:
        assert not page.built                          # cheap until it is first shown or used
        page.show()
        app.processEvents()
        assert page.built and len(page.sections) == len(SECTIONS)
    finally:
        page.close()

    class FakeWindow:                                   # build_main_window without a real window
        def __init__(self):
            self.guide = GuidePage()
    monkeypatch.setattr(main_window, "MainWindow", FakeWindow)
    assert main_window.build_main_window().guide.built  # what main.py builds behind the splash


# ------------------------------------------------------------- part 4: white theme
from PySide6.QtGui import QColor, QPalette, QTextCharFormat  # noqa: E402

from nexa.ui import theme  # noqa: E402
from nexa.ui.highlighter import COMMENT_COLOR, ERROR_COLOR, GROUP_STYLES, NexaHighlighter  # noqa: E402
from nexa.tokens import KEYWORD_CATEGORIES  # noqa: E402


def _luminance(color) -> float:
    return 0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()


def test_theme_is_light_even_in_windows_dark_mode(app):
    assert app.property("nexa_base_style").lower() == "fusion"
    pal = app.palette()
    for role in (QPalette.Window, QPalette.Base, QPalette.Button, QPalette.AlternateBase, QPalette.ToolTipBase):
        assert _luminance(pal.color(role)) > 0.9, role             # white / near-white surfaces
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        assert _luminance(pal.color(role)) < 0.3, role             # dark readable text
    assert pal.color(QPalette.Window).name().upper() == theme.BACKGROUND
    assert pal.color(QPalette.Highlight).name().upper() == theme.SELECTION
    assert "background: #FFFFFF" in app.styleSheet()


def test_stylesheet_has_no_dark_backgrounds():
    import re
    qss = re.sub(r"/\*.*?\*/", "", theme.STYLE_FILE.read_text(encoding="utf-8"), flags=re.S)
    checked = 0
    for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", qss):
        if "::handle" in selector:
            continue                       # scrollbar handles are grey bars, not surfaces
        for value in re.findall(r"background(?:-color)?\s*:\s*(#[0-9A-Fa-f]{6})", body):
            checked += 1
            assert (_luminance(QColor(value)) > 0.75
                    or value.upper() in (theme.PRIMARY, theme.PRIMARY_HOVER)), (selector.strip(), value)
    assert checked > 20


def test_every_visible_surface_is_light(window):
    """Walk every widget of all pages: no widget paints a dark background."""
    for show in (window.show_dashboard, window.show_guide, window.show_compiler, window.show_lab,
                 window.open_simulator):
        show()
        QApplication.processEvents()
    for w in window.findChildren(QWidget):
        if w.objectName() in ("tryButton", "primaryButton") or (hasattr(w, "isChecked") and w.isChecked()):
            continue                                                 # navy buttons by design
        color = w.palette().color(w.backgroundRole())
        if color.alpha() == 0:
            continue                                                 # transparent (e.g. scrollbars)
        assert _luminance(color) > 0.75, (type(w).__name__, w.objectName(), color.name())


def test_highlighter_colours_follow_the_lexer(app):
    from PySide6.QtWidgets import QPlainTextEdit
    edit = QPlainTextEdit()                 # a document needs a layout before formats apply
    doc = edit.document()
    hl = NexaHighlighter(doc)
    edit.setPlainText('NUM x := 12 ADD 3/ // note\nSHOW("hi")/ CHECK TRUE 12abc')
    app.processEvents()

    def fmt_at(line, col):
        block = doc.findBlockByNumber(line)
        for r in block.layout().formats():
            if r.start <= col < r.start + r.length:
                return QTextCharFormat(r.format)       # copy: the range is a temporary
        return QTextCharFormat()

    color = lambda line, col: fmt_at(line, col).foreground().color().name().upper()
    assert color(0, 0) == GROUP_STYLES["DATA_TYPE"][0]      # NUM
    assert fmt_at(0, 4).foreground().style() == Qt.NoBrush  # x: plain identifier
    assert color(0, 12) == GROUP_STYLES["ARITHMETIC_OP"][0]  # ADD
    assert color(0, 9) == GROUP_STYLES["INTEGER"][0]         # 12
    assert color(0, 20) == COMMENT_COLOR and fmt_at(0, 20).fontItalic()
    assert color(1, 0) == GROUP_STYLES["IO"][0]              # SHOW
    assert color(1, 5) == GROUP_STYLES["STRING"][0]          # "hi"
    assert color(1, 12) == GROUP_STYLES["CONDITION"][0]      # CHECK
    assert color(1, 18) == GROUP_STYLES["BOOLEAN"][0]        # TRUE
    err = fmt_at(1, 23)                                      # 12abc is a lexical error
    assert err.foreground().color().name().upper() == ERROR_COLOR
    assert err.underlineStyle() == QTextCharFormat.WaveUnderline
    assert hl.document() is doc


def test_every_keyword_group_has_a_highlight_colour():
    assert set(KEYWORD_CATEGORIES.values()) <= set(GROUP_STYLES)


def test_editor_and_examples_are_highlighted(window):
    assert isinstance(window.editor.highlighter, NexaHighlighter)
    assert all(isinstance(box.highlighter, NexaHighlighter)
               for view in window.guide.sections for box in view.examples)
    from PySide6.QtGui import QFont
    font = window.editor.font()         # Consolas on Windows; the offscreen test platform has no fonts
    assert font.pointSize() == theme.EDITOR_FONT_SIZE == 12
    assert font.family() == "Consolas" or font.styleHint() == QFont.Monospace
    assert window.editor.highlighter.document() is window.editor.document()


def test_dfa_uses_theme_colours_and_refits_until_zoomed(window):
    from nexa.ui import dfa_view
    assert dfa_view.C_USED_LINE.name().upper() == theme.PRIMARY
    assert dfa_view.C_ERR_LINE.name().upper() == theme.ERROR
    assert dfa_view.C_PATH_LINE.name().upper() == theme.ACCENT
    window.show_compiler()
    window.lexical.show_tab(window.lexical.DIAGRAM_TAB)        # the diagram lives in its own tab
    QApplication.processEvents()
    view = window.lexical.dfa
    view.resize(300, 200); QApplication.processEvents()
    small = view.transform().m11()
    view.resize(900, 600); QApplication.processEvents()
    assert view.transform().m11() > small            # still fitted after the window grows
    view.user_zoomed = True
    zoom = view.transform().m11()
    view.resize(500, 400); QApplication.processEvents()
    assert view.transform().m11() == zoom            # the user's zoom is kept
    view.user_zoomed = False


# ------------------------------------------------------------- Grammar Lab page
from nexa.grammar.analysis import AMBIGUOUS as LAB_AMBIGUOUS  # noqa: E402
from nexa.grammar.presets import CURRENT, ORIGINAL, preset_names  # noqa: E402
from nexa.ui.grammar_lab_page import OWN_GRAMMAR, TAB_TITLES  # noqa: E402


@pytest.fixture
def lab(window):
    window.show_lab()
    QApplication.processEvents()
    return window.lab


def _tree_leaves(item) -> list[str]:
    if item.childCount() == 0:
        return [] if item.text(0) == "ε" else [item.text(0)]
    return [s for i in range(item.childCount()) for s in _tree_leaves(item.child(i))]


def test_lab_layout_presets_and_tabs(lab):
    assert [lab.preset_box.itemText(i) for i in range(lab.preset_box.count())] == preset_names() + [OWN_GRAMMAR]
    assert lab.tab_titles == TAB_TITLES == ["Summary", "Left Recursion", "Left Factoring", "Ambiguity", "Transformed"]
    assert lab.report is not None                       # the first visit analyses the preset shown
    assert set(lab.check_cards) == {"Left recursion", "Non-determinism", "Ambiguity", "LL(1)",
                                    "LR(0)", "SLR(1)", "LALR(1)", "CLR(1)"}


@pytest.mark.parametrize("name", preset_names())
def test_lab_summary_cards_show_the_report(lab, name):
    lab.load_preset(name)
    assert lab.report.name == name and not lab.showing_error
    for check in lab.report.checks:
        card = lab.check_cards[check.name]
        assert card.status == check.status and card.reason.text() == check.reason
        assert card.badge.text() == {"ok": "OK", "problem": "PROBLEM", "possible": "POSSIBLY"}[check.status]
    assert lab.compare_box.isVisibleTo(lab) == (name == ORIGINAL)


def test_lab_v21_is_green_where_expected(lab):
    lab.load_preset(CURRENT)
    status = {n: c.status for n, c in lab.check_cards.items()}
    assert status == {"Left recursion": "ok", "Non-determinism": "ok", "Ambiguity": "ok", "LL(1)": "ok",
                      "LR(0)": "problem", "SLR(1)": "ok", "LALR(1)": "ok", "CLR(1)": "ok"}
    assert "188 conflict(s)" in lab.check_cards["LR(0)"].reason.text()
    assert not lab.trees_box.isVisibleTo(lab)


def test_lab_original_shows_the_comparison(lab):
    lab.load_preset(ORIGINAL)
    text = lab.compare_label.text()
    assert "FIRST/FIRST clashes: original 2, v2.1 0." in text and "LL(1) conflicts: original 2, v2.1 0." in text
    assert "LOOP_STMT" in lab.notes_label.text()


@pytest.mark.parametrize("name", ["Ambiguous expression", "Dangling else"])
def test_lab_ambiguity_tab_shows_both_trees(lab, name):
    lab.load_preset(name)
    lab.show_tab("Ambiguity")
    QApplication.processEvents()
    a = lab.report.ambiguity
    assert a.verdict == LAB_AMBIGUOUS and lab.amb_verdict.text() == "AMBIGUOUS"
    assert lab.trees_box.isVisibleTo(lab) and " ".join(a.sentence) in lab.amb_sentence.text()
    for view in lab.tree_views:
        assert _tree_leaves(view.topLevelItem(0)) == a.sentence      # each tree yields the sentence
    shapes = [view.topLevelItem(0) for view in lab.tree_views]
    assert _tree_leaves(shapes[0]) == _tree_leaves(shapes[1])


def test_lab_left_recursion_and_factoring_tabs(lab):
    lab.load_preset("Indirect left recursion")
    html = lab.lr_view.toPlainText()
    assert "INDIRECT: S => A => S" in html and "Substitute S into A" in html and "A' -> c A' | a d A' | ε" in html
    lab.load_preset("Common prefix")
    text = lab.factoring_view.toPlainText()
    assert "Factor 'ID' out of S" in text and "S' -> ASSIGN E | LPAREN RPAREN" in text


def test_lab_transformed_tab_and_copy(lab):
    lab.load_preset("Left-recursive expression")
    t = lab.report.transformed
    assert lab.transformed_text.toPlainText() == t.grammar.to_text()
    assert "0 conflicts" in lab.ll1_status.text() and not lab.ll1_conflicts.isVisibleTo(lab)
    model = lab.first_follow_view.model()
    assert [r[0] for r in model.rows] == t.grammar.nonterminals
    lab.copy_button.click()
    assert QApplication.clipboard().text() == t.grammar.to_text()
    lab.load_preset("Dangling else")
    assert "1 conflict(s) remain" in lab.ll1_status.text() and "ELSE" in lab.ll1_conflicts.toPlainText()


def test_lab_grammar_errors_are_clear_and_hide_old_results(lab):
    lab.load_preset("Common prefix")
    lab.editor.setPlainText("S -> a B\nthis line is wrong\nB -> b")
    assert lab.preset_box.currentText() == OWN_GRAMMAR
    lab.analyze_button.click()
    assert lab.showing_error and lab.report is None
    assert lab.error_label.text().startswith("GRAMMAR ERROR at line 2")
    assert lab.editor.textCursor().selectedText() == "this line is wrong"
    lab.editor.setPlainText("S -> a B | a C\nB -> b\nC -> c")
    lab.analyze_button.click()
    assert not lab.showing_error and not lab.error_label.isVisibleTo(lab)
    assert lab.report.name == "your own grammar"
    assert lab.report.factoring.grammar.rules["S"] == [("a", "S'")]
