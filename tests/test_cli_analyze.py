"""python -m nexa analyze: the Grammar Lab report in the terminal."""
import pytest

from nexa import workbench as wb
from nexa.__main__ import main as cli_main
from nexa.grammar.analysis import format_report
from nexa.grammar.presets import preset_names


def run(capsys, *args):
    rc = cli_main(["analyze", *args])
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_list_shows_every_preset(capsys):
    rc, out, _ = run(capsys, "--list")
    assert rc == 0 and all(name in out for name in preset_names())


def test_default_is_the_current_grammar(capsys):
    rc, out, _ = run(capsys)
    assert rc == 0 and out.startswith("Grammar Lab: Nexa v2.1 (current)")
    assert "UNAMBIGUOUS (proven: every LL(1)/LR(1) grammar is unambiguous)" in out
    assert "188 conflict(s)" in out                       # LR(0) conflicts stay visible


def test_cli_prints_the_same_report_as_the_gui_uses(capsys):
    rc, out, _ = run(capsys, "--preset", "Ambiguous expression")
    assert rc == 0 and out == format_report(wb.lab_preset_report("Ambiguous expression"))
    assert "AMBIGUOUS: 'ID PLUS ID PLUS ID' has two parse trees." in out
    assert "Parse tree 1:" in out and "Parse tree 2:" in out


def test_original_preset_prints_the_comparison(capsys):
    rc, out, _ = run(capsys, "--preset", "nexa original")
    assert rc == 0 and "=== ORIGINAL SPEC -> v2.1" in out
    assert "FIRST/FIRST clashes: original 2, v2.1 0." in out
    assert "LOOP_STMT is used but never defined" in out


def test_max_length_bounds_the_claim(capsys):
    rc, out, _ = run(capsys, "--preset", "Dangling else", "--max-length", "7")
    assert rc == 0 and "no ambiguous sentence found up to length 7" in out and "AMBIGUOUS\n" not in out
    rc, out, _ = run(capsys, "--preset", "Dangling else", "--max-length", "9")
    assert "AMBIGUOUS: 'IF E THEN IF E THEN OTHER ELSE OTHER' has two parse trees." in out


def test_file_input_and_errors(capsys, tmp_path):
    good = tmp_path / "g.txt"
    good.write_text("S -> ID ASSIGN E | ID LPAREN RPAREN\nE -> ID\n", encoding="utf-8")
    rc, out, _ = run(capsys, "--file", str(good))
    assert rc == 0 and "S' -> ASSIGN E | LPAREN RPAREN" in out
    bad = tmp_path / "bad.txt"
    bad.write_text("S -> a\nnot a rule\n", encoding="utf-8")
    rc, out, _ = run(capsys, "--file", str(bad))
    assert rc == 1 and out.startswith("GRAMMAR ERROR at line 2:")
    rc, _, err = run(capsys, "--file", str(tmp_path / "missing.txt"))
    assert rc == 1 and "cannot read" in err
    rc, _, err = run(capsys, "--preset", "nexa")
    assert rc == 1 and "several presets" in err


def test_preset_and_file_are_exclusive(capsys):
    with pytest.raises(SystemExit):
        cli_main(["analyze", "--preset", "Common prefix", "--file", "x.txt"])
