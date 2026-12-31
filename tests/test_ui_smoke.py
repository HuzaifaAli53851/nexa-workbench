"""GUI smoke tests: the window follows the instructor's flow.

Runs headless (QT_QPA_PLATFORM=offscreen). Skipped when PySide6 is not installed.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from nexa import workbench as wb  # noqa: E402
from nexa.ui import theme  # noqa: E402
from nexa.lexer import TRANSITIONS, tokenize  # noqa: E402
from nexa.ui.dfa_view import StateNode  # noqa: E402
from nexa.ui.main_window import DEFAULT_SOURCE, EDITOR_DEFAULT_WIDTH, MainWindow, example_files  # noqa: E402
from nexa.ui.syntax_panel import PREFER_SHIFT_BANNER  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def app():
    from nexa.ui.theme import apply_theme
    application = QApplication.instance() or QApplication([])
    apply_theme(application)          # test with the real look: Fusion, light palette, style.qss
    return application


@pytest.fixture(scope="module")
def shared_window(app):
    """One MainWindow per module: building it is the slow part. `win` resets it before each test."""
    w = MainWindow()
    yield w
    w.close()
    w.deleteLater()


def reset_window(w: MainWindow) -> MainWindow:
    """Put a used window back into the state a fresh MainWindow() starts in."""
    w._debounce.stop()
    w.syntax.prefer_shift_box.setChecked(False)
    w.syntax.parser_box.setCurrentIndex(0)            # placeholder, no parser tabs
    w.syntax.states_view.search.setText("")
    w.lexical.only_used_box.setChecked(False)
    w.lexical.set_token_view("Table view")
    w.lexical.show_tab(w.lexical.TOKENS_TAB)
    w.sidebar.set_collapsed(False)
    w.set_code_visible(True)
    w.show_phase(1)
    w.simulator.pause()
    w.simulator.set_mode("Line by line")
    w.simulator.show_side_panel(True)
    total = sum(w.splitter.sizes())
    w.splitter.setSizes([EDITOR_DEFAULT_WIDTH, max(200, total - EDITOR_DEFAULT_WIDTH)])
    w.current_file = None
    w.editor.setPlainText(DEFAULT_SOURCE)
    w.editor.document().setModified(False)            # or load_file() would ask "Discard changes?"
    w.example_box.setCurrentIndex(0)
    w._update_title()
    w.refresh()
    w.show_dashboard()
    w.lexical.tokens_view.clearSelection()            # refresh() already cleared the DFA path
    return w


@pytest.fixture
def win(shared_window):
    return reset_window(shared_window)


def window_state(w: MainWindow) -> dict:
    return {
        "page": w.current_page, "method": w.syntax.method, "stack": w.syntax.stack.currentIndex(), "tabs": w.syntax.tab_titles(),
        "prefer_shift": (w.syntax.prefer_shift_box.isChecked(), w.syntax.prefer_shift_box.isHidden(),
                         w.syntax.prefer_shift_banner.isHidden()),
        "source": w.editor.toPlainText(), "modified": w.editor.document().isModified(),
        "file": w.current_file, "example": w.example_box.currentIndex(), "title": w.windowTitle(),
        "tokens": w.lexical.tokens_view.model().rowCount(), "only_used": w.lexical.only_used_box.isChecked(),
        "token_view": w.lexical.token_view_mode, "stream": w.lexical.stream_text(),
        "dfa_path": list(w.lexical.dfa.path), "path_label": w.lexical.path_label.text(),
        "debounce": w._debounce.isActive(),
        "lexical_tab": w.lexical.tabs.currentIndex(), "lexical_titles": w.lexical.tab_titles(),
        "sim": (w.simulator.mode, w.simulator.timer.isActive(), w.simulator.side.isHidden()),
        "phase": (w.current_phase, w.phase_stack.currentIndex(), w.code_visible, w.parser_row.isHidden()),
        "badges": [w.phase_bar.badge(n) for n in range(1, 7)], "sidebar": (w.sidebar.collapsed, w.sidebar.current),
    }


def test_reset_window_matches_fresh_window(shared_window):
    """Guards the shared-window fixture: a used-then-reset window must equal a new one."""
    w = shared_window
    w.load_file(EXAMPLES / "02_condition.nx")
    select_parser(w, "LR(0)")
    w.syntax.prefer_shift_box.setChecked(True)
    w.lexical.only_used_box.setChecked(True)
    w.lexical.view_buttons.button(1).click()
    w.lexical.show_tab(w.lexical.DIAGRAM_TAB)
    w.open_simulator(2)
    w.simulator.set_mode("Overall")
    w.simulator.next()
    w.simulator.steps_btn.click()
    w.show_phase(3)
    w.set_code_visible(False)
    w.sidebar.set_collapsed(True)
    w.show_compiler()
    w.editor.setPlainText("BEGIN #")
    reset_window(w)
    fresh = MainWindow()
    try:
        assert window_state(w) == window_state(fresh)
    finally:
        fresh.close()
        fresh.deleteLater()


def select_parser(win, method):
    win.syntax.parser_box.setCurrentText(method)   # emits method_changed -> refresh


def test_window_builds_with_placeholder(win):
    assert win.syntax.method is None
    assert win.syntax.stack.currentIndex() == 0
    assert win.syntax.placeholder.text().startswith("Choose a parser above")
    assert win.syntax.tabs.count() == 0      # no parser tabs before a parser is chosen
    assert win.lexical.tokens_view.model().rowCount() > 0   # tokens are live from the start


@pytest.mark.parametrize("path", example_files(), ids=lambda p: p.name)
def test_each_example_fills_tokens_table(win, path):
    win.load_file(path)
    expected = len(tokenize(path.read_text(encoding="utf-8")).tokens)
    assert win.lexical.tokens_view.model().rowCount() == expected


def test_sample_combo_lists_every_example(win):
    labels = [win.example_box.itemText(i) for i in range(win.example_box.count())]
    assert len(labels) == 1 + len(example_files())
    assert "invalid/lexical_errors.nx" in labels


def test_typing_invalid_text_shows_lexical_error(win):
    win.editor.setPlainText("BEGIN #")
    assert win._debounce.isActive()           # typing only schedules a refresh ...
    win.refresh()                             # ... which we trigger directly instead of waiting
    assert not win._debounce.isActive()
    errs = win.lexical.lex.errors
    assert len(errs) == 1 and errs[0].phase == "LEXICAL" and (errs[0].line, errs[0].column) == (1, 7)
    assert win.lexical.errors_view.model().rowCount() == 1
    assert "1 lexical error" in win.lexical.errors_status.text()
    assert win.lexical.tab_titles()[win.lexical.ERRORS_TAB] == "Errors (1)"
    assert win.lexical.header.status.text() == "2 tokens, 1 lexical error"
    assert win.lexical.dfa.node_color("SERR") == "error"


def test_clean_code_says_no_lexical_errors(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    assert win.lexical.errors_status.text() == "No lexical errors"


def test_ll1_accepts_basic_example(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "LL(1)")
    assert win.syntax.stack.currentIndex() == 2
    assert win.syntax.status_label.text().startswith("ACCEPTED")
    assert win.syntax.tab_titles() == ["Grammar", "FIRST/FOLLOW", "LL(1) Table",
                                       "Trace", "Parse Tree", "Conflicts (0)"]   # AST: phase 3
    assert win.syntax.trace_view.model().rows[-1][3] == "Accept"
    assert win.syntax.tree.topLevelItemCount() == 1


def test_ll1_reparses_on_edit(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "LL(1)")
    win.editor.setPlainText(win.editor.toPlainText().replace("20/", "20"))   # drop a terminator
    win.refresh()
    assert win.syntax.status_label.text().startswith("REJECTED")
    assert "SYNTAX ERROR at line" in win.syntax.detail_label.text()


def test_lexical_errors_block_parsing(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    select_parser(win, "LL(1)")
    assert win.syntax.stack.currentIndex() == 1
    assert win.syntax.status_label.text() == "Not run: fix the 4 lexical error(s) first (phase 1)"
    assert win.syntax.lexerr_view.model().rowCount() == len(win.lexical.lex.errors) > 0
    assert win.last_result.parse is None


def test_lr0_shows_188_conflicts(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "LR(0)")
    assert win.syntax.conflict_count == 188
    assert "Conflicts (188)" in win.syntax.tab_titles()
    assert win.syntax.conflict_view.model().rowCount() == 188
    assert "188 conflict" in win.syntax.table_caption.text()


@pytest.mark.parametrize("method", ["LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"])
def test_lr_tabs(win, method):
    select_parser(win, method)
    titles = win.syntax.tab_titles()
    assert titles[0] == "Grammar" and "LR States" in titles and "ACTION/GOTO" in titles
    assert "Trace" in titles and "Parse Tree" in titles
    assert win.syntax.tabs.tabToolTip(titles.index("Trace")).startswith("Stack Trace")
    assert titles == ["Grammar", "FIRST/FOLLOW", "ACTION/GOTO", "LR States", "Trace",
                      "Parse Tree", f"Conflicts ({len(wb.lr_tables()[method].conflicts)})"]
    n = len(wb.lr_tables()[method].states)
    assert win.syntax.states_view.state_list.count() == n
    assert win.syntax.table_view.model().rowCount() == n


@pytest.mark.parametrize("method", ["SLR(1)", "CLR(1)", "LALR(1)"])
def test_lr_parsers_accept_and_fill_trace_and_tree(win, method):
    win.load_file(EXAMPLES / "02_condition.nx")
    select_parser(win, method)
    syn = win.syntax
    assert syn.status_label.text().startswith("ACCEPTED")
    trace = syn.trace_view.model()
    assert trace.rowCount() == len(win.last_result.parse.steps) > 0
    assert trace.rows[0][1] == "0" and trace.rows[0][3].startswith("Shift to state")
    assert trace.rows[-1][3] == "Accept"
    assert syn.tree.topLevelItem(0).text(0) == "Program"


def test_lr_live_reparse_on_edit(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "LALR(1)")
    assert win.syntax.status_label.text().startswith("ACCEPTED")
    win.editor.setPlainText(win.editor.toPlainText().replace("20/", "20"))   # drop a terminator
    win.refresh()   # what the debounce timer calls after an edit
    assert win.syntax.status_label.text().startswith("REJECTED")
    assert "SYNTAX ERROR at line" in win.syntax.detail_label.text()
    assert win.syntax.trace_view.model().rows[-1][3].startswith("ERROR:")


def test_lr0_conflict_error_and_prefer_shift_demo(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "SLR(1)")
    assert win.syntax.prefer_shift_box.isHidden()             # checkbox only for LR(0)
    select_parser(win, "LR(0)")
    syn = win.syntax
    assert not syn.prefer_shift_box.isHidden() and not syn.prefer_shift_box.isChecked()
    assert syn.prefer_shift_banner.isHidden()
    assert syn.status_label.text().startswith("REJECTED")
    assert "GRAMMAR ERROR" in syn.detail_label.text() and "LR(0) conflict in state" in syn.detail_label.text()

    syn.prefer_shift_box.setChecked(True)                      # re-parses through options_changed
    assert win.last_result.prefer_shift
    assert not syn.prefer_shift_banner.isHidden()
    assert syn.prefer_shift_banner.text() == PREFER_SHIFT_BANNER
    assert "prefer-shift demo" in syn.status_label.text()
    assert any("preferring SHIFT" in r[3] for r in syn.trace_view.model().rows)

    select_parser(win, "SLR(1)")                               # demo never leaks into other methods
    assert not win.last_result.prefer_shift and syn.prefer_shift_banner.isHidden()


def test_lr_states_search(win):
    select_parser(win, "CLR(1)")
    sv = win.syntax.states_view
    sv.search.setText("I12")
    assert sv.state_list.count() == 1
    assert sv.items_text.toPlainText().startswith("I12")
    sv.search.setText("")
    assert sv.state_list.count() == 813


def test_back_to_placeholder_hides_tabs(win):
    select_parser(win, "LL(1)")
    win.syntax.parser_box.setCurrentIndex(0)
    assert win.syntax.tabs.count() == 0 and win.syntax.stack.currentIndex() == 0


def test_dfa_has_one_node_per_state(win):
    nodes = [i for i in win.lexical.dfa.scene().items() if isinstance(i, StateNode)]
    assert sorted(n.name for n in nodes) == sorted(TRANSITIONS)
    assert len(win.lexical.dfa.edges) == len(wb.dfa_edges())


def test_dfa_token_click_highlights_path(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    view = win.lexical.tokens_view
    row = next(i for i, t in enumerate(win.lexical.lex.tokens) if t.lexeme == "age")
    view.setCurrentIndex(view.model().index(row, 0))
    assert win.lexical.dfa.path == ["S0", "SID", "SID", "SID"]
    assert win.lexical.path_label.full_text == "age: S0 -> SID x3 -> accept ID"
    assert win.lexical.dfa.node_color("SID") == "path"
    assert win.lexical.dfa.node_color("SCHAR") == "idle"


def test_dfa_only_used_states(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.lexical.only_used_box.setChecked(True)
    dfa = win.lexical.dfa
    assert dfa.nodes["SID"].isVisible() and not dfa.nodes["SCHAR"].isVisible()
    assert not dfa.edges[("SCHAR", "SCHAR_BODY")].isVisible()
    win.lexical.only_used_box.setChecked(False)
    assert dfa.nodes["SCHAR"].isVisible()


def test_window_closes_without_crash(tmp_path):
    """Regression: a scene.addPath() item was freed twice at exit (segfault on close)."""
    import subprocess
    import sys
    script = tmp_path / "close.py"
    script.write_text("\n".join([
        "from PySide6.QtWidgets import QApplication",
        "from nexa.ui.main_window import MainWindow",
        "app = QApplication([])",
        "w = MainWindow(); w.show(); app.processEvents()",
        "w.syntax.parser_box.setCurrentText('LL(1)'); app.processEvents()",
        "w.close()",
    ]))
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(root))
    proc = subprocess.run([sys.executable, str(script)], cwd=root, env=env, timeout=120)
    assert proc.returncode == 0


# ------------------------------------------------------------------ tokens panel
@pytest.mark.parametrize("path", example_files(), ids=lambda p: p.name)
def test_token_columns_are_not_cut_off(win, path):
    """Every column except the stretched last one is wider than its longest text."""
    win.load_file(path)
    view = win.lexical.tokens_view
    model, cell_fm = view.model(), view.fontMetrics()
    head_fm = view.horizontalHeader().fontMetrics()
    for c, title in enumerate(model.headers[:-1]):
        need = max([head_fm.horizontalAdvance(title)] + [cell_fm.horizontalAdvance(r[c]) for r in model.rows])
        assert view.columnWidth(c) >= need + 16, (title, view.columnWidth(c), need)


def test_token_view_toggle_and_stream(win):
    lex = win.lexical
    assert lex.token_view_mode == "Table view"
    assert [b.text() for b in lex.view_buttons.buttons()] == ["Table view", "Stream view"]
    win.load_file(EXAMPLES / "01_basic.nx")
    lex.view_buttons.button(1).click()
    assert lex.token_view_mode == "Stream view" and lex.token_stack.currentWidget() is lex.stream_view
    assert lex.stream_text() == wb.token_stream_text(lex.lex.tokens)
    assert "3 | <NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>" in lex.stream_text()
    lex.view_buttons.button(0).click()
    assert lex.token_stack.currentWidget() is lex.tokens_view


def test_stream_view_updates_live_and_keeps_pairs_together(win):
    win.lexical.set_token_view("Stream view")
    win.editor.setPlainText('BEGIN\nTEXT student_marks := "a b"/\nFINISH')
    win.refresh()
    text = win.lexical.stream_text()
    assert '2 | <TEXT> <ID, student_marks> <ASSIGN> <STR_LIT, "a b"> <TERMINATOR>' in text
    shown = win.lexical.stream_view.document().toRawText()   # toPlainText() turns NBSP into spaces
    assert '<STR_LIT,\u00a0"a\u00a0b">' in shown          # wrapping never splits a pair
    assert win.lexical.token_view_mode == "Stream view"     # the chosen view survives a refresh


def test_click_in_stream_shows_dfa_path(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    lex = win.lexical
    lex.set_token_view("Stream view")
    span = next(s for s in wb.token_stream_layout(lex.lex.tokens)[1]
                if lex.lex.tokens[s.token_index].lexeme == "age")
    cur = lex.stream_view.textCursor()
    block = lex.stream_view.document().findBlockByNumber(span.row)
    cur.setPosition(block.position() + span.start + 2)
    lex.stream_view.setTextCursor(cur)
    assert lex.dfa.path == ["S0", "SID", "SID", "SID"]
    assert lex.path_label.full_text == "age: S0 -> SID x3 -> accept ID"


def test_ast_is_on_the_phase_3_page_after_an_accepted_parse(win):
    select_parser(win, "LALR(1)")
    win.load_file(EXAMPLES / "03_array_function.nx")
    sem = win.semantic
    assert win.phase_pages[3] is sem and sem.stack.currentIndex() == 1
    assert sem.tab_titles()[:3] == ["AST", "Symbols", "Errors (0)"]
    assert "AST" not in win.syntax.tab_titles() and "Symbols" not in win.syntax.tab_titles()
    top = sem.ast_tree.topLevelItem(0)
    assert top.text(0) == "Program" and top.child(0).text(0) == "items[0]: FunctionDecl NUM SUM_TWO"
    assert top.child(0).text(2) == "3:1"
    ret = top.child(0).child(2).child(0).child(0)        # body > GIVE > first ADD second: typed NUM
    assert ret.text(0) == "value: BinaryOp ADD" and ret.text(1) == "NUM"
    win.editor.setPlainText("BEGIN\nNUM x := 5 - 3/\nFINISH")      # rejected: the page says why
    win.refresh()
    assert sem.stack.currentIndex() == 0 and sem.ast_tree.topLevelItemCount() == 0
    assert "rejected" in sem.reason.text() and "phase 2" in sem.reason.text()
    assert sem.header.status.text() == "Not run: the parser rejected the program"


def test_phase_3_without_a_parser_says_choose_one(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    sem = win.semantic
    assert sem.stack.currentIndex() == 0 and sem.reason.text().startswith("Choose a parser above")
    assert sem.header.status.text() == "No parser chosen"


def test_phase_3_has_the_six_tabs(win):
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "01_basic.nx")
    sem = win.semantic
    assert sem.tab_titles()[:2] == ["AST", "Symbols"]
    assert sem.tab_titles()[3:] == ["SDD", "Annotated Tree", "TAC"]
    assert [sem.tabs.tabToolTip(i).split(" (")[0] for i in range(6)] == [
        "Abstract Syntax Tree", "Symbol Table", "Semantic Errors", "SDD Rules", "Annotated Parse Tree",
        "Three-Address Code"]
    assert all(sem.tabs.isTabEnabled(i) for i in range(6))


def test_symbol_table_tab_scopes_rows_and_highlights(win):
    select_parser(win, "CLR(1)")
    win.load_file(EXAMPLES / "03_array_function.nx")
    sem = win.semantic
    assert win.syntax.status_label.text() == "ACCEPTED   (CLR(1))"
    assert sem.header.status.text() == "0 semantic errors, 0 warnings; 24 TAC instructions   (CLR(1))"
    titles = sem.tab_titles()
    assert titles.index("Symbols") == titles.index("AST") + 1
    view = sem.symbol_view
    assert view.scope_names == ["global  (4)", "function SUM_TWO  (2)", "function DISPLAY_MESSAGE  (0)"]
    model = view.table.model()
    assert [model.headerData(c, Qt.Horizontal) for c in range(model.columnCount())] == [
        "Name", "Kind", "Type", "Width", "Offset", "Scope", "Level", "Declared", "Size/Params", "Init", "Used at"]
    assert model.rowCount() == 6
    view.select_scope("function SUM_TWO")              # the scope tree filters the table
    assert [view.table.model().index(r, 0).data() for r in range(view.table.model().rowCount())] == ["first", "second"]
    view.select_scope("global")
    row = [s.name for s in view.shown].index("scores")
    win.set_code_visible(False)                         # a click shows the hidden code
    view.table.setCurrentIndex(view.table.model().index(row, 0))
    marks = win.editor.highlighted_spans()
    assert marks[0] == (13, 11, "scores") and len(marks) == 7 and {m[2] for m in marks} == {"scores"}
    assert win.editor.textCursor().blockNumber() + 1 == 13 and win.code_visible   # jumped to the declaration


def test_semantic_errors_in_status_and_error_list(win):
    select_parser(win, "LL(1)")
    win.editor.setPlainText("BEGIN\nSHOW(ghost)/\nNUM u/\nSHOW(u)/\nEXIT/\nFINISH")
    win.refresh()
    sem, lex = win.semantic, win.lexical
    assert win.syntax.status_label.text() == "ACCEPTED   (LL(1))"
    assert sem.header.status.text() == "2 semantic errors, 1 warning   (LL(1))"
    assert sem.tab_titles()[sem.ERRORS_TAB] == "Errors (3)"
    assert sem.tabs.tabBar().tabData(sem.ERRORS_TAB) == "error"
    model = sem.errors_view.model()
    rows = [[model.index(r, c).data() for c in range(4)] for r in range(model.rowCount())]
    assert rows == [
        ["SEMANTIC", "2", "6", "undeclared identifier 'ghost': it is not declared in this scope or in any enclosing scope"],
        ["SEMANTIC", "4", "6", "Warning: 'u' is read before any value is assigned to it (declared at line 3 without a value)"],
        ["SEMANTIC", "5", "1", "EXIT is only allowed inside a REPEAT or COUNT loop"],
    ]
    assert lex.errors_status.text() == "No lexical errors"           # phase 1 lists lexical errors only
    sem.errors_view.clicked.emit(model.index(2, 0))
    assert win.editor.textCursor().blockNumber() + 1 == 5
    win.editor.setPlainText("BEGIN\nNUM x := 1/\nCHECK (TRUE) { NUM x := 2/ }\nFINISH")
    win.refresh()
    assert sem.header.status.text() == "0 semantic errors, 1 warning; 3 TAC instructions   (LL(1))"
    assert sem.tabs.tabBar().tabData(sem.ERRORS_TAB) == "warn"


# ------------------------------------------------------------------ DFA simulation (its own page)
def sim_rows(sim):
    m = sim.table.model()
    return [[m.index(r, c).data() for c in range(m.columnCount())] for r in range(m.rowCount())]


def press(widget, key):
    from PySide6.QtTest import QTest
    QTest.keyClick(widget, key)
    QApplication.processEvents()


def test_toolbar_and_diagram_tab_open_the_simulator_on_the_cursor_line(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.show_compiler()
    win.editor.go_to(5, 3)
    win.sidebar.buttons["simulator"].click()               # Tools > DFA Simulator
    sim = win.simulator
    assert win.current_page == "simulator" and sim.mode == "Line by line" and sim.line == 5 and sim.index == -1
    sim.back_btn.click()
    assert win.current_page == "compiler"
    win.editor.go_to(3, 1)
    win.lexical.sim_button.click()
    assert win.current_page == "simulator" and sim.line == 3


def test_dfa_sim_line_by_line_steps(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(3)                                    # NUM age := 20/
    sim, dfa = win.simulator, win.simulator.dfa
    assert sim.mode == "Line by line" and sim.mode_buttons.button(0).isChecked()
    assert sim.index == -1 and len(sim.steps) == 14
    assert [sim.table.model().headerData(c, Qt.Horizontal) for c in range(6)] == [
        "Col", "Char", "Class", "From", "To", "Action"]
    assert dfa.node_color("S0") == "current" and sim.what.text().startswith("Nothing read yet")
    sim.next_btn.click()                                     # 'N': S0 -> SID
    assert sim.index == 0 and dfa.node_color("SID") == "current" and dfa.sim.edge == ("S0", "SID")
    assert sim.table.currentIndex().row() == 0
    assert sim.progress.text() == "Step 1 / 14 - line 3"
    assert sim.what.text() == "Reading 'N' (a letter). State S0 → SID: reading an identifier or keyword."
    for _ in range(2):
        sim.next_btn.click()                                 # 'U', 'M': keyword
    assert "'NUM' is a reserved word, so token <NUM> recognized. Back to S0." in sim.what.text()
    assert sim.tokens_found == ["<NUM>"]
    sim.next_btn.click()                                     # space: skip
    sim.next_btn.click()                                     # 'a': S0 -> SID, SID visited before
    assert dfa.node_color("SID") == "current" and dfa.node_color("S0") == "visited"
    sim.prev_btn.click()
    assert sim.index == 3 and dfa.node_color("S0") == "current" and dfa.sim.edge is None
    sim.end_btn.click()
    assert sim.index == 13 and dfa.node_color("SSLASH") == "current"
    assert " ".join(sim.tokens_found) == "<NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>"
    assert sim.table.currentIndex().row() == 13
    sim.reset_btn.click()
    assert sim.index == -1 and dfa.node_color("S0") == "current"
    assert sim.tokens_found == [] and sim.tokens_view.toPlainText() == "(none yet)"


def test_dfa_sim_keyboard_steps_and_the_explanation_changes(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.resize(1366, 768)
    win.open_simulator(3)
    sim = win.simulator
    win.activateWindow()
    sim.setFocus()
    QApplication.processEvents()
    texts = [sim.what.text()]
    for _ in range(5):
        press(sim, Qt.Key_Right)
        texts.append(sim.what.text())
    assert sim.index == 4
    assert all(a != b for a, b in zip(texts, texts[1:]))     # a new sentence for every step
    press(sim, Qt.Key_Left)
    assert sim.index == 3 and sim.what.text() == texts[4]
    press(sim, Qt.Key_End)
    assert sim.index == len(sim.steps) - 1
    press(sim, Qt.Key_Home)
    assert sim.index == -1
    press(sim, Qt.Key_Space)
    assert sim.timer.isActive()
    press(sim, Qt.Key_Space)
    assert not sim.timer.isActive()
    # Back returns to the compiler with the same code
    code = win.editor.toPlainText()
    sim.back_btn.click()
    assert win.current_page == "compiler" and win.editor.toPlainText() == code


def test_dfa_sim_current_character_is_marked_on_the_big_line(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(3)
    sim = win.simulator
    for _ in range(6):
        sim.next()                                           # 'g' of age is current, 'a' is the lexeme so far
    text = sim.line_view.text().replace("\u200b", "")       # break opportunities between characters
    assert "text-decoration:underline\">g</span>" in text
    assert f"color:#9CA3AF\">N</span>" in text              # already read: greyed


def test_dfa_sim_play_pause_and_speed(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(2)
    sim = win.simulator
    sim.speed.setValue(10)
    assert sim.timer.interval() == 100
    sim.play_btn.click()
    assert sim.timer.isActive() and sim.play_btn.text() == "❚❚  Pause"
    sim._tick()
    sim._tick()
    assert sim.index == 1
    sim.play_btn.click()
    assert not sim.timer.isActive() and sim.play_btn.text() == "▶  Play"
    sim.play_btn.click()
    for _ in range(10):
        sim._tick()
    assert sim.index == 4 and not sim.timer.isActive()       # BEGIN has 5 steps: stops at the end
    sim.back_btn.click()
    assert not sim.timer.isActive()


def test_dfa_sim_overall_mode_crosses_lines(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(1)
    sim, dfa = win.simulator, win.simulator.dfa
    sim.mode_buttons.button(1).click()
    assert sim.mode == "Overall" and len(sim.steps) == len(win.editor.toPlainText())
    assert sim.table.model().headerData(0, Qt.Horizontal) == "Line"
    sim.line_spin.setValue(2)                                # jumps to the first step of line 2
    assert (sim.current_step.line, sim.current_step.column) == (2, 1)
    assert sim.progress.text() == f"Step {sim.index + 1} / {len(sim.steps)} - line 2"
    for _ in range(5):
        sim.next_btn.click()                                 # E G I N, then the newline
    assert sim.current_step.is_newline and sim.current_step.line == 2
    assert sim.what.text().startswith("End of line 2: the newline is skipped")
    sim.next_btn.click()                                     # no stop: straight into line 3
    assert (sim.current_step.line, sim.current_step.column) == (3, 1)
    assert sim.progress.text().endswith("- line 3") and sim.line_spin.value() == 3
    assert dfa.node_color("SID") == "current" and "UM&nbsp;age" in sim.line_view.text().replace("\u200b", "")
    assert "<BEGIN>" in sim.tokens_found
    # switching back keeps the character: line 3, column 1
    sim.set_mode("Line by line")
    assert sim.line == 3 and sim.index == 0 and len(sim.steps) == 14


def test_line_summary_uses_token_pairs_and_opens_the_simulator(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.show_compiler()
    lex = win.lexical
    lex.show_tab(lex.SUMMARY_TAB)
    m = lex.summary.table.model()
    rows = [[m.index(r, c).data() for c in range(4)] for r in range(m.rowCount())]
    assert rows[2] == ["3", "<NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>",
                       "S0 SID SASSIGN SASSIGN_END SINT SSLASH", ""]
    assert rows[6][:2] == ["7", "<FINISH>"]   # after FINISH: the "// expected output:" comment block
    win.simulator.set_mode("Overall")
    lex.summary.table.clicked.emit(m.index(3, 1))            # a click on line 4
    sim = win.simulator
    assert win.current_page == "simulator"
    assert sim.mode == "Line by line" and sim.line == 4 and sim.mode_buttons.button(0).isChecked()
    assert sim.line_spin.value() == 4 and sim.steps[0].line == 4
    # edge counts on the diagram and visit counts on hover
    edge = sim.dfa.edges[("SID", "SID")]
    assert edge.count_item.isVisible() and edge.count_item.text() == f"×{sim.run.edge_counts[('SID', 'SID')]}"
    assert not sim.dfa.edges[("SDOT", "SDEC")].count_item.isVisible()
    assert f"Visited {sim.run.state_visits['SID']} time(s)" in sim.dfa.nodes["SID"].toolTip()


def test_dfa_sim_error_step_is_red_and_explained(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    lex = win.lexical
    assert lex.summary.table.model().data(lex.summary.table.model().index(1, 3), Qt.BackgroundRole) is not None
    lex.summary.pick_row(1)                                  # NUM a := 12abc/
    sim = win.simulator
    err = next(i for i, s in enumerate(sim.steps) if s.kind == "error")
    sim.go_to(err - 1)
    assert sim.dfa.node_color("SBADNUM") == "current"
    sim.next_btn.click()
    assert sim.dfa.node_color("SBADNUM") == "stuck"
    assert "ERROR: '12abc' - a letter cannot follow a number (state SBADNUM)." in sim.what.text()
    m = sim.table.model()
    assert m.data(m.index(err, 5)) == "ERROR: malformed numeric literal '12abc'"
    assert QColor(m.data(m.index(err, 0), Qt.BackgroundRole)).name() == theme.ERROR_BG.lower()
    sim.next_btn.click()                                     # recovery: '/' is read from S0 again
    assert sim.dfa.node_color("SSLASH") == "current" and sim.dfa.node_color("SBADNUM") == "visited"


def test_simulator_follows_edits_made_on_the_compiler_page(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(3)
    win.simulator.next()
    win.simulator.back_btn.click()
    win.editor.setPlainText("NUM x := 1/")
    win.open_simulator(1)
    assert win.simulator.source == "NUM x := 1/" and win.simulator.index == -1
    assert len(win.simulator.steps) == len("NUM x := 1/")


def test_simulator_side_panel_collapses(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(3)
    sim = win.simulator
    sim.steps_btn.click()
    assert sim.side.isHidden()
    sim.steps_btn.click()
    assert not sim.side.isHidden()


def test_token_click_shows_its_path_in_the_diagram_tab(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    lex = win.lexical
    lex.tokens_view.setCurrentIndex(lex.tokens_view.model().index(2, 0))    # 'age'
    assert lex.dfa.sim is None and lex.dfa.path == ["S0", "SID", "SID", "SID"]
    assert lex.dfa.node_color("SID") == "path"
    assert lex.path_label.full_text.startswith("age") or "age" in lex.path_label.full_text


# ------------------------------------------------------------------ layout
def test_phase_bar_opens_each_phase_beside_the_same_editor(win):
    from nexa.ui.phases import PHASES
    win.load_file(EXAMPLES / "01_basic.nx")
    editor, text = win.editor, win.editor.toPlainText()
    for ph in PHASES:
        win.phase_bar.steps[ph.number].click()
        assert win.current_page == "compiler" and win.current_phase == ph.number
        assert win.phase_stack.currentWidget() is win.phase_pages[ph.number]
        assert win.phase_bar.steps[ph.number].isChecked() and win.sidebar.current == ph.key
        assert win.parser_row.isVisibleTo(win) == (ph.number in (2, 3))       # one parser for 2 and 3
        assert win.editor is editor and editor.isVisibleTo(win) and editor.toPlainText() == text
        assert win.splitter.widget(0) is win.code_panel and editor.parent() is win.code_panel
    assert len(win.findChildren(type(editor))) == 1                           # never a second editor


def test_dashboard_open_compiler_starts_at_phase_1(win):
    win.show_phase(2)
    win.show_dashboard()
    win.dashboard.compiler_card.clicked.emit()
    assert win.current_page == "compiler" and win.current_phase == 1


def test_hide_code_and_ctrl_e_keep_text_and_width(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    win.show_phase(1)
    at_laptop_size(win)
    assert win.code_action.shortcut().toString() == "Ctrl+E" and win.code_action in win.actions()
    total = sum(win.splitter.sizes())
    win.splitter.setSizes([500, total - 500])                                 # the user drags the divider
    win.code_button.click()
    assert not win.code_visible and win.code_panel.isHidden() and win.code_button.text() == "Show code"
    win.show_phase(2)
    assert win.code_panel.isHidden()                                          # hidden on every phase page
    win.code_action.trigger()                                                 # what Ctrl+E does
    QApplication.processEvents()
    assert win.code_visible and win.splitter.sizes()[0] == 500
    assert win.editor.toPlainText() == (EXAMPLES / "01_basic.nx").read_text(encoding="utf-8")


def test_error_click_shows_the_hidden_code_and_jumps(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    win.show_phase(1)
    win.set_code_visible(False)
    lex = win.lexical
    first = lex.diagnostics[0]
    lex.errors_view.clicked.emit(lex.errors_view.model().index(0, 0))
    cur = win.editor.textCursor()
    assert win.code_visible and (cur.blockNumber() + 1, cur.positionInBlock() + 1) == (first.line, first.column)


def test_phase_badges_match_the_results(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    assert win.phase_bar.badge(1) == "✗ 4" and win.phase_bar.badge(2) == "–"
    assert [win.phase_bar.badge(n) for n in (4, 5, 6)] == ["soon"] * 3
    select_parser(win, "LALR(1)")
    win.load_file(EXAMPLES / "invalid" / "missing_terminator.nx")
    assert win.phase_bar.badge(1) == "✓" and win.phase_bar.badge(2) == "✗ 1" and win.phase_bar.badge(3) == "–"
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "invalid" / "semantic_errors.nx")
    assert win.phase_bar.badge(2) == "✓" and win.phase_bar.badge(3) == "✗ 13"
    assert win.sidebar.buttons["phase3"].badge == "✗ 13"
    win.show_phase(2)                                                       # live on every page
    win.editor.setPlainText("BEGIN\nNUM x := 1/\nFINISH\n")
    win.refresh()
    assert win.phase_bar.badge(3) == "✓"


def test_long_file_path_does_not_widen_the_editor_column(win):
    win.load_file(EXAMPLES / "03_array_function.nx")
    label = win.file_label
    assert label.full_text.endswith("03_array_function.nx") and label.toolTip() == label.full_text
    assert label.minimumSizeHint().width() < 100


# ------------------------------------------------------------------ readability rules
def test_tables_use_at_least_10pt_and_titles_12pt_bold(win):
    from PySide6.QtWidgets import QAbstractItemView
    win.load_file(EXAMPLES / "02_condition.nx")
    win.show_compiler()
    select_parser(win, "LL(1)")
    QApplication.processEvents()
    for page in (win.compiler_page, win.simulator):
        for view in page.findChildren(QAbstractItemView):
            view.ensurePolished()
            assert view.font().pointSizeF() >= 10, (type(view).__name__, view.objectName())
    titles = [lab for lab in win.lexical.findChildren(QLabel) if lab.text().startswith(("Tokens  (", "Errors"))]
    assert titles and all(t.font().pointSize() >= 12 and t.font().bold() for t in titles)
    assert win.simulator.what.font().pointSize() >= 11


def test_errors_tab_title_shows_the_error_count_with_a_red_dot(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    lex = win.lexical
    assert lex.tab_titles()[lex.ERRORS_TAB] == "Errors (4)"
    assert lex.tabs.tabBar().tabData(lex.ERRORS_TAB) == "error" and not lex.tabs.tabIcon(lex.ERRORS_TAB).isNull()
    win.load_file(EXAMPLES / "01_basic.nx")
    assert lex.tab_titles()[lex.ERRORS_TAB] == "Errors (0)" and lex.tabs.tabIcon(lex.ERRORS_TAB).isNull()
    select_parser(win, "LR(0)")
    i = win.syntax.tab_titles().index("Conflicts (188)")
    assert win.syntax.tabs.tabBar().tabData(i) == "error"


def test_every_short_button_has_a_tooltip(win):
    from PySide6.QtWidgets import QAbstractButton
    win.load_file(EXAMPLES / "01_basic.nx")
    win.open_simulator(3)
    for page in (win.compiler_page, win.simulator):
        for b in page.findChildren(QAbstractButton):
            if b.objectName().startswith(("Scroll", "qt_")) or len(b.text().strip()) > 12:
                continue                                         # Qt's own arrows; long texts explain themselves
            if b.text().strip() in ("Open...", "Save", "Home"):
                continue
            assert b.toolTip(), (b.text(), b.objectName(), type(b.parent()).__name__, b.parent().objectName(), type(b.parent().parent()).__name__)


# ------------------------------------------------------------------ 1366 x 768 (the target laptop screen)
def at_laptop_size(win, sidebar_collapsed=False):
    win.sidebar.set_collapsed(sidebar_collapsed)
    QApplication.processEvents()          # let the layout take the new sidebar width before resizing
    win.show()
    win.resize(1366, 768)
    for _ in range(3):
        QApplication.processEvents()
    assert (win.width(), win.height()) == (1366, 768)       # nothing forces a bigger window


def test_1366x768_tokens_table_shows_at_least_8_rows(win):
    win.load_file(EXAMPLES / "02_condition.nx")
    win.show_compiler()
    at_laptop_size(win)
    for method in (None, "LL(1)"):                          # without and with a parser
        if method:
            select_parser(win, method)
            QApplication.processEvents()
        tv = win.lexical.tokens_view
        assert tv.viewport().height() >= 8 * tv.verticalHeader().defaultSectionSize(), method
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")  # with an error list under it
    QApplication.processEvents()
    tv = win.lexical.tokens_view
    assert tv.viewport().height() >= 8 * tv.verticalHeader().defaultSectionSize()
    assert win.lexical.errors_view.viewport().height() >= 4 * win.lexical.errors_view.verticalHeader().defaultSectionSize()


def test_1366x768_dfa_diagram_tab_is_at_least_400px_tall(win):
    win.load_file(EXAMPLES / "02_condition.nx")
    win.show_compiler()
    at_laptop_size(win)
    win.lexical.show_tab(win.lexical.DIAGRAM_TAB)
    QApplication.processEvents()
    assert win.lexical.dfa.height() >= 400


def test_1366x768_simulator_diagram_and_steps_have_room(win):
    win.load_file(EXAMPLES / "02_condition.nx")
    at_laptop_size(win)
    win.open_simulator(3)
    QApplication.processEvents()
    sim = win.simulator
    assert sim.dfa.height() >= 400 and sim.dfa.width() > sim.side.width()
    assert sim.table.viewport().height() >= 8 * sim.table.verticalHeader().defaultSectionSize()


def test_1366x768_editor_and_phase_page_share_the_width(win):
    from nexa.ui.main_window import EDITOR_MIN_WIDTH
    win.load_file(EXAMPLES / "02_condition.nx")
    win.show_compiler()
    at_laptop_size(win)
    for n in (1, 2, 3):
        win.show_phase(n)
        if n == 2:
            select_parser(win, "LL(1)")
        QApplication.processEvents()
        editor, page = win.splitter.sizes()
        assert editor >= EDITOR_MIN_WIDTH and page > editor, n


# ------------------------------------------------------------------ navigation (sidebar)
def test_sidebar_reaches_every_page_and_highlights_it(win):
    from nexa.ui.phases import PHASES
    win.load_file(EXAMPLES / "01_basic.nx")
    sb = win.sidebar
    expected = {"dashboard": "dashboard", "guide": "guide", "lab": "lab", "simulator": "simulator"}
    expected.update({p.key: "compiler" for p in PHASES if p.available})
    for key, page in expected.items():
        sb.buttons[key].click()
        assert win.current_page == page, key
        assert sb.current == win.page_key
    assert win.simulator.source == win.editor.toPlainText()        # the simulator runs the editor's code


def test_sidebar_coming_soon_phases_are_disabled(win):
    from nexa.ui.phases import COMING_SOON, PHASES
    for p in PHASES:
        b = win.sidebar.buttons[p.key]
        assert b.isEnabled() == p.available
        if not p.available:
            assert COMING_SOON in b.toolTip()
            assert b.badge == "soon"
    assert [p.number for p in PHASES if not p.available] == [4, 5, 6]


def test_sidebar_collapses_to_icons(win):
    sb = win.sidebar
    wide = sb.width()
    sb.toggle_btn.click()
    QApplication.processEvents()
    assert sb.collapsed and sb.width() < wide and all(b.compact for b in sb.buttons.values())
    assert all(b.toolTip() for b in sb.buttons.values())               # icons explain themselves
    sb.toggle_btn.click()
    assert not sb.collapsed and sb.width() == wide


def test_sidebar_phase_badges_follow_the_results(win):
    win.load_file(EXAMPLES / "invalid" / "lexical_errors.nx")
    assert win.sidebar.buttons["phase1"].badge == "✗ 4"
    win.load_file(EXAMPLES / "01_basic.nx")
    assert win.sidebar.buttons["phase1"].badge == "✓" and win.sidebar.buttons["phase2"].badge == "–"


# ------------------------------------------------------------------ tool pages
def test_tool_pages_are_reached_from_their_phase_and_return_to_it(win):
    win.load_file(EXAMPLES / "01_basic.nx")
    select_parser(win, "LL(1)")
    win.show_phase(1)
    win.lexical.sim_button.click()                       # Phase 1: Open DFA Simulator ▶
    assert win.current_page == "simulator" and win.sidebar.current == "simulator"
    assert win.simulator.source == win.editor.toPlainText()
    win.simulator.back_btn.click()
    assert win.page_key == "phase1"
    win.show_phase(2)
    win.syntax.lab_button.click()                        # Phase 2: Open Grammar Lab ▶
    assert win.current_page == "lab" and win.sidebar.current == "lab"
    win.sidebar.buttons["simulator"].click()             # sidebar, from another tool page
    win.simulator.back_btn.click()
    assert win.page_key == "phase2"                      # back to the phase shown last


def test_token_pairs_use_one_textbook_form_everywhere(win):
    from nexa.tokens import token_pair
    win.editor.setPlainText("BEGIN\nNUM age := 5/\nFINISH")
    win.refresh()
    toks = win.lexical.lex.tokens
    pairs = [token_pair(t) for t in toks]
    assert pairs == ["<BEGIN>", "<NUM>", "<ID, age>", "<ASSIGN>", "<INT_LIT, 5>", "<TERMINATOR>", "<FINISH>", "<EOF>"]
    win.lexical.set_token_view("Stream view")
    stream = win.lexical.stream_view.toPlainText()
    assert "<FINISH>" in stream and "<FINISH," not in stream and "<ID, age>" in stream
    win.open_simulator(3)
    win.simulator.end()                                  # run the line to its end: FINISH is found
    assert "<FINISH>" in win.simulator.tokens_found and not any("<FINISH," in p for p in win.simulator.tokens_found)


@pytest.mark.parametrize("size", [(1366, 768), (1920, 1080)])
def test_every_page_fits_the_screen_with_the_sidebar_open(win, size):
    select_parser(win, "LALR(1)")
    win.load_file(EXAMPLES / "invalid" / "semantic_errors.nx")
    win.sidebar.set_collapsed(False)
    win.show()
    for key, btn in win.sidebar.buttons.items():
        if not btn.isEnabled():
            continue
        btn.click()
        for _ in range(2):              # a page may fill itself on its first show (the Lab analyses)
            QApplication.processEvents()
            win.resize(*size)
        for _ in range(3):
            QApplication.processEvents()
        assert (win.width(), win.height()) == size, key
    win.navigate("phase3")
    win.semantic.show_tab(win.semantic.ERRORS_TAB)
    QApplication.processEvents()
    view = win.semantic.errors_view
    assert view.viewport().height() / view.verticalHeader().defaultSectionSize() >= 8


# ---------------------------------------------------------------- phase 3: SDD Rules, Annotated Parse Tree, TAC
def test_sdd_rules_tab_lists_every_production_and_searches(win):
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "02_condition.nx")
    view = win.semantic.sdd_view
    m = view.table.model()
    assert m.rowCount() == 112 and view.count.text() == "112 productions"
    assert [m.headerData(c, Qt.Horizontal) for c in range(3)] == ["#", "Production", "Semantic rules"]
    view.search.setText("ElsePart")
    assert 0 < view.table.model().rowCount() < 112 and "of 112" in view.count.text()
    assert all("elsepart" in (view.table.model().index(r, 1).data() + view.table.model().index(r, 2).data()).lower()
               for r in range(view.table.model().rowCount()))
    view.search.clear()


def test_annotated_tree_tab_tree_details_and_sdd_highlight(win):
    select_parser(win, "SLR(1)")
    win.load_file(EXAMPLES / "02_condition.nx")
    sem = win.semantic
    assert not sem.annotated_tab.blocked and sem.tab_titles()[4] == "Annotated Tree"
    view = sem.annotated_view
    assert view.views.tabText(2).startswith("Evaluation order (")
    # find an ArithTail that adds: its attributes are in the Attributes column
    node = next(n for n in sem.annotation.root.walk() if n.symbol == "ArithTail" and n.entry.production.rhs)
    item = view.items[node.uid]
    assert item.text(1) == "inh=marks, syn=t1"
    view.tree.setCurrentItem(item)
    html_text = view.details.toHtml()
    assert "ArithTail -&gt; ADD Term ArithTail1" in html_text and "(inherited)" in html_text
    # the production of the selected node is highlighted in SDD Rules, and its line in the editor
    assert sem.sdd_view.highlighted is node.entry
    assert win.editor.textCursor().blockNumber() + 1 == node.line == 5
    # filters
    n_all = len(view.items)
    view.only_attrs.setChecked(True)
    assert len(view.items) < n_all
    assert not any(n.is_epsilon for uid, n in view.nodes.items() if uid in view.items)
    view.only_attrs.setChecked(False)


def test_annotated_tree_diagram_and_order(win, tmp_path):
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "01_basic.nx")
    view = win.semantic.annotated_view
    win.show_phase(3)
    win.semantic.show_tab(win.semantic.ANNOTATED_TAB)
    view.views.setCurrentIndex(view.DIAGRAM)
    QApplication.processEvents()
    assert view.diagram.boxes and not any(b.isHidden() for b in view.diagram_buttons)
    assert view.diagram.height() >= 400
    out = tmp_path / "tree.png"
    assert view.diagram.export_png(str(out)) and out.stat().st_size > 1000
    # clicking a box selects the node everywhere
    node = next(n for n in win.semantic.annotation.root.walk() if n.symbol == "VarInit")
    view.diagram.boxes[node.uid].setSelected(True)
    assert view.tree.currentItem() is view.items[node.uid]
    view.views.setCurrentIndex(view.ORDER)
    m = view.order.model()
    assert m.rowCount() == len(win.semantic.annotation.steps)
    assert [m.index(0, c).data() for c in range(4)] == ["1", "BEGIN", "lexeme", "BEGIN"]
    view.views.setCurrentIndex(view.TREE)


def test_tac_tab_groups_by_line_and_follows_the_cursor(win, tmp_path):
    select_parser(win, "LALR(1)")
    win.load_file(EXAMPLES / "02_condition.nx")
    sem = win.semantic
    tv = sem.tac_view
    instrs = [i.text(2) for i in tv.instruction_items()]
    assert instrs[:4] == ["marks = 85", "bonus = 5", "t1 = marks + bonus", "total = t1"]
    heads = [tv.tree.topLevelItem(i).text(0) for i in range(tv.tree.topLevelItemCount())
             if not tv.tree.topLevelItem(i).text(2)]
    assert heads[0] == "line 3:  NUM marks := 85/" and "line 5:  NUM total := marks ADD bonus/" in heads
    assert tv.info.text().startswith("15 instructions, 1 temporary, 6 labels")
    # the editor cursor on line 6 (CHECK) selects its jumps
    win.go_to_source(6, 1)
    assert tv.selected_lines() == [6] and len(tv.tree.selectedItems()) == 4
    # clicking an instruction moves the editor to its line
    item = next(i for i in tv.instruction_items() if i.text(2) == 'print "Good"')
    tv._clicked(item)
    assert win.editor.textCursor().blockNumber() + 1 == 12
    tv.copy()
    assert QApplication.clipboard().text().splitlines()[2].strip().startswith("1")
    out = tmp_path / "p.tac.txt"
    tv.export(str(out))
    assert "if total >= 90 goto L1" in out.read_text(encoding="utf-8")
    assert sem.tab_titles()[5] == "TAC" and sem.tabs.tabToolTip(5) == "Three-Address Code"
    assert "TAC instructions" in sem.header.status.text()


def test_tac_and_annotated_tabs_say_why_when_there_are_errors(win):
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "invalid" / "type_errors.nx")
    sem = win.semantic
    assert sem.annotated_tab.blocked and sem.tac_tab.blocked
    assert "fix the 21 semantic / type errors first" in sem.tac_tab.reason.text()
    assert sem.tab_titles()[5] == "TAC" and "21 semantic / type errors" in sem.tabs.tabToolTip(5)
    assert win.phase_status[3].badge == "✗ 21"
    assert sem.sdd_view.table.model().rowCount() == 112         # the SDD itself does not depend on the program


def test_1366x768_phase_3_ir_tabs_are_readable(win):
    select_parser(win, "LL(1)")
    win.load_file(EXAMPLES / "05_loops.nx")
    win.show_phase(3)
    at_laptop_size(win)
    sem = win.semantic
    sem.show_tab(sem.TAC_TAB)
    QApplication.processEvents()
    tv = sem.tac_view.tree
    row = tv.visualItemRect(tv.topLevelItem(1)).height()
    assert tv.viewport().height() >= 8 * row
    sem.show_tab(sem.ANNOTATED_TAB)
    view = sem.annotated_view
    view.views.setCurrentIndex(view.DIAGRAM)
    QApplication.processEvents()
    assert view.diagram.height() >= 400
    view.views.setCurrentIndex(view.ORDER)
    QApplication.processEvents()
    assert view.order.viewport().height() >= 8 * view.order.verticalHeader().defaultSectionSize()
    view.views.setCurrentIndex(view.TREE)
    sem.show_tab(sem.SDD_TAB)
    QApplication.processEvents()
    assert sem.sdd_view.table.viewport().height() >= 8 * sem.sdd_view.table.verticalHeader().defaultSectionSize()
    assert (win.width(), win.height()) == (1366, 768)


# ------------------------------------------------------------------ tab bars fit without scroll arrows
_TAB_FIT_PROBE = r'''
import json, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QToolButton
from nexa.ui.main_window import MainWindow
from nexa.ui.theme import apply_theme
root = Path(sys.argv[1])
app = QApplication([]); apply_theme(app)
win = MainWindow(); win.show(); win.resize(1366, 768)
def settle():
    for _ in range(5): app.processEvents()
out = []
cases = [("LL(1)", "01_basic.nx"), ("LR(0)", "invalid/semantic_errors.nx"), ("SLR(1)", "invalid/type_errors.nx"),
         ("CLR(1)", "05_loops.nx"), ("LALR(1)", "invalid/lexical_errors.nx")]
for method, name in cases:
    win.syntax.parser_box.setCurrentText(method)
    win.load_file(root / "examples" / name)
    for n, page in ((1, win.lexical), (2, win.syntax), (3, win.semantic)):
        win.show_phase(n); settle()
        tabs = page.tabs
        bar = tabs.tabBar()
        if not bar.count():
            continue
        need = sum(bar.tabSizeHint(i).width() for i in range(bar.count()))
        arrows = sum(1 for b in bar.findChildren(QToolButton) if b.isVisible())
        out.append([method, name, n, [bar.tabText(i) for i in range(bar.count())], need, tabs.width(), arrows,
                    win.width(), win.height()])
print(json.dumps(out))
'''


@pytest.mark.skipif(sys.platform != "win32", reason="measures real Windows font metrics (offscreen text is wider)")
def test_1366x768_phase_tab_bars_need_no_scroll_buttons(tmp_path):
    """With the code panel shown, the tab bars of phases 1, 2 (all 5 parsers) and 3 fit: no scroll arrows.
    Runs on the real Windows platform in a subprocess: the offscreen platform measures text ~1.85x wider."""
    import json
    import subprocess
    script = tmp_path / "tab_fit.py"
    script.write_text(_TAB_FIT_PROBE, encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="windows", PYTHONPATH=str(root))
    proc = subprocess.run([sys.executable, str(script), str(root)], cwd=root, env=env, timeout=180,
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout.strip().splitlines()[-1])
    assert {r[2] for r in rows} == {1, 2, 3} and len({r[0] for r in rows}) == 5
    for method, name, phase_no, titles, need, have, arrows, w, h in rows:
        where = f"phase {phase_no}, {method}, {name}: {titles}"
        assert (w, h) == (1366, 768), where
        assert need <= have and arrows == 0, f"{where} needs {need} px, has {have}"
    phase3 = next(r for r in rows if r[2] == 3 and r[1] == "invalid/type_errors.nx")
    assert phase3[3] == ["AST", "Symbols", "Errors (21)", "SDD", "Annotated Tree", "TAC"]
