"""Table-driven shift-reduce driver for LR(0), SLR(1), CLR(1) and LALR(1)
(spec sections 18 and 20.2).

The four methods differ only in their ACTION/GOTO tables (nexa/parsers/lr_tables.py).
The driver is the same for all of them:

    stack = [(0, -, -)]
    loop:
        s = state on top of the stack, a = current lookahead
        ACTION[s, a] = shift t      -> push (t, a, leaf for the token), advance
        ACTION[s, a] = reduce A->β  -> pop |β| entries, push (GOTO[s', A], A, node A)
        ACTION[s, a] = accept       -> done
        ACTION[s, a] empty          -> SYNTAX error
        ACTION[s, a] has >1 action  -> GRAMMAR error (conflict); never resolved silently

Only when prefer_shift=True (an LR(0) teaching demo) is a shift/reduce cell resolved, by
taking the shift, and every such step is labelled in the trace.
"""
from __future__ import annotations

from ..errors import Diagnostic
from ..grammar.grammar import EPSILON, Production
from ..parse_tree import ParseNode
from ..tokens import END_MARKER, Token
from .hints import describe_token, syntax_hint
from .ll1 import ParseResult, TraceStep, _fmt_input
from .lr_tables import Action, LRTable

PREFER_SHIFT_NOTE = "(conflict resolved by preferring SHIFT)"
PARTIAL_ROOT = "(parse stack at the error)"


def terminal_order(table: LRTable) -> list[str]:
    """Terminals in grammar order (first appearance in the productions), then '$'.

    This is the same order Grammar.terminals uses, so 'expected one of' lists read
    the same way for LL(1) and LR."""
    lhs = {p.lhs for p in table.productions}
    seen: list[str] = []
    for p in table.productions:
        for s in p.rhs:
            if s not in lhs and s not in seen:
                seen.append(s)
    return seen + [END_MARKER]


def expected_terminals(table: LRTable, state: int, order: list[str] | None = None) -> list[str]:
    """Every terminal with a non-empty ACTION cell in this state."""
    return [t for t in (order or terminal_order(table)) if table.action.get((state, t))]


def describe_action(table: LRTable, act: Action) -> str:
    if act.kind == "shift":
        return f"shift to {act.target}"
    if act.kind == "reduce":
        return f"reduce {table.productions[act.target]}"
    return "accept"


def lr_parse(tokens: list[Token], table: LRTable, prefer_shift: bool = False,
             max_steps: int = 200_000) -> ParseResult:
    # stack entries: (state, symbol, node). The bottom entry has no symbol and no node.
    stack: list[tuple[int, str | None, ParseNode | None]] = [(0, None, None)]
    pos = 0
    steps: list[TraceStep] = []
    order = terminal_order(table)

    def stack_text() -> str:
        parts = [str(stack[0][0])]
        for state, sym, _ in stack[1:]:
            parts += [sym, str(state)]
        return " ".join(parts)

    def record(action: str) -> None:
        steps.append(TraceStep(len(steps) + 1, stack_text(), _fmt_input(tokens, pos), action))

    def fail(phase: str, tok: Token, msg: str) -> ParseResult:
        record(f"ERROR: {msg}")
        return ParseResult(False, steps, _partial_tree(stack), Diagnostic(phase, msg, tok.line, tok.column))

    while len(steps) < max_steps:
        state = stack[-1][0]
        tok = tokens[pos]
        look = tok.terminal
        acts = table.action.get((state, look), [])

        if not acts:
            expected = expected_terminals(table, state, order)
            msg = (f"unexpected {describe_token(tok)}; expected one of: {', '.join(expected)}"
                   + syntax_hint(expected, look))
            return fail("SYNTAX", tok, msg)

        note = ""
        if len(acts) > 1:
            shifts = [a for a in acts if a.kind == "shift"]
            if prefer_shift and shifts:
                act, note = shifts[0], "   " + PREFER_SHIFT_NOTE
            else:
                return fail("GRAMMAR", tok, _conflict_message(table, state, look, acts, prefer_shift))
        else:
            act = acts[0]

        if act.kind == "shift":
            record(f"Shift to state {act.target}{note}")
            stack.append((act.target, look, ParseNode(look, token=tok)))
            pos += 1
        elif act.kind == "reduce":
            prod = table.productions[act.target]
            below = stack[-1 - len(prod.rhs)][0] if prod.rhs else state
            target = table.goto.get((below, prod.lhs))
            if target is None:   # cannot happen with a correctly built table
                return fail("GRAMMAR", tok, f"no GOTO entry for state {below} on {prod.lhs}")
            record(f"Reduce by {prod}   (goto state {target}){note}")
            stack.append((target, prod.lhs, _reduce(stack, prod)))
        else:   # accept
            record("Accept")
            return ParseResult(True, steps, stack[-1][2])
    return fail("SYNTAX", tokens[pos], "parser step limit exceeded")


def _reduce(stack: list, prod: Production) -> ParseNode:
    """Pop len(rhs) entries and return the new node for prod.lhs."""
    if not prod.rhs:
        return ParseNode(prod.lhs, children=[ParseNode(EPSILON, is_epsilon=True)])
    children = [node for _, _, node in stack[-len(prod.rhs):]]
    del stack[-len(prod.rhs):]
    return ParseNode(prod.lhs, children=children)


def _conflict_message(table: LRTable, state: int, look: str, acts: list[Action], prefer_shift: bool) -> str:
    alts = " / ".join(describe_action(table, a) for a in acts)
    msg = (f"{table.method} conflict in state {state} on '{look}': {alts}. "
           f"{table.method} cannot parse this grammar deterministically "
           f"({len(table.conflicts)} conflicts).")
    if prefer_shift:
        msg += " Preferring shift does not help here: this cell has no shift action."
    return msg


def _partial_tree(stack: list) -> ParseNode | None:
    """On an error, the parse is a forest (the nodes on the stack). Show it under one root."""
    nodes = [node for _, _, node in stack[1:]]
    return ParseNode(PARTIAL_ROOT, children=nodes) if nodes else None
