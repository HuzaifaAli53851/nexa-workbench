"""The phase list (nexa/ui/phases.py) and the phase badges (workbench.phase_status), CLI included."""
from pathlib import Path

from nexa import workbench as wb
from nexa.__main__ import main as cli_main
from nexa.lexer import tokenize
from nexa.ui.phases import PHASES, TOOLS, phase

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def read(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


def test_six_phases_in_order_and_4_to_6_are_coming_soon():
    assert [p.name for p in PHASES] == [
        "Lexical Analysis", "Syntax Analysis", "Semantic Analysis & Intermediate Code",
        "TAC Forms & Backpatching", "Code Optimization", "Code Generation"]
    assert [p.number for p in PHASES] == [1, 2, 3, 4, 5, 6]
    assert [p.available for p in PHASES] == [True, True, True, False, False, False]
    assert phase(3).coming_tabs == ()          # SDD Rules, Annotated Parse Tree and TAC are built
    assert [p.glyph for p in PHASES] == list("①②③④⑤⑥")
    assert [t.name for t in TOOLS] == ["Grammar Lab", "DFA Simulator"]


def test_phases_module_has_no_qt_dependency():
    src = (Path(wb.__file__).parent / "ui" / "phases.py").read_text(encoding="utf-8")
    assert "PySide6" not in src                 # the CLI imports it


def test_badges_without_a_parser():
    st = wb.phase_status(wb.RunResult("", tokenize(read("02_condition.nx"))))
    assert [st[n].badge for n in range(1, 7)] == ["✓", "–", "–", "soon", "soon", "soon"]
    assert st[1].note == "58 tokens, 0 lexical errors" and st[2].note == "no parser chosen"


def test_badges_lexical_syntax_and_semantic_errors():
    lex = wb.phase_status(wb.run(read("invalid/lexical_errors.nx"), "LL(1)"))
    assert (lex[1].badge, lex[2].state, lex[3].state) == ("✗ 4", "none", "none")
    syn = wb.phase_status(wb.run(read("invalid/missing_terminator.nx"), "LALR(1)"))
    assert (syn[1].badge, syn[2].badge, syn[3].state) == ("✓", "✗ 1", "none")
    assert syn[2].note == "REJECTED (LALR(1))" and syn[3].note == "not run: the parser rejected the program"
    sem = wb.phase_status(wb.run(read("invalid/semantic_errors.nx"), "LL(1)"))
    assert (sem[2].badge, sem[3].badge) == ("✓", "✗ 13")
    ok = wb.phase_status(wb.run(read("01_basic.nx"), "SLR(1)"))
    assert (ok[2].note, ok[3].badge) == ("ACCEPTED (SLR(1))", "✓")


def test_prefer_shift_demo_is_not_analysed():
    st = wb.phase_status(wb.run(read("01_basic.nx"), "LR(0)", prefer_shift=True))
    assert st[2].state == "ok" and "prefer-shift demo" in st[2].note
    assert st[3].state == "none" and "not a real parse" in st[3].note


def test_cli_phases(capsys):
    assert cli_main(["phases", str(EXAMPLES / "invalid" / "semantic_errors.nx"), "--parser", "LL(1)"]) == 1
    out = capsys.readouterr().out
    assert "③ Semantic Analysis & Intermediate Code    ✗ 13" in out
    assert "④ TAC Forms & Backpatching                 soon" in out
    assert cli_main(["phases", str(EXAMPLES / "01_basic.nx")]) == 0
    assert "② Syntax Analysis                          –      no parser chosen" in capsys.readouterr().out
