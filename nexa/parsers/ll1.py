"""LL(1) predictive parser: table construction, conflict detection, and a
table-driven driver that records every step (spec sections 17 and 20.1)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import Diagnostic
from ..grammar.grammar import EPSILON, Grammar, Production
from ..parse_tree import ParseNode
from ..tokens import END_MARKER, Token


@dataclass
class LL1Conflict:
    nonterminal: str
    lookahead: str
    productions: list[Production]

    def __str__(self) -> str:
        alts = "  vs  ".join(str(p) for p in self.productions)
        return f"M[{self.nonterminal}, {self.lookahead}]: {alts}"


@dataclass
class LL1Table:
    grammar: Grammar
    cells: dict[tuple[str, str], list[Production]] = field(default_factory=dict)

    @property
    def conflicts(self) -> list[LL1Conflict]:
        return [LL1Conflict(a, t, ps) for (a, t), ps in self.cells.items() if len(ps) > 1]

    @property
    def columns(self) -> list[str]:
        return list(self.grammar.terminals) + [END_MARKER]

    def get(self, nonterminal: str, terminal: str) -> Production | None:
        ps = self.cells.get((nonterminal, terminal))
        return ps[0] if ps else None

    def expected(self, nonterminal: str) -> list[str]:
        return [t for t in self.columns if (nonterminal, t) in self.cells]


def build_ll1_table(g: Grammar) -> LL1Table:
    """M[A,a] gets A->α for a in FIRST(α); if α ⇒* ε, also for b in FOLLOW(A)."""
    table = LL1Table(g)
    for p in g.productions:
        first = g.first_of_sequence(p.rhs)
        targets = (first - {EPSILON}) | (g.follow[p.lhs] if EPSILON in first else set())
        for t in targets:
            cell = table.cells.setdefault((p.lhs, t), [])
            if p not in cell:
                cell.append(p)
    return table


@dataclass
class TraceStep:
    step: int
    stack: str      # bottom ... top (top is the right-most symbol)
    input: str      # remaining input, first token on the left
    action: str


@dataclass
class ParseResult:
    accepted: bool
    steps: list[TraceStep]
    tree: ParseNode | None
    error: Diagnostic | None = None


def _fmt_input(tokens: list[Token], pos: int, limit: int = 7) -> str:
    rest = [t.terminal for t in tokens[pos:]]
    if len(rest) > limit:
        rest = rest[:limit - 1] + ["...", END_MARKER]
    return " ".join(rest)


def ll1_parse(tokens: list[Token], table: LL1Table, max_steps: int = 200_000) -> ParseResult:
    g = table.grammar
    root = ParseNode(g.start)
    # stack holds (symbol, parse node); bottom is the end marker
    stack: list[tuple[str, ParseNode | None]] = [(END_MARKER, None), (g.start, root)]
    pos = 0
    steps: list[TraceStep] = []

    def snapshot(action: str) -> None:
        steps.append(TraceStep(len(steps) + 1, " ".join(s for s, _ in stack),
                               _fmt_input(tokens, pos), action))

    snapshot("Start")
    while len(steps) < max_steps:
        top, node = stack[-1]
        tok = tokens[pos]
        look = tok.terminal

        if top == END_MARKER:
            if look == END_MARKER:
                steps.append(TraceStep(len(steps) + 1, END_MARKER, END_MARKER, "Accept"))
                return ParseResult(True, steps, root)
            return _fail(steps, root, tok, f"unexpected token '{tok.lexeme}' after end of program")

        if g.is_terminal(top):
            if top == look:
                stack.pop()
                node.token = tok
                pos += 1
                snapshot(f"Match {top} '{tok.lexeme}'")
                continue
            return _fail(steps, root, tok, f"expected {top} but found {_describe(tok)}")

        prod = table.get(top, look)
        if prod is None:
            expected = table.expected(top)
            msg = f"unexpected {_describe(tok)} while parsing {top}; expected one of: {', '.join(expected)}"
            if "TERMINATOR" in expected and look != "TERMINATOR":
                msg += "  (hint: missing '/' at the end of the previous statement?)"
            elif "RBRACE" in expected and look in ("FINISH", END_MARKER):
                msg += "  (hint: a block is missing its closing '}')"
            return _fail(steps, root, tok, msg)
        stack.pop()
        if prod.rhs:
            children = [ParseNode(s) for s in prod.rhs]
            node.children = children
            for sym, child in reversed(list(zip(prod.rhs, children))):
                stack.append((sym, child))
        else:
            node.children = [ParseNode(EPSILON, is_epsilon=True)]
        snapshot(f"Expand {prod}")
    return _fail(steps, root, tokens[pos], "parser step limit exceeded")


def _describe(tok: Token) -> str:
    return "end of input" if tok.type == "EOF" else f"{tok.type} '{tok.lexeme}'"


def _fail(steps, root, tok: Token, msg: str) -> ParseResult:
    diag = Diagnostic("SYNTAX", msg, tok.line, tok.column)
    steps.append(TraceStep(len(steps) + 1, steps[-1].stack if steps else "", steps[-1].input if steps else "",
                           f"ERROR: {msg}"))
    return ParseResult(False, steps, root, diag)
