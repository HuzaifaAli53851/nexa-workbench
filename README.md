# Nexa Compiler Workbench

Nexa is a domain-specific language for student academic search and admission assistance. This repository is an
educational compiler workbench for it, written in Python + PySide6. You write a Nexa program, pick a parsing method,
and inspect every phase: tokens, the lexer DFA, FIRST/FOLLOW, parsing tables, the stack trace and the parse tree.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pytest -q                                   # 379 tests, about 12 s
python main.py                                        # desktop workbench (re-parses live as you type)
```

### Desktop screens

`python main.py` opens one window (a `QStackedWidget` of pages). After the splash, a **sidebar** on the left
reaches every page: Home · Learn Nexa · COMPILER (the 6 phases) · TOOLS (Grammar Lab, DFA Simulator). The current
page is highlighted; phases 4-6 are greyed out ("Coming soon"). « collapses it to icons.

1. **Splash screen.** "Nexa" and a loading bar. While it shows, the grammar, the LL(1) table, the LR tables and the
   item sets of all four LR methods are built (the bar advances per step), so the compiler responds immediately.
   It stays at least 1.5 s, then fades into the dashboard.
2. **Dashboard.** Three cards: **Learn Nexa**, **Open Compiler** and **Grammar Lab** (mouse or Tab + Enter).
3. **Learn Nexa.** A language guide with 14 sections (program structure, types, variables, I/O, operators,
   operator precedence, conditions, loops, functions, arrays, academic commands, common mistakes). Keyword tables
   list Keyword | Meaning | Equivalent in C/Python | Example, and all 42 reserved words appear. Every section has
   an example; **Try it** opens it in the compiler. The search box filters keywords. The text lives in
   `nexa/ui/guide_content.py`; a test runs every example through LL(1) and LALR(1).
4. **Compiler.** One page per compiler phase, beside one shared source editor (see "Compiler phases" below).
5. **Grammar Lab** (sidebar, or "Open Grammar Lab ▶" on phase 2). See below.
6. **DFA Simulator** (sidebar, or "Open DFA Simulator ▶" on phase 1). See below.

The app uses one white theme (`nexa/ui/style.qss` and `nexa/ui/theme.py`). It forces the Fusion style and a light
palette, so it stays white when Windows is in dark mode. Code is coloured by `nexa/ui/highlighter.py`, which runs
the real lexer on each line, so the colours always match what the compiler sees.

| Splash | Dashboard |
|---|---|
| ![splash](docs/screenshots/k_splash.png) | ![dashboard](docs/screenshots/l_dashboard.png) |
| **Learn Nexa** | **Compiler, phase 2 (LL(1))** |
| ![guide](docs/screenshots/m_language_guide.png) | ![compiler](docs/screenshots/phase_2_syntax_ll1.png) |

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
python -m nexa dfa examples/01_basic.nx --line 3                 # the DFA, character by character, on line 3
python -m nexa dfa examples/01_basic.nx --all                    # whole program + per-line summary + visit/edge counts
python -m nexa ast examples/03_array_function.nx                 # abstract syntax tree (--parser to pick the parser)
python -m nexa symbols examples/03_array_function.nx             # scopes, symbol table, SEMANTIC errors/warnings
python -m nexa symbols examples/invalid/semantic_errors.nx       # one of each semantic error, exit code 1
python -m nexa phases examples/invalid/semantic_errors.nx --parser "LL(1)"   # the 6 phase badges: ① ✓ ② ✓ ③ ✗ 13
python -m nexa types examples/invalid/type_errors.nx            # the type of every expression + 21 type errors
python -m nexa sdd --find ArithTail                              # the SDD: semantic rules and S/I attributes per production
python -m nexa annotate examples/02_condition.nx --order         # annotated parse tree (without --order) / evaluation order
python -m nexa tac examples/05_loops.nx --run --input 5          # three-address code, then run it
python -m nexa analyze --list                                    # Grammar Lab presets
python -m nexa analyze --preset "Nexa original"                  # left recursion, non-determinism, ambiguity
python -m nexa analyze --file my_grammar.txt --max-length 12     # any grammar in nexa_grammar.py notation
```

## Grammar Lab

Checks a grammar for left recursion, non-determinism and ambiguity. It works on the frozen grammar, on
the original grammar from section 15 of the specification, on five textbook grammars, or on any grammar typed in
the same notation as `nexa_grammar.py`. The code is `nexa/grammar/analysis.py` (pure Python) and
`nexa/grammar/presets.py`. Every transformation works on a copy; `nexa_grammar.py` is never changed.

| Check | How |
|---|---|
| Left recursion | Left-corner graph and its strongly connected components: direct, indirect and hidden (through a nullable prefix) cycles, each with its productions. Elimination uses the textbook algorithm (order the non-terminals, substitute, remove immediate left recursion), and every step is shown. |
| Non-determinism | Alternatives with a literal common prefix, and FIRST/FIRST clashes that are not visible as a prefix. |
| Left factoring | Repeatedly factors the longest prefix shared by two or more alternatives. A clash without a visible prefix is exposed by substituting the leading non-terminal, then factored. Every step is shown. |
| Ambiguity | **UNAMBIGUOUS (proven)** only if the LL(1) or the CLR(1) table has no conflicts. Otherwise a bounded, time-limited search over leftmost derivations, shortest sentence first. **AMBIGUOUS** only with a sentence and two parse trees, both checked against the grammar. Otherwise **Possibly ambiguous … up to length N**, because ambiguity is undecidable in general. |
| Make LL(1) | Remove left recursion, left factor, recompute FIRST/FOLLOW, build the LL(1) table and report any conflicts that remain. |

Results for the two Nexa grammars:
- **v2.1:** no left recursion, no non-determinism, proven unambiguous (it is LL(1)). Only LR(0) has conflicts (188).
- **Section 15 original:** no left recursion either. It has two FIRST/FIRST clashes on `ID`: `STATEMENT` (assignment
  vs call) and `FACTOR` (`ID` vs array access). It is CLR(1), so it is proven unambiguous. The make-LL(1) pipeline
  turns it into an LL(1) grammar.

| Summary (original spec) | Ambiguity (ambiguous expression) |
|---|---|
| ![summary](docs/screenshots/p_lab_summary_original.png) | ![ambiguity](docs/screenshots/t_lab_ambiguity.png) |
| **Left recursion (indirect)** | **Transformed (left-recursive expression)** |
| ![left recursion](docs/screenshots/r_lab_left_recursion.png) | ![transformed](docs/screenshots/v_lab_transformed.png) |

## DFA simulation (line by line, or the whole program)

`nexa/dfa_sim.py` replays the lexer DFA one character at a time. It uses only the DFA data in `nexa/lexer.py`
and the lexer's rules: maximal munch, no back-tracking, and the same errors and recovery. Tests check that the replay
gives exactly the lexer's tokens and errors for every example. Each step records the line:column, the
character (space ␣, tab →, newline ↵), its class, the states before and after, and the action: `continue`,
`skip whitespace`, `accept INT_LIT '20'`, `keyword check: 'NUM' is a reserved word -> NUM`,
`comment discarded`, or `ERROR: <the lexer's message>`.

`dfa_sim.explain(step)` turns every step into one or two plain-English sentences, for example
"Reading '5' (a digit). State SINT → SINT: still reading an integer. Next character '/' (a slash) has no move from
SINT, and SINT is accepting → token <INT_LIT, 85> recognized. Back to S0." The CLI prints them with
`python -m nexa dfa FILE --line N --explain`.

**Open DFA Simulator ▶** (on the phase 1 page, or "DFA Simulator" in the sidebar) opens the simulator as its own page, on the
line the editor's cursor is on. **← Back to Compiler** returns to the phase shown last, with the code unchanged. The page has:

* A top bar: **Line by line** (one line) or **Overall** (first character to last, without stopping between lines),
  the line selector, the progress ("Step 56 / 257 - line 4"), and large |< Reset, < Prev, Next >, ▶ Play / Pause,
  speed and End >| buttons. Keyboard: Left / Right = Prev / Next, Space = Play / Pause, Home / End.
* The current source line in large monospace. The current character is boxed, the lexeme read so far is
  shaded, and characters already read are grey.
* A **What is happening** box with the explanation of the current step (red for an error).
* The diagram, large, following the current state: the current state and the edge just taken in orange,
  visited states light orange, a stuck error state red. Each used edge shows how often the program takes it (×n);
  hover a state to see its visit count.
* On the right (the **Steps** button hides it): the step table with the current row highlighted, and the tokens
  found so far as `<TYPE, lexeme>` chips.

## Compiler phases

The project has 6 phases, named in one list (`nexa/ui/phases.py`). Each phase is one page; phases 4-6 do not
exist yet and show "Coming soon" with one line on what they will do.

| # | Phase | Page |
|---|---|---|
| ① | Lexical Analysis | Tokens (Table / Stream) · Errors (n) · DFA Diagram · Line Summary · **Open DFA Simulator ▶** |
| ② | Syntax Analysis | Grammar · FIRST/FOLLOW · LL(1) Table or ACTION/GOTO · LR States (LR only) · Trace (stack trace) · Parse Tree · Conflicts (n) · **Open Grammar Lab ▶** |
| ③ | Semantic Analysis & Intermediate Code | AST (with types) · Symbols (symbol table + Width, Offset) · Errors (n) (semantic + type errors) · SDD (rules) · Annotated Tree (annotated parse tree) · TAC (three-address code) |

Tab titles are short so every tab bar fits at 1366 × 768 with the code shown, without scroll arrows; hovering a
tab shows its full name. A test (`test_1366x768_phase_tab_bars_need_no_scroll_buttons`) checks this for phases
1-3 with all five parsers.
| ④ | TAC Forms & Backpatching | coming soon: quadruples, triples, indirect triples, backpatching |
| ⑤ | Code Optimization | coming soon: basic blocks, flow graph, loop detection, optimized TAC |
| ⑥ | Code Generation | coming soon (to be confirmed) |

The compiler page is designed for a 1366 × 768 laptop screen first (and checked at 1920 × 1080):

* **Phase bar** at the top: ① Lexical → ② Syntax → ③ Semantic & IC → ④ → ⑤ → ⑥. Each step has a badge: ✓ green
  (passed), ✗ red with the error count, – grey (not run, or no parser chosen; the tooltip says why), "soon" for
  4-6. Click a step to open its page. The same badges are printed by `python -m nexa phases FILE --parser M`.
* **One options row** under it: sample program, Open, Save, the **Parser** selector (on phases 2 and 3, shared by
  both) and **Hide code / Show code** (Ctrl+E).
* **One source editor** on the left of every phase page: the same widget, so its text, cursor and width stay
  when you switch phases. Hiding it gives the phase page the full width; its dragged width comes back when shown.
  Live re-analysis while typing works on every page. Clicking any error, AST node or symbol jumps to its line
  (and shows the editor if it was hidden).
* Every phase page has a **status line** ("58 tokens, 0 lexical errors", "ACCEPTED (LALR(1))",
  "13 semantic errors, 2 warnings (LALR(1))"), and tabs with problems show a count and a red (or amber, for
  warnings only) dot: "Errors (4)", "Conflicts (188)", and "Errors (15)" on phase 3.
* Phase 2 says "Choose a parser above" until one is chosen. Phase 3 needs an accepted parse; otherwise it says
  why (no parser, lexical errors, the parser rejected the program, or the LR(0) prefer-shift demo).
* Tables use at least 10 pt and section titles 12 pt bold. Every short button has a tooltip.

All screenshots at 1366 × 768:

| ① Lexical Analysis | ② Syntax Analysis (LL(1), Trace) |
|---|---|
| ![phase 1](docs/screenshots/phase_1_lexical.png) | ![phase 2](docs/screenshots/phase_2_syntax_ll1.png) |
| **③ Semantic Analysis & IC (semantic_errors.nx, Symbol Table)** | **④ Coming soon** |
| ![phase 3](docs/screenshots/phase_3_semantic.png) | ![phase 4](docs/screenshots/phase_4_coming_soon.png) |
| **Sidebar collapsed to icons** | **DFA Simulator** |
| ![collapsed](docs/screenshots/phase_5_sidebar_collapsed.png) | ![simulator](docs/screenshots/phase_6_dfa_simulator.png) |
| **Grammar Lab** | **Simulator: an error step (stuck in SBADNUM)** |
| ![lab](docs/screenshots/phase_7_grammar_lab.png) | ![error](docs/screenshots/sim_c_error_step.png) |
| **Simulator: Line by line, inside a string** | **Simulator: Overall, crossing from line 3 to line 4** |
| ![line by line](docs/screenshots/sim_a_line_by_line_mid_line.png) | ![overall](docs/screenshots/sim_b_overall_line_boundary.png) |

## SDD, annotated parse tree and three-address code (phase 3)

The method is the textbook's (Aho, Lam, Sethi, Ullman, *Compilers*, chapters 5 and 6):

* **SDD** (SDD Rules): the syntax-directed definition of every one of the 112 productions (`nexa/ir/sdd.py`). For each
  production it gives the semantic rules and which attributes are synthesized (S) or inherited (I). Synthesized
  attributes are `.type .addr .code .val`. Inherited ones are `.inh` for the `...Tail` non-terminals (Fig. 5.13:
  `Tail.inh` carries the left operand down and `Tail.syn` brings the result up, which keeps `a SUBTRACT b SUBTRACT c`
  left associative), `.true .false` for conditions and `.next` for statements. The definition is L-attributed:
  the evaluator refuses any rule that reads a right sibling. Search with the box. The production of the node
  selected in the Annotated Parse Tree is highlighted.
* **Annotated Tree** (Annotated Parse Tree): the parse tree of any of LL(1), SLR(1), CLR(1) and LALR(1); all four give the same
  tree and the same code. Every node shows its attribute values. *Tree* lists them, and clicking a node shows
  each attribute and the rule that set it. *Diagram* has zoom, Fit and Export PNG. *Evaluation order* lists
  every step, depth first and left to right (inherited attributes before a child, synthesized ones after).
  The filters hide ε nodes and nodes without attributes.
* **TAC** (Three-Address Code): `x = y op z`, `x = (DEC) y`, `if x relop y goto L`, `param` / `call`, `x = y[i]` and the
  other forms of section 6.2, grouped by source line. Clicking an instruction marks its line; moving the editor
  cursor selects that line's instructions. Copy and Export .txt are available. The code is only generated for a
  program without lexical, syntax, semantic or type errors; otherwise the tab says why.

Decisions (agreed with the project owner):

* Booleans are built as syntax-tree nodes, and the rule where they are used turns them into code (section
  6.6.6). As a condition they become jumping code with short-circuit `ALL` / `ANY` / `NOT` (Fig. 6.37). As a
  value (`FLAG f := x GT 0`, `SHOW`, arguments) they become jumping code that stores TRUE / FALSE. A FLAG variable
  used as a condition gives `if f goto L` (section 6.2.1).
* Temporaries and labels are numbered in the order they appear in the final code. A label that no jump uses
  is not printed.
* The academic commands run against a small fixed dataset (`nexa/ir/academic_data.py`).
* SHOW prints NUM as `85`, DEC as `-5.0`, PRECISE as `125000.75`, FLAG as `TRUE` / `FALSE`, and TEXT / LETTER
  without quotes.
* Every valid example ends with an `// expected output:` block (and `// input:` where it reads input). The
  tests run its TAC (`nexa/ir/tac_runner.py`) and compare.

CLI output of `tac`, `types`, `sdd` and `annotate --order`: [docs/PHASE3_REPORT.md](docs/PHASE3_REPORT.md).

| SDD Rules (the selected node's production highlighted) | Annotated Parse Tree: Tree |
|---|---|
| ![sdd](docs/screenshots/phase3_a_sdd_rules.png) | ![tree](docs/screenshots/phase3_b_annotated_tree.png) |
| **Annotated Parse Tree: Diagram** | **Annotated Parse Tree: Evaluation order** |
| ![diagram](docs/screenshots/phase3_c_annotated_diagram.png) | ![order](docs/screenshots/phase3_d_evaluation_order.png) |
| **Three-Address Code (cursor on line 6)** | **Three-Address Code with type errors** |
| ![tac](docs/screenshots/phase3_e_three_address_code.png) | ![blocked](docs/screenshots/phase3_f_tac_not_generated.png) |

## AST and symbol table (phase 3)

After a parser (any except LR(0)) accepts a program, the phase 3 page shows the **AST** (click a node to jump to
it) and **Symbols**, the symbol table (scope tree and table; click a scope to filter, click a row to mark the declaration
and every use in the editor). **Errors (n)** lists the SEMANTIC errors (red) and warnings (yellow); click
one to jump to it. Lexical errors stay on the phase 1 page.

See the phase 3 screenshot above.

## Status (milestone 2 + UI + Grammar Lab + AST and symbol table)

| Area | Status |
|---|---|
| Language design | Grammar **v2.1 frozen**, see `docs/GRAMMAR_v2.1.md` |
| Lexer | Table-driven DFA, line:column on every token, reports every lexical error in one pass, DFA path per lexeme |
| Grammar analysis | Nullable, FIRST, FOLLOW, unreachable/unused checks |
| LL(1) | Table, conflict check, step-by-step driver, parse tree, syntax errors with expected tokens. **Working.** |
| SLR(1) / CLR(1) / LALR(1) | Item sets, ACTION/GOTO tables, shift-reduce driver with stack trace and parse tree. **Working**; trees are identical to LL(1) on every example. |
| LR(0) | Same driver. Grammar v2.1 has 188 LR(0) conflicts, so it **stops with a GRAMMAR error at the first conflict**. An optional, clearly labelled "prefer shift" demo mode exists for comparison. |
| Desktop UI | Splash, dashboard, Learn Nexa guide and compiler page in a white theme. Compiler page: editor with line numbers, syntax highlighting and sample programs; live Tokens (table or stream view), lexical errors and lexer DFA; parser selector with tabs for Grammar, FIRST / FOLLOW, LR States, parsing table, Stack Trace, Parse Tree, AST, Symbol Table and Conflicts; one error list for LEXICAL and SEMANTIC diagnostics |
| Grammar Lab | Left recursion, non-determinism, left factoring, ambiguity and make-LL(1) on any grammar, in the GUI and with `python -m nexa analyze` |
| AST | `nexa/ast_builder.py` builds it from the parse tree (identical for every working parser); every `...Tail` chain is folded left to right, so `a SUBTRACT b SUBTRACT c` = `(a - b) - c`. GUI tab **AST**, CLI `ast` |
| Symbol table + declaration checks | `nexa/semantic/`: global, function, block and COUNT-header scopes; undeclared / redeclared / used-before-declaration names, array and LENGTH misuse, calls to non-functions, argument counts, GIVE rules, EXIT/SKIP outside loops (phase SEMANTIC, line:col); warnings for shadowing and straight-line reads before assignment. GUI tab **Symbol Table** (scope tree, click a row to mark its declaration and uses), CLI `symbols` |
| Type checking, interpreter, academic dataset | Later milestones |

## Parser compatibility of grammar v2.1

| Method | States | Conflicts |
|---|---|---|
| LL(1) | — | 0 |
| LR(0) | 217 | 188 shift/reduce, all from ε-productions (expected for LR(0); reported, not hidden) |
| SLR(1) | 217 | 0 |
| CLR(1) | 813 | 0 |
| LALR(1) | 217 | 0 |
