# Nexa Compiler Workbench

Nexa is a domain-specific language for student academic search and admission assistance. This repository is an
educational compiler workbench for it, written in Python + PySide6. You write a Nexa program, pick a parsing method,
and inspect every phase: tokens, the lexer DFA, FIRST/FOLLOW, parsing tables, the stack trace and the parse tree.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pytest -q                                   # 133 tests
python -m nexa run examples/01_basic.nx              # terminal demo: tokens, LL(1) trace, parse tree
python -m nexa run examples/invalid/missing_terminator.nx
python -m nexa grammar                                # grammar, FIRST/FOLLOW, 5-method compatibility
python -m nexa table                                  # LL(1) predictive table
python -m nexa run examples/02_condition.nx --parser "LALR(1)"   # any of LL(1), LR(0), SLR(1), CLR(1), LALR(1)
python -m nexa tokens examples/01_basic.nx --stream   # token stream: <NUM> <ID, age> <ASSIGN> <INT_LIT, 20> ...
python -m nexa states --parser "CLR(1)" --state 12    # one LR item set with its transitions
python -m nexa lr0-report                             # LR(0) prefer-shift experiment -> docs/LR0_PREFER_SHIFT_RESULTS.md
python main.py                                        # desktop workbench (F5 = run)
```

## Status (milestone 1)

| Area | Status |
|---|---|
| Language design | Grammar **v2.1 frozen**, see `docs/GRAMMAR_v2.1.md` |
| Lexer | Table-driven DFA, line:column on every token, lexical errors with recovery, DFA path per lexeme |
| Grammar analysis | Nullable, FIRST, FOLLOW, unreachable/unused checks |
| LL(1) | Table, conflict check, step-by-step driver, parse tree, syntax errors with expected tokens. **Working.** |
| LR(0) / SLR(1) / CLR(1) / LALR(1) | Item sets, ACTION/GOTO tables, conflict reports. **Shift-reduce driver: next milestone.** |
| Desktop UI | Editor with line numbers, examples, parser selector, tabs for Tokens, Lexer DFA, Grammar, FIRST/FOLLOW, Parsing Table, Stack Trace, Parse Tree, Compatibility |
| Semantic analysis, interpreter, academic dataset | Later milestones |

## Parser compatibility of grammar v2.1

| Method | States | Conflicts |
|---|---|---|
| LL(1) | — | 0 |
| LR(0) | 217 | 188 shift/reduce, all from ε-productions (expected for LR(0); reported, not hidden) |
| SLR(1) | 217 | 0 |
| CLR(1) | 813 | 0 |
| LALR(1) | 217 | 0 |
