"""Scopes and the symbol table.

Scopes nest with parent links: global (level 0) > one per function > one per block, and one for
each COUNT header (the loop variable lives there; the loop body is a block inside it).
lookup() walks outward from a scope to the global scope.
"""
from __future__ import annotations

from dataclasses import dataclass, field

VARIABLE, ARRAY, FUNCTION, PARAMETER = "variable", "array", "function", "parameter"
READ, WRITE, CALL = "read", "write", "call"
_USE_MARK = {READ: "r", WRITE: "w", CALL: "call"}


@dataclass
class Use:
    line: int
    col: int
    kind: str                       # read | write | call

    def __str__(self) -> str:
        return f"{self.line}:{self.col} {_USE_MARK[self.kind]}"


@dataclass(eq=False)
class Symbol:
    name: str
    kind: str                       # variable | array | function | parameter
    type: str                       # data type; element type of an array; return type of a function
    line: int                       # declared at (the name itself)
    col: int
    scope: "Scope | None" = None
    size: int | None = None         # arrays
    params: list[tuple[str, str]] | None = None   # functions: (type, name)
    initialized: bool | None = None  # given a value at its declaration (None: not applicable)
    uses: list[Use] = field(default_factory=list)
    width: int | None = None        # bytes (types.WIDTH); a function: the size of its locals
    offset: int | None = None       # relative address in its function's (or the global) storage
    assigned: bool = field(default=False, repr=False)   # analysis state: an assignment has been seen

    @property
    def scope_name(self) -> str:
        return self.scope.name if self.scope else ""

    @property
    def level(self) -> int:
        return self.scope.level if self.scope else 0

    @property
    def declared(self) -> str:
        return f"{self.line}:{self.col}"

    @property
    def size_or_params(self) -> str:
        if self.kind == ARRAY:
            return str(self.size)
        if self.kind == FUNCTION:
            return "(" + ", ".join(f"{t} {n}" for t, n in self.params or []) + ")"
        return ""

    @property
    def init_text(self) -> str:
        return "-" if self.initialized is None else ("yes" if self.initialized else "no")

    @property
    def used_at(self) -> str:
        return ", ".join(str(u) for u in self.uses)

    def positions(self) -> list[tuple[int, int, int]]:
        """(line, col, length) of the declaration and of every use, for highlighting."""
        n = len(self.name)
        return [(self.line, self.col, n)] + [(u.line, u.col, n) for u in self.uses]


@dataclass(eq=False)
class Scope:
    name: str                       # global | function NAME | CHECK block @L:C | COUNT header @L:C ...
    kind: str                       # global | function | block | count
    level: int
    parent: "Scope | None" = None
    line: int = 0
    col: int = 0
    loop: bool = False              # REPEAT body or COUNT header: EXIT / SKIP allowed inside
    function: Symbol | None = None  # the function this scope belongs to (None at top level)
    symbols: dict[str, Symbol] = field(default_factory=dict)
    children: list["Scope"] = field(default_factory=list)

    def lookup_local(self, name: str) -> Symbol | None:
        return self.symbols.get(name)

    def lookup(self, name: str) -> Symbol | None:
        s: Scope | None = self
        while s is not None:
            if name in s.symbols:
                return s.symbols[name]
            s = s.parent
        return None

    def ancestors(self) -> list["Scope"]:
        """This scope and every enclosing one, innermost first."""
        out, s = [], self
        while s is not None:
            out.append(s)
            s = s.parent
        return out

    @property
    def in_loop(self) -> bool:
        return any(s.loop for s in self.ancestors())

    @property
    def path(self) -> str:
        return " > ".join(s.name for s in reversed(self.ancestors()))

    def add(self, sym: Symbol) -> None:
        sym.scope = self
        self.symbols[sym.name] = sym


class SymbolTable:
    def __init__(self):
        self.global_scope = Scope("global", "global", 0)
        self.scopes: list[Scope] = [self.global_scope]

    def new_scope(self, name: str, kind: str, parent: Scope, line: int, col: int,
                  loop: bool = False) -> Scope:
        s = Scope(name, kind, parent.level + 1, parent, line, col, loop, parent.function)
        parent.children.append(s)
        self.scopes.append(s)
        return s

    def symbols(self, scope: Scope | None = None, recursive: bool = True) -> list[Symbol]:
        """Symbols in declaration order: all of them, or one scope (and, if recursive, its inner scopes)."""
        if scope is None:
            scopes = self.scopes
        elif recursive:
            scopes = [s for s in self.scopes if scope in s.ancestors()]
        else:
            scopes = [scope]
        out = [sym for s in scopes for sym in s.symbols.values()]
        return sorted(out, key=lambda s: (s.line, s.col))

    def find(self, name: str) -> list[Symbol]:
        return [s for s in self.symbols() if s.name == name]

    def scope_lines(self) -> list[str]:
        """Indented scope tree: 'global (level 0): 3 symbols'."""
        out = []

        def walk(s: Scope, depth: int) -> None:
            where = f" @{s.line}:{s.col}" if s.line and "@" not in s.name else ""
            names = ", ".join(s.symbols) or "-"
            out.append(f"{'  ' * depth}{s.name}{where}  (level {s.level}): {names}")
            for c in s.children:
                walk(c, depth + 1)

        walk(self.global_scope, 0)
        return out


TABLE_HEADERS = ["Name", "Kind", "Type", "Width", "Offset", "Scope", "Level", "Declared", "Size/Params", "Init",
                 "Used at"]


def _num(v: int | None) -> str:
    return "" if v is None else str(v)


def symbol_row(s: Symbol) -> list[str]:
    return [s.name, s.kind, s.type, _num(s.width), _num(s.offset), s.scope_name, str(s.level), s.declared,
            s.size_or_params, s.init_text, s.used_at]
