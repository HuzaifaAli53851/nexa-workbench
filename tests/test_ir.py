"""Phase 3 parts 2-4: the SDD, the annotated parse tree and three-address code."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from nexa import workbench as wb
from nexa.__main__ import main
from nexa.grammar.grammar import nexa_grammar
from nexa.ir import sdd as S
from nexa.ir.annotate import SDDError, annotate
from nexa.ir.tac_runner import run_tac

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.nx"))
IR_PARSERS = ["LL(1)", "SLR(1)", "CLR(1)", "LALR(1)"]


def compile_ir(src: str, method: str = "LL(1)"):
    r = wb.run(src, method)
    assert wb.ir_blocker(r) is None, [str(d) for d in r.diagnostics]
    return wb.annotate_program(r)


def tac(body: str, method: str = "LL(1)") -> list[str]:
    """TAC of BEGIN body FINISH: one string per instruction, label placements as 'L1:'."""
    return [str(x) for x in compile_ir(f"BEGIN\n{body}\nFINISH", method).tac.instrs]


def after(code: list[str], first: str) -> list[str]:
    """The code from the first instruction equal to `first`."""
    return code[code.index(first):]


DECLS = "NUM a := 0/\nNUM b := 1/\nNUM c := 2/\nNUM d := 3/\n"


# ====================================================================== the SDD
def test_every_production_has_an_sdd_entry():
    g = nexa_grammar()
    assert len(g.productions) == 112
    for p in g.productions:
        e = S.SDD.get((p.lhs, tuple(p.rhs)))
        assert e is not None, f"no SDD entry for {p}"
        assert e.production is p and e.index == p.index
        assert e.rules_text
    assert len(S.SDD) == len(g.productions)


def test_attribute_kinds_are_recorded():
    e = S.SDD[("ArithTail", ("ADD", "Term", "ArithTail"))]
    assert e.head == "ArithTail -> ADD Term ArithTail1"
    assert e.kinds == {"ArithTail1.inh": "I", "ArithTail.syn": "S"}
    assert e.kinds_text == "S: ArithTail.syn; I: ArithTail1.inh"
    e = S.SDD[("ArithTail", ())]
    assert e.rules_text == "ArithTail.syn = ArithTail.inh"
    e = S.SDD[("IfStmt", ("CHECK", "LPAREN", "Expr", "RPAREN", "Block", "ElsePart"))]
    assert {"Expr.true", "Expr.false", "ElsePart.inh", "Block.next"} <= {t for t, k in e.kinds.items() if k == "I"}
    e = S.SDD[("RepeatStmt", ("REPEAT", "LPAREN", "Expr", "RPAREN", "Block"))]
    assert e.kinds["begin"] == "local" and e.kinds["RepeatStmt.code"] == "S"
    # textbook subscripts: a symbol that repeats the head, or occurs twice, is numbered
    assert S.SDD[("IdStmtTail", ("LBRACKET", "Expr", "RBRACKET", "ASSIGN", "Expr"))].names[1::3] == ["Expr1", "Expr2"]


def test_every_tail_passes_inh_down_and_syn_up():
    """Fig. 5.13: X -> Y Tail sets Tail.inh; Tail -> op Y Tail1 sets Tail1.inh, Tail.syn = Tail1.syn;
    Tail -> ε sets Tail.syn = Tail.inh."""
    for tail in ("OrTail", "AndTail", "ArithTail", "TermTail", "ArgTail", "ParamTail"):
        eps = S.SDD[(tail, ())]
        assert eps.kinds == {f"{tail}.syn": "S"} and eps.rules_text == f"{tail}.syn = {tail}.inh"
        for e in S.entries():
            if e.lhs == tail and e.production.rhs:
                assert e.kinds == {f"{tail}1.inh": "I", f"{tail}.syn": "S"}, e.head


def test_sdd_is_l_attributed_on_every_example():
    """The evaluator refuses a rule that reads a right sibling or the parent's synthesized attributes."""
    for f in EXAMPLES:
        ann = compile_ir(f.read_text(encoding="utf-8"))
        assert ann.steps


def test_a_rule_that_is_not_l_attributed_is_refused(monkeypatch):
    e = S.SDD[("ArithExpr", ("Term", "ArithTail"))]
    bad = S.I("Term.peek", "Term.peek = ArithTail.syn", lambda p: p("ArithTail.syn"))
    bad.kind = "I"
    monkeypatch.setattr(e, "rules", [bad] + e.rules)
    with pytest.raises(SDDError, match="not L-attributed"):
        compile_ir("BEGIN\nNUM a := 1/\nFINISH")


def test_sdd_find():
    found = S.find("jump(")
    assert any(e.lhs == "Expr" for e in found)
    assert all("jump(" in (e.head + e.rules_text).lower() for e in found)


# ====================================================================== annotated parse tree
def test_annotated_tree_stores_attributes_and_rules():
    ann = compile_ir("BEGIN\nNUM a := 1/\nNUM b := 2/\nNUM c := 3/\na := b ADD c MULTIPLY a/\nFINISH")
    nodes = list(ann.root.walk())
    tails = [n for n in nodes if n.symbol == "ArithTail" and n.entry.production.rhs]
    assert tails and str(tails[0].attrs["inh"]) == "b" and str(tails[0].attrs["syn"]) == "t2"
    terms = [n for n in nodes if n.symbol == "TermTail" and n.entry.production.rhs]
    assert str(terms[0].attrs["inh"]) == "c"
    entry, rule = tails[0].rule_of["syn"]
    assert entry.head == "ArithTail -> ADD Term ArithTail1" and rule.text == "ArithTail.syn = ArithTail1.syn"
    assert "inh" in tails[0].inherited and "syn" not in tails[0].inherited
    # every non-terminal used a production with an SDD entry, every terminal has its lexeme
    for n in nodes:
        if n.is_epsilon:
            continue
        assert n.attrs, n.label
        assert n.entry is not None or n.is_terminal


def test_evaluation_order_is_depth_first_left_to_right():
    ann = compile_ir("BEGIN\nNUM a := 1/\nNUM b := 2/\nNUM c := 3/\na := b SUBTRACT c SUBTRACT a/\nFINISH")
    assert [s.n for s in ann.steps] == list(range(1, len(ann.steps) + 1))
    first = {}
    for s in ann.steps:
        first.setdefault((id(s.node), s.attr), s.n)
    for n in ann.root.walk():
        for k in n.inherited:      # a node's inherited attributes come before everything in its subtree
            for c in n.walk():
                for a in c.attrs:
                    if c is not n or a not in n.inherited:
                        assert first[(id(n), k)] < first[(id(c), a)], (n.label, k, c.label, a)
    # the textbook's step text
    line = next(s.text() for s in ann.steps if s.node.symbol == "ArithTail" and s.attr == "inh"
                and str(s.value) == "t1")
    assert re.match(r"#\d+\s+ArithTail\.inh = t1   \(rule: ArithTail -> SUBTRACT Term ArithTail1: "
                    r"ArithTail1\.inh = t = new Temp\(\)", line), line


def test_annotated_tree_text_filters():
    ann = compile_ir("BEGIN\nNUM a := 1/\nFINISH")
    full = ann.tree_text()
    assert "ε" in full
    assert "ε" not in ann.tree_text(hide_epsilon=True)
    slim = ann.tree_text(hide_epsilon=True, only_with_attrs=True)
    assert "VarInit   [inh=a, code=1 instr]" in slim
    assert "TermTail   [inh=1, syn=1]" in full


# ====================================================================== TAC: expressions
def test_tac_precedence():
    assert after(tac(DECLS + "a := b ADD c MULTIPLY d/"), "t1 = c * d") == ["t1 = c * d", "t2 = b + t1", "a = t2"]


def test_tac_left_associative():
    code = after(tac(DECLS + "a := b SUBTRACT c SUBTRACT d/"), "t1 = b - c")
    assert code == ["t1 = b - c", "t2 = t1 - d", "a = t2"]
    code = after(tac(DECLS + "a := b DIVIDE c MULTIPLY d MOD b/"), "t1 = b / c")
    assert code == ["t1 = b / c", "t2 = t1 * d", "t3 = t2 % b", "a = t3"]


def test_tac_parentheses_and_unary_minus():
    code = after(tac(DECLS + "a := -(b ADD c) MULTIPLY -d/"), "t1 = b + c")
    assert code == ["t1 = b + c", "t2 = minus t1", "t3 = minus d", "t4 = t2 * t3", "a = t4"]


def test_tac_arrays():
    code = tac("ARRAY NUM arr[3]/\nNUM i := 1/\narr[i] := 5/\nNUM a := arr[i ADD 1]/")
    assert code == ["i = 1", "t1 = i * 4", "arr[t1] = 5", "t2 = i + 1", "t3 = t2 * 4", "t4 = arr[t3]", "a = t4"]
    code = tac("ARRAY DEC xs[2]/\nxs[1] := 2/\nACCEPT(xs[0])/")
    assert code == ["t1 = 1 * 8", "t2 = (DEC) 2", "xs[t1] = t2", "t3 = 0 * 8", "read t4", "xs[t3] = t4"]


def test_tac_widening():
    code = tac("NUM y := 2/\nDEC x := y/\nx := x ADD y/\nPRECISE p := x/")
    assert code == ["y = 2", "t1 = (DEC) y", "x = t1", "t2 = (DEC) y", "t3 = x + t2", "x = t3",
                    "t4 = (PRECISE) x", "p = t4"]


def test_tac_text_concatenation_and_length():
    code = tac('TEXT s := "a" ADD "b"/\nARRAY NUM v[4]/\nNUM n := LENGTH(v)/')
    assert code == ['t1 = "a" + "b"', "s = t1", "n = 4"]


# ====================================================================== TAC: booleans
def test_tac_short_circuit_all():
    code = tac("NUM x := 1/\nNUM y := 2/\nCHECK (x GT 0 ALL y GT 0) { SHOW(1)/ }")
    assert after(code, "if x > 0 goto L1") == [
        "if x > 0 goto L1", "goto L2", "L1:", "if y > 0 goto L3", "goto L2", "L3:", "print 1", "L2:"]


def test_tac_short_circuit_any_and_not():
    code = tac("NUM x := 1/\nNUM y := 2/\nCHECK (x GT 0 ANY NOT (y GT 0)) { SHOW(1)/ }")
    assert after(code, "if x > 0 goto L1") == [
        "if x > 0 goto L1", "goto L2", "L2:", "if y > 0 goto L3", "goto L1", "L1:", "print 1", "L3:"]


def test_tac_flag_assignment_uses_jumping_code():
    code = tac("NUM x := 1/\nFLAG f := x GT 0/\nFLAG g := f/\nFLAG h := TRUE/")
    assert code == ["x = 1", "if x > 0 goto L1", "goto L2", "L1:", "t1 = TRUE", "goto L3", "L2:", "t1 = FALSE",
                    "L3:", "f = t1", "g = f", "h = TRUE"]


def test_tac_flag_variable_and_constant_as_conditions():
    code = tac("FLAG f := TRUE/\nCHECK (f) { SHOW(1)/ }\nREPEAT (FALSE) { SHOW(2)/ }")
    assert code[:5] == ["f = TRUE", "if f goto L1", "goto L2", "L1:", "print 1"]
    assert "goto L4" in code          # REPEAT (FALSE): the test is a jump to the exit


def test_tac_comparing_flags_materializes_them():
    code = tac("NUM x := 1/\nFLAG f := (x GT 0) EQ TRUE/")
    assert code[:9] == ["x = 1", "if x > 0 goto L1", "goto L2", "L1:", "t1 = TRUE", "goto L3", "L2:",
                        "t1 = FALSE", "L3:"]
    assert "if t1 == TRUE goto L4" in code


# ====================================================================== TAC: statements
def test_tac_check_recheck_otherwise():
    code = tac("NUM m := 70/\nCHECK (m GE 90) { SHOW(1)/ }\nRECHECK (m GE 60) { SHOW(2)/ }\nOTHERWISE { SHOW(3)/ }")
    assert code == ["m = 70", "if m >= 90 goto L1", "goto L2", "L1:", "print 1", "goto L3",
                    "L2:", "if m >= 60 goto L4", "goto L5", "L4:", "print 2", "goto L3",
                    "L5:", "print 3", "L3:"]


def test_tac_repeat():
    code = tac("NUM i := 0/\nREPEAT (i LT 3) { i := i ADD 1/ }\nSHOW(i)/")
    assert code == ["i = 0", "L1:", "if i < 3 goto L2", "goto L3", "L2:", "t1 = i + 1", "i = t1", "goto L1",
                    "L3:", "print i"]


def test_tac_count_with_exit_and_skip():
    code = tac("COUNT (NUM i := 0; i LT 5; i := i ADD 1)\n{\n CHECK (i EQ 1) { SKIP/ }\n CHECK (i EQ 3) { EXIT/ }\n"
               " SHOW(i)/\n}")
    assert code == ["i = 0",
                    "L1:", "if i < 5 goto L2", "goto L3",
                    "L2:", "if i == 1 goto L4", "goto L5", "L4:", "goto L6",        # SKIP -> the update
                    "L5:", "if i == 3 goto L7", "goto L8", "L7:", "goto L3",        # EXIT -> after the loop
                    "L8:", "print i",
                    "L6:", "t1 = i + 1", "i = t1", "goto L1",
                    "L3:"]
    out = run_tac(compile_ir("BEGIN\n" + "COUNT (NUM i := 0; i LT 5; i := i ADD 1)\n{\n CHECK (i EQ 1) { SKIP/ }\n"
                             " CHECK (i EQ 3) { EXIT/ }\n SHOW(i)/\n}\nFINISH").tac)
    assert out.output == ["0", "2"]


def test_tac_skip_in_repeat_goes_to_the_test():
    code = tac("NUM i := 0/\nREPEAT (i LT 4)\n{\n i := i ADD 1/\n CHECK (i EQ 2) { SKIP/ }\n SHOW(i)/\n}")
    assert code[1:3] == ["L1:", "if i < 4 goto L2"]
    assert code[code.index("if i == 2 goto L4") + 3] == "goto L1"


def test_tac_functions():
    src = ("BEGIN\nTASK NUM twice(NUM x)\n{\n GIVE x MULTIPLY 2/\n}\nTASK EMPTY hi(NUM n)\n{\n SHOW(n)/\n}\n"
           "NUM r := twice(3) ADD 1/\nhi(r)/\nFINISH")
    ann = compile_ir(src)
    assert [str(x) for x in ann.tac.instrs] == [
        "param 3", "t1 = call twice, 1", "t2 = t1 + 1", "r = t2", "param r", "call hi, 1",
        "func twice:", "t3 = x * 2", "return t3", "endfunc",
        "func hi:", "print n", "endfunc"]
    assert run_tac(ann.tac).output == ["7"]


def test_tac_argument_and_return_widening():
    code = tac("TASK DEC half(DEC v)\n{\n GIVE 1/\n}\nDEC h := half(4)/")
    assert code == ["t1 = (DEC) 4", "param t1", "t2 = call half, 1", "h = t2",
                    "func half:", "t3 = (DEC) 1", "return t3", "endfunc"]


def test_tac_nested_calls_get_their_own_frames():
    """Recursion is refused by the semantic analysis (v2.1); a function calling another one is fine."""
    src = ("BEGIN\nTASK NUM sq(NUM k)\n{\n GIVE k MULTIPLY k/\n}\n"
           "TASK NUM sum_sq(NUM k, NUM j)\n{\n NUM s := sq(k)/\n CHECK (j GT 0) { GIVE s ADD sq(j)/ }\n GIVE s/\n}\n"
           "NUM k := 10/\nSHOW(sum_sq(3, 4))/\nSHOW(sum_sq(2, 0))/\nSHOW(k)/\nFINISH")
    assert run_tac(compile_ir(src).tac).output == ["25", "4", "10"]


def test_tac_academic_commands():
    code = tac('NUM n := SEARCH_UNIVERSITY("UK")/\nFIND_COURSE("Business")/\nFLAG ok := CHECK_ELIGIBILITY(70, 60.5)/')
    assert code == ['param "UK"', "t1 = call SEARCH_UNIVERSITY, 1", "n = t1",
                    'param "Business"', "call FIND_COURSE, 1",
                    "param 70", "param 60.5", "t2 = call CHECK_ELIGIBILITY, 2", "ok = t2"]
    out = run_tac(compile_ir('BEGIN\nNUM n := SEARCH_UNIVERSITY("Mars")/\nSHOW(n)/\n'
                             'SHOW(CHECK_ELIGIBILITY(70, 60.5))/\nFINISH').tac)
    assert out.output == ["No matches", "0", "TRUE"]


def test_every_instruction_remembers_its_source_line():
    ann = compile_ir((ROOT / "examples" / "02_condition.nx").read_text(encoding="utf-8"))
    lines = {str(x): x.line for x in ann.tac.instrs if x.op != "label"}
    assert lines['print "Good"'] == 12 and lines["t1 = marks + bonus"] == 5 and lines["if total >= 60 goto L5"] == 10
    assert all(x.line > 0 for x in ann.tac.instrs)


# ====================================================================== the runner
def test_show_format():
    src = ("BEGIN\nNUM n := 85/\nDEC d := -5/\nDEC e := 7.5/\nPRECISE p := 125000.75/\nFLAG f := n GT 1/\n"
           "LETTER l := 'A'/\nTEXT t := \"hi\"/\nSHOW(n)/\nSHOW(d)/\nSHOW(e)/\nSHOW(p)/\nSHOW(f)/\nSHOW(l)/\nSHOW(t)/\n"
           "SHOW(7 DIVIDE 2)/\nSHOW(7.0 DIVIDE 2)/\nFINISH")
    assert run_tac(compile_ir(src).tac).output == ["85", "-5.0", "7.5", "125000.75", "TRUE", "A", "hi", "3", "3.5"]


@pytest.mark.parametrize("body, message, line", [
    ("NUM z := 0/\nNUM a := 5 DIVIDE z/", "division by zero", 3),
    ("ARRAY NUM v[2]/\nNUM i := 2/\nv[i] := 1/", "index 2 is outside the array 'v'", 4),
    ("ARRAY NUM v[2]/\nNUM a := v[0]/", "'v[0]' is read before it has a value", 3),
    ("NUM x/\nACCEPT(x)/", "no more inputs", 3),
])
def test_runtime_errors(body, message, line):
    out = run_tac(compile_ir(f"BEGIN\n{body}\nFINISH").tac)
    assert out.error is not None and message in out.error.message and out.error.line == line
    assert str(out.error).startswith(f"RUNTIME line {line}: ")


def test_input_is_converted_to_the_target_type():
    ann = compile_ir("BEGIN\nDEC x/\nACCEPT(x)/\nSHOW(x)/\nFINISH")
    assert run_tac(ann.tac, ["3"]).output == ["3.0"]
    assert "not a DEC value" in run_tac(ann.tac, ["abc"]).error.message


# ====================================================================== every example
def expected_block(path: Path) -> tuple[list[str], list[str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    inputs: list[str] = []
    for ln in lines:
        if ln.startswith("// input:"):
            inputs = [x.strip() for x in ln.split(":", 1)[1].split(",") if x.strip()]
    k = lines.index("// expected output:")
    return inputs, [ln[3:] if ln.startswith("// ") else ln[2:] for ln in lines[k + 1:] if ln.startswith("//")]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_runs_to_its_expected_output(path):
    inputs, expected = expected_block(path)
    assert expected
    for method in IR_PARSERS:
        out = run_tac(compile_ir(path.read_text(encoding="utf-8"), method).tac, inputs)
        assert out.error is None, out.error
        assert out.output == expected, method


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_the_same_tac_from_every_parser(path):
    src = path.read_text(encoding="utf-8")
    texts = {m: compile_ir(src, m).tac.text() for m in IR_PARSERS}
    assert len(set(texts.values())) == 1
    orders = {m: [s.text() for s in compile_ir(src, m).steps] for m in IR_PARSERS}
    assert len({tuple(v) for v in orders.values()}) == 1


@pytest.mark.parametrize("name", ["semantic_errors.nx", "type_errors.nx"])
def test_no_tac_for_a_program_with_errors(name):
    r = wb.run((ROOT / "examples" / "invalid" / name).read_text(encoding="utf-8"))
    why = wb.ir_blocker(r)
    assert why is not None and "semantic / type error" in why
    assert wb.annotate_program(r) is None


def test_no_tac_without_an_accepted_parse():
    r = wb.run((ROOT / "examples" / "invalid" / "missing_terminator.nx").read_text(encoding="utf-8"))
    assert "rejected" in wb.ir_blocker(r)
    r = wb.run((ROOT / "examples" / "invalid" / "lexical_errors.nx").read_text(encoding="utf-8"))
    assert "lexical" in wb.ir_blocker(r)


# ====================================================================== CLI
def test_cli_sdd(capsys):
    assert main(["sdd"]) == 0
    out = capsys.readouterr().out
    assert "(112 of 112 productions)" in out
    assert "ArithTail -> ADD Term ArithTail1" in out and "[I] ArithTail1.inh = t = new Temp(); gen(t '=' ArithTail.inh.addr '+' Term.addr)" in out
    assert main(["sdd", "--find", "ElsePart"]) == 0
    out = capsys.readouterr().out
    assert "ElsePart -> OTHERWISE Block" in out and "ArithTail" not in out


def test_cli_annotate(capsys):
    f = str(ROOT / "examples" / "02_condition.nx")
    assert main(["annotate", f]) == 0
    out = capsys.readouterr().out
    tree = out.split("\n", 3)[3]
    assert "ANNOTATED PARSE TREE" in out and "RelTail   [inh=total" in tree and "ε" not in tree
    assert main(["annotate", f, "--order", "--parser", "SLR(1)"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"#1\s+BEGIN\.lexeme = BEGIN", out)
    assert "Expr.true = L3   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Expr.true = newlabel())" in out


def test_cli_tac(capsys):
    f = str(ROOT / "examples" / "05_loops.nx")
    assert main(["tac", f, "--run", "--input", "5"]) == 0
    out = capsys.readouterr().out
    assert "THREE-ADDRESS CODE  (40 instructions, 10 temporaries, 15 labels)" in out and "// line 19: DEC ratio := -2.5 MULTIPLY (x DIVIDE 4)/" in out
    assert out.rstrip().endswith("7\n-2.5")
    assert main(["tac", str(ROOT / "examples" / "invalid" / "type_errors.nx")]) == 1
    assert "Not generated: fix the 21 semantic / type errors first" in capsys.readouterr().out
    assert main(["tac", f, "--run"]) == 1
    assert "RUNTIME line 18: ACCEPT needs an input value" in capsys.readouterr().out
