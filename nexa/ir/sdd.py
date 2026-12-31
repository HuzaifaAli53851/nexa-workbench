"""Syntax-Directed Definition for Nexa grammar v2.1 (Aho, Lam, Sethi, Ullman, chapters 5 and 6).

Every one of the 112 productions has an entry: its semantic rules as text (shown to the user) and the
Python code that applies them. The evaluator is nexa/ir/annotate.py; it walks the parse tree depth
first, left to right, computing a child's inherited attributes before visiting it and the parent's
synthesized attributes after its last child. It checks that every rule only reads what an
L-attributed definition may read, so the SDD is L-attributed by construction (section 5.2.4).

Attributes (textbook names)
  synthesized  .type   the expression's type            (section 6.5)
               .addr   where its value is (a name, constant or temp; "place")   (section 6.4)
               .code   its three-address code           (section 6.4, Fig. 6.19)
               .val    its constant value when known    (section 5.1, Fig. 5.1)
               .node   a boolean expression not yet turned into code: a syntax-tree node (section 5.3.1)
               .syn    the result of a ...Tail chain (Fig. 5.13: T'.syn)
               .op .name .n .list .entry .width   small helpers (relational operator, a command's name,
                                                  an argument count, an argument list, a symbol table entry,
                                                  a storage width as in Fig. 6.15)
               .funcs  the code of the functions, kept apart from the main program
  inherited    .inh    for a ...Tail: the left operand passed down (Fig. 5.13: T'.inh). This is how the
                       left-factored grammar keeps left associativity: a SUBTRACT b SUBTRACT c computes
                       t1 = a - b first and passes t1 down. For ElsePart: the label where it starts; for
                       VarInit, IdStmtTail, IdSuffix, IndexOpt: the symbol table entry of the name before it
               .true .false   the jump targets of a condition B (section 6.6, Fig. 6.36 / 6.37)
               .next   the label after a statement (S.next)
               .break .continue   where EXIT and SKIP jump inside a REPEAT or COUNT loop
  local        begin, cont, f   rule-local values, as `begin` in the textbook's while rule (Fig. 6.36)

Boolean expressions. Nexa has one Expr for numbers and conditions, and its grammar is left factored,
so a rule cannot see whether an ANY / ALL follows an operand when it would have to choose that
operand's B.true / B.false. The ...Tail rules therefore build the boolean's syntax-tree node
(AndTail1.inh = And(AndTail.inh, RelExpr), exactly like Fig. 5.13 builds T'.inh), and the rule where
the expression is used turns the node into code:
  * as a condition (CHECK, RECHECK, REPEAT, COUNT): jumping code jump(B, B.true, B.false) with the
    rules of Fig. 6.37 (short-circuit ALL / ANY / NOT);
  * as a value (FLAG f := x GT 1, SHOW, arguments ...): rvalue(B) of section 6.6.6:
    jump(B, L1, L2); L1: t = TRUE; goto L3; L2: t = FALSE; L3: .
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..grammar.grammar import EPSILON, Production, nexa_grammar
from ..semantic import types as T
from ..semantic.analyzer import ACADEMIC_SIGNATURES
from .tac import (BIN_SYMBOL, REL_SYMBOL, Addr, Const, Instr, Label, Name, apply_binary, apply_relop,
                  const_of, flag_const)


# ====================================================================== boolean syntax-tree nodes
class BoolNode:
    """A boolean expression whose jumping code has not been generated yet."""


@dataclass(eq=False)
class Rel(BoolNode):
    """E1 relop E2. `code` computes both operands; it runs before the test."""
    oper: str
    a1: Addr
    a2: Addr
    code: list[Instr] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.a1} {self.oper} {self.a2}"


@dataclass(eq=False)
class Val(BoolNode):
    """A FLAG value used as a condition: a variable, TRUE / FALSE, a call ..."""
    addr: Addr
    code: list[Instr] = field(default_factory=list)

    def __str__(self) -> str:
        return str(self.addr)


@dataclass(eq=False)
class And(BoolNode):
    b1: BoolNode
    b2: BoolNode

    def __str__(self) -> str:
        return f"({self.b1}) ALL ({self.b2})"


@dataclass(eq=False)
class Or(BoolNode):
    b1: BoolNode
    b2: BoolNode

    def __str__(self) -> str:
        return f"({self.b1}) ANY ({self.b2})"


@dataclass(eq=False)
class Not(BoolNode):
    b1: BoolNode

    def __str__(self) -> str:
        return f"NOT ({self.b1})"


@dataclass(eq=False)
class Operand:
    """What an expression synthesizes, bundled: the value of a ...Tail's .inh / .syn."""
    type: str
    addr: Addr | None = None
    code: list[Instr] = field(default_factory=list)
    node: BoolNode | None = None
    val: object = None

    def __str__(self) -> str:
        return str(self.node) if self.node is not None else str(self.addr)


# ====================================================================== the SDD's structure
@dataclass
class Rule:
    target: str          # "ArithTail1.inh" (an attribute) or "begin" (a rule-local value)
    text: str            # the rule as shown to the user
    fn: Callable         # fn(p) -> the value
    at: str | None = None    # the right-side symbol it runs before (None: its own child / the end)
    kind: str = ""       # S (synthesized), I (inherited) or local; filled in by Entry

    @property
    def owner(self) -> str:
        return self.target.split(".", 1)[0] if "." in self.target else ""

    @property
    def attr(self) -> str:
        return self.target.split(".", 1)[1] if "." in self.target else self.target


@dataclass
class Entry:
    production: Production
    index: int                  # as `python -m nexa grammar` numbers the productions (from 0)
    names: list[str]            # textbook names of the right-side symbols: Expr1, Expr2, ArithTail1 ...
    rules: list[Rule]

    @property
    def lhs(self) -> str:
        return self.production.lhs

    @property
    def head(self) -> str:
        return f"{self.lhs} -> {' '.join(self.names) if self.names else EPSILON}"

    @property
    def kinds(self) -> dict[str, str]:
        """attribute -> S / I / local, e.g. {'ArithTail1.inh': 'I', 'ArithTail.syn': 'S'}"""
        return {r.target: r.kind for r in self.rules}

    @property
    def kinds_text(self) -> str:
        """'S: ArithTail.syn; I: ArithTail1.inh'; several attributes of one symbol as Term.{addr, code}."""
        parts = []
        for kind, name in (("S", "S"), ("I", "I"), ("local", "local")):
            owners: dict[str, list[str]] = {}
            for r in self.rules:
                if r.kind == kind:
                    owners.setdefault(r.owner, []).append(r.attr)
            if not owners:
                continue
            names = []
            for owner, attrs in owners.items():
                attrs = sorted(set(attrs))
                if not owner:
                    names += attrs
                elif len(attrs) == 1:
                    names.append(f"{owner}.{attrs[0]}")
                else:
                    names.append(f"{owner}.{{{', '.join(attrs)}}}")
            parts.append(f"{name}: " + ", ".join(names))
        return "; ".join(parts) or "-"

    @property
    def rules_text(self) -> str:
        """The rules, one per line. Rules that differ only in the attribute they copy
        (Term.type = TermTail.syn.type, Term.val = TermTail.syn.val, ...) are shown as one line:
        Term.a = TermTail.syn.a   (a = type, val, node, addr, code)."""
        lines: list[str] = []
        k = 0
        rules = self.rules
        while k < len(rules):
            r = rules[k]
            pattern = _pattern(r)
            group = [r]
            while k + len(group) < len(rules) and pattern is not None and _pattern(rules[k + len(group)]) == pattern:
                group.append(rules[k + len(group)])
            if len(group) > 2:
                lines.append(f"{pattern}   (a = {', '.join(g.attr for g in group)})")
            else:
                lines += [g.text for g in group]
            k += len(group)
        return "\n".join(lines) or "(no rules)"


def _pattern(r: Rule) -> str | None:
    """'Term.a = TermTail.syn.a' for the rule 'Term.type = TermTail.syn.type' (None: not a copy rule)."""
    a = r.attr
    if r.kind != "S" or r.text.count(f".{a}") < 2:
        return None
    return r.text.replace(f".{a}", ".a")


def textbook_names(p: Production) -> list[str]:
    """E -> E1 + T: a right-side symbol that repeats the left side, or appears twice, gets a subscript."""
    counts: dict[str, int] = {}
    for s in p.rhs:
        counts[s] = counts.get(s, 0) + 1
    seen: dict[str, int] = {}
    out = []
    for s in p.rhs:
        if counts[s] > 1 or s == p.lhs:
            seen[s] = seen.get(s, 0) + 1
            out.append(f"{s}{seen[s]}")
        else:
            out.append(s)
    return out


def S(target: str, text: str, fn: Callable, at: str | None = None) -> Rule:
    return Rule(target, text, fn, at)


def I(target: str, text: str, fn: Callable) -> Rule:
    return Rule(target, text, fn)


def L(name: str, text: str, fn: Callable, at: str) -> Rule:
    return Rule(name, text, fn, at)


_SPECS: list[tuple[str, list[Rule]]] = []


def sdd(production: str, *rules: Rule) -> None:
    _SPECS.append((production, list(rules)))


# ====================================================================== code-generation helpers
def operand(p, name: str) -> Operand:
    """X's synthesized expression attributes as one value."""
    return Operand(p(f"{name}.type"), p(f"{name}.addr"), p(f"{name}.code"), p(f"{name}.node"), p(f"{name}.val"))


def as_bool(o: Operand) -> BoolNode:
    return o.node if o.node is not None else Val(o.addr, list(o.code))


def label(lab: Label, p) -> list[Instr]:
    return [Instr("label", label=lab, line=p.line)]


def jump(b: BoolNode, t: Label, f: Label, p) -> list[Instr]:
    """Jumping code for B with B.true = t, B.false = f (Fig. 6.37)."""
    if isinstance(b, Rel):            # B -> E1 rel E2
        return b.code + [Instr("if", arg1=b.a1, arg2=b.a2, oper=b.oper, label=t, line=p.line),
                         Instr("goto", label=f, line=p.line)]
    if isinstance(b, Val):            # B -> true / false / a FLAG value
        if isinstance(b.addr, Const):
            return b.code + [Instr("goto", label=t if b.addr.value else f, line=p.line)]
        return b.code + [Instr("iftrue", arg1=b.addr, label=t, line=p.line), Instr("goto", label=f, line=p.line)]
    if isinstance(b, Or):             # B -> B1 || B2: B1.true = B.true; B1.false = newlabel()
        lab = p.newlabel()
        return jump(b.b1, t, lab, p) + label(lab, p) + jump(b.b2, t, f, p)
    if isinstance(b, And):            # B -> B1 && B2: B1.true = newlabel(); B1.false = B.false
        lab = p.newlabel()
        return jump(b.b1, lab, f, p) + label(lab, p) + jump(b.b2, t, f, p)
    if isinstance(b, Not):            # B -> ! B1: B1.true = B.false; B1.false = B.true
        return jump(b.b1, f, t, p)
    raise TypeError(b)


def rvalue(o: Operand, p) -> tuple[Addr, list[Instr]]:
    """The value of an expression: a pending boolean becomes TRUE / FALSE in a temp through jumping
    code (section 6.6.6); any other expression already has its address."""
    if o.node is None:
        return o.addr, list(o.code)
    t, lt, lf, ln = p.newtemp(T.FLAG), p.newlabel(), p.newlabel(), p.newlabel()
    code = (jump(o.node, lt, lf, p) + label(lt, p) + [p.gen("copy", result=t, arg1=flag_const(True)),
                                                       Instr("goto", label=ln, line=p.line)]
            + label(lf, p) + [p.gen("copy", result=t, arg1=flag_const(False))] + label(ln, p))
    return t, code


def widen(a: Addr, from_type: str, to_type: str, p) -> tuple[Addr, list[Instr]]:
    """widen(a, t, w) of Fig. 6.27: a conversion into a new temp when the types differ."""
    if from_type == to_type or not (T.is_numeric(from_type) and T.is_numeric(to_type)):
        return a, []
    t = p.newtemp(to_type)
    return t, [p.gen("conv", result=t, arg1=a, oper=to_type)]


def assign(entry, o: Operand, p) -> list[Instr]:
    """S -> id = E of Fig. 6.19, with the widening of Fig. 6.27: E.code || gen(id '=' widen(E))."""
    a, code = rvalue(o, p)
    a, conv = widen(a, o.type, entry.type, p)
    return code + conv + [p.gen("copy", result=p.name(entry), arg1=a)]


def element_offset(entry, index: Operand, p) -> tuple[Addr, list[Instr]]:
    """L -> id [ E ] of Fig. 6.22: L.addr = new Temp(); gen(L.addr '=' E.addr '*' width)."""
    a, code = rvalue(index, p)
    t = p.newtemp(T.NUM)
    width = Const(T.WIDTH[entry.type], T.NUM, str(T.WIDTH[entry.type]))
    return t, code + [p.gen("binop", result=t, arg1=a, arg2=width, oper="*")]


def binary(oper_word: str, left: Operand, right: Operand, p) -> Operand:
    """E -> E1 op E2 of Fig. 6.27: E.type = max(E1.type, E2.type); a1 = widen(...); a2 = widen(...);
    E.addr = new Temp(); gen(E.addr '=' a1 op a2)."""
    ty = T.binary_result(oper_word, left.type, right.type)[0] or left.type
    a, ca = widen(left.addr, left.type, ty, p)
    b, cb = widen(right.addr, right.type, ty, p)
    t = p.newtemp(ty)
    code = left.code + right.code + ca + cb + [p.gen("binop", result=t, arg1=a, arg2=b, oper=BIN_SYMBOL[oper_word])]
    val = None
    if left.val is not None and right.val is not None:
        try:
            val = apply_binary(BIN_SYMBOL[oper_word], left.val, right.val)
        except ZeroDivisionError:
            val = None
    return Operand(ty, t, code, None, val)


def relation(oper: str, left: Operand, right: Operand, p) -> Operand:
    """B -> E1 rel E2: the operands' code and the test, kept as a node (Fig. 6.37 turns it into jumps)."""
    a, ca = rvalue(left, p)
    b, cb = rvalue(right, p)
    if T.is_numeric(left.type) and T.is_numeric(right.type):
        ty = T.wider(left.type, right.type)
        a, wa = widen(a, left.type, ty, p)
        b, wb = widen(b, right.type, ty, p)
        ca, cb = ca + wa, cb + wb
    val = apply_relop(oper, left.val, right.val) if left.val is not None and right.val is not None else None
    return Operand(T.FLAG, None, [], Rel(oper, a, b, ca + cb), val)


def call_code(entry_or_cmd, args: list[Operand], param_types: list[str] | None, p) -> list[Instr]:
    """Fig. 6.52: the arguments' code, then param a1 ... param an (widened to the parameters' types)."""
    code, addrs = [], []
    for i, o in enumerate(args):
        a, c = rvalue(o, p)
        code += c
        if param_types is not None:
            a, conv = widen(a, o.type, param_types[i], p)
            code += conv
        addrs.append(a)
    return code + [p.gen("param", arg1=a) for a in addrs]


def literal(token_type: str):
    """Primary -> INT_LIT | DEC_LIT | ...: rules for a constant."""
    ty = T.LITERAL_TYPE[token_type]
    return [
        S("Primary.type", f"Primary.type = {ty}", lambda p: ty),
        S("Primary.val", f"Primary.val = {token_type}.lexval", lambda p: p.const(token_type).value),
        S("Primary.node", "Primary.node = none", lambda p: None),
        S("Primary.addr", f"Primary.addr = the constant {token_type}.lexval", lambda p: p.const(token_type)),
        S("Primary.code", "Primary.code = '' (a constant needs no code)", lambda p: []),
    ]


def copy_expr(lhs: str, src: str) -> list[Rule]:
    """lhs.type = src.type; lhs.val = src.val; lhs.node = src.node; lhs.addr = src.addr; lhs.code = src.code"""
    return [S(f"{lhs}.{a}", f"{lhs}.{a} = {src}.{a}", (lambda a: lambda p: p(f"{src}.{a}"))(a))
            for a in ("type", "val", "node", "addr", "code")]


def from_syn(lhs: str, tail: str) -> list[Rule]:
    """lhs takes the result of its ...Tail chain: lhs.X = tail.syn.X"""
    def get(a):
        return lambda p: getattr(p(f"{tail}.syn"), a)
    return [S(f"{lhs}.{a}", f"{lhs}.{a} = {tail}.syn.{a}", get(a)) for a in ("type", "val", "node", "addr", "code")]


def stmt_context(child: str, parent: str, loops: bool = True) -> list[Rule]:
    """child.next = parent.next (and break / continue for statements that may contain EXIT / SKIP)."""
    rules = [I(f"{child}.next", f"{child}.next = {parent}.next", lambda p: p(f"{parent}.next"))]
    if loops:
        rules += [I(f"{child}.break", f"{child}.break = {parent}.break", lambda p: p.opt(f"{parent}.break")),
                  I(f"{child}.continue", f"{child}.continue = {parent}.continue",
                    lambda p: p.opt(f"{parent}.continue"))]
    return rules


# ====================================================================== program structure
sdd("Program -> BEGIN TopList FINISH",
    I("TopList.next", "TopList.next = newlabel()", lambda p: p.newlabel()),
    S("Program.code", "Program.code = TopList.code || label(TopList.next) || TopList.funcs   "
                      "(the main program, then the functions)",
      lambda p: p("TopList.code") + label(p("TopList.next"), p) + p("TopList.funcs")))

sdd("TopList -> TopItem TopList",
    I("TopItem.next", "TopItem.next = newlabel()", lambda p: p.newlabel()),
    I("TopList1.next", "TopList1.next = TopList.next", lambda p: p("TopList.next")),
    S("TopList.code", "TopList.code = TopItem.code || label(TopItem.next) || TopList1.code",
      lambda p: p("TopItem.code") + label(p("TopItem.next"), p) + p("TopList1.code")),
    S("TopList.funcs", "TopList.funcs = TopItem.funcs || TopList1.funcs",
      lambda p: p("TopItem.funcs") + p("TopList1.funcs")))

sdd("TopList -> ε",
    S("TopList.code", "TopList.code = ''", lambda p: []),
    S("TopList.funcs", "TopList.funcs = ''", lambda p: []))

sdd("TopItem -> FunctionDecl",
    S("TopItem.code", "TopItem.code = ''  (a function is not part of the main program)", lambda p: []),
    S("TopItem.funcs", "TopItem.funcs = FunctionDecl.code", lambda p: p("FunctionDecl.code")))

sdd("TopItem -> Stmt",
    I("Stmt.next", "Stmt.next = TopItem.next", lambda p: p("TopItem.next")),
    I("Stmt.break", "Stmt.break = none  (not inside a loop)", lambda p: None),
    I("Stmt.continue", "Stmt.continue = none", lambda p: None),
    S("TopItem.code", "TopItem.code = Stmt.code", lambda p: p("Stmt.code")),
    S("TopItem.funcs", "TopItem.funcs = ''", lambda p: []))


def _enter_function(p):
    entry = p("ID.entry")
    p.ctx.function = entry
    return entry


def _function_code(p):
    entry = p.local("f")
    p.ctx.function = None
    return ([p.gen("func", name=entry.name, params=[p.name(e) for e in p("ParamsOpt.list")])]
            + p("Block.code") + label(p("Block.next"), p) + [p.gen("endfunc")])


sdd("FunctionDecl -> TASK ReturnType ID LPAREN ParamsOpt RPAREN Block",
    L("f", "f = ID.entry   (the function being translated: GIVE returns its type)", _enter_function, at="LPAREN"),
    I("Block.next", "Block.next = newlabel()", lambda p: p.newlabel()),
    I("Block.break", "Block.break = none", lambda p: None),
    I("Block.continue", "Block.continue = none", lambda p: None),
    S("FunctionDecl.code", "FunctionDecl.code = gen('func' ID.lexeme ':') || Block.code || label(Block.next) "
                           "|| gen('endfunc')", _function_code))

sdd("ReturnType -> DataType",
    S("ReturnType.type", "ReturnType.type = DataType.type", lambda p: p("DataType.type")))
sdd("ReturnType -> EMPTY",
    S("ReturnType.type", "ReturnType.type = EMPTY", lambda p: T.EMPTY))

sdd("ParamsOpt -> Param ParamTail",
    I("ParamTail.inh", "ParamTail.inh = [Param.entry]   (the parameters so far)", lambda p: [p("Param.entry")]),
    S("ParamsOpt.list", "ParamsOpt.list = ParamTail.syn", lambda p: p("ParamTail.syn")))
sdd("ParamsOpt -> ε",
    S("ParamsOpt.list", "ParamsOpt.list = []", lambda p: []))
sdd("ParamTail -> COMMA Param ParamTail",
    I("ParamTail1.inh", "ParamTail1.inh = ParamTail.inh + [Param.entry]",
      lambda p: p("ParamTail.inh") + [p("Param.entry")]),
    S("ParamTail.syn", "ParamTail.syn = ParamTail1.syn", lambda p: p("ParamTail1.syn")))
sdd("ParamTail -> ε",
    S("ParamTail.syn", "ParamTail.syn = ParamTail.inh", lambda p: p("ParamTail.inh")))
sdd("Param -> DataType ID",
    S("Param.entry", "Param.entry = ID.entry   (in the function's symbol table, offset from section 6.3.4)",
      lambda p: p("ID.entry")))

sdd("Block -> LBRACE StmtList RBRACE",
    *stmt_context("StmtList", "Block"),
    S("Block.code", "Block.code = StmtList.code", lambda p: p("StmtList.code")))

sdd("StmtList -> Stmt StmtList",
    I("Stmt.next", "Stmt.next = newlabel()", lambda p: p.newlabel()),
    I("Stmt.break", "Stmt.break = StmtList.break", lambda p: p.opt("StmtList.break")),
    I("Stmt.continue", "Stmt.continue = StmtList.continue", lambda p: p.opt("StmtList.continue")),
    *stmt_context("StmtList1", "StmtList"),
    S("StmtList.code", "StmtList.code = Stmt.code || label(Stmt.next) || StmtList1.code   (Fig. 6.36: S -> S1 S2)",
      lambda p: p("Stmt.code") + label(p("Stmt.next"), p) + p("StmtList1.code")))
sdd("StmtList -> ε",
    S("StmtList.code", "StmtList.code = ''", lambda p: []))

for _kind, _loops in (("VarDecl", False), ("ArrayDecl", False), ("IdStmt", False), ("InputStmt", False),
                      ("OutputStmt", False), ("ReturnStmt", False), ("IfStmt", True), ("RepeatStmt", False),
                      ("CountStmt", False), ("ExitStmt", True), ("SkipStmt", True), ("AcademicStmt", False)):
    sdd(f"Stmt -> {_kind}",
        *stmt_context(_kind, "Stmt", _loops),
        S("Stmt.code", f"Stmt.code = {_kind}.code", (lambda k: lambda p: p(f"{k}.code"))(_kind)))

# ====================================================================== declarations and statements
sdd("VarDecl -> DataType ID VarInit TERMINATOR",
    I("VarInit.inh", "VarInit.inh = ID.entry", lambda p: p("ID.entry")),
    S("VarDecl.code", "VarDecl.code = VarInit.code   (the declaration itself needs no code: its width and "
                      "offset are in the symbol table)", lambda p: p("VarInit.code")))
sdd("VarInit -> ASSIGN Expr",
    S("VarInit.code", "VarInit.code = Expr.code || gen(VarInit.inh '=' widen(Expr.addr, Expr.type, "
                      "VarInit.inh.type))   (a FLAG condition is stored with jumping code, section 6.6.6)",
      lambda p: assign(p("VarInit.inh"), operand(p, "Expr"), p)))
sdd("VarInit -> ε",
    S("VarInit.code", "VarInit.code = ''", lambda p: []))
sdd("ArrayDecl -> ARRAY DataType ID LBRACKET INT_LIT RBRACKET TERMINATOR",
    S("ArrayDecl.width", "ArrayDecl.width = INT_LIT.lexval x DataType.width   (Fig. 6.15: array(n, t).width "
                         "= n x t.width)", lambda p: int(p("INT_LIT.lexeme")) * p("DataType.width")),
    S("ArrayDecl.code", "ArrayDecl.code = ''", lambda p: []))

sdd("IdStmt -> ID IdStmtTail TERMINATOR",
    I("IdStmtTail.inh", "IdStmtTail.inh = ID.entry", lambda p: p("ID.entry")),
    S("IdStmt.code", "IdStmt.code = IdStmtTail.code", lambda p: p("IdStmtTail.code")))
sdd("IdStmtTail -> ASSIGN Expr",
    S("IdStmtTail.code", "IdStmtTail.code = Expr.code || gen(IdStmtTail.inh '=' widen(Expr.addr, Expr.type, "
                         "IdStmtTail.inh.type))   (Fig. 6.19)",
      lambda p: assign(p("IdStmtTail.inh"), operand(p, "Expr"), p)))


def _store_offset(p):
    return element_offset(p("IdStmtTail.inh"), operand(p, "Expr1"), p)


def _store_code(p):
    entry = p("IdStmtTail.inh")
    t, offset_code = p.memo("off", _store_offset)
    a, code = rvalue(operand(p, "Expr2"), p)
    a, conv = widen(a, p("Expr2.type"), entry.type, p)
    return offset_code + code + conv + [p.gen("index_set", result=p.name(entry), arg1=t, arg2=a)]


sdd("IdStmtTail -> LBRACKET Expr RBRACKET ASSIGN Expr",
    S("IdStmtTail.offset", "IdStmtTail.offset = new Temp(); gen(IdStmtTail.offset '=' Expr1.addr '*' "
                           "IdStmtTail.inh.width)   (computed after Expr1, Fig. 6.22)",
      lambda p: p.memo("off", _store_offset)[0], at="ASSIGN"),
    S("IdStmtTail.code", "IdStmtTail.code = Expr1.code || <the offset> || Expr2.code || "
                         "gen(IdStmtTail.inh '[' IdStmtTail.offset ']' '=' Expr2.addr)", _store_code))
sdd("IdStmtTail -> LPAREN ArgsOpt RPAREN",
    S("IdStmtTail.code", "IdStmtTail.code = the arguments' code || gen('param' a) for each argument || "
                         "gen('call' IdStmtTail.inh.name ',' n)   (Fig. 6.52)",
      lambda p: call_code(p("IdStmtTail.inh"), p("ArgsOpt.list"), [t for t, _ in p("IdStmtTail.inh").params], p)
      + [p.gen("call", name=p("IdStmtTail.inh").name, n=len(p("ArgsOpt.list")))]))


def _read_code(p):
    entry, offset = p("LValue.entry"), p("LValue.offset")
    if offset is None:
        return p("LValue.code") + [p.gen("read", result=p.name(entry))]
    t = p.newtemp(entry.type)
    return p("LValue.code") + [p.gen("read", result=t), p.gen("index_set", result=p.name(entry), arg1=offset, arg2=t)]


sdd("InputStmt -> ACCEPT LPAREN LValue RPAREN TERMINATOR",
    S("InputStmt.code", "InputStmt.code = LValue.code || gen('read' LValue.entry), or for an element: "
                        "t = new Temp(); gen('read' t) || gen(LValue.entry '[' LValue.offset ']' '=' t)", _read_code))
sdd("LValue -> ID IndexOpt",
    I("IndexOpt.inh", "IndexOpt.inh = ID.entry", lambda p: p("ID.entry")),
    S("LValue.entry", "LValue.entry = ID.entry", lambda p: p("ID.entry")),
    S("LValue.offset", "LValue.offset = IndexOpt.offset", lambda p: p("IndexOpt.offset")),
    S("LValue.code", "LValue.code = IndexOpt.code", lambda p: p("IndexOpt.code")))


def _index_offset(p):
    return element_offset(p("IndexOpt.inh"), operand(p, "Expr"), p)


sdd("IndexOpt -> LBRACKET Expr RBRACKET",
    S("IndexOpt.offset", "IndexOpt.offset = new Temp()   (Fig. 6.22)", lambda p: p.memo("off", _index_offset)[0]),
    S("IndexOpt.code", "IndexOpt.code = Expr.code || gen(IndexOpt.offset '=' Expr.addr '*' IndexOpt.inh.width)",
      lambda p: p.memo("off", _index_offset)[1]))
sdd("IndexOpt -> ε",
    S("IndexOpt.offset", "IndexOpt.offset = none", lambda p: None),
    S("IndexOpt.code", "IndexOpt.code = ''", lambda p: []))


def _print_code(p):
    a, code = rvalue(operand(p, "Expr"), p)
    return code + [p.gen("print", arg1=a)]


sdd("OutputStmt -> SHOW LPAREN Expr RPAREN TERMINATOR",
    S("OutputStmt.code", "OutputStmt.code = Expr.code || gen('print' Expr.addr)", _print_code))
sdd("ReturnStmt -> GIVE ReturnValue TERMINATOR",
    S("ReturnStmt.code", "ReturnStmt.code = ReturnValue.code || gen('return' ReturnValue.addr)",
      lambda p: p("ReturnValue.code") + [p.gen("return", arg1=p("ReturnValue.addr"))]))


def _return_value(p):
    a, code = rvalue(operand(p, "Expr"), p)
    a, conv = widen(a, p("Expr.type"), p.ctx.function.type, p)
    return a, code + conv


sdd("ReturnValue -> Expr",
    S("ReturnValue.addr", "ReturnValue.addr = widen(Expr.addr, Expr.type, f.type)   (f: the enclosing function)",
      lambda p: p.memo("ret", _return_value)[0]),
    S("ReturnValue.code", "ReturnValue.code = Expr.code || <the widening>", lambda p: p.memo("ret", _return_value)[1]))
sdd("ReturnValue -> ε",
    S("ReturnValue.addr", "ReturnValue.addr = none", lambda p: None),
    S("ReturnValue.code", "ReturnValue.code = ''", lambda p: []))
sdd("ExitStmt -> EXIT TERMINATOR",
    S("ExitStmt.code", "ExitStmt.code = gen('goto' ExitStmt.break)   (leave the loop: its S.next)",
      lambda p: [p.gen("goto", label=p("ExitStmt.break"))]))
sdd("SkipStmt -> SKIP TERMINATOR",
    S("SkipStmt.code", "SkipStmt.code = gen('goto' SkipStmt.continue)   (the COUNT update, or the REPEAT test)",
      lambda p: [p.gen("goto", label=p("SkipStmt.continue"))]))
sdd("AcademicStmt -> AcademicCall TERMINATOR",
    S("AcademicStmt.code", "AcademicStmt.code = AcademicCall.code || gen('call' AcademicCall.name ',' "
                           "AcademicCall.n)",
      lambda p: p("AcademicCall.code") + [p.gen("call", name=p("AcademicCall.name"), n=p("AcademicCall.n"))]))

# ---------------------------------------------------------------------- flow of control (Fig. 6.36)
sdd("IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart",
    I("Expr.true", "Expr.true = newlabel()", lambda p: p.newlabel()),
    I("Expr.false", "Expr.false = newlabel()", lambda p: p.newlabel()),
    *stmt_context("Block", "IfStmt"),
    I("ElsePart.inh", "ElsePart.inh = Expr.false   (where the rest of the CHECK starts)", lambda p: p("Expr.false")),
    *stmt_context("ElsePart", "IfStmt"),
    S("IfStmt.code", "IfStmt.code = Expr.code || label(Expr.true) || Block.code || ElsePart.code",
      lambda p: p("Expr.code") + label(p("Expr.true"), p) + p("Block.code") + p("ElsePart.code")))
sdd("ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart",
    I("Expr.true", "Expr.true = newlabel()", lambda p: p.newlabel()),
    I("Expr.false", "Expr.false = newlabel()", lambda p: p.newlabel()),
    *stmt_context("Block", "ElsePart"),
    I("ElsePart1.inh", "ElsePart1.inh = Expr.false", lambda p: p("Expr.false")),
    *stmt_context("ElsePart1", "ElsePart"),
    S("ElsePart.code", "ElsePart.code = gen('goto' ElsePart.next) || label(ElsePart.inh) || Expr.code || "
                       "label(Expr.true) || Block.code || ElsePart1.code",
      lambda p: [p.gen("goto", label=p("ElsePart.next"))] + label(p("ElsePart.inh"), p) + p("Expr.code")
      + label(p("Expr.true"), p) + p("Block.code") + p("ElsePart1.code")))
sdd("ElsePart -> OTHERWISE Block",
    *stmt_context("Block", "ElsePart"),
    S("ElsePart.code", "ElsePart.code = gen('goto' ElsePart.next) || label(ElsePart.inh) || Block.code",
      lambda p: [p.gen("goto", label=p("ElsePart.next"))] + label(p("ElsePart.inh"), p) + p("Block.code")))
sdd("ElsePart -> ε",
    S("ElsePart.code", "ElsePart.code = label(ElsePart.inh)   (no else part: the false exit falls through)",
      lambda p: label(p("ElsePart.inh"), p)))

sdd("RepeatStmt -> REPEAT LPAREN Expr RPAREN Block",
    L("begin", "begin = newlabel()", lambda p: p.newlabel(), at="REPEAT"),
    I("Expr.true", "Expr.true = newlabel()", lambda p: p.newlabel()),
    I("Expr.false", "Expr.false = RepeatStmt.next", lambda p: p("RepeatStmt.next")),
    I("Block.next", "Block.next = begin", lambda p: p.local("begin")),
    I("Block.break", "Block.break = RepeatStmt.next   (EXIT leaves the loop)", lambda p: p("RepeatStmt.next")),
    I("Block.continue", "Block.continue = begin   (SKIP goes back to the test)", lambda p: p.local("begin")),
    S("RepeatStmt.code", "RepeatStmt.code = label(begin) || Expr.code || label(Expr.true) || Block.code || "
                         "gen('goto' begin)   (Fig. 6.36: while)",
      lambda p: label(p.local("begin"), p) + p("Expr.code") + label(p("Expr.true"), p) + p("Block.code")
      + [p.gen("goto", label=p.local("begin"))]))

sdd("CountStmt -> COUNT LPAREN CountInit SEMICOLON Expr SEMICOLON CountUpdate RPAREN Block",
    L("begin", "begin = newlabel()   (the test)", lambda p: p.newlabel(), at="Expr"),
    I("Expr.true", "Expr.true = newlabel()", lambda p: p.newlabel()),
    I("Expr.false", "Expr.false = CountStmt.next", lambda p: p("CountStmt.next")),
    L("cont", "cont = newlabel()   (the update)", lambda p: p.newlabel(), at="Block"),
    I("Block.next", "Block.next = cont", lambda p: p.local("cont")),
    I("Block.break", "Block.break = CountStmt.next   (EXIT leaves the loop)", lambda p: p("CountStmt.next")),
    I("Block.continue", "Block.continue = cont   (SKIP goes to the update)", lambda p: p.local("cont")),
    S("CountStmt.code", "CountStmt.code = CountInit.code || label(begin) || Expr.code || label(Expr.true) || "
                        "Block.code || label(cont) || CountUpdate.code || gen('goto' begin)",
      lambda p: p("CountInit.code") + label(p.local("begin"), p) + p("Expr.code") + label(p("Expr.true"), p)
      + p("Block.code") + label(p.local("cont"), p) + p("CountUpdate.code") + [p.gen("goto", label=p.local("begin"))]))
sdd("CountInit -> DataType ID ASSIGN Expr",
    S("CountInit.code", "CountInit.code = Expr.code || gen(ID.entry '=' widen(Expr.addr, Expr.type, DataType.type))",
      lambda p: assign(p("ID.entry"), operand(p, "Expr"), p)))
sdd("CountInit -> ID ASSIGN Expr",
    S("CountInit.code", "CountInit.code = Expr.code || gen(ID.entry '=' widen(Expr.addr, Expr.type, ID.entry.type))",
      lambda p: assign(p("ID.entry"), operand(p, "Expr"), p)))
sdd("CountUpdate -> ID ASSIGN Expr",
    S("CountUpdate.code", "CountUpdate.code = Expr.code || gen(ID.entry '=' widen(Expr.addr, Expr.type, "
                          "ID.entry.type))", lambda p: assign(p("ID.entry"), operand(p, "Expr"), p)))


# ====================================================================== expressions
def _expr_code(p):
    t = p.opt("Expr.true")
    if t is None:                            # a value: its code as computed below
        return p("OrExpr.code")
    return jump(as_bool(operand(p, "OrExpr")), t, p("Expr.false"), p)   # a condition B


sdd("Expr -> OrExpr",
    *copy_expr("Expr", "OrExpr")[:4],
    S("Expr.code", "Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; "
                   "B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code", _expr_code))

for _lhs, _left, _tail, _word, _cls in (("OrExpr", "AndExpr", "OrTail", "ANY", Or),
                                         ("AndExpr", "RelExpr", "AndTail", "ALL", And)):
    sdd(f"{_lhs} -> {_left} {_tail}",
        I(f"{_tail}.inh", f"{_tail}.inh = {_left}   (the left operand: its type, addr, code and node)",
          (lambda left: lambda p: operand(p, left))(_left)),
        *from_syn(_lhs, _tail))
    sdd(f"{_tail} -> {_word} {_left} {_tail}",
        I(f"{_tail}1.inh", f"{_tail}1.inh = new {_cls.__name__}({_tail}.inh, {_left})   (a syntax-tree node "
                           f"for {_tail}.inh {_word} {_left}, Fig. 5.13; its jumping code is made where it is used)",
          (lambda tail, left, cls: lambda p: Operand(T.FLAG, None, [], cls(as_bool(p(f"{tail}.inh")),
                                                                         as_bool(operand(p, left)))))(_tail, _left, _cls)),
        S(f"{_tail}.syn", f"{_tail}.syn = {_tail}1.syn", (lambda tail: lambda p: p(f"{tail}1.syn"))(_tail)))
    sdd(f"{_tail} -> ε",
        S(f"{_tail}.syn", f"{_tail}.syn = {_tail}.inh", (lambda tail: lambda p: p(f"{tail}.inh"))(_tail)))

sdd("RelExpr -> ArithExpr RelTail",
    I("RelTail.inh", "RelTail.inh = ArithExpr   (the left operand)", lambda p: operand(p, "ArithExpr")),
    *from_syn("RelExpr", "RelTail"))
sdd("RelTail -> RelOp ArithExpr",
    S("RelTail.syn", "RelTail.syn = new Rel(RelOp.op, RelTail.inh, ArithExpr): the test 'RelTail.inh.addr relop "
                     "ArithExpr.addr' (numbers widened to max of the types); its code computes both operands",
      lambda p: relation(p("RelOp.op"), p("RelTail.inh"), operand(p, "ArithExpr"), p)))
sdd("RelTail -> ε",
    S("RelTail.syn", "RelTail.syn = RelTail.inh", lambda p: p("RelTail.inh")))

sdd("ArithExpr -> Term ArithTail",
    I("ArithTail.inh", "ArithTail.inh = Term   (the left operand)", lambda p: operand(p, "Term")),
    *from_syn("ArithExpr", "ArithTail"))
sdd("Term -> Unary TermTail",
    I("TermTail.inh", "TermTail.inh = Unary   (the left operand)", lambda p: operand(p, "Unary")),
    *from_syn("Term", "TermTail"))
for _tail, _right, _words in (("ArithTail", "Term", ("ADD", "SUBTRACT")),
                              ("TermTail", "Unary", ("MULTIPLY", "DIVIDE", "MOD"))):
    for _w in _words:
        sdd(f"{_tail} -> {_w} {_right} {_tail}",
            I(f"{_tail}1.inh", f"{_tail}1.inh = t = new Temp(); gen(t '=' {_tail}.inh.addr '{BIN_SYMBOL[_w]}' "
                               f"{_right}.addr)   (t.type = max of the two, operands widened: Fig. 6.27)",
              (lambda tail, right, w: lambda p: binary(w, p(f"{tail}.inh"), operand(p, right), p))(_tail, _right, _w)),
            S(f"{_tail}.syn", f"{_tail}.syn = {_tail}1.syn", (lambda tail: lambda p: p(f"{tail}1.syn"))(_tail)))
    sdd(f"{_tail} -> ε",
        S(f"{_tail}.syn", f"{_tail}.syn = {_tail}.inh", (lambda tail: lambda p: p(f"{tail}.inh"))(_tail)))


def _minus(p):
    o = operand(p, "Unary1")
    t = p.newtemp(o.type)
    return t, o.code + [p.gen("unop", result=t, arg1=o.addr, oper="minus")]


sdd("Unary -> NOT Unary",
    S("Unary.type", "Unary.type = FLAG", lambda p: T.FLAG),
    S("Unary.val", "Unary.val = not Unary1.val (when known)",
      lambda p: (not p("Unary1.val")) if p("Unary1.val") is not None else None),
    S("Unary.node", "Unary.node = new Not(Unary1)   (Fig. 6.37: B -> ! B1 swaps B1.true and B1.false)",
      lambda p: Not(as_bool(operand(p, "Unary1")))),
    S("Unary.addr", "Unary.addr = none   (a boolean: see Unary.node)", lambda p: None),
    S("Unary.code", "Unary.code = ''   (in the node)", lambda p: []))
sdd("Unary -> MINUS Unary",
    S("Unary.type", "Unary.type = Unary1.type", lambda p: p("Unary1.type")),
    S("Unary.val", "Unary.val = - Unary1.val (when known)",
      lambda p: -p("Unary1.val") if p("Unary1.val") is not None else None),
    S("Unary.node", "Unary.node = none", lambda p: None),
    S("Unary.addr", "Unary.addr = new Temp()", lambda p: p.memo("minus", _minus)[0]),
    S("Unary.code", "Unary.code = Unary1.code || gen(Unary.addr '=' 'minus' Unary1.addr)",
      lambda p: p.memo("minus", _minus)[1]))
sdd("Unary -> Primary", *copy_expr("Unary", "Primary"))

sdd("Primary -> ID IdSuffix",
    I("IdSuffix.inh", "IdSuffix.inh = ID.entry   (top.get(id.lexeme))", lambda p: p("ID.entry")),
    *copy_expr("Primary", "IdSuffix"))
for _lit in ("INT_LIT", "DEC_LIT", "STR_LIT", "CHAR_LIT", "TRUE", "FALSE"):
    sdd(f"Primary -> {_lit}", *literal(_lit))
sdd("Primary -> LPAREN Expr RPAREN", *copy_expr("Primary", "Expr"))
sdd("Primary -> LENGTH LPAREN ID RPAREN",
    S("Primary.type", "Primary.type = NUM", lambda p: T.NUM),
    S("Primary.val", "Primary.val = ID.entry.size   (known when the array is declared)", lambda p: p("ID.entry").size),
    S("Primary.node", "Primary.node = none", lambda p: None),
    S("Primary.addr", "Primary.addr = the constant ID.entry.size",
      lambda p: Const(p("ID.entry").size, T.NUM, str(p("ID.entry").size))),
    S("Primary.code", "Primary.code = ''", lambda p: []))


def _academic_value(p):
    t = p.newtemp(p("AcademicCall.type"))
    return t, p("AcademicCall.code") + [p.gen("call", result=t, name=p("AcademicCall.name"), n=p("AcademicCall.n"))]


sdd("Primary -> AcademicCall",
    S("Primary.type", "Primary.type = AcademicCall.type", lambda p: p("AcademicCall.type")),
    S("Primary.val", "Primary.val = none", lambda p: None),
    S("Primary.node", "Primary.node = none", lambda p: None),
    S("Primary.addr", "Primary.addr = new Temp()", lambda p: p.memo("call", _academic_value)[0]),
    S("Primary.code", "Primary.code = AcademicCall.code || gen(Primary.addr '=' 'call' AcademicCall.name ',' "
                      "AcademicCall.n)", lambda p: p.memo("call", _academic_value)[1]))


def _element(p):
    entry = p("IdSuffix.inh")
    off, code = element_offset(entry, operand(p, "Expr"), p)
    t = p.newtemp(entry.type)
    return t, code + [p.gen("index_get", result=t, arg1=p.name(entry), arg2=off)]


def _call_value(p):
    entry = p("IdSuffix.inh")
    code = call_code(entry, p("ArgsOpt.list"), [t for t, _ in entry.params], p)
    t = p.newtemp(entry.type)
    return t, code + [p.gen("call", result=t, name=entry.name, n=len(p("ArgsOpt.list")))]


sdd("IdSuffix -> LBRACKET Expr RBRACKET",
    S("IdSuffix.type", "IdSuffix.type = IdSuffix.inh.type   (the element type)", lambda p: p("IdSuffix.inh").type),
    S("IdSuffix.val", "IdSuffix.val = none", lambda p: None),
    S("IdSuffix.node", "IdSuffix.node = none", lambda p: None),
    S("IdSuffix.addr", "IdSuffix.addr = new Temp()   (E -> L: E.addr = new Temp(), Fig. 6.22)",
      lambda p: p.memo("elem", _element)[0]),
    S("IdSuffix.code", "IdSuffix.code = Expr.code || gen(t '=' Expr.addr '*' width) || gen(IdSuffix.addr '=' "
                       "IdSuffix.inh '[' t ']')", lambda p: p.memo("elem", _element)[1]))
sdd("IdSuffix -> LPAREN ArgsOpt RPAREN",
    S("IdSuffix.type", "IdSuffix.type = IdSuffix.inh.type   (the function's return type)",
      lambda p: p("IdSuffix.inh").type),
    S("IdSuffix.val", "IdSuffix.val = none", lambda p: None),
    S("IdSuffix.node", "IdSuffix.node = none", lambda p: None),
    S("IdSuffix.addr", "IdSuffix.addr = new Temp()", lambda p: p.memo("call", _call_value)[0]),
    S("IdSuffix.code", "IdSuffix.code = the arguments' code || gen('param' a) for each || gen(IdSuffix.addr '=' "
                       "'call' IdSuffix.inh ',' n)   (Fig. 6.52)", lambda p: p.memo("call", _call_value)[1]))
sdd("IdSuffix -> ε",
    S("IdSuffix.type", "IdSuffix.type = IdSuffix.inh.type", lambda p: p("IdSuffix.inh").type),
    S("IdSuffix.val", "IdSuffix.val = none", lambda p: None),
    S("IdSuffix.node", "IdSuffix.node = none", lambda p: None),
    S("IdSuffix.addr", "IdSuffix.addr = IdSuffix.inh   (the variable itself)", lambda p: p.name(p("IdSuffix.inh"))),
    S("IdSuffix.code", "IdSuffix.code = ''", lambda p: []))

sdd("ArgsOpt -> Expr ArgTail",
    I("ArgTail.inh", "ArgTail.inh = [Expr]   (the arguments so far)", lambda p: [operand(p, "Expr")]),
    S("ArgsOpt.list", "ArgsOpt.list = ArgTail.syn", lambda p: p("ArgTail.syn")))
sdd("ArgsOpt -> ε",
    S("ArgsOpt.list", "ArgsOpt.list = []", lambda p: []))
sdd("ArgTail -> COMMA Expr ArgTail",
    I("ArgTail1.inh", "ArgTail1.inh = ArgTail.inh + [Expr]", lambda p: p("ArgTail.inh") + [operand(p, "Expr")]),
    S("ArgTail.syn", "ArgTail.syn = ArgTail1.syn", lambda p: p("ArgTail1.syn")))
sdd("ArgTail -> ε",
    S("ArgTail.syn", "ArgTail.syn = ArgTail.inh", lambda p: p("ArgTail.inh")))

sdd("AcademicCall -> AcademicCmd LPAREN ArgsOpt RPAREN",
    S("AcademicCall.name", "AcademicCall.name = AcademicCmd.name", lambda p: p("AcademicCmd.name")),
    S("AcademicCall.type", "AcademicCall.type = the command's result type (NUM; FLAG for CHECK_ELIGIBILITY)",
      lambda p: ACADEMIC_SIGNATURES[p("AcademicCmd.name")][1]),
    S("AcademicCall.n", "AcademicCall.n = |ArgsOpt.list|", lambda p: len(p("ArgsOpt.list"))),
    S("AcademicCall.code", "AcademicCall.code = the arguments' code || gen('param' a) for each argument",
      lambda p: call_code(None, p("ArgsOpt.list"), None, p)))
for _cmd in ("SEARCH_UNIVERSITY", "FIND_COURSE", "CHECK_ELIGIBILITY", "FIND_SCHOLARSHIP"):
    sdd(f"AcademicCmd -> {_cmd}",
        S("AcademicCmd.name", f"AcademicCmd.name = {_cmd}", (lambda c: lambda p: c)(_cmd)))
for _word, _sym in REL_SYMBOL.items():
    sdd(f"RelOp -> {_word}",
        S("RelOp.op", f"RelOp.op = '{_sym}'", (lambda s: lambda p: s)(_sym)))
for _ty in ("NUM", "DEC", "PRECISE", "TEXT", "LETTER", "FLAG"):
    sdd(f"DataType -> {_ty}",
        S("DataType.type", f"DataType.type = {_ty}", (lambda t: lambda p: t)(_ty)),
        S("DataType.width", f"DataType.width = {T.WIDTH[_ty]}   (Fig. 6.15)", (lambda t: lambda p: T.WIDTH[t])(_ty)))


# ====================================================================== the table, checked against the grammar
def _build() -> dict[Production, Entry]:
    g = nexa_grammar()
    index = {(p.lhs, tuple(p.rhs)): p for p in g.productions}
    table: dict[tuple, Entry] = {}
    for spec, rules in _SPECS:
        lhs, body = (s.strip() for s in spec.split("->", 1))
        rhs = () if body == EPSILON else tuple(body.split())
        key = (lhs, rhs)
        if key not in index:
            raise ValueError(f"SDD entry for a production that is not in grammar v2.1: {spec}")
        prod = index[key]
        if key in table:
            raise ValueError(f"two SDD entries for {spec}")
        names = textbook_names(prod)
        for r in rules:
            if "." not in r.target:
                r.kind = "local"
            elif r.owner == lhs:
                r.kind = "S"
            elif r.owner in names:
                r.kind = "I"
            else:
                raise ValueError(f"{spec}: rule for {r.target}, which is not a symbol of the production")
            if r.at is not None and r.at not in names:
                raise ValueError(f"{spec}: rule {r.target} runs before {r.at}, which is not in the production")
        table[key] = Entry(prod, prod.index, names, rules)
    return table


SDD: dict[tuple[str, tuple[str, ...]], Entry] = _build()   # (lhs, rhs) -> entry


def entries() -> list[Entry]:
    """In grammar order (production 0 .. 111)."""
    return sorted(SDD.values(), key=lambda e: e.index)


def find(text: str) -> list[Entry]:
    """Entries whose production or rules contain `text` (case ignored)."""
    t = text.lower()
    return [e for e in entries() if t in e.head.lower() or t in e.rules_text.lower() or t in str(e.production).lower()]
