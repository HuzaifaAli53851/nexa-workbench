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
nexa/semantic/analyzer.py    declaration checks -> SEMANTIC diagnostics (no type checking yet) [done]
nexa/workbench.py            pipeline used by both CLI and GUI
nexa/__main__.py             CLI: run | tokens | grammar | table | states | dfa [--line N [--explain] | --all] | lr0-report | analyze | ast | symbols
nexa/ui/                     PySide6 pages (splash, dashboard, guide, compiler, grammar lab, DFA simulator
                             dfa_sim_page.py), theme.py + style.qss, highlighter. Layout targets 1366 x 768 first.
examples/*.nx                valid programs; examples/invalid/*.nx must be rejected (lexer, parser or semantic checks)
tests/                       pytest
```

## Commands
```
pip install -r requirements.txt
python -m pytest -q
python -m nexa run examples/03_array_function.nx      # tokens + LL(1) trace + parse tree
python -m nexa grammar                                # FIRST/FOLLOW + compatibility of all 5 methods
python main.py                                        # desktop workbench
```

## Style
Python 3.10+, type hints, dataclasses, small modules, no global mutable state beyond simple caches.
Error messages are written for students: say what was found, what was expected, and where.
