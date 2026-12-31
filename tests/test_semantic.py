"""Symbol table, scopes and declaration checks (nexa/semantic)."""
from pathlib import Path

import pytest

from nexa import workbench as wb
from nexa.semantic.symbols import symbol_row

ROOT = Path(__file__).resolve().parents[1]


def sem(body: str, method: str = "LL(1)"):
    res = wb.run(f"BEGIN\n{body}\nFINISH", method)
    assert res.accepted, res.diagnostics
    return res.semantic


def only_errors(body: str):
    """(line, col, message) of every SEMANTIC error; the body starts on line 2."""
    return [(d.line, d.column, d.message) for d in sem(body).errors]


def assert_one_error(body: str, line: int, col: int, text: str):
    errs = only_errors(body)
    assert len(errs) == 1, errs
    assert errs[0][:2] == (line, col) and text in errs[0][2], errs


@pytest.mark.parametrize("path", sorted((ROOT / "examples").glob("*.nx")), ids=lambda p: p.name)
def test_valid_examples_have_no_semantic_errors_or_warnings(path):
    res = wb.run(path.read_text(encoding="utf-8"))
    assert res.semantic.diagnostics == []
    assert wb.semantic_status(res) == "ACCEPTED - 0 semantic errors"


def test_every_diagnostic_is_semantic_with_a_position():
    s = sem("SHOW(y)/\nNUM u/\nSHOW(u)/")
    assert {d.phase for d in s.diagnostics} == {"SEMANTIC"}
    assert all(d.line and d.column for d in s.diagnostics)
    assert str(s.errors[0]).startswith("SEMANTIC ERROR at line 2, column 6:")
    assert str(s.warnings[0]).startswith("SEMANTIC WARNING at line 4, column 6:")


# ------------------------------------------------------------------ each error type
def test_undeclared_identifier():
    assert_one_error("SHOW(nobody)/", 2, 6, "undeclared identifier 'nobody'")
    assert_one_error("ghost := 1/", 2, 1, "undeclared identifier 'ghost'")
    assert_one_error("ACCEPT(ghost)/", 2, 8, "undeclared identifier 'ghost'")


def test_redeclaration_in_the_same_scope():
    assert_one_error("NUM a/\nTEXT a/", 3, 6, "'a' is already declared in this scope (a variable, at line 2, column 5)")
    assert_one_error("TASK EMPTY f(NUM p)\n{\n    NUM p := 1/\n}", 4, 9, "a parameter")
    assert_one_error("TASK EMPTY f(NUM p, DEC p)\n{\n}", 2, 25, "'p' is already declared")
    assert_one_error("TASK EMPTY f()\n{\n}\nNUM f/", 5, 5, "(a function, at line 2, column 12)")


def test_use_before_declaration():
    assert_one_error("SHOW(n)/\nNUM n := 1/", 2, 6, "'n' is used before its declaration (declared later at line 3")
    # no forward calls: a function must be declared above its first call
    assert_one_error("later()/\nTASK EMPTY later()\n{\n}", 2, 1, "'later' is used before its declaration")


def test_declaration_in_an_inner_scope_is_not_visible_outside():
    assert_one_error("CHECK (TRUE) { NUM inner := 1/ }\nSHOW(inner)/", 3, 6, "undeclared identifier 'inner'")


def test_array_without_index_and_index_on_non_array():
    assert_one_error("ARRAY NUM xs[2]/\nSHOW(xs)/", 3, 6, "array 'xs' is used without an index")
    assert_one_error("ARRAY NUM xs[2]/\nxs := 1/", 3, 1, "array 'xs' is used without an index")
    assert_one_error("NUM n := 1/\nSHOW(n[0])/", 3, 6, "'n' is a variable, not an array")
    assert_one_error("NUM n := 1/\nn[0] := 2/", 3, 1, "'n' is a variable, not an array")


def test_length_on_non_array():
    assert_one_error("NUM n := 1/\nSHOW(LENGTH(n))/", 3, 13, "LENGTH needs an array, but 'n' is a variable")
    assert only_errors("ARRAY NUM xs[2]/\nSHOW(LENGTH(xs))/") == []


def test_calling_something_that_is_not_a_function():
    assert_one_error("NUM n := 1/\nn()/", 3, 1, "'n' is a variable, not a function")
    assert_one_error("NUM n := 1/\nSHOW(n(2))/", 3, 6, "'n' is a variable, not a function")
    assert_one_error("TASK NUM f()\n{\n    GIVE 1/\n}\nSHOW(f)/", 6, 6, "'f' is a function, not a variable")


def test_wrong_number_of_arguments():
    fn = "TASK NUM add(NUM a, NUM b)\n{\n    GIVE a ADD b/\n}\n"
    assert_one_error(fn + "SHOW(add(1))/", 6, 6, "'add' takes 2 arguments but 1 argument was given")
    assert_one_error(fn + "add(1, 2, 3)/", 6, 1, "takes 2 arguments but 3 arguments were given")
    assert only_errors(fn + "SHOW(add(1, 2))/") == []
    assert_one_error('FLAG r := CHECK_ELIGIBILITY(80)/', 2, 11, "CHECK_ELIGIBILITY takes 2 arguments")
    assert_one_error('FIND_COURSE("a", "b")/', 2, 1, "FIND_COURSE takes 1 argument (TEXT name) but 2")


def test_give_rules():
    assert_one_error("GIVE 1/", 2, 1, "GIVE is only allowed inside a TASK")
    assert_one_error("TASK EMPTY f()\n{\n    GIVE 1/\n}", 4, 5, "'f' is an EMPTY function, so GIVE cannot return a value")
    assert_one_error("TASK NUM f()\n{\n    GIVE/\n}", 4, 5, "'f' must return a NUM value")
    assert only_errors("TASK EMPTY f()\n{\n    GIVE/\n}\nTASK NUM g()\n{\n    CHECK (TRUE) { GIVE 1/ }\n    GIVE 2/\n}") == []


def test_exit_and_skip_only_inside_loops():
    assert_one_error("EXIT/", 2, 1, "EXIT is only allowed inside a REPEAT or COUNT loop")
    assert_one_error("CHECK (TRUE) { SKIP/ }", 2, 16, "SKIP is only allowed inside a REPEAT or COUNT loop")
    ok = "REPEAT (TRUE) { CHECK (TRUE) { EXIT/ } SKIP/ }\nCOUNT (NUM i := 0; i LT 3; i := i ADD 1) { EXIT/ }"
    assert only_errors(ok) == []
    # a loop outside the function does not count for a GIVE-less function body
    assert_one_error("REPEAT (TRUE) {\nEXIT/\n}\nTASK EMPTY f()\n{\n    EXIT/\n}", 7, 5, "EXIT is only allowed")


def test_recursion_and_array_size():
    assert_one_error("TASK NUM f(NUM n)\n{\n    GIVE f(n)/\n}", 4, 10, "'f' calls itself")
    assert_one_error("ARRAY NUM xs[0]/", 2, 11, "must have at least 1 element")


# ------------------------------------------------------------------ warnings
def test_shadowing_is_a_warning_not_an_error():
    s = sem("NUM x := 1/\nCHECK (TRUE) { NUM x := 2/ SHOW(x)/ }\nSHOW(x)/")
    assert s.errors == []
    (w,) = s.warnings
    assert (w.line, w.column) == (3, 20) and w.severity == "warning"
    assert "'x' shadows the variable 'x' declared in scope 'global' at line 2, column 5" in w.message
    outer, inner = s.table.find("x")
    assert [str(u) for u in outer.uses] == ["4:6 r"] and [str(u) for u in inner.uses] == ["3:33 r"]
    p = sem("NUM n := 1/\nTASK EMPTY f(NUM n)\n{\n}")          # a parameter shadowing a global
    assert p.errors == [] and "'n' shadows the variable 'n'" in p.warnings[0].message


def test_read_before_assignment_warning_straight_line_only():
    s = sem("NUM u/\nSHOW(u)/\nSHOW(u)/")
    assert s.errors == [] and [(w.line, w.column) for w in s.warnings] == [(3, 6)]   # once per variable
    assert "'u' is read before any value is assigned to it" in s.warnings[0].message
    assert sem("NUM u/\nu := 1/\nSHOW(u)/").warnings == []
    assert sem("NUM u/\nACCEPT(u)/\nSHOW(u)/").warnings == []
    # inside a loop a later iteration may have assigned it: no warning
    assert sem("NUM u/\nREPEAT (TRUE) { SHOW(u)/ u := 1/ EXIT/ }").warnings == []
    assert sem("ARRAY NUM xs[2]/\nSHOW(xs[0])/").warnings == []                       # arrays: no warning


# ------------------------------------------------------------------ scopes
def test_count_variable_is_scoped_to_the_loop():
    s = sem("COUNT (NUM i := 0; i LT 3; i := i ADD 1) { SHOW(i)/ }\nSHOW(i)/")
    assert [(e.line, e.column) for e in s.errors] == [(3, 6)]
    assert "undeclared identifier 'i'" in s.errors[0].message
    (i,) = s.table.find("i")
    assert i.scope.kind == "count" and i.scope_name == "COUNT header @2:1" and i.level == 1
    body = i.scope.children[0]
    assert body.kind == "block" and body.parent is i.scope and body.level == 2
    assert [str(u) for u in i.uses] == ["2:20 r", "2:28 w", "2:33 r", "2:49 r"]
    # two loops can both declare i (different scopes)
    assert only_errors("COUNT (NUM i := 0; i LT 3; i := i ADD 1) { }\nCOUNT (NUM i := 0; i LT 3; i := i ADD 1) { }") == []


def test_scope_tree_and_lookup_walks_outward():
    s = sem("NUM g := 1/\nTASK EMPTY f(NUM p)\n{\n    CHECK (p GT g) { REPEAT (TRUE) { SHOW(g ADD p)/ EXIT/ } }\n}")
    t = s.table
    names = [(sc.name, sc.level, sc.parent.name if sc.parent else None) for sc in t.scopes]
    assert names == [("global", 0, None), ("function f", 1, "global"),
                     ("CHECK block @5:20", 2, "function f"), ("REPEAT block @5:36", 3, "CHECK block @5:20")]
    inner = t.scopes[-1]
    assert inner.lookup("p").kind == "parameter" and inner.lookup("g").scope is t.global_scope
    assert inner.lookup_local("g") is None and inner.path == "global > function f > CHECK block @5:20 > REPEAT block @5:36"
    assert [sym.name for sym in t.symbols(t.scopes[1])] == ["p"]
    assert [sym.name for sym in t.symbols(t.global_scope, recursive=False)] == ["g", "f"]


def test_symbol_rows():
    s = sem('TASK FLAG ok(NUM m, DEC d)\n{\n    GIVE m GT d/\n}\nARRAY TEXT names[4]/\nFLAG r := ok(1, 2.5)/')
    rows = [symbol_row(x) for x in s.table.symbols()]
    assert rows == [
        # Width / Offset: textbook relative addresses; a function's width = the size of its locals,
        # and offsets restart at 0 inside it (parameters first)
        ["ok", "function", "FLAG", "12", "", "global", "0", "2:11", "(NUM m, DEC d)", "-", "7:11 call"],
        ["m", "parameter", "NUM", "4", "0", "function ok", "1", "2:18", "", "yes", "4:10 r"],
        ["d", "parameter", "DEC", "8", "4", "function ok", "1", "2:25", "", "yes", "4:15 r"],
        ["names", "array", "TEXT", "32", "0", "global", "0", "6:12", "4", "no", ""],
        ["r", "variable", "FLAG", "1", "32", "global", "0", "7:6", "", "yes", ""],
    ]


@pytest.mark.parametrize("method", ["SLR(1)", "CLR(1)", "LALR(1)"])
def test_same_symbol_table_from_every_parser(method):
    src = (ROOT / "examples" / "05_loops.nx").read_text(encoding="utf-8")
    ref, other = wb.run(src, "LL(1)").semantic, wb.run(src, method).semantic
    assert [symbol_row(s) for s in other.table.symbols()] == [symbol_row(s) for s in ref.table.symbols()]


def test_no_semantic_result_without_an_accepted_parse():
    res = wb.run("BEGIN\nSHOW(x)\nFINISH")
    assert res.semantic is None and wb.semantic_status(res).startswith("NOT ANALYSED")


def test_cli_symbols(capsys):
    from nexa.__main__ import main as cli_main
    assert cli_main(["symbols", str(ROOT / "examples" / "03_array_function.nx"), "--parser", "SLR(1)"]) == 0
    out = capsys.readouterr().out
    assert "function SUM_TWO @3:10  (level 1): first, second" in out
    assert "Name             Kind       Type   Width  Offset  Scope" in out and out.rstrip().endswith("ACCEPTED - 0 semantic errors")
    assert cli_main(["symbols", str(ROOT / "examples" / "invalid" / "missing_terminator.nx")]) == 1
    assert "NOT ANALYSED" in capsys.readouterr().out


# ------------------------------------------------------------------ the example files
def test_symbol_table_of_03_array_function():
    res = wb.run((ROOT / "examples" / "03_array_function.nx").read_text(encoding="utf-8"))
    t = res.semantic.table
    assert res.ok and res.semantic.diagnostics == []
    assert [s.name for s in t.scopes] == ["global", "function SUM_TWO", "function DISPLAY_MESSAGE"]
    by_name = {s.name: s for s in t.symbols()}
    assert set(by_name) == {"SUM_TWO", "first", "second", "DISPLAY_MESSAGE", "scores", "result"}
    f = by_name["SUM_TWO"]
    assert (f.kind, f.type, f.params, f.scope_name, f.level, f.declared) == (
        "function", "NUM", [("NUM", "first"), ("NUM", "second")], "global", 0, "3:10")
    assert [str(u) for u in f.uses] == ["17:15 call"]
    for name, col in (("first", 22), ("second", 33)):
        p = by_name[name]
        assert (p.kind, p.type, p.scope_name, p.level, p.declared, p.initialized) == (
            "parameter", "NUM", "function SUM_TWO", 1, f"3:{col}", True)
    assert [str(u) for u in by_name["first"].uses] == ["5:10 r"]
    assert [str(u) for u in by_name["second"].uses] == ["5:20 r"]
    d = by_name["DISPLAY_MESSAGE"]
    assert (d.type, d.params, [str(u) for u in d.uses]) == ("EMPTY", [], ["18:1 call"])
    arr = by_name["scores"]
    assert (arr.kind, arr.type, arr.size, arr.declared, arr.initialized) == ("array", "NUM", 3, "13:11", False)
    assert [str(u) for u in arr.uses] == ["14:1 w", "15:1 w", "16:1 w", "17:23 r", "17:34 r", "20:13 r"]
    r = by_name["result"]
    assert (r.kind, r.initialized, [str(u) for u in r.uses]) == ("variable", True, ["19:6 r"])
    assert arr.positions()[0] == (13, 11, 6) and len(arr.positions()) == 7


def _expected_from_comments(path: Path) -> list[tuple[int, bool, str]]:
    """'// line N: [warning: ]text' comments -> (N, is_warning, text); N must be the comment's own line."""
    out = []
    for i, text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if "// line " in text:
            note = text.split("// line ", 1)[1]
            n, msg = note.split(":", 1)
            assert int(n) == i, f"comment on line {i} says line {n}"
            msg = msg.strip()
            out.append((i, msg.startswith("warning:"), msg))
    return out


@pytest.mark.parametrize("method", ["LL(1)", "SLR(1)", "CLR(1)", "LALR(1)"])
def test_semantic_errors_example_reports_each_error_on_its_line(method):
    path = ROOT / "examples" / "invalid" / "semantic_errors.nx"
    res = wb.run(path.read_text(encoding="utf-8"), method)
    assert res.accepted and not res.ok                       # parses, but semantically rejected
    expected = _expected_from_comments(path)
    got = [(d.line, d.is_warning) for d in res.semantic.diagnostics]
    assert got == [(n, w) for n, w, _ in expected]
    assert len(res.semantic.errors) == 13 and len(res.semantic.warnings) == 2
    keyword = {11: "already declared", 17: "EMPTY function", 22: "must return a NUM", 25: "undeclared identifier",
               26: "used before its declaration", 28: "without an index", 29: "not an array",
               30: "LENGTH needs an array", 31: "not a function", 32: "takes 2 arguments but 1",
               33: "GIVE is only allowed inside a TASK", 34: "EXIT is only allowed", 37: "SKIP is only allowed",
               38: "shadows", 41: "read before any value"}
    for d in res.semantic.diagnostics:
        assert keyword[d.line] in d.message, d
    assert wb.semantic_status(res) == "SEMANTIC ERRORS: 13"


def test_cli_run_reports_semantic_errors():
    import subprocess, sys
    out = subprocess.run([sys.executable, "-m", "nexa", "run", "examples/invalid/semantic_errors.nx", "--no-tree"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 1
    assert "Parse status: ACCEPTED" in out.stdout and out.stdout.rstrip().endswith("SEMANTIC ERRORS: 13")
