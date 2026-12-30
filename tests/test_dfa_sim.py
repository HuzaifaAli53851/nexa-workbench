"""DFA replay (nexa/dfa_sim.py): same tokens as the lexer, line steps vs whole program, counts."""
from collections import Counter
from pathlib import Path

import pytest

from nexa import workbench as wb
from nexa.dfa_sim import (dfa_steps, dfa_steps_for_line, show_char, simulate, source_lines, step_row)
from nexa.lexer import ACCEPTING, TRANSITIONS, char_class, tokenize

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted((ROOT / "examples").glob("*.nx")) + sorted((ROOT / "examples" / "invalid").glob("*.nx"))
EXTRA = ["", "   \n\t\n", "NUM x/", "BEGIN\r\nFINISH\r\n", 'TEXT s := "a\\qb"/', "LETTER c := 'ab'/",
         "x := 1//c", "FLAG f := 5.\nNUM n := 12abc/ @ :", 'TEXT s := "open\nNUM y/', "a-b//x\n//only"]


def key(t):
    return (t.type, t.lexeme, t.line, t.column, t.value)


def src(path: Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("text", [src(p) for p in FILES] + EXTRA, ids=[p.name for p in FILES] + list(map(repr, EXTRA)))
def test_replay_gives_the_lexers_tokens_errors_and_usage(text):
    run, lex = simulate(text), tokenize(text)
    assert [key(t) for t in run.tokens] == [key(t) for t in lex.tokens]
    assert [str(d) for d in run.errors] == [str(d) for d in lex.errors]
    usage = wb.dfa_usage(lex)
    assert run.state_visits == usage.states and run.edge_counts == usage.edges
    assert run.error_states == usage.error_states


@pytest.mark.parametrize("text", [src(p) for p in FILES] + EXTRA, ids=[p.name for p in FILES] + list(map(repr, EXTRA)))
def test_whole_program_is_the_line_steps_plus_the_newline_steps(text):
    whole = dfa_steps(text)
    assert len(whole) == len(text)                               # one step per character
    assert "".join(s.char for s in whole) == text
    per_line = [s for n in range(1, len(text.split("\n")) + 1) for s in dfa_steps_for_line(text, n)]
    assert [step_row(s, True) for s in whole if not s.is_newline] == [step_row(s, True) for s in per_line]
    assert all(s.action == "skip whitespace (newline)" for s in whole if s.is_newline)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_visit_and_edge_counts_match_the_step_list(path):
    run = simulate(src(path))
    edges = [s for s in run.steps if s.is_edge]
    assert sum(run.edge_counts.values()) == len(edges)
    assert run.edge_counts == dict(Counter((s.before, s.after) for s in edges))
    lexemes = sum(1 for s in edges if s.ends_lexeme)
    assert run.state_visits["S0"] == lexemes == sum(1 for s in edges if s.before == "S0")
    assert sum(run.state_visits.values()) == len(edges) + lexemes
    for s in run.steps:                                          # every step is a real DFA move
        if s.is_edge:
            assert TRANSITIONS[s.before][char_class(s.char)] == s.after
        else:
            assert (s.before, s.after, s.cls) in {("S0", "S0", "whitespace"), ("S0", "S0", "newline")}


def test_per_line_summary():
    text = src(ROOT / "examples" / "01_basic.nx")
    run = simulate(text)
    assert [ls.line for ls in run.lines] == list(range(1, len(source_lines(text)) + 1))
    l1, l3 = run.lines[0], run.lines[2]
    assert l1.tokens == [] and l1.states == ["S0", "SSLASH", "SCOMMENT"]
    assert l3.tokens_text == "<NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>"
    assert l3.states == ["S0", "SID", "SASSIGN", "SASSIGN_END", "SINT", "SSLASH"]
    assert run.steps[l3.first_step].line == 3 and run.steps[l3.first_step].column == 1
    assert l3.steps == 14 and l3.errors == []
    bad = simulate(src(ROOT / "examples" / "invalid" / "lexical_errors.nx")).lines
    assert [(ls.line, [d.message for d in ls.errors]) for ls in bad if ls.errors] == [
        (2, ["malformed numeric literal '12abc'"]),
        (3, ["malformed decimal literal '5.': a digit must follow '.'"]),
        (4, ['unterminated string literal "never closed/']),
        (5, ["unexpected character '#'"])]


def test_tokens_until_and_shown_characters():
    run = simulate("NUM a/\nb")
    assert [t.type for t in run.tokens_until(2)] == ["NUM"]
    assert [t.type for t in run.tokens_until(len(run.steps) - 1)] == ["NUM", "ID", "TERMINATOR", "ID"]
    assert [show_char(c) for c in (" ", "\t", "\n", "x")] == ["␣", "→", "↵", "x"]
    with pytest.raises(ValueError):
        dfa_steps_for_line("NUM a/", 2)


# ------------------------------------------------------------------ step tables
def table(text: str, line: int = 1) -> list[tuple[str, str, str, str, str]]:
    return [(s.shown, s.cls, s.before, s.after, s.action) for s in dfa_steps_for_line(text, line)]


def test_step_table_declaration():
    assert table("NUM age := 20/") == [
        ("N", "letter", "S0", "SID", "continue"),
        ("U", "letter", "SID", "SID", "continue"),
        ("M", "letter", "SID", "SID", "keyword check: 'NUM' is a reserved word -> NUM"),
        ("␣", "whitespace", "S0", "S0", "skip whitespace"),
        ("a", "letter", "S0", "SID", "continue"),
        ("g", "letter", "SID", "SID", "continue"),
        ("e", "letter", "SID", "SID", "accept ID 'age'"),
        ("␣", "whitespace", "S0", "S0", "skip whitespace"),
        (":", "colon", "S0", "SASSIGN", "continue"),
        ("=", "equals", "SASSIGN", "SASSIGN_END", "accept ASSIGN ':='"),
        ("␣", "whitespace", "S0", "S0", "skip whitespace"),
        ("2", "digit", "S0", "SINT", "continue"),
        ("0", "digit", "SINT", "SINT", "accept INT_LIT '20'"),
        ("/", "slash", "S0", "SSLASH", "accept TERMINATOR '/'"),
    ]
    steps = dfa_steps_for_line("NUM age := 20/", 1)
    assert steps[6].note == "next character ␣ (whitespace) has no transition from SID"
    assert steps[-1].note == "end of input: the DFA stops in SSLASH"


def test_step_table_string_with_escaped_quote():
    rows = table('SHOW("say \\"hi\\"")/')
    assert rows[5:] == [
        ('"', "dquote", "S0", "SSTR", "continue"),
        ("s", "letter", "SSTR", "SSTR", "continue"),
        ("a", "letter", "SSTR", "SSTR", "continue"),
        ("y", "letter", "SSTR", "SSTR", "continue"),
        ("␣", "whitespace", "SSTR", "SSTR", "continue"),          # a space inside a string is not skipped
        ("\\", "backslash", "SSTR", "SSTR_ESC", "continue"),
        ('"', "dquote", "SSTR_ESC", "SSTR", "continue"),          # the escaped quote does not end the string
        ("h", "letter", "SSTR", "SSTR", "continue"),
        ("i", "letter", "SSTR", "SSTR", "continue"),
        ("\\", "backslash", "SSTR", "SSTR_ESC", "continue"),
        ('"', "dquote", "SSTR_ESC", "SSTR", "continue"),
        ('"', "dquote", "SSTR", "SSTR_END", "accept STR_LIT '\"say \\\"hi\\\"\"'"),
        (")", "delim", "S0", "SDELIM", "accept RPAREN ')'"),
        ("/", "slash", "S0", "SSLASH", "accept TERMINATOR '/'"),
    ]
    tok = dfa_steps_for_line('SHOW("say \\"hi\\"")/', 1)[16].token
    assert tok.value == 'say "hi"'


def test_step_table_comment_after_terminator():
    assert table("SHOW(x)/ // done") == [
        ("S", "letter", "S0", "SID", "continue"), ("H", "letter", "SID", "SID", "continue"),
        ("O", "letter", "SID", "SID", "continue"),
        ("W", "letter", "SID", "SID", "keyword check: 'SHOW' is a reserved word -> SHOW"),
        ("(", "delim", "S0", "SDELIM", "accept LPAREN '('"),
        ("x", "letter", "S0", "SID", "accept ID 'x'"),
        (")", "delim", "S0", "SDELIM", "accept RPAREN ')'"),
        ("/", "slash", "S0", "SSLASH", "accept TERMINATOR '/'"),     # the space after '/' ends the terminator
        ("␣", "whitespace", "S0", "S0", "skip whitespace"),
        ("/", "slash", "S0", "SSLASH", "continue"),
        ("/", "slash", "SSLASH", "SCOMMENT", "continue"),
        ("␣", "whitespace", "SCOMMENT", "SCOMMENT", "continue"),
        ("d", "letter", "SCOMMENT", "SCOMMENT", "continue"),
        ("o", "letter", "SCOMMENT", "SCOMMENT", "continue"),
        ("n", "letter", "SCOMMENT", "SCOMMENT", "continue"),
        ("e", "letter", "SCOMMENT", "SCOMMENT", "comment discarded"),
    ]


def test_step_table_terminator_then_comment_without_space():
    rows = table("x := 1//c")
    assert rows[5:] == [
        ("1", "digit", "S0", "SINT", "accept INT_LIT '1'"),
        ("/", "slash", "S0", "SSLASH", "continue"),
        ("/", "slash", "SSLASH", "SCOMMENT", "continue"),        # maximal munch: '//' opens a comment
        ("c", "letter", "SCOMMENT", "SCOMMENT", "comment discarded"),
    ]
    assert [t.type for t in tokenize("x := 1//c").tokens] == ["ID", "ASSIGN", "INT_LIT", "EOF"]


def test_step_table_malformed_number():
    assert table("12abc") == [
        ("1", "digit", "S0", "SINT", "continue"),
        ("2", "digit", "SINT", "SINT", "continue"),
        ("a", "letter", "SINT", "SBADNUM", "continue"),
        ("b", "letter", "SBADNUM", "SBADNUM", "continue"),
        ("c", "letter", "SBADNUM", "SBADNUM", "ERROR: malformed numeric literal '12abc'"),
    ]
    last = dfa_steps_for_line("12abc", 1)[-1]
    assert last.failed and last.kind == "error" and "SBADNUM" not in ACCEPTING
    assert last.errors[0].message == tokenize("12abc").errors[0].message


def test_errors_and_recovery_match_the_lexer():
    rows = table("NUM c := 3 # 4/")
    assert ("#", "other", "S0", "SERR", "ERROR: unexpected character '#'") in rows
    assert rows[-3:] == [("␣", "whitespace", "S0", "S0", "skip whitespace"),       # scanning goes on
                         ("4", "digit", "S0", "SINT", "accept INT_LIT '4'"),
                         ("/", "slash", "S0", "SSLASH", "accept TERMINATOR '/'")]
    bad_escape = dfa_steps_for_line('TEXT s := "a\\qb"/', 1)
    s = [x for x in bad_escape if x.token is not None and x.token.type == "STR_LIT"][0]
    assert s.failed and s.action == "accept STR_LIT '\"a\\qb\"'; ERROR: unknown escape sequence '\\q'"


# ------------------------------------------------------------------ CLI
def test_cli_dfa_line(capsys):
    from nexa.__main__ import main
    assert main(["dfa", str(ROOT / "examples" / "01_basic.nx"), "--line", "3"]) == 0
    out = capsys.readouterr().out
    assert "Line 3: NUM age := 20/" in out
    assert "  3    M     letter      SID      SID          keyword check: 'NUM' is a reserved word -> NUM" in out
    assert "14 steps.  Tokens: <NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>" in out
    assert main(["dfa", str(ROOT / "examples" / "invalid" / "lexical_errors.nx"), "--line", "2"]) == 1
    assert "ERROR: malformed numeric literal '12abc'" in capsys.readouterr().out
    assert main(["dfa", str(ROOT / "examples" / "01_basic.nx"), "--line", "99"]) == 2
    assert "line 99 does not exist" in capsys.readouterr().err


def test_cli_dfa_all(capsys):
    from nexa.__main__ import main
    assert main(["dfa", str(ROOT / "examples" / "01_basic.nx"), "--all"]) == 0
    out = capsys.readouterr().out
    run = simulate(src(ROOT / "examples" / "01_basic.nx"))
    assert f"WHOLE PROGRAM  ({len(run.steps)} steps, 23 tokens including EOF, 0 lexical error(s))" in out
    assert "  1     21   ↵     newline     S0        S0           skip whitespace (newline)" in out
    for section in ("PER-LINE SUMMARY", "STATE VISITS", "EDGE COUNTS"):
        assert section in out
    assert "  S0           23      Start state" in out and "  SID       SID          46" in out
    assert main(["dfa", str(ROOT / "examples" / "invalid" / "lexical_errors.nx"), "--all"]) == 1


def test_cli_dfa_without_options_is_unchanged(capsys):
    """The original `dfa FILE` output: states, edges, one path per lexeme, usage line."""
    from nexa.__main__ import main
    assert main(["dfa", str(ROOT / "examples" / "01_basic.nx")]) == 0
    out = capsys.readouterr().out
    assert "DFA PATH PER LEXEME" in out and "STEP" not in out and "PER-LINE SUMMARY" not in out
    assert "    3:5    age: S0 -> SID x3 -> accept ID" in out


# ------------------------------------------------------------------ plain-English explanations
from nexa.dfa_sim import explain, explain_report  # noqa: E402


def _explained(line: str) -> list[str]:
    return [explain(s) for s in dfa_steps_for_line(line, 1)]


def test_explain_reading_an_integer_and_accepting_it():
    texts = _explained("NUM marks := 85/")
    assert texts[13] == "Reading '8' (a digit). State S0 → SINT: reading an integer."
    assert texts[14] == ("Reading '5' (a digit). State SINT → SINT: still reading an integer. "
                         "Next character '/' (a slash) has no move from SINT, and SINT is accepting "
                         "→ token <INT_LIT, 85> recognized. Back to S0.")
    assert texts[3] == "Skipping ' ' (a space): whitespace only separates tokens. The DFA stays in S0."
    assert "'NUM' is a reserved word, so token <NUM> recognized" in texts[2]
    assert "'marks' is not a reserved word, so token <ID, marks> recognized" in texts[8]


def test_explain_comment_and_end_of_input():
    texts = _explained("// hi.")
    assert texts[3] == "Reading 'h' (a letter) inside a comment: SCOMMENT → SCOMMENT (comments are ignored)."
    assert texts[-1].endswith("The input ends here, and SCOMMENT is accepting: "
                              "the comment ends and is discarded (no token). Back to S0.")


def test_explain_errors():
    texts = _explained("NUM a := 12abc/")
    assert "ERROR: '12abc' - a letter cannot follow a number (state SBADNUM)." in texts[13]
    assert _explained("#")[0].startswith("ERROR: '#' cannot start any token (state SERR).")
    assert "ERROR: '5.' - a digit must follow the '.' (state SDOT)." in _explained("5.")[-1]


def test_explain_newline_and_every_step_has_text():
    steps = simulate("BEGIN\nFINISH").steps
    newline = next(s for s in steps if s.is_newline)
    assert explain(newline).startswith("End of line 1: the newline is skipped")
    for ex in sorted((ROOT / "examples").glob("*.nx")):
        for s in simulate(ex.read_text(encoding="utf-8")).steps:
            assert explain(s)


def test_cli_dfa_line_explain():
    out = explain_report("NUM a/", 1)
    assert out.splitlines()[0] == "  1. col 1   Reading 'N' (a letter). State S0 → SID: reading an identifier or keyword."
    assert explain_report("\n", 1) == "  (empty line: no steps)"


def test_cli_dfa_explain_flag(capsys):
    from nexa.__main__ import main as cli_main
    rc = cli_main(["dfa", str(ROOT / "examples" / "invalid" / "lexical_errors.nx"), "--line", "2", "--explain"])
    out = capsys.readouterr().out
    assert rc == 1 and "WHAT IS HAPPENING" in out
    assert "ERROR: '12abc' - a letter cannot follow a number (state SBADNUM)." in out
    assert cli_main(["dfa", "--explain"]) == 2


def test_line_replay_ends_like_the_whole_run():
    """Line by line: the last lexeme of a line is stopped by the newline after it, as in Overall mode."""
    for ex in sorted((ROOT / "examples").glob("*.nx")):
        src = ex.read_text(encoding="utf-8")
        run = simulate(src)
        for n in range(1, len(src.split("\n")) + 1):
            line = dfa_steps_for_line(src, n)
            whole = [s for s in run.steps if s.line == n and not s.is_newline]
            assert [(s.action, s.note, s.stop, s.next_char) for s in line] == \
                   [(s.action, s.note, s.stop, s.next_char) for s in whole], (ex.name, n)
    last = dfa_steps_for_line("NUM a/\nFINISH", 1)[-1]
    assert explain(last).startswith("Reading '/' (a slash). State S0 → SSLASH")
    assert "The newline that follows has no move from SSLASH, and SSLASH is accepting" in explain(last)
    assert "The input ends here" in explain(dfa_steps_for_line("NUM a/\nFINISH", 2)[-1])
