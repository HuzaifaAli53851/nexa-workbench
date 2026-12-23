# Nexa Compiler Workbench

Nexa is a domain-specific language for student academic search and admission assistance. This repository is an
educational compiler workbench for it, written in Python + PySide6. You write a Nexa program, pick a parsing method,
and inspect every phase: tokens, the lexer DFA, FIRST/FOLLOW, parsing tables, the stack trace and the parse tree.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pytest -q                                   # 306 tests, about 12 s
python main.py                                        # desktop workbench (re-parses live as you type)
```

### Desktop screens

`python main.py` opens three pages in one window (a `QStackedWidget`). Every page except the dashboard has a
**Home** button in its top bar.

1. **Splash screen.** "Nexa" and a loading bar. While it shows, the grammar, the LL(1) table, the LR tables and the
   item sets of all four LR methods are built (the bar advances per step), so the compiler responds immediately.
   It stays at least 1.5 s, then fades into the dashboard.
2. **Dashboard.** Two cards: **Learn Nexa** and **Open Compiler** (mouse or Tab + Enter).
3. **Learn Nexa.** A language guide with 14 sections (program structure, types, variables, I/O, operators,
   operator precedence, conditions, loops, functions, arrays, academic commands, common mistakes). Keyword tables
   list Keyword | Meaning | Equivalent in C/Python | Example, and all 42 reserved words appear. Every section has
   an example; **Try it** opens it in the compiler. The search box filters keywords. The text lives in
   `nexa/ui/guide_content.py`; a test runs every example through LL(1) and LALR(1).
4. **Compiler.** Editor, Lexical Analysis and Syntax Analysis panels (see the status table below).

The app uses one white theme (`nexa/ui/style.qss` and `nexa/ui/theme.py`). It forces the Fusion style and a light
palette, so it stays white when Windows is in dark mode. Code is coloured by `nexa/ui/highlighter.py`, which runs
the real lexer on each line, so the colours always match what the compiler sees.

| Splash | Dashboard |
|---|---|
| ![splash](docs/screenshots/k_splash.png) | ![dashboard](docs/screenshots/l_dashboard.png) |
| **Learn Nexa** | **Compiler (LALR(1))** |
| ![guide](docs/screenshots/m_language_guide.png) | ![compiler](docs/screenshots/n_compiler_lalr1.png) |

### Terminal commands (everything in the GUI is also here)

```bash
python -m nexa run examples/01_basic.nx                          # tokens, LL(1) stack trace, parse tree
python -m nexa run examples/02_condition.nx --parser "LALR(1)"   # any of LL(1), LR(0), SLR(1), CLR(1), LALR(1)
python -m nexa run examples/01_basic.nx --no-trace --no-tree     # just the result
python -m nexa run examples/invalid/missing_terminator.nx        # REJECTED with line:column and a hint
python -m nexa run examples/01_basic.nx --parser "LR(0)" --prefer-shift   # LR(0) demo only, labelled as not real LR(0)
python -m nexa tokens examples/01_basic.nx                       # token table
python -m nexa tokens examples/01_basic.nx --stream              # <NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR> ...
python -m nexa dfa examples/01_basic.nx                          # lexer DFA states/edges + the path of every lexeme
python -m nexa grammar                                           # productions, FIRST/FOLLOW, 5-method compatibility
python -m nexa table                                             # LL(1) predictive table
python -m nexa states --parser "CLR(1)" --state 12               # LR item sets with transitions (also --find TEXT)
python -m nexa lr0-report                                        # LR(0) prefer-shift experiment -> docs/LR0_PREFER_SHIFT_RESULTS.md
```

## Status (milestone 2 + UI)

| Area | Status |
|---|---|
| Language design | Grammar **v2.1 frozen**, see `docs/GRAMMAR_v2.1.md` |
| Lexer | Table-driven DFA, line:column on every token, reports every lexical error in one pass, DFA path per lexeme |
| Grammar analysis | Nullable, FIRST, FOLLOW, unreachable/unused checks |
| LL(1) | Table, conflict check, step-by-step driver, parse tree, syntax errors with expected tokens. **Working.** |
| SLR(1) / CLR(1) / LALR(1) | Item sets, ACTION/GOTO tables, shift-reduce driver with stack trace and parse tree. **Working**; trees are identical to LL(1) on every example. |
| LR(0) | Same driver. Grammar v2.1 has 188 LR(0) conflicts, so it **stops with a GRAMMAR error at the first conflict**. An optional, clearly labelled "prefer shift" demo mode exists for comparison. |
| Desktop UI | Splash, dashboard, Learn Nexa guide and compiler page in a white theme. Compiler page: editor with line numbers, syntax highlighting and sample programs; live Tokens (table or stream view), lexical errors and lexer DFA; parser selector with tabs for Grammar, FIRST / FOLLOW, LR States, parsing table, Stack Trace, Parse Tree and Conflicts |
| Semantic analysis, interpreter, academic dataset | Later milestones |

## Parser compatibility of grammar v2.1

| Method | States | Conflicts |
|---|---|---|
| LL(1) | — | 0 |
| LR(0) | 217 | 188 shift/reduce, all from ε-productions (expected for LR(0); reported, not hidden) |
| SLR(1) | 217 | 0 |
| CLR(1) | 813 | 0 |
| LALR(1) | 217 | 0 |
