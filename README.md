# Nexa Compiler Workbench

Nexa is a domain-specific language for student academic search and admission assistance. This repository is an
educational compiler workbench for it, written in Python + PySide6. You write a Nexa program, pick a parsing method,
and inspect every phase: tokens, the lexer DFA, FIRST/FOLLOW, parsing tables, the stack trace and the parse tree.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pytest -q                                   # 255 tests, about 6 s
python main.py                                        # desktop workbench (re-parses live as you type)
```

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

## Status (milestone 2)

| Area | Status |
|---|---|
| Language design | Grammar **v2.1 frozen**, see `docs/GRAMMAR_v2.1.md` |
| Lexer | Table-driven DFA, line:column on every token, reports every lexical error in one pass, DFA path per lexeme |
| Grammar analysis | Nullable, FIRST, FOLLOW, unreachable/unused checks |
| LL(1) | Table, conflict check, step-by-step driver, parse tree, syntax errors with expected tokens. **Working.** |
| SLR(1) / CLR(1) / LALR(1) | Item sets, ACTION/GOTO tables, shift-reduce driver with stack trace and parse tree. **Working**; trees are identical to LL(1) on every example. |
| LR(0) | Same driver. Grammar v2.1 has 188 LR(0) conflicts, so it **stops with a GRAMMAR error at the first conflict**. An optional, clearly labelled "prefer shift" demo mode exists for comparison. |
| Desktop UI | Editor with line numbers and sample programs; live Tokens (table or stream view), lexical errors and lexer DFA; parser selector with tabs for Grammar, FIRST / FOLLOW, LR States, parsing table, Stack Trace, Parse Tree and Conflicts |
| Semantic analysis, interpreter, academic dataset | Later milestones |

## Parser compatibility of grammar v2.1

| Method | States | Conflicts |
|---|---|---|
| LL(1) | — | 0 |
| LR(0) | 217 | 188 shift/reduce, all from ε-productions (expected for LR(0); reported, not hidden) |
| SLR(1) | 217 | 0 |
| CLR(1) | 813 | 0 |
| LALR(1) | 217 | 0 |
