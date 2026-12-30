"""Declaration checks over the AST: builds the symbol table and reports SEMANTIC diagnostics.

Rules (docs/GRAMMAR_v2.1.md section 6). Type checking is a later milestone and is not done here.

Errors
  * undeclared identifier
  * redeclaration in the same scope
  * use before declaration (the name is declared later in a scope that encloses the use;
    this includes calling a function declared further down: there are no forward calls)
  * an array used without an index, an index on something that is not an array
  * LENGTH on something that is not an array
  * calling something that is not a function, a function used as a variable
  * wrong number of arguments (user functions and academic commands)
  * GIVE outside a function; GIVE with a value in an EMPTY function; GIVE without a value
    in a function that returns a type
  * EXIT / SKIP outside REPEAT or COUNT
  * a function that calls itself (v2.1 has no recursion, section 6.3)
  * an array size below 1 (section 6.4)
Warnings
  * a variable read before any assignment, when that is visible in straight-line code
    (no loop between the read and the declaration, and no assignment anywhere before it)
  * a declaration that shadows a name of an enclosing scope

Scopes: global > one per function (its parameters and the top level of its body) > one per
block (CHECK, RECHECK, OTHERWISE, REPEAT and COUNT bodies), and one per COUNT header (the
loop variable), which encloses the COUNT body.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import ast_nodes as A
from ..errors import Diagnostic
from .symbols import (ARRAY, CALL, FUNCTION, PARAMETER, READ, VARIABLE, WRITE, Scope, Symbol, SymbolTable,
                      Use)

PHASE = "SEMANTIC"

# Academic commands: argument names and return type (GRAMMAR_v2.1.md section 6.9)
ACADEMIC_SIGNATURES: dict[str, tuple[tuple[str, ...], str]] = {
    "SEARCH_UNIVERSITY": (("TEXT location",), "NUM"),
    "FIND_COURSE": (("TEXT name",), "NUM"),
    "FIND_SCHOLARSHIP": (("TEXT category",), "NUM"),
    "CHECK_ELIGIBILITY": (("NUM|DEC marks", "NUM|DEC minimum"), "FLAG"),
}


@dataclass
class SemanticResult:
    table: SymbolTable
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if not d.is_warning]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.is_warning]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class _Pending:
    """A name that was not visible where it was used; resolved at the end."""
    name: str
    line: int
    col: int
    kind: str
    scope: Scope


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


class Analyzer:
    def __init__(self):
        self.table = SymbolTable()
        self.diags: list[Diagnostic] = []
        self.pending: list[_Pending] = []
        self.warned_unassigned: set[int] = set()

    # ------------------------------------------------------------------ reporting
    def error(self, line: int, col: int, message: str) -> None:
        self.diags.append(Diagnostic(PHASE, message, line, col))

    def warning(self, line: int, col: int, message: str) -> None:
        self.diags.append(Diagnostic(PHASE, message, line, col, severity="warning"))

    # ------------------------------------------------------------------ entry
    def analyze(self, program: A.Program) -> SemanticResult:
        g = self.table.global_scope
        for item in program.items:
            if isinstance(item, A.FunctionDecl):
                self.function(item, g)
            else:
                self.stmt(item, g)
        self.resolve_pending()
        self.diags.sort(key=lambda d: (d.line, d.column, d.is_warning))
        return SemanticResult(self.table, self.diags)

    # ------------------------------------------------------------------ declarations
    def declare(self, scope: Scope, sym: Symbol) -> Symbol | None:
        first = scope.lookup_local(sym.name)
        if first is not None:
            what = "a parameter" if first.kind == PARAMETER else f"a {first.kind}"
            self.error(sym.line, sym.col, f"'{sym.name}' is already declared in this scope "
                                          f"({what}, at line {first.line}, column {first.col})")
            return None
        outer = scope.parent.lookup(sym.name) if scope.parent else None
        if outer is not None:
            self.warning(sym.line, sym.col, f"'{sym.name}' shadows the {outer.kind} '{outer.name}' declared in "
                                            f"scope '{outer.scope_name}' at line {outer.line}, column {outer.col}")
        scope.add(sym)
        return sym

    def function(self, fn: A.FunctionDecl, scope: Scope) -> None:
        line, col = fn.name_pos
        sym = Symbol(fn.name, FUNCTION, fn.return_type, line, col,
                     params=[(p.type, p.name) for p in fn.params])
        self.declare(scope, sym)
        fscope = self.table.new_scope(f"function {fn.name}", "function", scope, line, col)
        fscope.function = sym
        for p in fn.params:
            pl, pc = p.name_pos
            psym = Symbol(p.name, PARAMETER, p.type, pl, pc, initialized=True)
            psym.assigned = True
            self.declare(fscope, psym)
        for s in fn.body.stmts:            # the body's top level shares the function scope
            self.stmt(s, fscope)

    def block(self, block: A.Block, parent: Scope, label: str, loop: bool = False) -> None:
        scope = self.table.new_scope(f"{label} block @{block.line}:{block.col}", "block", parent,
                                     block.line, block.col, loop)
        for s in block.stmts:
            self.stmt(s, scope)

    # ------------------------------------------------------------------ statements
    def stmt(self, s: A.Node, scope: Scope) -> None:
        if isinstance(s, A.VarDecl):
            if s.init is not None:
                self.expr(s.init, scope)
            line, col = s.name_pos
            sym = Symbol(s.name, VARIABLE, s.type, line, col, initialized=s.init is not None)
            sym.assigned = s.init is not None
            self.declare(scope, sym)
        elif isinstance(s, A.ArrayDecl):
            line, col = s.name_pos
            if s.size < 1:
                self.error(line, col, f"array '{s.name}' must have at least 1 element, not {s.size}")
            self.declare(scope, Symbol(s.name, ARRAY, s.type, line, col, size=s.size, initialized=False))
        elif isinstance(s, A.Assign):
            self.expr(s.value, scope)
            self.use_name(s.name, s.line, s.col, WRITE, scope)
        elif isinstance(s, A.ArrayAssign):
            self.expr(s.index, scope)
            self.expr(s.value, scope)
            self.use_name(s.name, s.line, s.col, WRITE, scope, indexed=True)
        elif isinstance(s, A.Call):
            self.call(s, scope)
        elif isinstance(s, A.Input):
            t = s.target
            if isinstance(t, A.ArrayRef):
                self.expr(t.index, scope)
                self.use_name(t.name, t.line, t.col, WRITE, scope, indexed=True)
            else:
                self.use_name(t.name, t.line, t.col, WRITE, scope)
        elif isinstance(s, A.Output):
            self.expr(s.value, scope)
        elif isinstance(s, A.Return):
            self.give(s, scope)
        elif isinstance(s, A.If):
            self.expr(s.cond, scope)
            self.block(s.then, scope, "CHECK")
            for e in s.elifs:
                self.expr(e.cond, scope)
                self.block(e.body, scope, "RECHECK")
            if s.else_ is not None:
                self.block(s.else_, scope, "OTHERWISE")
        elif isinstance(s, A.Repeat):
            self.expr(s.cond, scope)
            self.block(s.body, scope, "REPEAT", loop=True)
        elif isinstance(s, A.Count):
            header = self.table.new_scope(f"COUNT header @{s.line}:{s.col}", "count", scope, s.line, s.col, loop=True)
            self.stmt(s.init, header)
            self.expr(s.cond, header)
            self.stmt(s.update, header)
            self.block(s.body, header, "COUNT")
        elif isinstance(s, (A.Exit, A.Skip)):
            word = "EXIT" if isinstance(s, A.Exit) else "SKIP"
            if not scope.in_loop:
                self.error(s.line, s.col, f"{word} is only allowed inside a REPEAT or COUNT loop")
        elif isinstance(s, A.AcademicCall):
            self.academic(s, scope)
        else:
            raise ValueError(f"unexpected statement {s.kind}")

    def give(self, s: A.Return, scope: Scope) -> None:
        if s.value is not None:
            self.expr(s.value, scope)
        fn = scope.function
        if fn is None:
            self.error(s.line, s.col, "GIVE is only allowed inside a TASK (function), not at the top level")
        elif fn.type == "EMPTY" and s.value is not None:
            self.error(s.line, s.col, f"'{fn.name}' is an EMPTY function, so GIVE cannot return a value: "
                                      f"write GIVE/")
        elif fn.type != "EMPTY" and s.value is None:
            self.error(s.line, s.col, f"'{fn.name}' must return a {fn.type} value: write GIVE value/, "
                                      f"not GIVE/")

    # ------------------------------------------------------------------ expressions
    def expr(self, e: A.Node, scope: Scope) -> None:
        if isinstance(e, A.Literal):
            return
        if isinstance(e, A.VarRef):
            self.use_name(e.name, e.line, e.col, READ, scope)
        elif isinstance(e, A.ArrayRef):
            self.expr(e.index, scope)
            self.use_name(e.name, e.line, e.col, READ, scope, indexed=True)
        elif isinstance(e, A.Length):
            line, col = e.name_pos
            sym = self.use_name(e.name, line, col, READ, scope, as_length=True)
            if sym is not None and sym.kind != ARRAY:
                self.error(line, col, f"LENGTH needs an array, but '{e.name}' is a {sym.kind}")
        elif isinstance(e, A.Call):
            self.call(e, scope)
        elif isinstance(e, A.AcademicCall):
            self.academic(e, scope)
        elif isinstance(e, A.BinaryOp):
            self.expr(e.left, scope)
            self.expr(e.right, scope)
        elif isinstance(e, A.UnaryOp):
            self.expr(e.operand, scope)
        else:
            raise ValueError(f"unexpected expression {e.kind}")

    def call(self, c: A.Call, scope: Scope) -> None:
        for a in c.args:
            self.expr(a, scope)
        sym = self.use_name(c.name, c.line, c.col, CALL, scope)
        if sym is None:
            return
        if sym.kind != FUNCTION:
            self.error(c.line, c.col, f"'{c.name}' is a {sym.kind}, not a function, so it cannot be called")
            return
        if scope.function is sym:
            self.error(c.line, c.col, f"'{c.name}' calls itself: recursion is not allowed in Nexa v2.1")
        want, got = len(sym.params or []), len(c.args)
        if want != got:
            self.error(c.line, c.col, f"'{c.name}' takes {_plural(want, 'argument')} "
                                      f"but {_plural(got, 'argument')} {'was' if got == 1 else 'were'} given")

    def academic(self, c: A.AcademicCall, scope: Scope) -> None:
        for a in c.args:
            self.expr(a, scope)
        params, _ = ACADEMIC_SIGNATURES[c.command]
        if len(params) != len(c.args):
            got = len(c.args)
            self.error(c.line, c.col, f"{c.command} takes {_plural(len(params), 'argument')} "
                                      f"({', '.join(params)}) but {_plural(got, 'argument')} "
                                      f"{'was' if got == 1 else 'were'} given")

    # ------------------------------------------------------------------ name resolution
    def use_name(self, name: str, line: int, col: int, kind: str, scope: Scope,
                 indexed: bool = False, as_length: bool = False) -> Symbol | None:
        sym = scope.lookup(name)
        if sym is None:
            self.pending.append(_Pending(name, line, col, kind, scope))
            return None
        sym.uses.append(Use(line, col, kind))
        if kind == CALL or as_length:
            return sym
        if indexed:
            if sym.kind != ARRAY:
                self.error(line, col, f"'{name}' is a {sym.kind}, not an array, so it cannot be indexed "
                                      f"with [...]")
            return sym
        if sym.kind == ARRAY:
            self.error(line, col, f"array '{name}' is used without an index: write {name}[i] "
                                  f"(LENGTH({name}) gives its size)")
        elif sym.kind == FUNCTION:
            self.error(line, col, f"'{name}' is a function, not a variable: call it as {name}(...)")
        elif kind == WRITE:
            sym.assigned = True
        elif kind == READ:
            self.check_assigned(sym, line, col, scope)
        return sym

    def check_assigned(self, sym: Symbol, line: int, col: int, scope: Scope) -> None:
        """Warn when a variable is read and no assignment to it has been seen before, unless a loop
        lies between the read and the declaration (a later iteration may have assigned it)."""
        if sym.kind != VARIABLE or sym.assigned or id(sym) in self.warned_unassigned:
            return
        for s in scope.ancestors():
            if s is sym.scope:
                break
            if s.loop:
                return
        self.warned_unassigned.add(id(sym))
        self.warning(line, col, f"'{sym.name}' is read before any value is assigned to it "
                                f"(declared at line {sym.line} without a value)")

    def resolve_pending(self) -> None:
        for p in self.pending:
            later = [s for s in self.table.symbols() if s.name == p.name and s.scope in p.scope.ancestors()
                     and (s.line, s.col) > (p.line, p.col)]
            if later:
                decl = later[0]
                decl.uses.append(Use(p.line, p.col, p.kind))
                self.error(p.line, p.col, f"'{p.name}' is used before its declaration "
                                          f"(declared later at line {decl.line}, column {decl.col})")
            else:
                self.error(p.line, p.col, f"undeclared identifier '{p.name}': it is not declared in this "
                                          f"scope or in any enclosing scope")
        for s in self.table.symbols():
            s.uses.sort(key=lambda u: (u.line, u.col))


def analyze(program: A.Program) -> SemanticResult:
    return Analyzer().analyze(program)
