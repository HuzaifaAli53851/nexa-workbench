"""Grammar Lab: left recursion, non-determinism (left factoring) and ambiguity checks.

Everything here works on a LabGrammar, a plain copy of a grammar's productions. The frozen
Nexa grammar (nexa_grammar.py) and its Grammar object are only ever *read*: every
transformation builds a new LabGrammar.

Algorithms (all written by hand, as the course requires):
  * left recursion: left-corner graph + strongly connected components; elimination with the
    textbook algorithm (order the non-terminals, substitute, remove immediate left recursion);
  * non-determinism: literal common prefixes and FIRST/FIRST clashes between alternatives;
  * left factoring: repeatedly factor the longest prefix shared by two or more alternatives;
  * ambiguity: a proof when the LL(1) or CLR(1) table has no conflicts, otherwise a bounded
    search over leftmost derivations for one sentence with two parse trees;
  * "make LL(1)": remove left recursion -> left factor -> FIRST/FOLLOW -> LL(1) table.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..parsers.ll1 import LL1Table, build_ll1_table
from ..parsers.lr_tables import AUG_START, LRBuilder, LRTable
from .grammar import EPSILON, Grammar

Alt = tuple[str, ...]           # one alternative (right-hand side); () is ε

DEFAULT_MAX_LENGTH = 10         # longest sentence the ambiguity search tries (terminals)
DEFAULT_TIME_LIMIT = 5.0        # seconds for the ambiguity search
MAX_TRANSFORM_STEPS = 400       # safety bound for factoring / substitution loops
EPSILON_WORDS = (EPSILON, "epsilon")
LR_METHODS = ["LR(0)", "SLR(1)", "LALR(1)", "CLR(1)"]


# =========================================================================== grammar text
class GrammarTextError(ValueError):
    """A grammar typed in the lab that cannot be read. phase GRAMMAR, with its line number."""

    def __init__(self, line: int, message: str):
        self.line = line
        self.message = message
        super().__init__(f"GRAMMAR ERROR at line {line}: {message}" if line else f"GRAMMAR ERROR: {message}")


def _fmt_alt(alt: Alt) -> str:
    return " ".join(alt) if alt else EPSILON


def fmt_production(lhs: str, alt: Alt) -> str:
    return f"{lhs} -> {_fmt_alt(alt)}"


@dataclass
class LabGrammar:
    """A grammar as plain data: start symbol + ordered rules. Safe to transform."""
    start: str
    rules: dict[str, list[Alt]]

    @classmethod
    def from_grammar(cls, g: Grammar) -> "LabGrammar":
        return cls(g.start, {n: [tuple(p.rhs) for p in g.by_lhs[n]] for n in g.nonterminals})

    def copy(self) -> "LabGrammar":
        return LabGrammar(self.start, {a: list(alts) for a, alts in self.rules.items()})

    @property
    def nonterminals(self) -> list[str]:
        return list(self.rules)

    @property
    def terminals(self) -> list[str]:
        seen: list[str] = []
        for alts in self.rules.values():
            for alt in alts:
                for s in alt:
                    if s not in self.rules and s not in seen:
                        seen.append(s)
        return seen

    def is_nt(self, sym: str) -> bool:
        return sym in self.rules

    def productions(self) -> list[tuple[str, Alt]]:
        return [(a, alt) for a, alts in self.rules.items() for alt in alts]

    def production_count(self) -> int:
        return sum(len(alts) for alts in self.rules.values())

    def fresh(self, base: str) -> str:
        """base' (or base'', ...) that is not used yet."""
        used = set(self.rules) | set(self.terminals) | {AUG_START}
        name = base + "'"
        while name in used:
            name += "'"
        return name

    def insert_after(self, anchor: str, name: str, alts: list[Alt]) -> None:
        rules: dict[str, list[Alt]] = {}
        for a, v in self.rules.items():
            rules[a] = v
            if a == anchor:
                rules[name] = alts
        if name not in rules:
            rules[name] = alts
        self.rules = rules

    def to_text(self) -> str:
        """Same notation as nexa_grammar.py; readable by parse_grammar_text()."""
        if not self.rules:
            return ""
        width = max(len(a) for a in self.rules) + 1
        lines = []
        for a, alts in self.rules.items():
            bodies = [_fmt_alt(alt) for alt in alts]
            one_line = f"{a:<{width}}-> " + " | ".join(bodies)
            if len(one_line) <= 100 or len(bodies) == 1:
                lines.append(one_line)
            else:
                lines.append(f"{a:<{width}}-> {bodies[0]}")
                lines.extend(f"{'':<{width}} | {b}" for b in bodies[1:])
        return "\n".join(lines)

    def to_grammar(self) -> Grammar:
        return Grammar(self.to_text(), self.start)

    def same_as(self, other: "LabGrammar") -> bool:
        return self.start == other.start and self.rules == other.rules


def parse_grammar_text(text: str) -> LabGrammar:
    """Read 'A -> x y | z' / '| w' lines ('#' starts a comment, ε or 'epsilon' is empty).
    The first left-hand side is the start symbol. Raises GrammarTextError with a line number."""
    rules: dict[str, list[Alt]] = {}
    lhs: str | None = None
    for no, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "->" in line:
            head, body = (part.strip() for part in line.split("->", 1))
            if "->" in body:
                raise GrammarTextError(no, "only one '->' is allowed per line")
            if not head:
                raise GrammarTextError(no, "missing the non-terminal before '->'")
            if len(head.split()) != 1:
                raise GrammarTextError(no, f"the left side must be one non-terminal, found '{head}'")
            if head in EPSILON_WORDS or head == "|":
                raise GrammarTextError(no, f"'{head}' cannot be a non-terminal")
            if head == AUG_START:
                raise GrammarTextError(no, f"'{AUG_START}' is reserved for the augmented LR start")
            lhs = head
            rules.setdefault(lhs, [])
        elif line.startswith("|"):
            if lhs is None:
                raise GrammarTextError(no, "an alternative '| ...' appears before any 'A -> ...' line")
            body = line
        else:
            raise GrammarTextError(no, f"expected 'Name -> symbols' or a '| alternative' line, found '{line}'")
        parts = body.split("|")
        for k, part in enumerate(parts):
            syms = part.split()
            if not syms:
                # "| x" on a continuation line starts with an empty piece: that one is fine
                if body.startswith("|") and k == 0:
                    continue
                raise GrammarTextError(no, "empty alternative: write ε for the empty string")
            if any(s in EPSILON_WORDS for s in syms):
                if len(syms) > 1:
                    raise GrammarTextError(no, f"ε must stand alone in an alternative, found '{part.strip()}'")
                syms = []
            rules[lhs].append(tuple(syms))
    if not rules:
        raise GrammarTextError(0, "the grammar is empty: write at least one 'A -> ...' line")
    start = next(iter(rules))
    return LabGrammar(start, rules)


# =========================================================================== basic sets
def nullable_set(lab: LabGrammar) -> set[str]:
    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for a, alt in lab.productions():
            if a not in nullable and all(s in nullable for s in alt):
                nullable.add(a)
                changed = True
    return nullable


def min_lengths(lab: LabGrammar) -> dict[str, float]:
    """Fewest terminals each symbol can derive (inf = derives no sentence at all)."""
    inf = float("inf")
    m: dict[str, float] = {n: inf for n in lab.rules}
    changed = True
    while changed:
        changed = False
        for a, alt in lab.productions():
            v = sum(m.get(s, 1) for s in alt)
            if v < m[a]:
                m[a] = v
                changed = True
    return m


def reachable_set(lab: LabGrammar) -> set[str]:
    seen = {lab.start}
    todo = [lab.start]
    while todo:
        for alt in lab.rules.get(todo.pop(), []):
            for s in alt:
                if lab.is_nt(s) and s not in seen:
                    seen.add(s)
                    todo.append(s)
    return seen


# =========================================================================== left recursion
@dataclass
class LeftEdge:
    src: str
    dst: str
    production: str
    hidden: bool          # True when dst is preceded by nullable symbols (A -> B C, B =>* ε)


@dataclass
class LeftRecursionCycle:
    path: list[str]                 # A, B, ... meaning A => B ... => A
    productions: list[str]
    hidden: bool

    @property
    def kind(self) -> str:
        return "direct" if len(self.path) == 1 else "indirect"

    def __str__(self) -> str:
        chain = " => ".join(self.path + [self.path[0]])
        extra = ", through a nullable prefix" if self.hidden else ""
        return f"{self.kind.upper()}{extra}: {chain}"


def left_edges(lab: LabGrammar, nullable: set[str] | None = None) -> list[LeftEdge]:
    nullable = nullable_set(lab) if nullable is None else nullable
    edges = []
    for a, alt in lab.productions():
        for i, s in enumerate(alt):
            if lab.is_nt(s):
                edges.append(LeftEdge(a, s, fmt_production(a, alt), hidden=i > 0))
            if s not in nullable:
                break
    return edges


def _sccs(nodes: list[str], succ: dict[str, list[str]]) -> list[list[str]]:
    """Tarjan's strongly connected components (iterative)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    out: list[list[str]] = []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on_stack.add(v)
            nxt = succ.get(v, [])
            if i < len(nxt):
                work.append((v, i + 1))
                w = nxt[i]
                if w not in index:
                    work.append((w, 0))
                elif w in on_stack:
                    low[v] = min(low[v], index[w])
                continue
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(comp)
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
    return out


def left_recursive_components(lab: LabGrammar) -> list[set[str]]:
    """Groups of non-terminals that can left-derive each other (A =>+ A ...)."""
    edges = left_edges(lab)
    succ: dict[str, list[str]] = {}
    for e in edges:
        succ.setdefault(e.src, [])
        if e.dst not in succ[e.src]:
            succ[e.src].append(e.dst)
    comps = []
    for comp in _sccs(lab.nonterminals, succ):
        if len(comp) > 1 or comp[0] in succ.get(comp[0], []):
            comps.append(set(comp))
    return comps


def find_left_recursion(lab: LabGrammar) -> list[LeftRecursionCycle]:
    """One shortest cycle through every left-recursive non-terminal (duplicates removed)."""
    edges = left_edges(lab)
    by_src: dict[str, list[LeftEdge]] = {}
    for e in edges:
        by_src.setdefault(e.src, []).append(e)
    order = {n: i for i, n in enumerate(lab.nonterminals)}
    cycles: list[LeftRecursionCycle] = []
    seen_keys: set[tuple[str, ...]] = set()
    for comp in left_recursive_components(lab):
        for a in sorted(comp, key=order.get):
            # BFS from a back to a, staying inside the component
            prev: dict[str, LeftEdge | None] = {}
            queue = [a]
            found: LeftEdge | None = None
            while queue and found is None:
                nxt_queue = []
                for v in queue:
                    for e in by_src.get(v, []):
                        if e.dst not in comp:
                            continue
                        if e.dst == a:
                            found = e
                            break
                        if e.dst not in prev:
                            prev[e.dst] = e
                            nxt_queue.append(e.dst)
                    if found:
                        break
                queue = nxt_queue
            if found is None:
                continue
            chain = [found]
            v = found.src
            while v != a:
                chain.append(prev[v])
                v = prev[v].src
            chain.reverse()
            path = [e.src for e in chain]
            k = path.index(min(path, key=order.get))
            key = tuple(path[k:] + path[:k])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            cycles.append(LeftRecursionCycle(path, [e.production for e in chain],
                                             hidden=any(e.hidden for e in chain)))
    cycles.sort(key=lambda c: (order[min(c.path, key=order.get)], len(c.path)))
    return cycles


@dataclass
class LeftRecursionResult:
    cycles: list[LeftRecursionCycle]
    steps: list[str]
    grammar: LabGrammar                 # the grammar after elimination
    remaining: list[LeftRecursionCycle]  # left recursion the algorithm could not remove
    notes: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.cycles)


def _dedupe(alts: list[Alt]) -> list[Alt]:
    out: list[Alt] = []
    for a in alts:
        if a not in out:
            out.append(a)
    return out


def eliminate_left_recursion(lab: LabGrammar) -> LeftRecursionResult:
    """Textbook algorithm (Aho et al., Algorithm 4.19):
        order the non-terminals A1 .. An
        for i = 1..n:  for j = 1..i-1:  replace Ai -> Aj γ by Ai -> δ1 γ | ... | δk γ
                       remove immediate left recursion of Ai:
                         A -> A α1 | ... | A αm | β1 | ... | βn   becomes
                         A -> β1 A' | ... | βn A' ,  A' -> α1 A' | ... | αm A' | ε
    Only the non-terminals that take part in left recursion are ordered, and Aj is only
    substituted into Ai when they are in the same left-recursive group: elsewhere the
    substitution cannot create or remove left recursion, it would only grow the grammar."""
    g = lab.copy()
    cycles = find_left_recursion(lab)
    steps: list[str] = []
    notes: list[str] = []
    if not cycles:
        steps.append("No left recursion found: the grammar is unchanged.")
        return LeftRecursionResult(cycles, steps, g, [], notes)

    comps = left_recursive_components(lab)
    group_of = {n: i for i, comp in enumerate(comps) for n in comp}
    order = [n for n in lab.nonterminals if n in group_of]
    steps.append("Order the non-terminals involved: "
                 + ", ".join(f"A{i + 1} = {n}" for i, n in enumerate(order)))
    if any(c.hidden for c in cycles):
        notes.append("Some left recursion goes through a nullable prefix (A -> B A ..., B =>* ε). "
                     "The textbook algorithm assumes no ε-productions, so it may not remove it.")
    for i, ai in enumerate(order):
        for aj in order[:i]:
            if group_of[aj] != group_of[ai]:
                continue
            new: list[Alt] = []
            replaced: list[Alt] = []
            for alt in g.rules[ai]:
                if alt and alt[0] == aj:
                    replaced.append(alt)
                    new.extend(delta + alt[1:] for delta in g.rules[aj])
                else:
                    new.append(alt)
            if replaced:
                g.rules[ai] = _dedupe(new)
                steps.append(
                    f"Substitute {aj} into {ai} (i={i + 1}, j={order.index(aj) + 1}): "
                    + "; ".join(fmt_production(ai, r) for r in replaced)
                    + f"  becomes  {ai} -> " + " | ".join(_fmt_alt(a) for a in g.rules[ai]))
        rec = [alt[1:] for alt in g.rules[ai] if alt and alt[0] == ai]
        if not rec:
            steps.append(f"{ai} has no immediate left recursion.")
            continue
        others = [alt for alt in g.rules[ai] if not (alt and alt[0] == ai)]
        if any(not a for a in rec):
            notes.append(f"{ai} -> {ai} derives nothing new (a cycle); it is dropped.")
            rec = [a for a in rec if a]
        new_nt = g.fresh(ai)
        before = f"{ai} -> " + " | ".join(_fmt_alt(a) for a in g.rules[ai])
        g.rules[ai] = _dedupe([b + (new_nt,) for b in others])
        g.insert_after(ai, new_nt, _dedupe([a + (new_nt,) for a in rec] + [()]))
        if not others:
            notes.append(f"Every alternative of {ai} starts with {ai}: {ai} derives no sentence.")
        steps.append(f"Remove immediate left recursion of {ai}:  {before}  becomes  "
                     f"{ai} -> " + (" | ".join(_fmt_alt(a) for a in g.rules[ai]) or "(nothing)")
                     + f" ,  {new_nt} -> " + " | ".join(_fmt_alt(a) for a in g.rules[new_nt]))
    remaining = find_left_recursion(g)
    if remaining:
        notes.append("Left recursion is still present after the algorithm: "
                     + "; ".join(str(c) for c in remaining))
    return LeftRecursionResult(cycles, steps, g, remaining, notes)


# =========================================================================== non-determinism
@dataclass
class CommonPrefix:
    nonterminal: str
    prefix: Alt
    alternatives: list[Alt]

    def __str__(self) -> str:
        alts = " | ".join(_fmt_alt(a) for a in self.alternatives)
        return f"{self.nonterminal} -> {alts}   share the prefix '{' '.join(self.prefix)}'"


@dataclass
class FirstClash:
    nonterminal: str
    first_alt: Alt
    second_alt: Alt
    terminals: list[str]

    def __str__(self) -> str:
        return (f"{self.nonterminal}: '{_fmt_alt(self.first_alt)}' and '{_fmt_alt(self.second_alt)}' "
                f"can both start with {', '.join(self.terminals)}")


def _lcp(a: Alt, b: Alt) -> Alt:
    n = 0
    while n < len(a) and n < len(b) and a[n] == b[n]:
        n += 1
    return a[:n]


def common_prefixes(lab: LabGrammar) -> list[CommonPrefix]:
    """Alternatives of one non-terminal that start with the same symbol(s)."""
    out = []
    for a, alts in lab.rules.items():
        groups: dict[str, list[Alt]] = {}
        for alt in alts:
            if alt:
                groups.setdefault(alt[0], []).append(alt)
        for members in groups.values():
            if len(members) < 2:
                continue
            prefix = members[0]
            for m in members[1:]:
                prefix = _lcp(prefix, m)
            out.append(CommonPrefix(a, prefix, members))
    return out


def first_clashes(lab: LabGrammar, g: Grammar | None = None) -> list[FirstClash]:
    """Pairs of alternatives whose FIRST sets overlap although they do not start with the same
    symbol (so the clash is not visible as a literal common prefix). Two nullable alternatives
    clash on ε."""
    g = lab.to_grammar() if g is None else g
    out = []
    for a, alts in lab.rules.items():
        firsts = [g.first_of_sequence(alt) for alt in alts]
        for i in range(len(alts)):
            for j in range(i + 1, len(alts)):
                if alts[i] and alts[j] and alts[i][0] == alts[j][0]:
                    continue        # a literal common prefix, reported by common_prefixes()
                shared = firsts[i] & firsts[j]
                if shared:
                    order = {t: k for k, t in enumerate(g.terminals)}
                    terms = sorted(shared, key=lambda t: (t == EPSILON, order.get(t, 0)))
                    out.append(FirstClash(a, alts[i], alts[j], terms))
    return out


@dataclass
class NonDeterminism:
    prefixes: list[CommonPrefix]
    clashes: list[FirstClash]

    @property
    def found(self) -> bool:
        return bool(self.prefixes or self.clashes)


# =========================================================================== left factoring
def _longest_shared_prefix(alts: list[Alt]) -> Alt:
    """Longest prefix common to two or more alternatives (Aho et al., Algorithm 4.21)."""
    best: Alt = ()
    srt = sorted(a for a in alts if a)
    for x, y in zip(srt, srt[1:]):
        p = _lcp(x, y)
        if len(p) > len(best):
            best = p
    return best


def _factor_once(g: LabGrammar, a: str, steps: list[str]) -> bool:
    prefix = _longest_shared_prefix(g.rules[a])
    if not prefix:
        return False
    matching = [alt for alt in g.rules[a] if alt[:len(prefix)] == prefix]
    new_nt = g.fresh(a)
    before = f"{a} -> " + " | ".join(_fmt_alt(x) for x in g.rules[a])
    new_alts: list[Alt] = []
    for alt in g.rules[a]:
        if alt[:len(prefix)] == prefix:
            if prefix + (new_nt,) not in new_alts:
                new_alts.append(prefix + (new_nt,))
        else:
            new_alts.append(alt)
    g.rules[a] = new_alts
    rests = _dedupe([alt[len(prefix):] for alt in matching])
    g.insert_after(a, new_nt, [r for r in rests if r] + [r for r in rests if not r])   # ε last
    steps.append(f"Factor '{' '.join(prefix)}' out of {a}:  {before}  becomes  "
                 f"{a} -> " + " | ".join(_fmt_alt(x) for x in g.rules[a])
                 + f" ,  {new_nt} -> " + " | ".join(_fmt_alt(x) for x in g.rules[new_nt]))
    return True


def left_factor(lab: LabGrammar, steps: list[str] | None = None) -> LabGrammar:
    """Repeat until no two alternatives of a non-terminal share a prefix:
       A -> α β1 | α β2 | γ   becomes   A -> α A' | γ ,  A' -> β1 | β2"""
    g = lab.copy()
    steps = [] if steps is None else steps
    for _ in range(MAX_TRANSFORM_STEPS):
        if not any(_factor_once(g, a, steps) for a in list(g.rules)):
            return g
    steps.append(f"Stopped after {MAX_TRANSFORM_STEPS} steps.")
    return g


def _expose_clash(g: LabGrammar, steps: list[str]) -> bool:
    """A FIRST/FIRST clash that is not a literal prefix: substitute the leading non-terminals
    of the clashing alternatives (A -> B γ with B -> δ1 | δ2 becomes A -> δ1 γ | δ2 γ) so the
    common prefix becomes visible to left factoring. Returns False when nothing can be done."""
    G = g.to_grammar()
    for clash in first_clashes(g, G):
        if EPSILON in clash.terminals and len(clash.terminals) == 1:
            continue
        a = clash.nonterminal
        targets = [alt for alt in (clash.first_alt, clash.second_alt)
                   if alt and g.is_nt(alt[0]) and alt[0] != a]
        if not targets:
            continue
        new: list[Alt] = []
        for alt in g.rules[a]:
            if alt in targets:
                new.extend(delta + alt[1:] for delta in g.rules[alt[0]])
            else:
                new.append(alt)
        new = _dedupe(new)
        if new == g.rules[a]:
            continue
        subs = ", ".join(sorted({alt[0] for alt in targets}))
        steps.append(f"{a}: alternatives clash on {', '.join(clash.terminals)} without a visible common "
                     f"prefix; substitute {subs} into {a}:  {a} -> " + " | ".join(_fmt_alt(x) for x in new))
        g.rules[a] = new
        return True
    return False


def remove_unreachable(g: LabGrammar, steps: list[str]) -> LabGrammar:
    reach = reachable_set(g)
    dead = [n for n in g.rules if n not in reach]
    if dead:
        g = g.copy()
        for n in dead:
            del g.rules[n]
        steps.append("Remove non-terminals that can no longer be reached: " + ", ".join(dead))
    return g


@dataclass
class FactoringResult:
    steps: list[str]
    grammar: LabGrammar
    notes: list[str] = field(default_factory=list)


def factor_for_ll1(lab: LabGrammar) -> FactoringResult:
    """Left factoring, then (only if FIRST/FIRST clashes remain) substitution of the leading
    non-terminals of clashing alternatives followed by factoring again; bounded."""
    steps: list[str] = []
    notes: list[str] = []
    g = left_factor(lab, steps)
    limit = max(200, 6 * lab.production_count())
    for _ in range(MAX_TRANSFORM_STEPS):
        if g.production_count() > limit:
            notes.append(f"Stopped substituting: the grammar grew past {limit} productions.")
            break
        if not _expose_clash(g, steps):
            break
        g = left_factor(g, steps)
    g = remove_unreachable(g, steps)
    if not steps:
        steps.append("No common prefixes and no FIRST/FIRST clashes: nothing to factor.")
    return FactoringResult(steps, g, notes)


# =========================================================================== parse trees
@dataclass
class LabTree:
    symbol: str
    children: list["LabTree"] | None = None     # None for a terminal leaf, [] for an ε node

    @property
    def is_terminal(self) -> bool:
        return self.children is None

    def leaves(self) -> list[str]:
        if self.children is None:
            return [self.symbol]
        return [s for c in self.children for s in c.leaves()]

    def render(self, prefix: str = "", is_last: bool = True, root: bool = True) -> str:
        label = self.symbol
        lines = [label if root else prefix + ("└── " if is_last else "├── ") + label]
        child_prefix = "" if root else prefix + ("    " if is_last else "│   ")
        kids = self.children or []
        if self.children == []:
            lines.append(child_prefix + "└── " + EPSILON)
        for i, c in enumerate(kids):
            lines.append(c.render(child_prefix, i == len(kids) - 1, False))
        return "\n".join(lines)

    def shape(self):
        return (self.symbol, None if self.children is None else tuple(c.shape() for c in self.children))


def tree_brackets(tree: LabTree) -> dict[int, tuple[str, int, int]]:
    """id(node) -> (symbol, first leaf, last leaf + 1) for every non-terminal node. Two parse
    trees of one sentence differ exactly where one has a bracket the other does not."""
    out: dict[int, tuple[str, int, int]] = {}

    def walk(node: LabTree, start: int) -> int:
        if node.children is None:
            return start + 1
        end = start
        for c in node.children:
            end = walk(c, end)
        out[id(node)] = (node.symbol, start, end)
        return end

    walk(tree, 0)
    return out


def differing_nodes(t1: LabTree, t2: LabTree) -> tuple[set[int], set[int]]:
    """ids of the non-terminal nodes of t1 and of t2 whose bracket the other tree lacks."""
    b1, b2 = tree_brackets(t1), tree_brackets(t2)
    v1, v2 = set(b1.values()), set(b2.values())
    return {i for i, v in b1.items() if v not in v2}, {i for i, v in b2.items() if v not in v1}


def tree_from_leftmost(lab: LabGrammar, derivation: list[tuple[str, Alt]]) -> LabTree:
    """Build the parse tree of a leftmost derivation (list of productions in the order applied)."""
    root = LabTree(lab.start, [])
    pending: list[LabTree] = [root]      # non-terminal nodes still to expand, leftmost last
    for lhs, alt in derivation:
        node = pending.pop()
        assert node.symbol == lhs, f"derivation expands {lhs} but the leftmost non-terminal is {node.symbol}"
        node.children = [LabTree(s, [] if lab.is_nt(s) else None) for s in alt]
        for child in reversed(node.children):
            if lab.is_nt(child.symbol):
                pending.append(child)
    assert not pending, "derivation is incomplete"
    return root


def tree_is_valid(tree: LabTree, lab: LabGrammar) -> bool:
    """Every inner node is expanded by one of the grammar's productions."""
    if tree.children is None:
        return not lab.is_nt(tree.symbol)
    if not lab.is_nt(tree.symbol):
        return False
    if tuple(c.symbol for c in tree.children) not in lab.rules[tree.symbol]:
        return False
    return all(tree_is_valid(c, lab) for c in tree.children)


# =========================================================================== ambiguity
UNAMBIGUOUS = "UNAMBIGUOUS"
AMBIGUOUS = "AMBIGUOUS"
POSSIBLY = "POSSIBLY AMBIGUOUS"


@dataclass
class AmbiguityResult:
    verdict: str                     # UNAMBIGUOUS | AMBIGUOUS | POSSIBLY AMBIGUOUS
    headline: str
    explanation: list[str]
    sentence: list[str] | None = None
    trees: list[LabTree] = field(default_factory=list)
    searched_length: int = 0         # every sentence up to this length was checked
    search_complete: bool = False
    seconds: float = 0.0


@dataclass
class _SearchOutcome:
    sentence: list[str] | None
    derivations: list[list[tuple[str, Alt]]]
    searched_length: int
    stopped: str                    # '' | 'time' | 'size' | 'depth'


def _search_ambiguous(lab: LabGrammar, max_length: int, time_limit: float,
                      max_sentences: int = 300_000) -> _SearchOutcome:
    """Enumerate leftmost derivations of sentences of length 0, 1, ..., max_length (shortest
    first). Two different leftmost derivations of one sentence = two parse trees."""
    minlen = min_lengths(lab)
    if minlen.get(lab.start, float("inf")) == float("inf"):
        return _SearchOutcome(None, [], max_length, "")
    prods = {a: list(alts) for a, alts in lab.rules.items()}
    deadline = time.monotonic() + time_limit
    nodes = 0
    searched = -1
    for length in range(max_length + 1):
        max_steps = (length + 2) * (len(prods) + 2) * 2
        seen: dict[tuple[str, ...], list[tuple[str, Alt]]] = {}
        depth_cut = False
        # stack of (terminals so far, remaining symbols leftmost first, derivation)
        stack: list[tuple[tuple[str, ...], tuple[str, ...], tuple]] = [((), (lab.start,), ())]
        while stack:
            nodes += 1
            if nodes % 2000 == 0 and time.monotonic() > deadline:
                return _SearchOutcome(None, [], searched, "time")
            done, rest, deriv = stack.pop()
            while rest and rest[0] not in prods:
                done += (rest[0],)
                rest = rest[1:]
            if len(done) + sum(minlen.get(s, 1) for s in rest) > length:
                continue
            if not rest:
                if len(done) != length:
                    continue
                derivation = list(deriv)
                if done in seen:
                    return _SearchOutcome(list(done), [seen[done], derivation], searched, "")
                seen[done] = derivation
                if len(seen) > max_sentences:
                    return _SearchOutcome(None, [], searched, "size")
                continue
            if len(deriv) >= max_steps:
                depth_cut = True
                continue
            a = rest[0]
            for alt in reversed(prods[a]):
                stack.append((done, alt + rest[1:], deriv + ((a, alt),)))
        if depth_cut:
            return _SearchOutcome(None, [], searched, "depth")
        searched = length
    return _SearchOutcome(None, [], searched, "")


def check_ambiguity(lab: LabGrammar, ll1_conflicts: int, clr1_conflicts: int,
                    max_length: int = DEFAULT_MAX_LENGTH,
                    time_limit: float = DEFAULT_TIME_LIMIT) -> AmbiguityResult:
    if ll1_conflicts == 0 or clr1_conflicts == 0:
        which = "LL(1)" if ll1_conflicts == 0 else "CLR(1)"
        return AmbiguityResult(
            UNAMBIGUOUS, "UNAMBIGUOUS (proven: every LL(1)/LR(1) grammar is unambiguous)",
            [f"The {which} table of this grammar has no conflicts. A conflict-free {which} parser "
             "chooses exactly one move at every step, so every sentence has exactly one parse tree."])
    t0 = time.monotonic()
    out = _search_ambiguous(lab, max_length, time_limit)
    secs = time.monotonic() - t0
    if out.sentence is not None:
        trees = [tree_from_leftmost(lab, d) for d in out.derivations]
        ok = (len(trees) == 2 and trees[0].shape() != trees[1].shape()
              and all(tree_is_valid(t, lab) and t.leaves() == out.sentence for t in trees))
        if ok:
            shown = " ".join(out.sentence) if out.sentence else EPSILON
            return AmbiguityResult(
                AMBIGUOUS, "AMBIGUOUS",
                [f"The sentence '{shown}' ({len(out.sentence)} terminals) has two different parse trees "
                 "(two different leftmost derivations). Both trees were checked against the grammar."],
                out.sentence, trees, len(out.sentence), False, secs)
    n = out.searched_length
    why = {"time": f"the search stopped at its {time_limit:g} s time limit",
           "size": "the search stopped because too many sentences were generated",
           "depth": "the search stopped because derivations grew too long (the grammar has cycles)",
           "": "the search finished"}[out.stopped]
    headline = (f"Possibly ambiguous: conflicts exist but no ambiguous sentence found up to length {max(n, 0)}")
    return AmbiguityResult(
        POSSIBLY, headline,
        [f"The LL(1) table has {ll1_conflicts} conflict(s) and the CLR(1) table has {clr1_conflicts}, "
         "so neither proof applies.",
         f"Every sentence of up to {max(n, 0)} terminals has exactly one parse tree ({why}).",
         "Ambiguity of context-free grammars is undecidable in general, so a bounded search cannot "
         "prove that the grammar is unambiguous. Conflicts can also come from needing more than one "
         "token of lookahead."],
        searched_length=max(n, 0), search_complete=out.stopped == "", seconds=secs)


# =========================================================================== parser methods
@dataclass
class MethodCheck:
    method: str
    conflicts: list[str]
    states: int | None = None

    @property
    def ok(self) -> bool:
        return not self.conflicts


def method_checks(ll1: LL1Table, lr: dict[str, LRTable]) -> list[MethodCheck]:
    out = [MethodCheck("LL(1)", [str(c) for c in ll1.conflicts])]
    for m in LR_METHODS:
        out.append(MethodCheck(m, [str(c) for c in lr[m].conflicts], len(lr[m].states)))
    return out


def build_tables(g: Grammar) -> tuple[LL1Table, dict[str, LRTable]]:
    b = LRBuilder(g)
    return build_ll1_table(g), {"LR(0)": b.lr0(), "SLR(1)": b.slr1(), "LALR(1)": b.lalr1(), "CLR(1)": b.clr1()}


# =========================================================================== make LL(1)
@dataclass
class TransformedResult:
    grammar: LabGrammar
    first: dict[str, list[str]]
    follow: dict[str, list[str]]
    ll1_conflicts: list[str]
    left_recursion_left: list[LeftRecursionCycle]

    @property
    def is_ll1(self) -> bool:
        return not self.ll1_conflicts


def make_ll1(lab: LabGrammar) -> tuple[LeftRecursionResult, FactoringResult, TransformedResult]:
    """remove left recursion -> left factor -> recompute FIRST/FOLLOW -> LL(1) table."""
    lr = eliminate_left_recursion(lab)
    fac = factor_for_ll1(lr.grammar)
    g = fac.grammar.to_grammar()
    order = {t: i for i, t in enumerate(g.terminals + ["$", EPSILON])}
    srt = lambda s: sorted(s, key=lambda t: order.get(t, len(order)))   # noqa: E731
    table = build_ll1_table(g)
    res = TransformedResult(
        fac.grammar,
        {n: srt(g.first[n]) for n in g.nonterminals},
        {n: srt(g.follow[n]) for n in g.nonterminals},
        [str(c) for c in table.conflicts],
        find_left_recursion(fac.grammar))
    return lr, fac, res


# =========================================================================== full report
OK, PROBLEM, POSSIBLE = "ok", "problem", "possible"


@dataclass
class Check:
    name: str
    status: str          # ok | problem | possible
    reason: str


@dataclass
class LabReport:
    name: str
    grammar: LabGrammar
    left_recursion: LeftRecursionResult
    nondeterminism: NonDeterminism
    factoring: FactoringResult
    methods: list[MethodCheck]
    ambiguity: AmbiguityResult
    transformed: TransformedResult
    notes: list[str] = field(default_factory=list)

    def method(self, name: str) -> MethodCheck:
        return next(m for m in self.methods if m.method == name)

    @property
    def checks(self) -> list[Check]:
        lr = self.left_recursion
        if lr.found:
            shown = "; ".join(" => ".join(c.path + [c.path[0]]) + f" ({c.kind})" for c in lr.cycles[:3])
            more = f"; and {len(lr.cycles) - 3} more" if len(lr.cycles) > 3 else ""
            left = Check("Left recursion", PROBLEM, f"{len(lr.cycles)} cycle(s): {shown}{more}")
        else:
            left = Check("Left recursion", OK, "No non-terminal can derive itself as its leftmost symbol.")
        nd = self.nondeterminism
        if nd.found:
            parts = []
            if nd.prefixes:
                parts.append(f"{len(nd.prefixes)} common prefix(es)")
            if nd.clashes:
                parts.append(f"{len(nd.clashes)} FIRST/FIRST clash(es)")
            first = nd.prefixes[0] if nd.prefixes else nd.clashes[0]
            nondet = Check("Non-determinism", PROBLEM, " and ".join(parts) + f", e.g. {first}")
        else:
            nondet = Check("Non-determinism", OK, "The alternatives of every non-terminal start differently.")
        amb = self.ambiguity
        status = {UNAMBIGUOUS: OK, AMBIGUOUS: PROBLEM, POSSIBLY: POSSIBLE}[amb.verdict]
        reason = amb.headline if amb.verdict != AMBIGUOUS else \
            f"AMBIGUOUS: '{' '.join(amb.sentence or [EPSILON])}' has two parse trees."
        out = [left, nondet, Check("Ambiguity", status, reason)]
        for m in self.methods:
            states = f"{m.states} states, " if m.states is not None else ""
            if m.ok:
                out.append(Check(m.method, OK, f"{states}no conflicts: the grammar is {m.method}."))
            else:
                out.append(Check(m.method, PROBLEM, f"{states}{len(m.conflicts)} conflict(s), e.g. {m.conflicts[0]}"))
        return out


def analyze(lab: LabGrammar, name: str = "", max_length: int = DEFAULT_MAX_LENGTH,
            time_limit: float = DEFAULT_TIME_LIMIT,
            tables: tuple[LL1Table, dict[str, LRTable]] | None = None) -> LabReport:
    """All checks on a lab grammar. `tables` lets the caller pass already-built tables
    (the workbench passes its cached ones for the frozen grammar)."""
    g = lab.to_grammar()
    ll1, lr = tables if tables is not None else build_tables(g)
    methods = method_checks(ll1, lr)
    nondet = NonDeterminism(common_prefixes(lab), first_clashes(lab, g))
    clr = next(m for m in methods if m.method == "CLR(1)")
    amb = check_ambiguity(lab, len(ll1.conflicts), len(clr.conflicts), max_length, time_limit)
    left, fac, transformed = make_ll1(lab)
    notes = []
    unreachable = [n for n in lab.rules if n not in reachable_set(lab)]
    if unreachable:
        notes.append("Unreachable from the start symbol: " + ", ".join(unreachable))
    mins = min_lengths(lab)
    unproductive = [n for n in lab.rules if mins[n] == float("inf")]
    if unproductive:
        notes.append("Derive no sentence (unproductive): " + ", ".join(unproductive))
    return LabReport(name, lab, left, nondet, fac, methods, amb, transformed, notes)


# =========================================================================== text report
def format_report(r: LabReport, max_list: int = 12) -> str:
    out: list[str] = []

    def hr(title: str) -> None:
        out.append(f"\n=== {title} " + "=" * max(0, 70 - len(title)))

    def listing(items, empty: str) -> None:
        items = list(items)
        if not items:
            out.append(f"  {empty}")
        for x in items[:max_list]:
            out.append(f"  {x}")
        if len(items) > max_list:
            out.append(f"  ... and {len(items) - max_list} more")

    g = r.grammar
    out.append(f"Grammar Lab: {r.name or 'grammar'}  |  start {g.start}  |  "
               f"{len(g.rules)} non-terminals, {len(g.terminals)} terminals, {g.production_count()} productions")
    for n in r.notes:
        out.append(f"  note: {n}")
    hr("SUMMARY")
    mark = {OK: "OK      ", PROBLEM: "PROBLEM ", POSSIBLE: "POSSIBLY"}
    for c in r.checks:
        out.append(f"  [{mark[c.status]}] {c.name:<16} {c.reason}")

    hr("LEFT RECURSION")
    lr = r.left_recursion
    listing((f"{c}\n      " + "\n      ".join(c.productions) for c in lr.cycles), "none")
    if lr.found:
        out.append("  Elimination steps:")
        for i, s in enumerate(lr.steps, 1):
            out.append(f"    {i}. {s}")
        for n in lr.notes:
            out.append(f"  note: {n}")

    hr("NON-DETERMINISM")
    out.append("  Common prefixes:")
    listing((f"  {p}" for p in r.nondeterminism.prefixes), "  none")
    out.append("  FIRST/FIRST clashes without a visible common prefix:")
    listing((f"  {c}" for c in r.nondeterminism.clashes), "  none")

    hr("LEFT FACTORING (after left-recursion removal)")
    for i, s in enumerate(r.factoring.steps[:max_list], 1):
        out.append(f"  {i}. {s}")
    if len(r.factoring.steps) > max_list:
        out.append(f"  ... and {len(r.factoring.steps) - max_list} more steps")
    for n in r.factoring.notes:
        out.append(f"  note: {n}")

    hr("AMBIGUITY")
    a = r.ambiguity
    out.append(f"  {a.headline}")
    for line in a.explanation:
        out.append(f"  {line}")
    if a.verdict == AMBIGUOUS:
        for k, t in enumerate(a.trees, 1):
            out.append(f"\n  Parse tree {k}:")
            out.extend("    " + line for line in t.render().splitlines())

    hr("PARSER METHODS (original grammar)")
    for m in r.methods:
        states = f"{m.states:>4} states" if m.states is not None else " " * 11
        out.append(f"  {m.method:<8}{states}  {'OK, no conflicts' if m.ok else f'{len(m.conflicts)} conflict(s)'}")
        for c in m.conflicts[:3]:
            out.append(f"            {c}")
        if len(m.conflicts) > 3:
            out.append(f"            ... and {len(m.conflicts) - 3} more")

    hr("TRANSFORMED GRAMMAR (left recursion removed, left factored)")
    t = r.transformed
    if t.grammar.same_as(r.grammar):
        out.append("  (unchanged: no transformation was needed)")
    else:
        out.extend("  " + line for line in t.grammar.to_text().splitlines())
    out.append(f"\n  LL(1) table of the transformed grammar: "
               + ("0 conflicts, the grammar is LL(1)." if t.is_ll1 else f"{len(t.ll1_conflicts)} conflict(s) remain:"))
    if t.ll1_conflicts:
        listing(t.ll1_conflicts, "")
    if t.left_recursion_left:
        out.append("  Left recursion that remains: " + "; ".join(str(c) for c in t.left_recursion_left))
    return "\n".join(out).rstrip() + "\n"


def compare_reports(original: LabReport, current: LabReport) -> list[str]:
    """Short 'Original spec -> v2.1' comparison."""
    lines = []
    o, c = original, current
    lines.append(f"Left recursion: original {len(o.left_recursion.cycles)} cycle(s), "
                 f"v2.1 {len(c.left_recursion.cycles)}.")
    lines.append(f"Common prefixes: original {len(o.nondeterminism.prefixes)}, v2.1 {len(c.nondeterminism.prefixes)}.")
    lines.append(f"FIRST/FIRST clashes: original {len(o.nondeterminism.clashes)}, v2.1 {len(c.nondeterminism.clashes)}.")
    for clash in o.nondeterminism.clashes[:4]:
        lines.append(f"    original: {clash}")
    lines.append(f"LL(1) conflicts: original {len(o.method('LL(1)').conflicts)}, v2.1 {len(c.method('LL(1)').conflicts)}.")
    lines.append(f"Ambiguity: original {o.ambiguity.verdict}, v2.1 {c.ambiguity.verdict}.")
    if not c.left_recursion.found and not c.nondeterminism.found:
        lines.append("v2.1 has no left recursion and no non-determinism: alternatives that began with the "
                     "same token in the original are left-factored into one production plus a tail.")
    else:
        lines.append("v2.1 still has left recursion or non-determinism: see its report.")
    return lines
