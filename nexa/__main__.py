"""Terminal interface for the Nexa compiler workbench.

Examples
  python -m nexa run examples/01_basic.nx
  python -m nexa run examples/01_basic.nx --no-trace
  python -m nexa run examples/01_basic.nx --parser "SLR(1)"   # any of the 5 methods
  python -m nexa run examples/01_basic.nx --parser "LR(0)" --prefer-shift   # LR(0) demo only
  python -m nexa tokens examples/05_loops.nx
  python -m nexa tokens examples/05_loops.nx --stream   # <NUM> <ID, marks> <ASSIGN> ... per line
  python -m nexa grammar            # grammar, FIRST/FOLLOW, compatibility report
  python -m nexa table              # LL(1) predictive table (non-empty cells)
  python -m nexa states --parser "SLR(1)" [--state N] [--find TEXT]   # LR item sets + transitions
  python -m nexa dfa [examples/01_basic.nx]               # lexer DFA edges (+ path per lexeme)
  python -m nexa dfa FILE --line N [--explain]            # step table of one line (+ plain English)
  python -m nexa phases examples/02_condition.nx [--parser "LL(1)"]   # the six phase badges
  python -m nexa lr0-report [--out FILE]   # LR(0) prefer-shift experiment -> docs/LR0_PREFER_SHIFT_RESULTS.md
  python -m nexa ast examples/03_array_function.nx [--parser "LALR(1)"]   # abstract syntax tree
  python -m nexa symbols examples/03_array_function.nx   # scopes, symbol table, SEMANTIC errors
  python -m nexa types examples/invalid/type_errors.nx   # type of every expression, type errors
  python -m nexa sdd [--find ArithTail]                    # the SDD: semantic rules of every production
  python -m nexa annotate examples/02_condition.nx [--order] [--all]   # annotated parse tree / evaluation order
  python -m nexa tac examples/05_loops.nx [--run --input 5]            # three-address code (+ run it)
  python -m nexa analyze --list            # Grammar Lab presets
  python -m nexa analyze [--preset NAME | --file grammar.txt] [--max-length N] [--time-limit S]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import workbench as wb
from .grammar.grammar import EPSILON
from .grammar.nexa_grammar import GRAMMAR_VERSION
from .lexer import tokenize


def _hr(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def cmd_tokens(args) -> int:
    lex = tokenize(_read(args.file))
    if args.stream:
        _hr("TOKEN STREAM  (line | <TYPE> or <TYPE, lexeme> for identifiers and literals)")
        print(wb.token_stream_text(lex.tokens))
    else:
        _hr("TOKENS")
        print(f"{'LINE:COL':<10}{'CATEGORY':<16}{'TYPE':<20}LEXEME")
        for t in lex.tokens:
            print(f"{f'{t.line}:{t.column}':<10}{t.category:<16}{t.type:<20}{t.lexeme}")
    for e in lex.errors:
        print(e)
    return 0 if lex.ok else 1


PREFER_SHIFT_BANNER = "NOT A REAL LR(0) PARSE - conflicts were resolved by preferring shift."


def cmd_run(args) -> int:
    src = _read(args.file)
    result = wb.run(src, args.parser, prefer_shift=args.prefer_shift)
    print(f"Nexa grammar v{GRAMMAR_VERSION} | parser: {args.parser} | file: {args.file}")
    if args.prefer_shift:
        print(f"*** {PREFER_SHIFT_BANNER} ***")

    _hr("TOKEN STREAM")
    for t in result.lex.tokens:
        print(f"  {t.line:>3}:{t.column:<4} {str(t)}")

    if result.parse and not args.no_trace:
        _hr(f"{args.parser} STACK TRACE")
        steps = result.parse.steps
        w_stack = min(60, max(len(s.stack) for s in steps))
        w_in = min(45, max(len(s.input) for s in steps))
        print(f"{'STEP':>5}  {'STACK (top at right)':<{w_stack}}  {'INPUT':<{w_in}}  ACTION")
        for s in steps:
            stack = s.stack if len(s.stack) <= w_stack else "..." + s.stack[-(w_stack - 3):]
            print(f"{s.step:>5}  {stack:<{w_stack}}  {s.input:<{w_in}}  {s.action}")

    if result.parse and result.parse.accepted and not args.no_tree:
        _hr("PARSE TREE")
        print(result.parse.tree.render())

    _hr("RESULT")
    if args.prefer_shift:
        n = sum("preferring SHIFT" in s.action for s in result.parse.steps) if result.parse else 0
        print(f"  ({PREFER_SHIFT_BANNER} Conflict cells resolved this way: {n})")
    if result.accepted:
        n = len(result.parse.steps)
        print(f"Parse status: ACCEPTED  ({len(result.lex.tokens)} tokens, {n} parser steps, "
              f"{result.parse.tree.count()} tree nodes)")
        if result.semantic is not None and result.semantic.diagnostics:
            for d in result.semantic.diagnostics:
                print(" ", d)
            print(wb.semantic_status(result))
        return 0 if result.ok else 1
    print("Parse status: REJECTED")
    for d in result.diagnostics:
        print(" ", d)
    return 1


def cmd_grammar(args) -> int:
    g = wb.grammar()
    _hr(f"NEXA GRAMMAR v{GRAMMAR_VERSION}  ({len(g.productions)} productions, "
        f"{len(g.nonterminals)} non-terminals, {len(g.terminals)} terminals)")
    for p in g.productions:
        print(f"  {p.index:>3}  {p}")
    _hr("FIRST / FOLLOW")
    print(f"  {'NON-TERMINAL':<14} {'NULLABLE':<9} FIRST  |  FOLLOW")
    for n in g.nonterminals:
        first = ", ".join(sorted(g.first[n], key=lambda s: (s == EPSILON, s)))
        follow = ", ".join(sorted(g.follow[n]))
        print(f"  {n:<14} {'yes' if n in g.nullable else 'no':<9} {{{first}}}  |  {{{follow}}}")
    _hr("GRAMMAR VALIDATION")
    warnings = g.validate()
    print("  no unreachable productions, unknown or unused terminals" if not warnings else
          "\n".join(f"  {w.kind}: {w.message}" for w in warnings))
    _hr("PARSER COMPATIBILITY")
    print(f"  {'METHOD':<9}{'STATES':>7}  {'CONFLICTS':>9}  {'STATUS':<22} DRIVER")
    for c in wb.compatibility_report():
        st = "-" if c.states is None else str(c.states)
        print(f"  {c.method:<9}{st:>7}  {len(c.conflicts):>9}  {c.status:<22} "
              f"{('ready (stops at a conflict)' if c.conflicts else 'ready') if c.driver_ready else 'not ready'}")
    for c in wb.compatibility_report():
        if c.conflicts:
            limit = len(c.conflicts) if args.all else 8
            _hr(f"{c.method} CONFLICTS ({len(c.conflicts)})")
            for x in c.conflicts[:limit]:
                print("  ", x)
            if len(c.conflicts) > limit:
                print(f"   ... {len(c.conflicts) - limit} more (use --all)")
    return 0


def cmd_table(args) -> int:
    t = wb.ll1_table()
    _hr("LL(1) PREDICTIVE TABLE  M[NonTerminal, Terminal] (non-empty cells only)")
    for n in t.grammar.nonterminals:
        print(f"  {n}")
        for term in t.columns:
            for p in t.cells.get((n, term), []):
                print(f"      on {term:<18} {p}")
    print(f"\n  conflicts: {len(t.conflicts)}")
    return 0


def cmd_states(args) -> int:
    infos = wb.lr_states(args.parser)
    if args.state is not None and not 0 <= args.state < len(infos):
        print(f"{args.parser} has states I0 .. I{len(infos) - 1}; there is no I{args.state}.")
        return 1
    shown = [i for i in infos if (args.state is None or i.index == args.state)
             and (not args.find or args.find.lower() in i.text().lower())]
    _hr(f"{args.parser} ITEM SETS ({len(infos)} states"
        + (f", {len(shown)} matching '{args.find}'" if args.find else "") + ")")
    print("  (+ marks items added by closure)")
    for info in shown:
        print(info.text())
    return 0


def cmd_dfa(args) -> int:
    from .lexer import ACCEPTING, STATE_DESCRIPTIONS
    if args.explain and args.line is None:
        print("error: --explain goes with --line N", file=sys.stderr)
        return 2
    if args.line is not None or args.all:
        return _dfa_simulation(args)
    _hr("LEXER DFA STATES  (* = accepting)")
    for s, desc in STATE_DESCRIPTIONS.items():
        acc = f"* -> {ACCEPTING[s] or 'discard'}" if s in ACCEPTING else ""
        print(f"  {s:<12}{acc:<22}{desc}")
    _hr("LEXER DFA EDGES  (one per state pair)")
    for e in wb.dfa_edges():
        print(f"  {e.src:>11} -> {e.dst:<12} {e.full_label}")
    if args.file:
        lex = tokenize(_read(args.file))
        _hr(f"DFA PATH PER LEXEME  ({args.file})")
        for tr in lex.traces:
            print(f"  {tr.line:>3}:{tr.column:<4} {wb.dfa_path_text(tr)}")
        usage = wb.dfa_usage(lex)
        print()
        print(f"  states used: {len(usage.states)}/{len(STATE_DESCRIPTIONS)}   "
              f"edges used: {len(usage.edges)}   error states: "
              f"{', '.join(sorted(usage.error_states)) or 'none'}")
    return 0


def _dfa_simulation(args) -> int:
    """--line N: step table of one line;  --all: whole program + per-line summary + counts."""
    from . import dfa_sim
    if not args.file:
        print("error: --line and --all need a FILE", file=sys.stderr)
        return 2
    source = _read(args.file)
    if args.all:
        _hr(f"DFA SIMULATION, WHOLE PROGRAM  ({args.file})")
        print(dfa_sim.program_report(source))
        return 0 if dfa_sim.simulate(source).errors == [] else 1
    n_lines = len(source.split("\n"))
    if not 1 <= args.line <= n_lines:
        print(f"error: line {args.line} does not exist ({args.file} has {n_lines} lines)", file=sys.stderr)
        return 2
    _hr(f"DFA SIMULATION, LINE {args.line}  ({args.file})")
    print(dfa_sim.line_report(source, args.line))
    if args.explain:
        print("\nWHAT IS HAPPENING  (step by step, as in the GUI's DFA Simulator)\n")
        print(dfa_sim.explain_report(source, args.line))
    return 0 if not any(s.errors for s in dfa_sim.dfa_steps_for_line(source, args.line)) else 1


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def cmd_ast(args) -> int:
    result = wb.run(_read(args.file), args.parser)
    for d in result.diagnostics:
        print(d)
    if result.ast is None:
        print("No AST: the program was not accepted.")
        return 1
    _hr(f"AST  (from the {args.parser} parse tree; ...Tail chains folded left to right)")
    print(result.ast.render())
    print(f"\n{sum(1 for _ in result.ast.walk())} AST nodes.")
    return 0


def cmd_symbols(args) -> int:
    result = wb.run(_read(args.file), args.parser)
    print(f"Nexa grammar v{GRAMMAR_VERSION} | parser: {args.parser} | file: {args.file}")
    if result.semantic is None:
        for d in result.diagnostics:
            print(d)
        print(wb.semantic_status(result))
        return 1
    print(wb.symbols_text(result))
    return 0 if result.semantic.ok else 1


def cmd_types(args) -> int:
    result = wb.run(_read(args.file), args.parser)
    print(f"Nexa grammar v{GRAMMAR_VERSION} | parser: {args.parser} | file: {args.file}")
    if result.semantic is None:
        for d in result.diagnostics:
            print(d)
        print(wb.semantic_status(result))
        return 1
    print(wb.types_text(result))
    return 0 if result.semantic.ok else 1


def _ir_run(args):
    result = wb.run(_read(args.file), args.parser)
    print(f"Nexa grammar v{GRAMMAR_VERSION} | parser: {args.parser} | file: {args.file}")
    why = wb.ir_blocker(result)
    if why is not None:
        for d in result.diagnostics:
            print(d)
        print(why)
        return result, None
    return result, wb.annotate_program(result)


def cmd_sdd(args) -> int:
    print(wb.sdd_text(args.find))
    return 0


def cmd_annotate(args) -> int:
    _, ann = _ir_run(args)
    if ann is None:
        return 1
    if args.order:
        _hr(f"EVALUATION ORDER  ({len(ann.steps)} steps: depth first, left to right; "
            "inherited before a child, synthesized after)")
        print(ann.order_text())
    else:
        _hr("ANNOTATED PARSE TREE  [attributes]" + ("" if args.all else "   (ε nodes hidden; --all shows them)"))
        print(ann.tree_text(hide_epsilon=not args.all))
    return 0


def cmd_tac(args) -> int:
    from .ir.tac_runner import run_tac
    _, ann = _ir_run(args)
    if ann is None:
        return 1
    prog = ann.tac
    _hr(f"THREE-ADDRESS CODE  ({len(prog.rows())} instructions, {prog.temps} temporaries)")
    line = None
    for k, labels, instr, src in prog.rows():
        if src != line:
            print(f"        // line {src}")
            line = src
        print(f"  {k:>4}  {labels:<8}{instr}")
    if not args.run:
        return 0
    inputs = [x for x in (args.input or "").split(",") if x.strip()]
    out = run_tac(prog, inputs)
    _hr(f"OUTPUT  (input: {', '.join(inputs) or 'none'})")
    if out.output:
        print(out.text)
    if out.error:
        print(out.error)
        return 1
    return 0


def cmd_analyze(args) -> int:
    """Grammar Lab: left recursion, non-determinism, ambiguity (same report as the GUI page)."""
    from .grammar.analysis import GrammarTextError, format_report
    from .grammar.presets import ORIGINAL, PRESETS, get_preset
    if args.list:
        _hr("GRAMMAR LAB PRESETS")
        for p in PRESETS:
            print(f"  {p.name:<34}{p.description}")
        return 0
    try:
        if args.file:
            report = wb.lab_report(_read(args.file), args.file, args.max_length, args.time_limit)
        else:
            preset = get_preset(args.preset or PRESETS[0].name)
            report = wb.lab_preset_report(preset.name, args.max_length, args.time_limit)
    except KeyError as e:
        print(f"error: {e.args[0]}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: cannot read {args.file}: {e.strerror}", file=sys.stderr)
        return 1
    except GrammarTextError as e:
        print(e)
        return 1
    print(format_report(report), end="")
    if report.name == ORIGINAL:
        _hr("ORIGINAL SPEC -> v" + GRAMMAR_VERSION)
        for line in wb.lab_original_vs_current(args.max_length, args.time_limit):
            print(f"  {line}")
    return 0


def cmd_phases(args) -> int:
    """The six phase badges, as in the GUI's phase bar."""
    from .ui.phases import PHASES
    source = _read(args.file)
    result = wb.run(source, args.parser, prefer_shift=args.prefer_shift) if args.parser else \
        wb.RunResult("", tokenize(source))
    _hr(f"PHASES  ({args.file}, parser: {args.parser or 'none'})")
    status = wb.phase_status(result)
    for p in PHASES:
        st = status[p.number]
        print(f"  {p.glyph} {p.name:<40} {st.badge:<6} {st.note}")
    return 0 if all(s.state != "error" for s in status.values()) else 1


def cmd_lr0_report(args) -> int:
    paths = sorted((PROJECT_ROOT / "examples").glob("*.nx"))
    rows = wb.lr0_prefer_shift_report(paths)
    _hr("LR(0) WITH PREFER-SHIFT (NOT A REAL LR(0) PARSE)")
    print(f"  {'EXAMPLE':<24}{'ACCEPTED':<10}{'SAME TREE AS LL(1)':<20}{'RESOLVED':>9}{'STEPS':>7}  ERROR")
    for r in rows:
        print(f"  {r.example:<24}{'yes' if r.accepted else 'no':<10}{'yes' if r.same_tree_as_ll1 else 'no':<20}"
              f"{r.resolved:>9}{r.steps:>7}  {r.error}")
    print(f"\n  {sum(r.accepted for r in rows)}/{len(rows)} accepted, "
          f"{sum(r.same_tree_as_ll1 for r in rows)}/{len(rows)} with a tree identical to LL(1)")
    out = Path(args.out) if args.out else PROJECT_ROOT / "docs" / "LR0_PREFER_SHIFT_RESULTS.md"
    out.write_text(wb.lr0_prefer_shift_markdown(rows), encoding="utf-8")
    print(f"  written to {out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nexa", description="Nexa compiler workbench (terminal mode)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="tokenize and parse a Nexa program")
    r.add_argument("file")
    r.add_argument("--parser", default="LL(1)", choices=wb.PARSER_METHODS)
    r.add_argument("--no-trace", action="store_true")
    r.add_argument("--no-tree", action="store_true")
    r.add_argument("--prefer-shift", action="store_true",
                   help='LR(0) demo only: resolve shift/reduce conflicts by shifting (not a real LR(0) parse)')
    r.set_defaults(func=cmd_run)
    t = sub.add_parser("tokens", help="show the token stream only")
    t.add_argument("file")
    t.add_argument("--stream", action="store_true", help="print <TYPE, lexeme> pairs grouped by source line")
    t.set_defaults(func=cmd_tokens)
    g = sub.add_parser("grammar", help="grammar, FIRST/FOLLOW and parser compatibility")
    g.add_argument("--all", action="store_true", help="list every conflict")
    g.set_defaults(func=cmd_grammar)
    tb = sub.add_parser("table", help="print the LL(1) predictive table")
    tb.set_defaults(func=cmd_table)
    st = sub.add_parser("states", help="list LR item sets (I0, I1, ...) with transitions")
    st.add_argument("--parser", default="SLR(1)", choices=[m for m in wb.PARSER_METHODS if m != "LL(1)"])
    st.add_argument("--state", type=int, help="only show state I<N>")
    st.add_argument("--find", default="", help="only show states whose text contains this")
    st.set_defaults(func=cmd_states)
    d = sub.add_parser("dfa", help="lexer DFA edges, and the path of every lexeme of a file")
    d.add_argument("file", nargs="?")
    dm = d.add_mutually_exclusive_group()
    dm.add_argument("--line", type=int, metavar="N", help="step table of line N, character by character")
    dm.add_argument("--all", action="store_true",
                    help="whole-program step table + per-line summary + state/edge visit counts")
    d.add_argument("--explain", action="store_true",
                   help="with --line N: one plain-English sentence per step (the simulator's explanations)")
    d.set_defaults(func=cmd_dfa)
    ph = sub.add_parser("phases", help="status badge of each compiler phase (as in the GUI phase bar)")
    ph.add_argument("file")
    ph.add_argument("--parser", default=None, choices=wb.PARSER_METHODS,
                    help="the parser for phases 2 and 3 (default: none, as in the GUI before choosing one)")
    ph.add_argument("--prefer-shift", action="store_true", help="LR(0) demo only")
    ph.set_defaults(func=cmd_phases)
    lr0 = sub.add_parser("lr0-report", help="LR(0) prefer-shift experiment on every example; writes a Markdown report")
    lr0.add_argument("--out", help="output file (default: docs/LR0_PREFER_SHIFT_RESULTS.md)")
    lr0.set_defaults(func=cmd_lr0_report)
    at = sub.add_parser("ast", help="print the abstract syntax tree of an accepted program")
    at.add_argument("file")
    at.add_argument("--parser", default="LL(1)", choices=[m for m in wb.PARSER_METHODS if m != "LR(0)"])
    at.set_defaults(func=cmd_ast)
    sy = sub.add_parser("symbols", help="scopes, symbol table and SEMANTIC errors of an accepted program")
    sy.add_argument("file")
    sy.add_argument("--parser", default="LL(1)", choices=[m for m in wb.PARSER_METHODS if m != "LR(0)"])
    sy.set_defaults(func=cmd_symbols)
    ty = sub.add_parser("types", help="type of every expression and the type errors of an accepted program")
    ty.add_argument("file")
    ty.add_argument("--parser", default="LL(1)", choices=[m for m in wb.PARSER_METHODS if m != "LR(0)"])
    ty.set_defaults(func=cmd_types)
    sd = sub.add_parser("sdd", help="the syntax-directed definition: semantic rules of every production")
    sd.add_argument("--find", help="only productions or rules that contain this text")
    sd.set_defaults(func=cmd_sdd)
    ir_parsers = [m for m in wb.PARSER_METHODS if m != "LR(0)"]
    ao = sub.add_parser("annotate", help="annotated parse tree (attribute values) of an error-free program")
    ao.add_argument("file")
    ao.add_argument("--parser", default="LL(1)", choices=ir_parsers)
    ao.add_argument("--order", action="store_true", help="print the evaluation order (one line per attribute)")
    ao.add_argument("--all", action="store_true", help="also show the ε nodes")
    ao.set_defaults(func=cmd_annotate)
    tc = sub.add_parser("tac", help="three-address code of an error-free program")
    tc.add_argument("file")
    tc.add_argument("--parser", default="LL(1)", choices=ir_parsers)
    tc.add_argument("--run", action="store_true", help="run the code")
    tc.add_argument("--input", help="ACCEPT values, comma separated, e.g. 5,7")
    tc.set_defaults(func=cmd_tac)
    an = sub.add_parser("analyze", help="Grammar Lab: left recursion, non-determinism and ambiguity")
    src = an.add_mutually_exclusive_group()
    src.add_argument("--preset", help="a preset name, or a unique part of it (default: the current grammar)")
    src.add_argument("--file", help="a grammar in nexa_grammar.py notation")
    src.add_argument("--list", action="store_true", help="list the presets")
    an.add_argument("--max-length", type=int, default=None,
                    help="longest sentence (terminals) the ambiguity search tries (default 10)")
    an.add_argument("--time-limit", type=float, default=None, help="seconds for the ambiguity search (default 5)")
    an.set_defaults(func=cmd_analyze)
    args = ap.parse_args(argv)
    if getattr(args, "prefer_shift", False) and args.parser != wb.PREFER_SHIFT_METHOD:
        ap.error(f'--prefer-shift is only valid with --parser "{wb.PREFER_SHIFT_METHOD}"')
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # ε, •, tree glyphs on Windows consoles
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
