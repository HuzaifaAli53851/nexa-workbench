"""Grammar representation, FIRST/FOLLOW computation and grammar validation."""
from __future__ import annotations

from dataclasses import dataclass

from ..tokens import ALL_TOKEN_TYPES, END_MARKER

EPSILON = "ε"


@dataclass(frozen=True)
class Production:
    index: int
    lhs: str
    rhs: tuple[str, ...]  # empty tuple == ε

    def __str__(self) -> str:
        return f"{self.lhs} -> {' '.join(self.rhs) if self.rhs else EPSILON}"


@dataclass
class GrammarWarning:
    kind: str     # 'Unreachable production' | 'Unused terminal' | 'Unknown terminal'
    message: str


class Grammar:
    def __init__(self, text: str, start: str):
        self.start = start
        self.productions: list[Production] = []
        self.nonterminals: list[str] = []
        self._parse(text)
        nts = set(self.nonterminals)
        seen: list[str] = []
        for p in self.productions:
            for s in p.rhs:
                if s not in nts and s not in seen:
                    seen.append(s)
        self.terminals: list[str] = seen
        self.by_lhs: dict[str, list[Production]] = {n: [] for n in self.nonterminals}
        for p in self.productions:
            self.by_lhs[p.lhs].append(p)
        self.nullable = self._compute_nullable()
        self.first = self._compute_first()
        self.follow = self._compute_follow()

    # ------------------------------------------------------------------ parse
    def _parse(self, text: str) -> None:
        lhs = None
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if "->" in line:
                lhs, body = (part.strip() for part in line.split("->", 1))
                if lhs not in self.nonterminals:
                    self.nonterminals.append(lhs)
            elif line.startswith("|"):
                body = line
            else:
                raise ValueError(f"Cannot parse grammar line: {raw!r}")
            if lhs is None:
                raise ValueError("Alternative before any production")
            for alt in body.split("|"):
                alt = alt.strip()
                if not alt:
                    continue
                syms = tuple(s for s in alt.split() if s != EPSILON)
                self.productions.append(Production(len(self.productions), lhs, syms))

    def is_terminal(self, sym: str) -> bool:
        return sym not in self.by_lhs

    # -------------------------------------------------------------- analysis
    def _compute_nullable(self) -> set[str]:
        nullable: set[str] = set()
        changed = True
        while changed:
            changed = False
            for p in self.productions:
                if p.lhs not in nullable and all(s in nullable for s in p.rhs):
                    nullable.add(p.lhs)
                    changed = True
        return nullable

    def _compute_first(self) -> dict[str, set[str]]:
        first: dict[str, set[str]] = {t: {t} for t in self.terminals}
        for n in self.nonterminals:
            first[n] = set()
        changed = True
        while changed:
            changed = False
            for p in self.productions:
                before = len(first[p.lhs])
                first[p.lhs] |= self.first_of_sequence(p.rhs, first) - {EPSILON}
                if p.lhs in self.nullable:
                    first[p.lhs].add(EPSILON)
                if len(first[p.lhs]) != before:
                    changed = True
        return first

    def first_of_sequence(self, symbols, first=None) -> set[str]:
        """FIRST of a symbol string; contains ε if the whole string is nullable."""
        first = first if first is not None else self.first
        out: set[str] = set()
        for s in symbols:
            if s == END_MARKER:
                out.add(END_MARKER)
                return out
            out |= first.get(s, {s}) - {EPSILON}
            if s not in self.nullable:
                return out
        out.add(EPSILON)
        return out

    def _compute_follow(self) -> dict[str, set[str]]:
        follow: dict[str, set[str]] = {n: set() for n in self.nonterminals}
        follow[self.start].add(END_MARKER)
        changed = True
        while changed:
            changed = False
            for p in self.productions:
                for i, sym in enumerate(p.rhs):
                    if self.is_terminal(sym):
                        continue
                    before = len(follow[sym])
                    rest = self.first_of_sequence(p.rhs[i + 1:])
                    follow[sym] |= rest - {EPSILON}
                    if EPSILON in rest:
                        follow[sym] |= follow[p.lhs]
                    if len(follow[sym]) != before:
                        changed = True
        return follow

    def validate(self) -> list[GrammarWarning]:
        warnings: list[GrammarWarning] = []
        reachable = {self.start}
        stack = [self.start]
        while stack:
            for p in self.by_lhs[stack.pop()]:
                for s in p.rhs:
                    if not self.is_terminal(s) and s not in reachable:
                        reachable.add(s)
                        stack.append(s)
        for n in self.nonterminals:
            if n not in reachable:
                warnings.append(GrammarWarning(
                    "Unreachable production", f"{n} cannot be reached from {self.start}"))
        for t in self.terminals:
            if t not in ALL_TOKEN_TYPES:
                warnings.append(GrammarWarning(
                    "Unknown terminal", f"{t} is used in the grammar but the lexer never produces it"))
        for t in sorted(ALL_TOKEN_TYPES - set(self.terminals) - {"EOF"}):
            warnings.append(GrammarWarning(
                "Unused terminal", f"token {t} is produced by the lexer but not used by the grammar"))
        return warnings


_cached: Grammar | None = None


def nexa_grammar() -> Grammar:
    global _cached
    if _cached is None:
        from .nexa_grammar import NEXA_GRAMMAR, START_SYMBOL
        _cached = Grammar(NEXA_GRAMMAR, START_SYMBOL)
    return _cached
