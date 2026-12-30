"""AST builder: node types, left-associative folding, positions, same AST from every parser."""
from pathlib import Path

import pytest

from nexa import ast_nodes as A
from nexa import workbench as wb
from nexa.__main__ import main as cli_main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.nx"))
WORKING_PARSERS = ["LL(1)", "SLR(1)", "CLR(1)", "LALR(1)"]     # LR(0) stops at its conflicts


def ast_of(src: str, method: str = "LL(1)") -> A.Program:
    res = wb.run(src, method)
    assert res.accepted, res.diagnostics
    return res.ast


def expr_of(text: str) -> A.Node:
    return ast_of(f"BEGIN\nNUM r := {text}/\nFINISH").items[0].init


def tree(e: A.Node):
    """Compact form: ('SUBTRACT', ('SUBTRACT', 'a', 'b'), 'c')."""
    if isinstance(e, A.BinaryOp):
        return (e.op, tree(e.left), tree(e.right))
    if isinstance(e, A.UnaryOp):
        return (e.op, tree(e.operand))
    if isinstance(e, A.VarRef):
        return e.name
    if isinstance(e, A.Literal):
        return e.value
    return e.kind


def test_subtract_chain_is_left_associative():
    e = expr_of("a SUBTRACT b SUBTRACT c")
    assert tree(e) == ("SUBTRACT", ("SUBTRACT", "a", "b"), "c")       # (a - b) - c
    assert (e.line, e.col) == (2, 23) and (e.left.line, e.left.col) == (2, 12)   # operator positions


@pytest.mark.parametrize("text, expected", [
    ("a DIVIDE b MULTIPLY c MOD d", ("MOD", ("MULTIPLY", ("DIVIDE", "a", "b"), "c"), "d")),
    ("a ADD b SUBTRACT c ADD d", ("ADD", ("SUBTRACT", ("ADD", "a", "b"), "c"), "d")),
    ("a ANY b ANY c", ("ANY", ("ANY", "a", "b"), "c")),
    ("a ALL b ALL c", ("ALL", ("ALL", "a", "b"), "c")),
    ("a ADD b MULTIPLY c", ("ADD", "a", ("MULTIPLY", "b", "c"))),                 # precedence
    ("(a ADD b) MULTIPLY c", ("MULTIPLY", ("ADD", "a", "b"), "c")),
    ("a LT b ALL c GE d ANY e", ("ANY", ("ALL", ("LT", "a", "b"), ("GE", "c", "d")), "e")),
    ("NOT NOT a", ("NOT", ("NOT", "a"))),                                      # prefix, right-nested
    ("- a MULTIPLY b", ("MULTIPLY", ("MINUS", "a"), "b")),                      # unary binds tighter
    ("NOT a GT 5", ("GT", ("NOT", "a"), 5)),                                   # spec 8.4
])
def test_precedence_and_associativity(text, expected):
    assert tree(expr_of(text)) == expected


def test_every_statement_and_expression_node():
    src = """BEGIN
TASK NUM twice(NUM a)
{
    GIVE a MULTIPLY 2/
}
TASK EMPTY hello()
{
    SHOW("hi")/
    GIVE/
}
ARRAY NUM xs[3]/
NUM n/
DEC d := 1.50/
LETTER c := 'x'/
FLAG f := TRUE/
ACCEPT(n)/
ACCEPT(xs[0])/
xs[1] := twice(n)/
n := LENGTH(xs)/
hello()/
CHECK (n GT 1) { SHOW(n)/ } RECHECK (n EQ 1) { SKIP/ } RECHECK (f) { SHOW(d)/ } OTHERWISE { SHOW(c)/ }
REPEAT (f) { EXIT/ }
COUNT (NUM i := 0; i LT 3; i := i ADD 1) { SHOW(xs[i])/ }
COUNT (n := 0; n LT 3; n := n ADD 1) { SKIP/ }
FIND_COURSE("CS")/
f := CHECK_ELIGIBILITY(80, 50)/
FINISH"""
    prog = ast_of(src)
    kinds = {n.kind for n in prog.walk()}
    assert kinds == {"Program", "FunctionDecl", "Param", "Block", "VarDecl", "ArrayDecl", "Assign", "ArrayAssign",
                     "Call", "Input", "Output", "Return", "If", "Elif", "Repeat", "Count", "Exit", "Skip",
                     "AcademicCall", "BinaryOp", "Literal", "VarRef", "ArrayRef", "Length"}
    f1, f2 = prog.items[0], prog.items[1]
    assert (f1.return_type, f1.name, [(p.type, p.name) for p in f1.params]) == ("NUM", "twice", [("NUM", "a")])
    assert f1.name_pos == (2, 10) and f1.params[0].name_pos == (2, 20)
    assert f2.return_type == "EMPTY" and f2.body.stmts[1].value is None
    arr = prog.items[2]
    assert (arr.type, arr.name, arr.size, arr.name_pos) == ("NUM", "xs", 3, (11, 11))
    assert prog.items[3].init is None
    assert prog.items[4].init.value == "1.50" and prog.items[5].init.value == "x" and prog.items[6].init.value is True
    assert isinstance(prog.items[8].target, A.ArrayRef)
    assert isinstance(prog.items[9].value, A.Call) and prog.items[10].value.name_pos == (19, 13)
    if_ = prog.items[12]
    assert len(if_.elifs) == 2 and if_.else_ is not None and (if_.elifs[0].line, if_.elifs[0].col) == (21, 29)
    c1, c2 = prog.items[14], prog.items[15]
    assert isinstance(c1.init, A.VarDecl) and c1.init.name == "i" and isinstance(c2.init, A.Assign)
    assert c1.update.name == "i" and isinstance(c1.body.stmts[0].value, A.ArrayRef)
    assert prog.items[16].command == "FIND_COURSE" and len(prog.items[17].value.args) == 2


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_ast_is_identical_whichever_parser_built_the_tree(path):
    src = path.read_text(encoding="utf-8")
    shapes = {m: ast_of(src, m).shape() for m in WORKING_PARSERS}
    assert len({repr(s) for s in shapes.values()}) == 1


def test_no_ast_without_an_accepted_parse():
    assert wb.run("BEGIN\nNUM x := 5 - 3/\nFINISH").ast is None                  # syntax error
    assert wb.run("BEGIN\nNUM x := 12abc/\nFINISH").ast is None                  # lexical error
    demo = wb.run((ROOT / "examples" / "01_basic.nx").read_text(encoding="utf-8"), "LR(0)", prefer_shift=True)
    assert demo.ast is None                                                     # not a real parse


def test_cli_ast(capsys):
    assert cli_main(["ast", str(ROOT / "examples" / "03_array_function.nx"), "--parser", "LALR(1)"]) == 0
    out = capsys.readouterr().out
    assert "FunctionDecl NUM SUM_TWO  @3:1" in out and "ArrayDecl NUM scores[3]  @13:1" in out
    assert "34 AST nodes." in out
    assert cli_main(["ast", str(ROOT / "examples" / "invalid" / "missing_terminator.nx")]) == 1
    assert "No AST" in capsys.readouterr().out
