"""Abstract syntax tree for Nexa (built from the parse tree by nexa/ast_builder.py).

Every node keeps the line:column of the token it starts at (for operators: the operator
token), so semantic and runtime diagnostics can point at the source.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields


@dataclass
class Node:
    line: int
    col: int
    # E.type of the textbook: set on expression nodes by the type checker (nexa/semantic/analyzer.py).
    # A plain class attribute, not a dataclass field, so shape() and equality ignore it.
    etype = None

    @property
    def kind(self) -> str:
        return type(self).__name__

    def children(self) -> list[tuple[str, "Node"]]:
        """(role, child) pairs in source order, for printing and tree views."""
        out = []
        for f in fields(self):
            if f.name in ("line", "col", "name_pos"):
                continue
            v = getattr(self, f.name)
            if isinstance(v, Node):
                out.append((f.name, v))
            elif isinstance(v, list):
                out.extend((f"{f.name}[{i}]", x) for i, x in enumerate(v) if isinstance(x, Node))
        return out

    def summary(self) -> str:
        """The node's own data (no children), e.g. 'VarDecl NUM marks'."""
        return self.kind

    def render(self, prefix: str = "", is_last: bool = True, root: bool = True, role: str = "") -> str:
        typed = f" : {self.etype}" if self.etype else ""
        label = (f"{role}: " if role else "") + f"{self.summary()}{typed}  @{self.line}:{self.col}"
        lines = [label if root else prefix + ("└── " if is_last else "├── ") + label]
        child_prefix = "" if root else prefix + ("    " if is_last else "│   ")
        kids = self.children()
        for i, (r, c) in enumerate(kids):
            lines.append(c.render(child_prefix, i == len(kids) - 1, False, r))
        return "\n".join(lines)

    def walk(self):
        yield self
        for _, c in self.children():
            yield from c.walk()

    def shape(self):
        """Structure + data + positions, for comparing ASTs."""
        return (self.summary(), self.line, self.col, tuple((r, c.shape()) for r, c in self.children()))


# ------------------------------------------------------------------ program structure
@dataclass
class Program(Node):
    items: list[Node] = field(default_factory=list)       # FunctionDecl and statements, in order


@dataclass
class Param(Node):
    type: str
    name: str
    name_pos: tuple[int, int] = (0, 0)                    # line:col of the name itself

    def summary(self) -> str:
        return f"Param {self.type} {self.name}"


@dataclass
class Block(Node):
    stmts: list[Node] = field(default_factory=list)


@dataclass
class FunctionDecl(Node):
    return_type: str                                       # a data type or EMPTY
    name: str
    params: list[Param] = field(default_factory=list)
    body: Block | None = None
    name_pos: tuple[int, int] = (0, 0)                    # line:col of the name itself

    def summary(self) -> str:
        return f"FunctionDecl {self.return_type} {self.name}"


# ------------------------------------------------------------------ statements
@dataclass
class VarDecl(Node):
    type: str
    name: str
    init: Node | None = None
    name_pos: tuple[int, int] = (0, 0)                    # line:col of the name itself

    def summary(self) -> str:
        return f"VarDecl {self.type} {self.name}"


@dataclass
class ArrayDecl(Node):
    type: str
    name: str
    size: int
    name_pos: tuple[int, int] = (0, 0)                    # line:col of the name itself

    def summary(self) -> str:
        return f"ArrayDecl {self.type} {self.name}[{self.size}]"


@dataclass
class Assign(Node):
    name: str
    value: Node

    def summary(self) -> str:
        return f"Assign {self.name}"


@dataclass
class ArrayAssign(Node):
    name: str
    index: Node
    value: Node

    def summary(self) -> str:
        return f"ArrayAssign {self.name}[...]"


@dataclass
class Call(Node):
    """A user function call, as a statement or inside an expression."""
    name: str
    args: list[Node] = field(default_factory=list)

    def summary(self) -> str:
        return f"Call {self.name}({len(self.args)} args)"


@dataclass
class Input(Node):
    target: Node                                           # VarRef or ArrayRef


@dataclass
class Output(Node):
    value: Node


@dataclass
class Return(Node):
    value: Node | None = None


@dataclass
class Elif(Node):
    """One RECHECK (cond) { ... } part of an If."""
    cond: Node
    body: Block


@dataclass
class If(Node):
    cond: Node
    then: Block
    elifs: list[Elif] = field(default_factory=list)
    else_: Block | None = None


@dataclass
class Repeat(Node):
    cond: Node
    body: Block


@dataclass
class Count(Node):
    init: Node                                             # VarDecl (declares the loop variable) or Assign
    cond: Node
    update: Assign
    body: Block


@dataclass
class Exit(Node):
    pass


@dataclass
class Skip(Node):
    pass


@dataclass
class AcademicCall(Node):
    command: str                                           # SEARCH_UNIVERSITY, FIND_COURSE, ...
    args: list[Node] = field(default_factory=list)

    def summary(self) -> str:
        return f"AcademicCall {self.command}({len(self.args)} args)"


# ------------------------------------------------------------------ expressions
@dataclass
class BinaryOp(Node):
    op: str                                                # ADD, SUBTRACT, ..., EQ, ..., ALL, ANY
    left: Node
    right: Node

    def summary(self) -> str:
        return f"BinaryOp {self.op}"


@dataclass
class UnaryOp(Node):
    op: str                                                # NOT or MINUS
    operand: Node

    def summary(self) -> str:
        return f"UnaryOp {self.op}"


@dataclass
class Literal(Node):
    type: str                                              # INT_LIT, DEC_LIT, STR_LIT, CHAR_LIT, TRUE, FALSE
    value: object                                          # int, str (DEC_LIT keeps its exact text), bool
    lexeme: str = ""

    def summary(self) -> str:
        return f"Literal {self.type} {self.lexeme}"


@dataclass
class VarRef(Node):
    name: str

    def summary(self) -> str:
        return f"VarRef {self.name}"


@dataclass
class ArrayRef(Node):
    name: str
    index: Node

    def summary(self) -> str:
        return f"ArrayRef {self.name}[...]"


@dataclass
class Length(Node):
    name: str
    name_pos: tuple[int, int] = (0, 0)                    # line:col of the name itself

    def summary(self) -> str:
        return f"Length {self.name}"


def source_text(e: Node) -> str:
    """An expression written back in Nexa syntax, fully parenthesised where operators nest:
    'marks ADD (bonus MULTIPLY 2)'. Used by the `types` report and the TAC listing."""
    def inner(x: Node) -> str:
        return f"({source_text(x)})" if isinstance(x, (BinaryOp,)) else source_text(x)
    if isinstance(e, Literal):
        return e.lexeme or str(e.value)
    if isinstance(e, VarRef):
        return e.name
    if isinstance(e, ArrayRef):
        return f"{e.name}[{source_text(e.index)}]"
    if isinstance(e, Length):
        return f"LENGTH({e.name})"
    if isinstance(e, Call):
        return f"{e.name}({', '.join(source_text(a) for a in e.args)})"
    if isinstance(e, AcademicCall):
        return f"{e.command}({', '.join(source_text(a) for a in e.args)})"
    if isinstance(e, BinaryOp):
        return f"{inner(e.left)} {e.op} {inner(e.right)}"
    if isinstance(e, UnaryOp):
        return ("NOT " if e.op == "NOT" else "-") + inner(e.operand)
    return e.summary()
