# Engineer handoff: milestone 1 → milestone 2

## Step 0: set up and verify (do this first, about 10 minutes)

1. Put this folder in a new Git repo and commit it as-is ("Milestone 1: grammar v2.1, DFA lexer, LL(1), PySide6 shell").
2. Create a venv and run `pip install -r requirements.txt`.
3. Run these and save the output for the project owner:
   * `python -m pytest -q` → expect `133 passed`
   * `python -m nexa run examples/03_array_function.nx --no-trace` → expect `ACCEPTED`
   * `python -m nexa grammar | tail -25` → compatibility table
   * `python main.py` → take one screenshot of the Stack Trace tab and one of the Parse Tree tab
4. Open the folder in Cursor or Claude Code. Both read `AGENTS.md` (Claude Code via `CLAUDE.md`). Those rules are binding.

Report anything that fails before starting milestone 2. Windows consoles: the CLI forces UTF-8 output for the
`ε` and tree characters. If your terminal still shows garbage, run `chcp 65001` first.

## Milestone 2 prompt (paste into Cursor / Claude Code)

> Read AGENTS.md and docs/GRAMMAR_v2.1.md first. Do not modify nexa/grammar/nexa_grammar.py.
>
> Implement the LR shift-reduce parse driver, so that LR(0), SLR(1), CLR(1) and LALR(1) can all parse user programs, as
> LL(1) already does.
>
> 1. New module `nexa/parsers/lr_driver.py` with `lr_parse(tokens, table: LRTable) -> ParseResult`, reusing `TraceStep`,
>    `ParseResult` and `ParseNode` from the existing code. The stack holds (state, symbol, ParseNode). Each TraceStep records
>    the stack *before* the action (states and symbols, e.g. `0 BEGIN 1 TopList 5`), the remaining input, and the action
>    (`Shift 12`, `Reduce by TopList -> TopItem TopList`, `Accept`, or `ERROR: …`). Reducing an ε-production must create a
>    node with a single ε child, matching the LL(1) tree.
> 2. If the selected table has conflicts (LR(0) does), do NOT pick one. Before parsing, return a GRAMMAR diagnostic that
>    names the conflict count and says the method cannot parse with this grammar. If the parse reaches a conflicting cell,
>    stop with an error naming the state, the lookahead and the competing actions.
> 3. Syntax errors: list the terminals with a non-empty ACTION in the current state as "expected", and give line:column. Reuse
>    the hints the LL(1) parser gives for a missing '/' and a missing '}'.
> 4. Wire it into `nexa/workbench.py` (`IMPLEMENTED_DRIVERS`, `run()`), the CLI (`--parser` already exists) and the GUI
>    (Stack Trace and Parse Tree tabs must work for every method).
> 5. Add an "LR States" GUI tab and a `python -m nexa states --parser SLR(1)` CLI command that list each item set (I0, I1, …)
>    with its items (use `LRBuilder.item_str`) and its outgoing transitions. Include a search box in the GUI, because CLR(1) has 813 states.
> 6. Tests: every file in examples/*.nx is accepted by SLR(1), CLR(1) and LALR(1); every file in examples/invalid is rejected;
>    **the parse tree from each LR method is identical to the LL(1) tree for every valid example** (compare symbols and
>    token lexemes recursively); LR(0) refuses with a GRAMMAR diagnostic; a small hand-made grammar from a textbook
>    (E -> E PLUS T | T, T -> T STAR F | F, F -> LP E RP | ID) parses `ID PLUS ID STAR ID` with SLR(1) and gives the expected
>    reduction sequence.
> 7. Run `python -m pytest -q` and paste the summary. Paste the CLI output of
>    `python -m nexa run examples/01_basic.nx --parser "LALR(1)" --no-tree`.

## After milestone 2 (planned order; prompts will be provided)
3. AST builder (folds the `…Tail` chains left-to-right for left associativity), with an AST view in the GUI.
4. Semantic analyzer + symbol table tab (rules in GRAMMAR_v2.1.md §6).
5. Tree-walk interpreter + JSON academic dataset + an Output console tab (with ACCEPT input dialog).
6. Graphical diagrams: lexer DFA and LR state graph (QGraphicsView, no web views), plus export of trace and tree.
7. Final test pass, screenshots, report.
