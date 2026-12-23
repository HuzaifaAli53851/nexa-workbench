"""LR shift-reduce driver: LR(0), SLR(1), CLR(1), LALR(1) (spec sections 18 and 20.2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from nexa import workbench as wb
from nexa.__main__ import main as cli_main
from nexa.grammar.grammar import Grammar
from nexa.parse_tree import ParseNode
from nexa.parsers.hints import syntax_hint
from nexa.parsers.lr_driver import PREFER_SHIFT_NOTE, lr_parse
from nexa.parsers.lr_tables import LRBuilder
from nexa.tokens import Token

ROOT = Path(__file__).resolve().parents[1]
VALID = sorted((ROOT / "examples").glob("*.nx"))
INVALID = sorted((ROOT / "examples" / "invalid").glob("*.nx"))
LR1_METHODS = ["SLR(1)", "CLR(1)", "LALR(1)"]


def src(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def shape(node: ParseNode):
    """Symbol names and token lexemes, recursively."""
    return (node.symbol, node.token.lexeme if node.token else None, [shape(c) for c in node.children])


def test_examples_exist():
    assert len(VALID) >= 5 and len(INVALID) >= 4


# --------------------------------------------------------------- SLR / CLR / LALR
@pytest.mark.parametrize("method", LR1_METHODS)
@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_examples_accepted(method, path):
    res = wb.run(src(path), method)
    assert res.accepted, res.diagnostics
    assert res.parse.steps[-1].action == "Accept"
    assert res.diagnostics == []


@pytest.mark.parametrize("method", LR1_METHODS)
@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_tree_identical_to_ll1(method, path):
    ll = wb.run(src(path), "LL(1)")
    lr = wb.run(src(path), method)
    assert shape(lr.parse.tree) == shape(ll.parse.tree)


@pytest.mark.parametrize("method", LR1_METHODS)
@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_examples_rejected(method, path):
    ll = wb.run(src(path), "LL(1)")
    lr = wb.run(src(path), method)
    assert not lr.accepted
    d = lr.diagnostics[0]
    assert d.line > 0
    if d.phase == "SYNTAX":
        assert d.line == ll.diagnostics[0].line
        assert lr.parse.steps[-1].action.startswith("ERROR:")
    else:
        assert d.phase == "LEXICAL" and lr.parse is None


def test_lr_tables_have_no_conflicts_except_lr0():
    tabs = wb.lr_tables()
    assert len(tabs["LR(0)"].conflicts) == 188
    assert all(not tabs[m].conflicts for m in LR1_METHODS)


def test_trace_format():
    res = wb.run(src(ROOT / "examples" / "01_basic.nx"), "SLR(1)")
    steps = res.parse.steps
    assert steps[0].stack == "0" and steps[0].action.startswith("Shift to state ")
    assert steps[1].stack.startswith("0 BEGIN ")
    reduces = [s.action for s in steps if s.action.startswith("Reduce by ")]
    assert any(a.startswith("Reduce by TopList -> ε   (goto state ") for a in reduces)
    assert any(a.startswith("Reduce by DataType -> NUM   (goto state ") for a in reduces)
    # stack alternates state symbol state ... and starts/ends with a state number
    parts = steps[5].stack.split()
    assert all(p.isdigit() for p in parts[0::2]) and len(parts) % 2 == 1
    assert steps[-1].action == "Accept"


def test_tree_leaves_carry_tokens():
    res = wb.run(src(ROOT / "examples" / "01_basic.nx"), "LALR(1)")
    leaves = []

    def walk(n):
        if not n.children and not n.is_epsilon:
            leaves.append(n)
        for c in n.children:
            walk(c)
    walk(res.parse.tree)
    assert leaves and all(leaf.token is not None and leaf.token.line > 0 for leaf in leaves)
    assert [leaf.token for leaf in leaves] == res.lex.tokens[:-1]   # every token except EOF, in order


def test_syntax_error_message_and_hints():
    res = wb.run("BEGIN\nNUM marks := 85\nSHOW(marks)/\nFINISH", "CLR(1)")
    d = res.diagnostics[0]
    assert (d.phase, d.line, d.column) == ("SYNTAX", 3, 1)
    assert d.message.startswith("unexpected SHOW 'SHOW'; expected one of: ")
    assert "TERMINATOR" in d.message and "missing '/'" in d.message

    res = wb.run(src(ROOT / "examples" / "invalid" / "unmatched_brace.nx"), "LALR(1)")
    assert "missing its closing '}'" in res.diagnostics[0].message


# Exact LL(1) messages from milestone 2 (commit df4e963), before ll1.py moved to the shared
# hint helper. Any change to LL(1) error wording must be deliberate and update these.
LL1_GOLDEN = {
    "missing_terminator.nx": "SYNTAX ERROR at line 3, column 1: unexpected SHOW 'SHOW' while parsing TermTail; "
        "expected one of: RPAREN, COMMA, TERMINATOR, RBRACKET, SEMICOLON, ANY, ALL, ADD, SUBTRACT, MULTIPLY, "
        "DIVIDE, MOD, EQ, NE, GT, LT, GE, LE  (hint: missing '/' at the end of the previous statement?)",
    "unmatched_brace.nx": "SYNTAX ERROR at line 6, column 1: unexpected FINISH 'FINISH' while parsing StmtList; "
        "expected one of: ID, RBRACE, ARRAY, ACCEPT, SHOW, GIVE, EXIT, SKIP, CHECK, REPEAT, COUNT, "
        "SEARCH_UNIVERSITY, FIND_COURSE, CHECK_ELIGIBILITY, FIND_SCHOLARSHIP, NUM, DEC, PRECISE, TEXT, LETTER, "
        "FLAG  (hint: a block is missing its closing '}')",
    "chained_comparison.nx": "SYNTAX ERROR at line 3, column 18: unexpected LT 'LT' while parsing AndTail; "
        "expected one of: RPAREN, COMMA, TERMINATOR, RBRACKET, SEMICOLON, ANY, ALL  "
        "(hint: missing '/' at the end of the previous statement?)",
}
LL1_GOLDEN_INLINE = {
    "BEGIN\nCHECK (x GT 1)\n{\nSHOW(x)/\n": "SYNTAX ERROR at line 5, column 1: unexpected end of input while "
        "parsing StmtList; expected one of: ID, RBRACE, ARRAY, ACCEPT, SHOW, GIVE, EXIT, SKIP, CHECK, REPEAT, "
        "COUNT, SEARCH_UNIVERSITY, FIND_COURSE, CHECK_ELIGIBILITY, FIND_SCHOLARSHIP, NUM, DEC, PRECISE, TEXT, "
        "LETTER, FLAG  (hint: a block is missing its closing '}')",
    "BEGIN\nFINISH\nNUM": "SYNTAX ERROR at line 3, column 1: unexpected token 'NUM' after end of program",
}


def test_ll1_error_text_unchanged():
    """ll1.py now uses nexa/parsers/hints.py; its messages must be exactly what they were."""
    for name, expected in LL1_GOLDEN.items():
        assert str(wb.run(src(ROOT / "examples" / "invalid" / name), "LL(1)").diagnostics[0]) == expected
    for source, expected in LL1_GOLDEN_INLINE.items():
        assert str(wb.run(source, "LL(1)").diagnostics[0]) == expected


def test_hint_helper_rules():
    assert "missing '/'" in syntax_hint(["TERMINATOR", "ADD"], "SHOW")
    assert syntax_hint(["TERMINATOR"], "TERMINATOR") == ""
    assert "closing '}'" in syntax_hint(["RBRACE"], "FINISH")
    assert "closing '}'" in syntax_hint(["RBRACE"], "$")
    assert syntax_hint(["RBRACE"], "SHOW") == ""


def test_prefer_shift_rejected_for_other_methods():
    with pytest.raises(ValueError):
        wb.run("BEGIN FINISH", "SLR(1)", prefer_shift=True)


# --------------------------------------------------------------------- LR(0)
@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_lr0_stops_at_conflict(path):
    res = wb.run(src(path), "LR(0)")
    assert not res.accepted
    d = res.diagnostics[0]
    assert d.phase == "GRAMMAR" and d.line > 0
    assert "LR(0) conflict in state " in d.message and " on '" in d.message
    assert "shift to " in d.message and "reduce " in d.message
    assert "(188 conflicts)" in d.message
    assert res.parse.steps[-1].action.startswith("ERROR: LR(0) conflict")


def test_lr0_prefer_shift_results_documented():
    """Record honestly what the prefer-shift demo does; only 'no crash' is asserted."""
    rows = []
    for path in VALID:
        ll = wb.run(src(path), "LL(1)")
        res = wb.run(src(path), "LR(0)", prefer_shift=True)
        assert res.parse is not None and res.parse.steps
        resolved = sum(PREFER_SHIFT_NOTE in s.action for s in res.parse.steps)
        same = res.accepted and shape(res.parse.tree) == shape(ll.parse.tree)
        err = "" if res.accepted else str(res.diagnostics[0])
        rows.append((path.name, res.accepted, same, resolved, len(res.parse.steps), err))
    _write_lr0_report(rows)


def _write_lr0_report(rows) -> None:
    lines = [
        "# LR(0) with \"prefer shift\": results",
        "",
        "Generated by `tests/test_lr_driver.py::test_lr0_prefer_shift_results_documented`",
        "(rewritten on every `python -m pytest` run). Nothing in this file is hand-edited.",
        "",
        "LR(0) has 188 shift/reduce conflicts on grammar v2.1, so a real LR(0) parse stops at the first",
        "conflicting cell it reaches. The demo mode (`--prefer-shift` / GUI checkbox) instead takes the",
        "shift in every shift/reduce cell. **That is not LR(0) parsing**: it is an extra rule the table does",
        "not contain. This file records what happens when that rule is applied to each valid example.",
        "",
        "| Example | Accepted | Tree identical to LL(1) | Conflict cells resolved by shifting | Parser steps | Error |",
        "|---|---|---|---|---|---|",
    ]
    for name, acc, same, resolved, n, err in rows:
        lines.append(f"| `{name}` | {'yes' if acc else 'no'} | {'yes' if same else 'no'} | {resolved} | {n} | {err} |")
    n_acc = sum(r[1] for r in rows)
    n_same = sum(r[2] for r in rows)
    lines += [
        "",
        f"**Summary:** {n_acc}/{len(rows)} accepted, {n_same}/{len(rows)} with a tree identical to LL(1).",
        "",
        "Why this can work here: every one of the 188 conflicts is \"shift a token vs reduce by an",
        "ε-production\". Shifting is right whenever the token can start the optional part; when it",
        "cannot, the cell holds only the reduce, so there is no conflict to resolve. Preferring shift",
        "is still a heuristic. It is not guaranteed for other grammars or programs, and it does not change",
        "the fact that grammar v2.1 is **not LR(0)**.",
        "",
    ]
    (ROOT / "docs" / "LR0_PREFER_SHIFT_RESULTS.md").write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------- textbook grammar
TEXTBOOK = """
E -> E PLUS T | T
T -> T STAR F | F
F -> LP E RP | ID
"""


def _toks(*types: str) -> list[Token]:
    toks = [Token(t, t.lower(), 1, i + 1) for i, t in enumerate(types)]
    return toks + [Token("EOF", "", 1, len(types) + 1)]


def test_textbook_slr1_reduction_sequence():
    table = LRBuilder(Grammar(TEXTBOOK, "E")).slr1()
    assert not table.conflicts
    res = lr_parse(_toks("ID", "PLUS", "ID", "STAR", "ID"), table)
    assert res.accepted
    seq = [s.action.split("Reduce by ")[1].split("   ")[0].replace(" -> ", "->")
           for s in res.steps if s.action.startswith("Reduce by ")]
    assert seq == ["F->ID", "T->F", "E->T", "F->ID", "T->F", "F->ID", "T->T STAR F", "E->E PLUS T"]
    assert res.steps[-1].action == "Accept"
    assert res.tree.symbol == "E"


def test_textbook_syntax_error():
    table = LRBuilder(Grammar(TEXTBOOK, "E")).slr1()
    res = lr_parse(_toks("ID", "PLUS", "STAR"), table)
    assert not res.accepted and res.error.column == 3
    assert "unexpected STAR 'star'; expected one of: LP, ID" == res.error.message


# ------------------------------------------------------------------------ CLI
def test_cli_run_lr(capsys):
    assert cli_main(["run", str(ROOT / "examples" / "01_basic.nx"), "--parser", "LALR(1)", "--no-tree"]) == 0
    out = capsys.readouterr().out
    assert "LALR(1) STACK TRACE" in out and "Parse status: ACCEPTED" in out
    assert "not implemented" not in out


def test_cli_run_lr_error(capsys):
    rc = cli_main(["run", str(ROOT / "examples" / "invalid" / "missing_terminator.nx"), "--parser", "CLR(1)"])
    out = capsys.readouterr().out
    assert rc == 1 and "Parse status: REJECTED" in out and "SYNTAX ERROR at line 3, column 1" in out


def test_cli_prefer_shift_only_with_lr0(capsys):
    with pytest.raises(SystemExit):
        cli_main(["run", str(ROOT / "examples" / "01_basic.nx"), "--parser", "SLR(1)", "--prefer-shift"])
    rc = cli_main(["run", str(ROOT / "examples" / "01_basic.nx"), "--parser", "LR(0)", "--prefer-shift",
                   "--no-trace", "--no-tree"])
    out = capsys.readouterr().out
    assert "NOT A REAL LR(0) PARSE" in out
    assert rc in (0, 1)


def test_cli_states_single_state(capsys):
    assert cli_main(["states", "--parser", "LALR(1)", "--state", "1"]) == 0
    out = capsys.readouterr().out
    assert "\nI1\n" in out and "Program -> BEGIN • TopList FINISH" in out and "\nI2\n" not in out
    assert cli_main(["states", "--parser", "LALR(1)", "--state", "9999"]) == 1


def test_cli_grammar_reports_all_drivers_ready(capsys):
    cli_main(["grammar"])
    out = capsys.readouterr().out
    assert "next milestone" not in out


def test_lr_tables_cached():
    assert wb.lr_tables() is wb.lr_tables()
