"""Three-address code (Aho, Lam, Sethi, Ullman, section 6.2): addresses and instructions.

Addresses: a program name (a symbol table entry), a constant, or a compiler-generated temporary.
Instructions, in the textbook's notation:

    x = y op z        x = op y          x = y             x = (DEC) y      (widening)
    goto L            if x relop y goto L                 if x goto L      ifFalse x goto L
    L:                param x           call f, n         t = call f, n    return [x]
    x = y[i]          x[i] = y          read x            print x
    func NAME:        endfunc

newtemp() and newlabel() give fresh temporaries and labels. Both are numbered in the order they appear
in the final code (t1, t2 ... / L1, L2 ...), and a label that no instruction jumps to is not printed
(a label placement is not an instruction).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from ..semantic import types as T

# Nexa operator -> the textbook's TAC symbol
BIN_SYMBOL = {"ADD": "+", "SUBTRACT": "-", "MULTIPLY": "*", "DIVIDE": "/", "MOD": "%"}
REL_SYMBOL = {"EQ": "==", "NE": "!=", "GT": ">", "LT": "<", "GE": ">=", "LE": "<="}
NEGATED_REL = {"==": "!=", "!=": "==", ">": "<=", "<": ">=", ">=": "<", "<=": ">"}


# ------------------------------------------------------------------ addresses
class Addr:
    type: str = ""


@dataclass(eq=False)
class Temp(Addr):
    n: int
    type: str = ""

    def __str__(self) -> str:
        return f"t{self.n}"


@dataclass(eq=False)
class Name(Addr):
    """A source-program name: its symbol table entry (a variable, parameter or array)."""
    sym: object                       # nexa.semantic.symbols.Symbol
    text: str = ""                    # printed name (distinct when two symbols share a name)

    @property
    def type(self) -> str:            # type: ignore[override]
        return self.sym.type

    def __str__(self) -> str:
        return self.text or self.sym.name


@dataclass(eq=False)
class Const(Addr):
    value: object                     # int | float | Decimal | str | bool
    type: str = ""
    text: str = ""                    # as written: 85, 2.5, "High score", 'A', TRUE

    def __str__(self) -> str:
        return self.text


@dataclass(eq=False)
class Label:
    n: int = 0                        # 0 until named (numbered in order of appearance); -1: unused

    def __str__(self) -> str:
        return f"L{self.n}" if self.n > 0 else ("unused label" if self.n < 0 else "L?")


def const_of(token_type: str, lexeme: str) -> Const:
    """The constant a literal token denotes, with its Nexa type."""
    t = T.LITERAL_TYPE[token_type]
    if token_type == "INT_LIT":
        value: object = int(lexeme)
    elif token_type == "DEC_LIT":
        value = float(lexeme)
    elif token_type in ("STR_LIT", "CHAR_LIT"):
        value = lexeme[1:-1].encode("utf-8").decode("unicode_escape") if "\\" in lexeme else lexeme[1:-1]
    else:
        value = token_type == "TRUE"
    return Const(value, t, lexeme)


def flag_const(value: bool) -> Const:
    return Const(value, T.FLAG, "TRUE" if value else "FALSE")


# ------------------------------------------------------------------ instructions
@dataclass(eq=False)
class Instr:
    op: str                           # binop unop copy conv goto if iftrue iffalse label param call
    #                                   return index_get index_set read print func endfunc
    result: Addr | None = None
    arg1: Addr | None = None
    arg2: Addr | None = None
    oper: str = ""                    # +, -, ==, minus, the type of a conversion, ...
    label: Label | None = None
    name: str = ""                    # call / func: the function or academic command
    n: int = 0                        # call: number of parameters
    params: list = field(default_factory=list)   # func: the parameters' Name addresses, in order
    line: int = 0                     # source line the instruction comes from

    def __str__(self) -> str:
        op, r, a, b = self.op, self.result, self.arg1, self.arg2
        if op == "binop":
            return f"{r} = {a} {self.oper} {b}"
        if op == "unop":
            return f"{r} = {self.oper} {a}"
        if op == "copy":
            return f"{r} = {a}"
        if op == "conv":
            return f"{r} = ({self.oper}) {a}"
        if op == "goto":
            return f"goto {self.label}"
        if op == "if":
            return f"if {a} {self.oper} {b} goto {self.label}"
        if op == "iftrue":
            return f"if {a} goto {self.label}"
        if op == "iffalse":
            return f"ifFalse {a} goto {self.label}"
        if op == "label":
            return f"{self.label}:"
        if op == "param":
            return f"param {a}"
        if op == "call":
            return (f"{r} = " if r is not None else "") + f"call {self.name}, {self.n}"
        if op == "return":
            return "return" + (f" {a}" if a is not None else "")
        if op == "index_get":
            return f"{r} = {a}[{b}]"
        if op == "index_set":
            return f"{r}[{a}] = {b}"
        if op == "read":
            return f"read {r}"
        if op == "print":
            return f"print {a}"
        if op == "func":
            return f"func {self.name}:"
        if op == "endfunc":
            return "endfunc"
        raise ValueError(op)

    @property
    def jump_target(self) -> Label | None:
        return self.label if self.op in ("goto", "if", "iftrue", "iffalse") else None


# ------------------------------------------------------------------ the final program
@dataclass
class TacProgram:
    """The code of an annotated parse tree (Program.code): the main program, then the functions.
    Label placements that no jump uses are left out, and labels are numbered in order."""
    instrs: list[Instr]
    temps: int = 0                    # how many temporaries the code uses

    @property
    def size(self) -> int:
        """Number of instructions (label placements are not instructions)."""
        return sum(1 for x in self.instrs if x.op != "label")

    @property
    def summary(self) -> str:
        t = self.temps
        n = self.size
        labels = sum(1 for x in self.instrs if x.op == "label")
        return (f"{n} instruction{'s' if n != 1 else ''}, {t} temporar{'ies' if t != 1 else 'y'}, "
                f"{labels} label{'s' if labels != 1 else ''}")

    @property
    def main_end(self) -> int:
        """Index of the first `func` (the main program runs up to here)."""
        return next((i for i, x in enumerate(self.instrs) if x.op == "func"), len(self.instrs))

    def listing(self, numbered: bool = True) -> list[str]:
        """'  1  L1: t1 = c * d' lines: a label is printed in front of the instruction it marks."""
        out, pending, k = [], [], 0
        for x in self.instrs:
            if x.op == "label":
                pending.append(f"{x.label}:")
                continue
            k += 1
            lab = " ".join(pending)
            pending = []
            prefix = f"{k:>4}  " if numbered else ""
            out.append(f"{prefix}{lab:<8}{x}")
        if pending:
            prefix = f"{'':>4}  " if numbered else ""
            out.append(f"{prefix}{' '.join(pending):<8}")
        return out

    def text(self) -> str:
        return "\n".join(self.listing())

    def rows(self) -> list[tuple[int, str, str, int]]:
        """(number, labels, instruction, source line) for tables; label placements are merged into the
        instruction they mark. A label at the very end gets a row of its own with number 0."""
        out, pending, k = [], [], 0
        for x in self.instrs:
            if x.op == "label":
                pending.append(f"{x.label}:")
                continue
            k += 1
            out.append((k, " ".join(pending), str(x), x.line))
            pending = []
        if pending:
            out.append((0, " ".join(pending), "", self.instrs[-1].line if self.instrs else 0))
        return out


def finish(code: list[Instr], temps: int) -> TacProgram:
    """Drop unused label placements; number the labels and the temporaries in order of appearance
    (newtemp() creates them in evaluation order, where a function's code or a COUNT update comes
    before code printed above it, so they are renamed t1, t2 ... from the top of the final code)."""
    used = {id(x.label) for x in code if x.jump_target is not None}
    kept = [x for x in code if x.op != "label" or id(x.label) in used]
    n = 0
    seen: set[int] = set()
    for x in kept:
        lab = x.label
        if lab is not None and not lab.n:
            n += 1
            lab.n = n
        for a in (x.result, x.arg1, x.arg2):
            if isinstance(a, Temp) and id(a) not in seen:
                seen.add(id(a))
                a.n = len(seen)
    return TacProgram(kept, len(seen))


# ------------------------------------------------------------------ operations (shared with the runner)
def apply_binary(oper: str, a, b):
    """Value of a op b for TAC operands that already have the same type (the code widened them)."""
    if oper == "+":
        return a + b
    if oper == "-":
        return a - b
    if oper == "*":
        return a * b
    if oper == "/":
        if b == 0:
            raise ZeroDivisionError("division by zero")
        if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool):
            return a // b                 # NUM DIVIDE NUM: integer division (GRAMMAR_v2.1.md section 6)
        return a / b
    if oper == "%":
        if b == 0:
            raise ZeroDivisionError("MOD by zero")
        return a % b
    raise ValueError(oper)


def apply_relop(oper: str, a, b) -> bool:
    return {"==": a == b, "!=": a != b, ">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[oper]


def convert(value, to_type: str):
    """x = (DEC) y / (PRECISE) y: widening NUM -> DEC -> PRECISE."""
    if to_type == T.DEC:
        return float(value)
    if to_type == T.PRECISE:
        return Decimal(str(value))
    if to_type == T.NUM:
        return int(value)
    return value


def show(value) -> str:
    """How SHOW / print writes a value: NUM 85, DEC -5.0, PRECISE 125000.75, FLAG TRUE / FALSE,
    TEXT and LETTER without quotes."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)
