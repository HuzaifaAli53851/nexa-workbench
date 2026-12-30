"""Grammar analysis, parser compatibility and LL(1) parsing tests."""
from pathlib import Path

import pytest

from nexa import workbench as wb
from nexa.grammar.grammar import EPSILON, Grammar

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def wrap(body: str) -> str:
    return f"BEGIN\n{body}\nFINISH\n"


def accepts(src: str) -> bool:
    return wb.run(src).accepted


# --- grammar analysis -------------------------------------------------------------
def test_textbook_first_follow():
    g = Grammar("""
        E  -> T E2
        E2 -> PLUS T E2 | ε
        T  -> F T2
        T2 -> STAR F T2 | ε
        F  -> LP E RP | ID
    """, "E")
    assert g.first["E"] == {"LP", "ID"}
    assert g.first["E2"] == {"PLUS", EPSILON}
    assert g.follow["E"] == {"$", "RP"}
    assert g.follow["T"] == {"PLUS", "$", "RP"}
    assert g.follow["F"] == {"STAR", "PLUS", "$", "RP"}


def test_nexa_grammar_is_clean():
    assert wb.grammar().validate() == []


def test_compatibility_report_is_honest():
    rep = {c.method: c for c in wb.compatibility_report()}
    assert rep["LL(1)"].conflicts == []
    assert rep["SLR(1)"].conflicts == []
    assert rep["LALR(1)"].conflicts == []
    assert rep["CLR(1)"].conflicts == []
    # LR(0) cannot handle the ε-productions -- this must be REPORTED, not hidden.
    lr0 = rep["LR(0)"].conflicts
    assert lr0 and all(c.kind == "shift/reduce" for c in lr0)
    assert all(p.rhs == () for c in lr0 for p in c.productions)
    assert rep["LALR(1)"].states == rep["SLR(1)"].states <= rep["CLR(1)"].states


def test_ll1_conflict_detection_works():
    from nexa.parsers.ll1 import build_ll1_table
    g = Grammar("S -> ID ASSIGN ID | ID LPAREN RPAREN", "S")  # not left-factored
    c = build_ll1_table(g).conflicts
    assert len(c) == 1 and c[0].nonterminal == "S" and c[0].lookahead == "ID"


def test_lr_conflict_detection_works():
    from nexa.parsers.lr_tables import LRBuilder
    g = Grammar("E -> E PLUS E | ID", "E")  # ambiguous
    kinds = {c.kind for c in LRBuilder(g).lalr1().conflicts}
    assert kinds == {"shift/reduce"}


# --- example programs ---------------------------------------------------------------
@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.nx")), ids=lambda p: p.name)
def test_valid_examples_accepted(path):
    res = wb.run(path.read_text(encoding="utf-8"))
    assert res.accepted, [str(d) for d in res.diagnostics]
    assert res.parse.steps[-1].action == "Accept"


@pytest.mark.parametrize("path", sorted((EXAMPLES / "invalid").glob("*.nx")), ids=lambda p: p.name)
def test_invalid_examples_rejected(path):
    res = wb.run(path.read_text(encoding="utf-8"))
    assert not res.ok and res.diagnostics      # rejected by the lexer, the parser or the semantic checks
    assert all(d.line > 0 for d in res.diagnostics)


# --- language constructs (spec 25.2) ---------------------------------------------------
@pytest.mark.parametrize("body", [
    "NUM x/",
    "NUM x := 1/ DEC d := 2.5/ PRECISE p := 1.25/ TEXT t := \"a\"/ LETTER c := 'A'/ FLAG f := TRUE/",
    "ARRAY NUM a[5]/ a[0] := 1/ a[1 ADD 1] := a[0]/ SHOW(LENGTH(a))/ ACCEPT(a[2])/",
    "TASK NUM F(NUM a, DEC b) { GIVE a/ } NUM r := F(1, 2.5)/ F(1, 2)/",
    "TASK EMPTY P() { GIVE/ } P()/",
    "CHECK (x) { } RECHECK (y) { } RECHECK (z) { } OTHERWISE { }",
    "REPEAT (x LT 3) { x := x ADD 1/ EXIT/ SKIP/ }",
    "COUNT (NUM i := 0; i LT 5; i := i ADD 1) { SHOW(i)/ }",
    "COUNT (i := 0; i LT 5; i := i ADD 1) { }",
    "NUM n := -5/ NUM m := - - n/ FLAG f := NOT f/",
    "FLAG f := a ADD b MULTIPLY c GT d ALL e LE f ANY NOT g/",
    "FLAG e := CHECK_ELIGIBILITY(85, 80)/ NUM k := SEARCH_UNIVERSITY(\"PK\") ADD 1/",
    "SEARCH_UNIVERSITY(\"Pakistan\")/ FIND_COURSE(\"CS\")/ FIND_SCHOLARSHIP(\"Merit\")/",
    "SHOW(\"a\")/ // comment\n",
    "",
])
def test_constructs_accepted(body):
    assert accepts(wrap(body)), body


@pytest.mark.parametrize("src", [
    wrap("NUM x := 1"),                       # missing /
    wrap("CHECK (x) { SHOW(1)/"),             # unmatched brace
    wrap("FLAG f := 1 LT 2 LT 3/"),           # relational ops are non-chainable
    wrap("x := 5 - 3/"),                      # '-' is unary only; use SUBTRACT
    wrap("CHECK (x) { TASK NUM F() { } }"),   # functions only at top level
    wrap("COUNT (NUM i := 0/ i LT 5/ i := i ADD 1) { }"),  # header uses ';'
    wrap("OTHERWISE { }"),                    # OTHERWISE without CHECK
    wrap("ARRAY NUM a[n]/"),                  # size must be an integer constant
    wrap("NUM x := 1/") + "SHOW(x)/",         # statement after FINISH
    "NUM x := 1/",                            # no BEGIN
    wrap("5/"),                               # bare expression statement
])
def test_invalid_programs_rejected(src):
    assert not accepts(src)


def test_syntax_error_location_and_hint():
    res = wb.run("BEGIN\nNUM marks := 85\nSHOW(marks)/\nFINISH")
    d = res.diagnostics[0]
    assert (d.phase, d.line, d.column) == ("SYNTAX", 3, 1)
    assert "missing '/'" in d.message


def test_lexical_errors_stop_before_parsing():
    res = wb.run(wrap("NUM a := 12abc/"))
    assert res.parse is None and res.diagnostics[0].phase == "LEXICAL"


def test_precedence_shape_in_tree():
    """a ADD b MULTIPLY c: MULTIPLY must sit lower in the tree (inside Term)."""
    res = wb.run(wrap("NUM r := a ADD b MULTIPLY c/"))
    labels = []

    def walk(n, depth):
        if n.token is not None:
            labels.append((n.token.lexeme, depth))
        for ch in n.children:
            walk(ch, depth + 1)
    walk(res.parse.tree, 0)
    depth = dict(labels)
    assert depth["MULTIPLY"] > depth["ADD"]
