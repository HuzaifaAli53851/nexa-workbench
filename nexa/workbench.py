"""Glue used by both the terminal CLI and the PySide6 GUI.

Keeping this logic here means the GUI never contains compiler logic; it only
displays what these functions return.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .errors import Diagnostic
from .grammar.grammar import Grammar, nexa_grammar
from .lexer import LexResult, tokenize
from .parsers.ll1 import LL1Table, ParseResult, build_ll1_table, ll1_parse
from .parsers.lr_driver import lr_parse
from .parsers.lr_tables import LRTable, build_all

PARSER_METHODS = ["LL(1)", "LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"]
LR_METHODS = ["LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"]
IMPLEMENTED_DRIVERS = set(PARSER_METHODS)
PREFER_SHIFT_METHOD = "LR(0)"   # the only method the prefer-shift demo applies to


@dataclass
class Compatibility:
    method: str
    states: int | None
    conflicts: list
    driver_ready: bool

    @property
    def status(self) -> str:
        return "grammar accepted" if not self.conflicts else "grammar has conflicts"


_cache: dict[str, object] = {}


def grammar() -> Grammar:
    return nexa_grammar()


def ll1_table() -> LL1Table:
    if "ll1" not in _cache:
        _cache["ll1"] = build_ll1_table(grammar())
    return _cache["ll1"]


def lr_tables() -> dict[str, LRTable]:
    """All four LR tables, built once (about 0.4 s, CLR(1) included) and then cached."""
    if "lr" not in _cache:
        _cache["lr"] = build_all(grammar())
    return _cache["lr"]


def compatibility_report() -> list[Compatibility]:
    out = [Compatibility("LL(1)", None, ll1_table().conflicts, True)]
    for name, tab in lr_tables().items():
        out.append(Compatibility(name, len(tab.states), tab.conflicts, name in IMPLEMENTED_DRIVERS))
    return out


@dataclass
class RunResult:
    method: str
    lex: LexResult
    parse: ParseResult | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    prefer_shift: bool = False      # LR(0) demo mode: shift/reduce cells resolved by shifting

    @property
    def accepted(self) -> bool:
        return self.parse is not None and self.parse.accepted and self.lex.ok


def run(source: str, method: str = "LL(1)", prefer_shift: bool = False) -> RunResult:
    """Lex, then parse with the chosen method.

    prefer_shift is the LR(0) teaching demo: shift/reduce conflict cells are resolved by
    shifting (and labelled in the trace). It is refused for every other method."""
    if method not in PARSER_METHODS:
        raise ValueError(f"unknown parser method {method!r}; choose one of {PARSER_METHODS}")
    if prefer_shift and method != PREFER_SHIFT_METHOD:
        raise ValueError(f"prefer_shift is only valid with {PREFER_SHIFT_METHOD}, not {method}")
    lex = tokenize(source)
    res = RunResult(method, lex, diagnostics=list(lex.errors), prefer_shift=prefer_shift)
    if not lex.ok:
        return res  # do not parse a token stream that contains lexical errors
    if method == "LL(1)":
        res.parse = ll1_parse(lex.tokens, ll1_table())
    else:
        res.parse = lr_parse(lex.tokens, lr_tables()[method], prefer_shift=prefer_shift)
    if res.parse.error:
        res.diagnostics.append(res.parse.error)
    return res


# ---------------------------------------------------------------------------
# Lexer DFA as a graph (used by the GUI diagram and `python -m nexa dfa`)
# ---------------------------------------------------------------------------
_CLASS_SYMBOLS = {"dquote": '"', "squote": "'", "backslash": "\\", "dot": ".", "colon": ":",
                  "equals": "=", "slash": "/", "minus": "-"}
_SHORT_LABEL_MAX = 30


@dataclass
class DfaEdge:
    src: str
    dst: str
    classes: list[str]   # character classes, in CHAR_CLASSES order

    @property
    def full_label(self) -> str:
        return ", ".join(self.classes)

    @property
    def label(self) -> str:
        """Short label for the arrow; the full class list goes in the tooltip."""
        from .lexer import CHAR_CLASSES, EOF
        if len(self.full_label) <= _SHORT_LABEL_MAX:
            return self.full_label
        missing = [c for c in CHAR_CLASSES if c not in self.classes and c != EOF]
        if len(missing) <= 3:
            return "any except " + ", ".join(_CLASS_SYMBOLS.get(c, c) for c in missing)
        return ", ".join(self.classes[:2]) + f", … (+{len(self.classes) - 2})"


def dfa_edges() -> list[DfaEdge]:
    """One edge per (from_state, to_state) pair of the lexer DFA, classes grouped."""
    from .lexer import CHAR_CLASSES, TRANSITIONS
    grouped: dict[tuple[str, str], list[str]] = {}
    for src, trans in TRANSITIONS.items():
        for cls in CHAR_CLASSES:
            if cls in trans:
                grouped.setdefault((src, trans[cls]), []).append(cls)
    return [DfaEdge(s, d, cls) for (s, d), cls in grouped.items()]


@dataclass
class DfaUsage:
    """Which DFA states / edges the lexemes of one program went through."""
    states: dict[str, int] = field(default_factory=dict)            # state -> visits
    edges: dict[tuple[str, str], int] = field(default_factory=dict)  # (src, dst) -> uses
    error_states: set[str] = field(default_factory=set)             # where the DFA got stuck


def dfa_usage(lex: LexResult) -> DfaUsage:
    u = DfaUsage()
    for tr in lex.traces:
        for s in tr.states:
            u.states[s] = u.states.get(s, 0) + 1
        for a, b in zip(tr.states, tr.states[1:]):
            u.edges[(a, b)] = u.edges.get((a, b), 0) + 1
        if tr.result == "ERROR":
            u.error_states.add(tr.states[-1])
    return u


def compress_path(states: list[str], arrow: str = " -> ") -> str:
    """S0 SID SID SID  becomes  S0 -> SID x3"""
    parts: list[list] = []
    for s in states:
        if parts and parts[-1][0] == s:
            parts[-1][1] += 1
        else:
            parts.append([s, 1])
    return arrow.join(s if n == 1 else f"{s} x{n}" for s, n in parts)


def dfa_path_text(trace) -> str:
    """e.g.  marks: S0 -> SID x5 -> accept ID"""
    if trace.result == "ERROR":
        end = f"stuck in {trace.states[-1]} (LEXICAL error)"
    elif trace.result == "COMMENT":
        end = "accept, comment discarded"
    else:
        end = f"accept {trace.result}"
    return f"{trace.lexeme}: {compress_path(trace.states)} -> {end}"


# ---------------------------------------------------------------------------
# LR item sets as text (GUI "LR States" tab and `python -m nexa states`)
# ---------------------------------------------------------------------------
@dataclass
class LRStateInfo:
    index: int
    kernel: list[str]                       # kernel items
    closure: list[str]                      # items added by closure
    transitions: list[tuple[str, int]]      # (symbol, target state)

    @property
    def items(self) -> list[str]:
        return self.kernel + self.closure

    def text(self) -> str:
        lines = [f"I{self.index}"] + [f"    {i}" for i in self.kernel]
        lines += [f"  + {i}" for i in self.closure]
        lines += [f"    on {sym} goto I{t}" for sym, t in self.transitions] or ["    (no transitions)"]
        return "\n".join(lines)


def lr_states(method: str) -> list[LRStateInfo]:
    """Item sets I0, I1, ... of an LR method with items and outgoing transitions."""
    key = f"states:{method}"
    if key in _cache:
        return _cache[key]
    from .parsers.lr_tables import LRBuilder
    builder = LRBuilder(grammar())   # only used for item_str / production numbering
    table = lr_tables()[method]
    outgoing: dict[int, list[tuple[str, int]]] = {}
    for (s, sym), t in sorted(table.transitions.items()):
        outgoing.setdefault(s, []).append((sym, t))
    infos = []
    for idx, items in enumerate(table.states):
        # group LR(1) lookaheads by core:  A -> a • b , x/y/z
        cores: dict[tuple[int, int], list[str]] = {}
        for it in items:
            las = cores.setdefault((it[0], it[1]), [])
            if len(it) == 3:
                las.append(it[2])
        kernel, closure = [], []
        for (p, d), las in sorted(cores.items()):
            text = builder.item_str((p, d)) + (f" , {'/'.join(sorted(las))}" if las else "")
            (kernel if d > 0 or p == 0 else closure).append(text)
        infos.append(LRStateInfo(idx, kernel, closure, outgoing.get(idx, [])))
    _cache[key] = infos
    return infos
