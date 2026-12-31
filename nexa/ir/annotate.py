"""Annotated parse tree: evaluates the SDD of nexa/ir/sdd.py over a parse tree.

The order is the textbook's for an L-attributed SDD (section 5.2.4 / 5.5): depth first, left to right.
Before a child is visited its inherited attributes are computed; after the last child the node's
synthesized attributes are computed. Terminals get their attributes from the lexer (lexeme) and, for
an identifier, from the symbol table built by the semantic analysis (ID.entry = top.get(id.lexeme)).

Every attribute evaluation is recorded as a Step, in order:
    #17  ArithTail.inh = t1   (rule: ArithTail -> ADD Term ArithTail1: ArithTail1.inh = new Temp() ...)

The evaluator also checks that each rule only reads what an L-attributed SDD may read: the parent's
inherited attributes and the attributes of the children to the left (for an inherited attribute), or
anything of the production (for a synthesized one). A rule that breaks this raises SDDError.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..parse_tree import ParseNode
from ..semantic.symbols import ARRAY, PARAMETER, VARIABLE
from .sdd import SDD, BoolNode, Entry, Operand, Rule
from .tac import Addr, Instr, Label, Name, TacProgram, Temp, const_of, finish


class SDDError(Exception):
    pass


@dataclass(eq=False)
class ANode:
    """A parse-tree node with its attribute values."""
    symbol: str
    token: object = None                       # terminals
    children: list["ANode"] = field(default_factory=list)
    is_epsilon: bool = False
    entry: Entry | None = None                 # the SDD entry of the production used here
    attrs: dict[str, object] = field(default_factory=dict)
    inherited: set[str] = field(default_factory=set)
    rule_of: dict[str, tuple[Entry, Rule]] = field(default_factory=dict)   # attribute -> the rule that set it
    line: int = 0
    uid: int = 0

    @property
    def is_terminal(self) -> bool:
        return self.token is not None

    @property
    def label(self) -> str:
        if self.is_epsilon:
            return "ε"
        if self.token is not None:
            return f"{self.symbol}  '{self.token.lexeme}'"
        return self.symbol

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def shown_attrs(self) -> list[tuple[str, str]]:
        """(name, value) for display, without empty values (none, '' code)."""
        out = []
        for k, v in self.attrs.items():
            if v is None or (isinstance(v, list) and not v and k in ("code", "funcs")):
                continue
            out.append((k, fmt(v)))
        return out

    def attr_text(self) -> str:
        return ", ".join(f"{k}={v}" for k, v in self.shown_attrs())

    @property
    def has_semantic_attrs(self) -> bool:
        """False for ε, keywords and punctuation (only a lexeme) and nodes whose attributes are all empty."""
        if self.is_epsilon:
            return False
        if self.is_terminal:
            return self.symbol in VALUE_TERMINALS
        return bool(self.shown_attrs())

    def shown_children(self, hide_epsilon: bool = False, only_with_attrs: bool = False) -> list["ANode"]:
        """The children a filtered view shows; a hidden node's own children move up in its place."""
        out: list[ANode] = []
        for c in self.children:
            if hide_epsilon and c.is_epsilon:
                continue
            if only_with_attrs and not c.has_semantic_attrs:
                out.extend(c.shown_children(hide_epsilon, only_with_attrs))
            else:
                out.append(c)
        return out

    def details(self) -> list[tuple[str, str, str, str]]:
        """(attribute, value, kind, rule) for every attribute: kind S / I / local / lexer / table."""
        out = []
        for k, v in self.attrs.items():
            if k in self.rule_of:
                entry, rule = self.rule_of[k]
                out.append((k, fmt(v), rule.kind, f"{entry.head}:  {rule.text}"))
            elif k == "entry":
                out.append((k, fmt(v), "table", "symbol table: top.get(id.lexeme)"))
            else:
                out.append((k, fmt(v), "lexer", "from the lexer"))
        return out


VALUE_TERMINALS = {"ID", "INT_LIT", "DEC_LIT", "STR_LIT", "CHAR_LIT", "TRUE", "FALSE"}


def fmt(v) -> str:
    """An attribute value as text: t3, L2, marks, 85, (a > 0) ALL (b > 0), 4 instr ..."""
    if v is None:
        return "none"
    if isinstance(v, (Addr, Label, Operand, BoolNode)):
        return str(v)
    if isinstance(v, list):
        if all(isinstance(x, Instr) for x in v):
            return f"{len(v)} instr" if v else "''"
        return "[" + ", ".join(fmt(x) for x in v) + "]"
    if hasattr(v, "kind") and hasattr(v, "scope"):        # a symbol table entry
        return v.name
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return str(v)


@dataclass
class Step:
    n: int
    node: ANode
    attr: str
    value: object
    entry: Entry | None
    rule: Rule | None
    note: str = ""          # for terminals: "from the lexer" / "symbol table"

    @property
    def value_text(self) -> str:
        return fmt(self.value)

    @property
    def rule_text(self) -> str:
        if self.rule is None:
            return self.note
        return f"{self.entry.head}: {self.rule.text}"

    def text(self) -> str:
        return f"#{self.n:<4} {self.node.symbol}.{self.attr} = {self.value_text}   (rule: {self.rule_text})"


class Context:
    """newtemp / newlabel and the symbol table, shared by every rule of one evaluation."""

    def __init__(self, table):
        self.temps = 0
        self.labels: list[Label] = []
        self.function = None                    # the function being translated (FunctionDecl's local f)
        self.steps: list[Step] = []
        self.entry_at: dict[tuple[int, int], object] = {}
        names: dict[str, list] = {}
        for s in table.symbols():
            self.entry_at[(s.line, s.col)] = s
            for u in s.uses:
                self.entry_at[(u.line, u.col)] = s
            if s.kind in (VARIABLE, PARAMETER, ARRAY):
                names.setdefault(s.name, []).append(s)
        # a name declared twice (shadowing) gets #2, #3 ... in the code so the TAC stays unambiguous
        self.text_of = {id(s): (s.name if i == 0 else f"{s.name}#{i + 1}")
                        for same in names.values() for i, s in enumerate(same)}
        self._names: dict[int, Name] = {}

    def newtemp(self, type_: str) -> Temp:
        self.temps += 1
        return Temp(self.temps, type_)

    def newlabel(self) -> Label:
        lab = Label()
        self.labels.append(lab)
        return lab

    def name(self, sym) -> Name:
        if id(sym) not in self._names:
            self._names[id(sym)] = Name(sym, self.text_of.get(id(sym), sym.name))
        return self._names[id(sym)]


class P:
    """One use of a production at one node: what a rule sees (p("Term.addr"), p.newtemp(), ...)."""

    def __init__(self, ctx: Context, node: ANode, entry: Entry):
        self.ctx, self.node, self.entry = ctx, node, entry
        kids = [] if node.children and node.children[0].is_epsilon else node.children
        self.kids = kids
        self.order = {entry.lhs: -1}
        self.by_name = {entry.lhs: node}
        for i, (name, child) in enumerate(zip(entry.names, kids)):
            self.by_name[name] = child
            self.order[name] = i
        self.pos = 0                 # the child about to be visited (len(kids): all visited)
        self.rule: Rule | None = None
        self.cache: dict[str, object] = {}
        self.line = node.line

    # ---------------------------------------------------------------- reading attributes
    def _check(self, owner: str, attr: str) -> None:
        r = self.rule
        if r is None or r.kind == "S" and r.at is None:
            return                                   # a synthesized rule may read the whole production
        k = self.pos
        if owner == self.entry.lhs:
            if attr not in self.node.inherited and attr not in self.node.attrs:
                raise SDDError(f"{self.entry.head}: rule for {r.target} reads {owner}.{attr} before it exists")
            if attr not in self.node.inherited and r.kind == "I":
                raise SDDError(f"{self.entry.head}: inherited rule {r.target} reads the synthesized "
                               f"{owner}.{attr} (not L-attributed)")
            return
        j = self.order[owner]
        if j > k or (j == k and attr not in self.by_name[owner].inherited):
            raise SDDError(f"{self.entry.head}: rule for {r.target} reads {owner}.{attr} of a symbol to its right "
                           f"(not L-attributed)")

    def __call__(self, ref: str):
        owner, attr = ref.split(".", 1)
        if owner not in self.by_name:
            raise SDDError(f"{self.entry.head}: no symbol {owner}")
        self._check(owner, attr)
        node = self.by_name[owner]
        if attr not in node.attrs:
            raise SDDError(f"{self.entry.head}: {ref} is read before it is computed")
        return node.attrs[attr]

    def opt(self, ref: str):
        """An inherited attribute that may not be set (Expr.true outside a condition, break outside a loop)."""
        owner, attr = ref.split(".", 1)
        node = self.by_name[owner]
        if attr not in node.attrs:
            return None
        return self(ref)

    def local(self, name: str):
        return self.node.attrs[name]

    def memo(self, key: str, fn):
        """One computation shared by several rules (e.g. a temp and the code that fills it)."""
        if key not in self.cache:
            self.cache[key] = fn(self)
        return self.cache[key]

    # ---------------------------------------------------------------- generating
    def newtemp(self, type_: str) -> Temp:
        return self.ctx.newtemp(type_)

    def newlabel(self) -> Label:
        return self.ctx.newlabel()

    def gen(self, op: str, **kw) -> Instr:
        return Instr(op, line=self.line, **kw)

    def name(self, sym) -> Name:
        return self.ctx.name(sym)

    def const(self, terminal: str):
        tok = self.by_name[terminal].token
        return const_of(tok.type, tok.lexeme)


# ---------------------------------------------------------------------- building and evaluating
def _mirror(pn: ParseNode, counter: list[int]) -> ANode:
    counter[0] += 1
    n = ANode(pn.symbol, pn.token, [], pn.is_epsilon, uid=counter[0])
    n.children = [_mirror(c, counter) for c in pn.children]
    if pn.token is not None:
        n.line = pn.token.line
    else:
        lines = [c.line for c in n.children if c.line]
        n.line = lines[0] if lines else 0
    return n


def _fill_lines(n: ANode, parent_line: int) -> None:
    if not n.line:
        n.line = parent_line
    for c in n.children:
        _fill_lines(c, n.line)


def _production(n: ANode) -> tuple[str, tuple[str, ...]]:
    rhs = () if (n.children and n.children[0].is_epsilon) else tuple(c.symbol for c in n.children)
    return n.symbol, rhs


@dataclass
class Annotation:
    root: ANode
    steps: list[Step]
    tac: TacProgram
    context: Context

    def order_text(self) -> str:
        return "\n".join(s.text() for s in self.steps)

    def tree_text(self, hide_epsilon: bool = False, only_with_attrs: bool = False) -> str:
        lines: list[str] = []

        def walk(n: ANode, prefix: str, last: bool, root: bool) -> None:
            text = n.attr_text()
            label = n.label + (f"   [{text}]" if text else "")
            lines.append(label if root else prefix + ("└── " if last else "├── ") + label)
            kids = n.shown_children(hide_epsilon, only_with_attrs)
            child_prefix = "" if root else prefix + ("    " if last else "│   ")
            for i, c in enumerate(kids):
                walk(c, child_prefix, i == len(kids) - 1, False)

        walk(self.root, "", True, True)
        return "\n".join(lines)


def annotate(tree: ParseNode, table) -> Annotation:
    """Evaluate the SDD over the parse tree of an accepted, error-free program."""
    ctx = Context(table)
    root = _mirror(tree, [0])
    _fill_lines(root, 1)

    def record(node: ANode, attr: str, value, entry: Entry | None, rule: Rule | None, note: str = "") -> None:
        node.attrs[attr] = value
        if rule is not None:
            node.rule_of[attr] = (entry, rule)
        ctx.steps.append(Step(len(ctx.steps) + 1, node, attr, value, entry, rule, note))

    def run(p: P, rule: Rule) -> None:
        p.rule = rule
        value = rule.fn(p)
        p.rule = None
        target = p.node if rule.kind == "local" else p.by_name[rule.owner]
        if rule.kind == "I":
            target.inherited.add(rule.attr)
        record(target, rule.attr, value, p.entry, rule)

    def visit(node: ANode) -> None:
        if node.is_epsilon:
            return
        if node.is_terminal:
            record(node, "lexeme", node.token.lexeme, None, None, "from the lexer")
            if node.symbol == "ID":
                sym = ctx.entry_at.get((node.token.line, node.token.column))
                record(node, "entry", sym, None, None, "symbol table: top.get(id.lexeme)")
            return
        prod = _production(node)
        entry = SDD.get(prod)
        if entry is None:
            raise SDDError(f"no SDD entry for {prod[0]} -> {' '.join(prod[1]) or 'ε'}")
        node.entry = entry
        p = P(ctx, node, entry)
        for k, (name, child) in enumerate(zip(entry.names, p.kids)):
            p.pos = k
            for r in entry.rules:
                if (r.kind == "I" and r.owner == name) or (r.kind in ("S", "local") and r.at == name):
                    run(p, r)
            visit(child)
        p.pos = len(p.kids)
        for r in entry.rules:
            if r.kind == "S" and r.at is None:
                run(p, r)

    visit(root)
    code = finish(root.attrs.get("code", []), ctx.temps)
    for lab in ctx.labels:                  # a label no jump uses is not in the code
        if not lab.n:
            lab.n = -1
    return Annotation(root, ctx.steps, code, ctx)
