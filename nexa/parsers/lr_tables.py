"""LR(0), SLR(1), CLR(1) and LALR(1) table construction with conflict detection
(spec sections 18 and 20.2).

This module builds the tables and reports conflicts. The shift-reduce driver
that uses them (stack trace, parse tree) is nexa/parsers/lr_driver.py.

Conflicts are reported, never silently resolved.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..grammar.grammar import EPSILON, Grammar, Production
from ..tokens import END_MARKER

AUG_START = "Program'"


@dataclass(frozen=True)
class Action:
    kind: str           # 'shift' | 'reduce' | 'accept'
    target: int = -1    # state for shift, production index for reduce

    def __str__(self) -> str:
        return {"shift": f"s{self.target}", "reduce": f"r{self.target}", "accept": "acc"}[self.kind]


@dataclass
class LRConflict:
    kind: str           # 'shift/reduce' | 'reduce/reduce'
    state: int
    terminal: str
    actions: list[Action]
    productions: list[Production]

    def __str__(self) -> str:
        acts = ", ".join(str(a) for a in self.actions)
        prods = "; ".join(str(p) for p in self.productions)
        return f"{self.kind} in state {self.state} on '{self.terminal}': {acts}   [{prods}]"


@dataclass
class LRTable:
    method: str
    productions: list[Production]          # index 0 is the augmented production
    states: list[frozenset]                # item sets (LR(0) or LR(1) items)
    transitions: dict[tuple[int, str], int]
    action: dict[tuple[int, str], list[Action]] = field(default_factory=dict)
    goto: dict[tuple[int, str], int] = field(default_factory=dict)

    @property
    def conflicts(self) -> list[LRConflict]:
        out = []
        for (state, term), acts in sorted(self.action.items()):
            if len(acts) < 2:
                continue
            kinds = {a.kind for a in acts}
            kind = "shift/reduce" if "shift" in kinds else "reduce/reduce"
            prods = [self.productions[a.target] for a in acts if a.kind == "reduce"]
            out.append(LRConflict(kind, state, term, acts, prods))
        return out

    def add(self, state: int, term: str, act: Action) -> None:
        cell = self.action.setdefault((state, term), [])
        if act not in cell:
            cell.append(act)


class LRBuilder:
    def __init__(self, g: Grammar):
        self.g = g
        aug = Production(0, AUG_START, (g.start,))
        self.prods = [aug] + [Production(p.index + 1, p.lhs, p.rhs) for p in g.productions]
        self.by_lhs: dict[str, list[Production]] = {}
        for p in self.prods:
            self.by_lhs.setdefault(p.lhs, []).append(p)

    def _is_nt(self, s: str) -> bool:
        return s in self.by_lhs

    # ------------------------------------------------------------- LR(0)
    def closure0(self, items):
        result = set(items)
        work = list(items)
        while work:
            p, d = work.pop()
            rhs = self.prods[p].rhs
            if d < len(rhs) and self._is_nt(rhs[d]):
                for q in self.by_lhs[rhs[d]]:
                    it = (q.index, 0)
                    if it not in result:
                        result.add(it)
                        work.append(it)
        return frozenset(result)

    def lr0_collection(self):
        start = self.closure0({(0, 0)})
        states, index, trans = [start], {start: 0}, {}
        i = 0
        while i < len(states):
            moves: dict[str, set] = {}
            for p, d in states[i]:
                rhs = self.prods[p].rhs
                if d < len(rhs):
                    moves.setdefault(rhs[d], set()).add((p, d + 1))
            for sym in sorted(moves):
                tgt = self.closure0(moves[sym])
                if tgt not in index:
                    index[tgt] = len(states)
                    states.append(tgt)
                trans[(i, sym)] = index[tgt]
            i += 1
        return states, trans

    def _fill(self, method, states, trans, reduce_lookaheads) -> LRTable:
        t = LRTable(method, self.prods, states, trans)
        for (s, sym), tgt in trans.items():
            if self._is_nt(sym):
                t.goto[(s, sym)] = tgt
            else:
                t.add(s, sym, Action("shift", tgt))
        for s, items in enumerate(states):
            for item in items:
                p, d = item[0], item[1]
                if d != len(self.prods[p].rhs):
                    continue
                if p == 0:
                    t.add(s, END_MARKER, Action("accept"))
                    continue
                for la in reduce_lookaheads(item):
                    t.add(s, la, Action("reduce", p))
        return t

    def lr0(self) -> LRTable:
        states, trans = self.lr0_collection()
        all_terms = list(self.g.terminals) + [END_MARKER]
        return self._fill("LR(0)", states, trans, lambda item: all_terms)

    def slr1(self) -> LRTable:
        states, trans = self.lr0_collection()
        return self._fill("SLR(1)", states, trans,
                          lambda item: sorted(self.g.follow[self.prods[item[0]].lhs]))

    # ------------------------------------------------------------- LR(1)
    def closure1(self, items):
        result = set(items)
        work = list(items)
        g = self.g
        while work:
            p, d, la = work.pop()
            rhs = self.prods[p].rhs
            if d < len(rhs) and self._is_nt(rhs[d]):
                first = g.first_of_sequence(rhs[d + 1:])
                las = (first - {EPSILON}) | ({la} if EPSILON in first else set())
                for q in self.by_lhs[rhs[d]]:
                    for b in las:
                        it = (q.index, 0, b)
                        if it not in result:
                            result.add(it)
                            work.append(it)
        return frozenset(result)

    def lr1_collection(self):
        start = self.closure1({(0, 0, END_MARKER)})
        states, index, trans = [start], {start: 0}, {}
        i = 0
        while i < len(states):
            moves: dict[str, set] = {}
            for p, d, la in states[i]:
                rhs = self.prods[p].rhs
                if d < len(rhs):
                    moves.setdefault(rhs[d], set()).add((p, d + 1, la))
            for sym in sorted(moves):
                kernel = frozenset(moves[sym])
                tgt = self._kernel_cache.get(kernel)
                if tgt is None:
                    tgt = self.closure1(kernel)
                    self._kernel_cache[kernel] = tgt
                if tgt not in index:
                    index[tgt] = len(states)
                    states.append(tgt)
                trans[(i, sym)] = index[tgt]
            i += 1
        return states, trans

    def clr1(self) -> LRTable:
        self._kernel_cache = {}
        states, trans = self.lr1_collection()
        self._lr1 = (states, trans)
        return self._fill("CLR(1)", states, trans, lambda item: [item[2]])

    def lalr1(self) -> LRTable:
        if not hasattr(self, "_lr1"):
            self.clr1()
        states, trans = self._lr1
        core_of = [frozenset((p, d) for p, d, _ in st) for st in states]
        merged_index: dict[frozenset, int] = {}
        old_to_new: list[int] = []
        merged: list[set] = []
        for st, core in zip(states, core_of):
            if core not in merged_index:
                merged_index[core] = len(merged)
                merged.append(set())
            n = merged_index[core]
            merged[n] |= st
            old_to_new.append(n)
        new_trans = {(old_to_new[s], sym): old_to_new[t] for (s, sym), t in trans.items()}
        return self._fill("LALR(1)", [frozenset(m) for m in merged], new_trans, lambda item: [item[2]])

    # ---------------------------------------------------------- display
    def item_str(self, item) -> str:
        p = self.prods[item[0]]
        rhs = list(p.rhs)
        rhs.insert(item[1], "•")
        s = f"{p.lhs} -> {' '.join(rhs)}"
        return s + (f" , {item[2]}" if len(item) == 3 else "")


def build_all(g: Grammar) -> dict[str, LRTable]:
    b = LRBuilder(g)
    return {"LR(0)": b.lr0(), "SLR(1)": b.slr1(), "CLR(1)": b.clr1(), "LALR(1)": b.lalr1()}
