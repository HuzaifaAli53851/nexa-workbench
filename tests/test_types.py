"""Type checking (nexa/semantic/analyzer.py + nexa/semantic/types.py) and the storage layout
(Width / Offset) of the symbol table."""
from pathlib import Path

import pytest

from nexa import ast_nodes as A
from nexa import workbench as wb
from nexa.semantic import types as T

ROOT = Path(__file__).resolve().parents[1]
TYPE_ERRORS = ROOT / "examples" / "invalid" / "type_errors.nx"


def run(body: str, method: str = "LL(1)"):
    res = wb.run(f"BEGIN\n{body}\nFINISH", method)
    assert res.accepted, res.diagnostics
    return res


def errors(body: str) -> list[tuple[int, int, str]]:
    return [(d.line, d.column, d.message) for d in run(body).semantic.errors]


def type_of(body: str, expr: str) -> str:
    """Type of the expression in `SHOW(expr)/` at the end of the body."""
    res = run(f"{body}\nSHOW({expr})/")
    out = [s for s in res.ast.items if isinstance(s, A.Output)][-1]
    assert res.semantic.errors == [], res.semantic.errors
    return out.value.etype


DECLS = "NUM n := 7/\nDEC d := 2.5/\nPRECISE p := 1.25/\nTEXT s := \"x\"/\nLETTER c := 'a'/\nFLAG f := TRUE/"


# ------------------------------------------------------------------ the rules, one by one
@pytest.mark.parametrize("expr, want", [
    ("n ADD n", "NUM"), ("n ADD d", "DEC"), ("d MULTIPLY p", "PRECISE"), ("n DIVIDE 2", "NUM"),
    ("d DIVIDE n", "DEC"), ("n MOD 3", "NUM"), ("-d", "DEC"), ("s ADD s", "TEXT"),
    ("n EQ d", "FLAG"), ("s NE s", "FLAG"), ("f EQ f", "FLAG"), ("c LT c", "FLAG"), ("p GE n", "FLAG"),
    ("f ALL n GT 0", "FLAG"), ("NOT f ANY f", "FLAG"), ("LENGTH(arr)", "NUM"), ("arr[1]", "DEC"),
    ("SEARCH_UNIVERSITY(s)", "NUM"), ("CHECK_ELIGIBILITY(n, d)", "FLAG"),
])
def test_expression_types(expr, want):
    assert type_of(DECLS + "\nARRAY DEC arr[2]/\narr[1] := 1/", expr) == want


def test_widening_is_implicit_everywhere():
    body = """TASK PRECISE grow(DEC x)
{
    GIVE x/
}
NUM n := 3/
DEC d := n/
PRECISE p := grow(n)/
ARRAY PRECISE a[2]/
a[0] := d/
p := n ADD d/"""
    assert errors(body) == []


@pytest.mark.parametrize("body, where, text", [
    ("NUM n := 2.5/", (2, 10), "cannot assign a DEC value to the NUM variable 'n' (DEC -> NUM is narrowing"),
    ("PRECISE p := 1.5/\nDEC d := p/", (3, 10), "PRECISE -> DEC is narrowing"),
    ("TEXT t := 'a'/", (2, 11), "cannot assign a LETTER value to the TEXT variable 't'"),
    ("NUM n := 1/\nSHOW(n MOD 2.0)/", (3, 8), "MOD needs two NUM values, not NUM and DEC"),
    ("SHOW(\"a\" MULTIPLY 2)/", (2, 10), "MULTIPLY needs two numbers"),
    ("SHOW('a' ADD 'b')/", (2, 10), "ADD adds two numbers or joins two TEXT values, not LETTER and LETTER"),
    ("SHOW(TRUE GT FALSE)/", (2, 11), "GT compares two numbers (or two LETTERs)"),
    ("SHOW(1 EQ \"1\")/", (2, 8), "EQ compares two values of the same type"),
    ("SHOW(1 ANY TRUE)/", (2, 8), "ANY needs two FLAG values, not NUM and FLAG"),
    ("NUM m := 4/\nSHOW(NOT m GT 2)/", (3, 6), "NOT needs a FLAG value, not NUM"),
    ("SHOW(-\"x\")/", (2, 6), "unary minus needs a number, not TEXT"),
    ("CHECK (1) { }", (2, 8), "the condition of CHECK must be FLAG, but it is NUM"),
    ("CHECK (TRUE) { } RECHECK (\"x\") { }", (2, 27), "the condition of RECHECK must be FLAG, but it is TEXT"),
    ("REPEAT (2.5) { EXIT/ }", (2, 9), "the condition of REPEAT must be FLAG"),
    ("COUNT (NUM i := 0; i ADD 1; i := i ADD 1) { }", (2, 22), "the condition of the COUNT test"),
    ("ARRAY NUM a[2]/\na[TRUE] := 1/", (3, 3), "an array index must be NUM, but it is FLAG"),
    ("ARRAY NUM a[2]/\nACCEPT(a[1.5])/", (3, 10), "an array index must be NUM, but it is DEC"),
    ("ARRAY NUM a[2]/\nSHOW(a[\"0\"])/", (3, 8), "an array index must be NUM, but it is TEXT"),
    ("TASK EMPTY f(NUM x)\n{\n}\nf(2.5)/", (5, 3), "cannot pass a DEC value to parameter 1 of 'f' (NUM x)"),
    ("TASK FLAG ok()\n{\n    GIVE 1/\n}", (4, 10), "cannot give a NUM value from 'ok', which returns FLAG"),
    ("TASK EMPTY f()\n{\n}\nNUM x := f()/", (5, 10), "'f' is an EMPTY function: it gives no value"),
    ("FIND_COURSE(1)/", (2, 13), "argument 1 of FIND_COURSE (TEXT name) must be TEXT, but it is NUM"),
    ("FLAG e := CHECK_ELIGIBILITY(80, TRUE)/", (2, 33), "argument 2 of CHECK_ELIGIBILITY"),
])
def test_each_type_error(body, where, text):
    errs = errors(body)
    assert len(errs) == 1, errs
    line, col, msg = errs[0]
    assert (line, col) == where and msg.startswith("type error: ") and text in msg, errs[0]


def test_one_mistake_is_reported_once():
    # the undeclared name makes its expression untyped: no type error follows from it
    errs = errors("NUM n := ghost ADD 1 MULTIPLY 2/")
    assert [m for _, _, m in errs] == ["undeclared identifier 'ghost': it is not declared in this scope or in any "
                                       "enclosing scope"]
    errs = errors("SHOW((\"a\" SUBTRACT 1) ADD 2)/")    # the inner error leaves the outer ADD untyped
    assert len(errs) == 1 and "SUBTRACT" in errs[0][2]


def test_every_expression_of_the_valid_examples_is_typed():
    for path in sorted((ROOT / "examples").glob("*.nx")):
        res = wb.run(path.read_text(encoding="utf-8"))
        exprs = wb.expression_nodes(res.ast)
        assert exprs and all(n.etype for n in exprs), path.name


# ------------------------------------------------------------------ the example file
def _expected_lines(path: Path) -> list[int]:
    out = []
    for i, text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if "// line " in text:
            n = int(text.split("// line ", 1)[1].split(":", 1)[0])
            assert n == i, f"comment on line {i} says line {n}"
            out.append(n)
    return out


@pytest.mark.parametrize("method", ["LL(1)", "SLR(1)", "CLR(1)", "LALR(1)"])
def test_type_errors_example_reports_each_error_on_its_line(method):
    res = wb.run(TYPE_ERRORS.read_text(encoding="utf-8"), method)
    assert res.accepted and not res.ok
    diags = res.semantic.diagnostics
    assert [d.line for d in diags] == _expected_lines(TYPE_ERRORS)
    assert all(d.message.startswith("type error: ") and not d.is_warning for d in diags)
    keyword = {19: "from 'bad_give'", 27: "variable 'm'", 28: "variable 'n'", 29: "TEXT variable 't'",
               30: "NUM array 'a'", 31: "index must be NUM", 32: "SUBTRACT", 33: "ADD adds", 34: "MOD",
               35: "EQ compares", 36: "GT compares", 37: "ALL needs", 38: "NOT needs", 39: "unary minus",
               40: "condition of CHECK", 41: "condition of REPEAT", 42: "COUNT test", 43: "parameter 1 of 'half'",
               44: "EMPTY function", 45: "SEARCH_UNIVERSITY", 46: "CHECK_ELIGIBILITY"}
    for d in diags:
        assert keyword[d.line] in d.message, d
    assert len(diags) == 21 and wb.semantic_status(res) == "SEMANTIC ERRORS: 21"
    assert wb.phase_status(res)[3].badge == "✗ 21"


# ------------------------------------------------------------------ storage layout
def test_widths_and_offsets_follow_the_textbook_layout():
    res = run("""NUM a := 1/
DEC b := 2.0/
TASK NUM f(DEC x, NUM y)
{
    PRECISE z := 1.0/
    CHECK (y GT 0)
    {
        LETTER w := 'q'/
    }
    GIVE y/
}
ARRAY DEC arr[5]/
CHECK (TRUE)
{
    FLAG g := TRUE/
}
TEXT t := "s"/""")
    sym = {s.name: s for s in res.semantic.table.symbols()}
    layout = {n: (sym[n].width, sym[n].offset) for n in sym}
    assert layout == {
        "a": (4, 0), "b": (8, 4),                                     # global storage
        "f": (29, None),                                              # 8 + 4 + 16 + 1 bytes of locals
        "x": (8, 0), "y": (4, 8), "z": (16, 12), "w": (1, 28),        # offsets restart in a function
        "arr": (40, 12),                                              # 5 x DEC 8
        "g": (1, 52), "t": (8, 53),                                   # a block continues the global offset
    }
    assert T.WIDTH == {"NUM": 4, "DEC": 8, "PRECISE": 16, "LETTER": 1, "FLAG": 1, "TEXT": 8}


def test_cli_types(capsys):
    from nexa.__main__ import main as cli_main
    assert cli_main(["types", str(ROOT / "examples" / "02_condition.nx")]) == 0
    out = capsys.readouterr().out
    assert "    6:20   FLAG     (total GE 90) ALL (marks GT 0)" in out
    assert "TYPE ERRORS  (0)" in out and out.rstrip().endswith("ACCEPTED - 0 semantic errors")
    assert cli_main(["types", str(TYPE_ERRORS), "--parser", "LALR(1)"]) == 1
    out = capsys.readouterr().out
    assert "TYPE ERRORS  (21)" in out and "?        s SUBTRACT \"a\"" in out
