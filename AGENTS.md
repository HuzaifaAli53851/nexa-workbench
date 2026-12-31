# Nexa Compiler Workbench: rules for AI coding agents (Cursor, Claude Code)

University Compiler Construction project. The instructor reviews the code, so correctness and honesty
matter more than features.

## What this is
* **Nexa** = an English-keyword DSL for academic search and admissions (`BEGIN … FINISH`, `/` terminator, `:=`).
* **Workbench** = a Python + PySide6 desktop app: DFA lexer → user-selected parser (LL(1), LR(0), SLR(1), CLR(1), LALR(1))
  → parse tree → (later) semantic analysis → tree-walk interpreter.
* Spec: `docs/Nexa_Language_and_Compiler_Specification.pdf` (if present). Frozen grammar: `docs/GRAMMAR_v2.1.md`.

## Hard rules
1. **Python + PySide6 only.** No FastAPI, Flask, Streamlit, React, Electron or web views. No parser-generator
   libraries (no PLY, Lark, ANTLR, pyparsing). Every FIRST/FOLLOW, item set, table and driver is written by hand, because that is the assignment.
2. **The grammar is frozen** in `nexa/grammar/nexa_grammar.py` (v2.1). Never edit it to make a parser pass or to remove
   conflicts. If you believe it must change, stop and report: the production, the reason, and the conflicts before and after.
   Language changes need the project owner's approval, plus a version bump and an update to `docs/GRAMMAR_v2.1.md`.
3. **Never silently resolve conflicts.** No precedence tricks or "prefer shift" in the table builders. Conflicts are
   displayed (spec §20). LR(0) currently has 188 shift/reduce conflicts. That is expected and must stay visible.
4. **Nothing is hard-coded.** Traces, tables and trees are always generated from the grammar and the user's source (spec §17.2).
5. **The GUI holds no compiler logic.** `nexa/ui/*` only displays results from `nexa/workbench.py` and the phase modules.
   Every feature must also be reachable from the CLI (`python -m nexa …`), because the instructor reviews terminal output.
6. **All 42 reserved words and their meanings are fixed** (see `nexa/tokens.py`). Do not add, rename or remove any.
7. Every diagnostic carries a phase (LEXICAL/SYNTAX/GRAMMAR/SEMANTIC/RUNTIME) and a line:column where one exists.
8. Each change ships with pytest tests. Run `python -m pytest -q` before saying a task is done, and paste the summary line.

## Layout
```
main.py                      GUI entry point
nexa/tokens.py               token types, 42 reserved words, categories
nexa/lexer.py                table-driven DFA lexer (TRANSITIONS / ACCEPTING are data)
nexa/dfa_sim.py              character-by-character DFA replay (line / whole program), summary, counts,
                             plain-English explain(step) for the simulator [done]
nexa/grammar/nexa_grammar.py frozen grammar v2.1 (single source of truth)
nexa/grammar/grammar.py      Grammar, nullable, FIRST, FOLLOW, validation
nexa/grammar/analysis.py     Grammar Lab: left recursion, left factoring, ambiguity (on copies only)
nexa/grammar/presets.py      Grammar Lab presets (v2.1, original spec section 15, textbook grammars)
nexa/parsers/ll1.py          LL(1) table + driver with step trace + parse tree   [done]
nexa/parsers/lr_tables.py    LR(0)/SLR(1)/CLR(1)/LALR(1) tables + conflicts      [done]
nexa/parsers/lr_driver.py    shift-reduce driver for all four LR tables          [done]
nexa/parsers/hints.py        shared syntax-error hints
nexa/parse_tree.py           ParseNode shared by all parsers
nexa/ast_nodes.py            AST dataclasses (line:col on every node)
nexa/ast_builder.py          parse tree -> AST, ...Tail chains folded left to right    [done]
nexa/semantic/symbols.py     Scope, Symbol, SymbolTable
nexa/semantic/analyzer.py    declaration + type checks -> SEMANTIC diagnostics, E.type on every expression,
                             Width / Offset of every symbol                              [done]
nexa/semantic/types.py       the type rules (widening, operators, widths), shared with nexa/ir/
nexa/ir/sdd.py               the SDD: semantic rules (text + Python) of all 112 productions, S/I kinds (Dragon book ch. 5-6)
nexa/ir/annotate.py          evaluates the SDD over the parse tree -> annotated parse tree + evaluation order + TAC
nexa/ir/tac.py               three-address code: addresses, instructions, label/temp numbering
nexa/ir/tac_runner.py        TAC interpreter (inputs as a list; reused for Phase 5)
nexa/ir/academic_data.py     fixed dataset behind SEARCH_UNIVERSITY / FIND_COURSE / FIND_SCHOLARSHIP / CHECK_ELIGIBILITY
nexa/workbench.py            pipeline used by both CLI and GUI
nexa/workbench.py            also phase_status(): the ✓ / ✗ n / – / soon badge of each of the 6 phases
nexa/__main__.py             CLI: run | tokens | grammar | table | states | dfa [--line N [--explain] | --all] | lr0-report | analyze | ast | symbols
                             | phases FILE [--parser M]   (the phase bar's badges in the terminal) | types FILE
                             | sdd [--find TEXT] | annotate FILE [--order] [--all] | tac FILE [--run --input 5,7]
nexa/ui/                     PySide6 pages (splash, dashboard, guide, compiler, grammar lab, DFA simulator
                             dfa_sim_page.py), theme.py + style.qss, highlighter. Layout targets 1366 x 768 first.
nexa/ui/phases.py            the 6 compiler phases and the tools: ONE list, used by the sidebar and the phase bar
nexa/ui/nav.py               Sidebar (every page but the splash) and PhaseBar (top of the compiler page)
nexa/ui/phase_pages.py       PhaseHeader (title + status line + button), mark_tab(), the "Coming soon" page
nexa/ui/lexical_panel.py     phase 1 page   nexa/ui/syntax_panel.py  phase 2 page
nexa/ui/semantic_panel.py    phase 3 page (AST, symbol table, semantic errors, SDD Rules, Annotated Parse Tree, TAC)
nexa/ui/ir_views.py          the SDD Rules, Annotated Parse Tree (tree / diagram / evaluation order) and TAC views
examples/*.nx                valid programs, each ending with "// expected output:" (+ "// input:"); examples/invalid/*.nx must be rejected (lexer, parser or semantic checks)
tests/                       pytest
```

## UI layout rules
- One compiler phase = one page. New features go into their phase page as a new tab. New tools get their own page under "Tools" in the sidebar.
- Never stack more than two widgets vertically in one tab; otherwise use a new tab.
- Readable at 1366 x 768: tables show >= 8 rows, diagrams >= 400 px tall, fonts >= 10 pt (tables) / 11 pt (explanations).
- Empty or inactive panels must not take space.
- Every page has a status line; every tab with problems shows a count.
- The source editor is the single shared widget; never create a second editor.

## Commands
```
pip install -r requirements.txt
python -m pytest -q
python -m nexa run examples/03_array_function.nx      # tokens + LL(1) trace + parse tree
python -m nexa grammar                                # FIRST/FOLLOW + compatibility of all 5 methods
python -m nexa phases examples/invalid/semantic_errors.nx --parser "LL(1)"   # phase badges: ③ ✗ 13
python main.py                                        # desktop workbench
```

## Style
Python 3.10+, type hints, dataclasses, small modules, no global mutable state beyond simple caches.
Error messages are written for students: say what was found, what was expected, and where.
