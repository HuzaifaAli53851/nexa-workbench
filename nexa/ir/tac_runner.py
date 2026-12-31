"""A three-address code interpreter (used by the tests, and reused for Phase 5).

The machine is the textbook's: a program counter over the instruction list, a store for the global
names, one activation record (frame) per call for the locals and parameters (section 7.2), and a
parameter list filled by `param` and consumed by `call`. Arrays are blocks of `size` elements
addressed by byte offset (offset / width = the element number, section 6.4.3).

Input is given as a list (ACCEPT reads the next value). Academic commands use the fixed dataset of
nexa/ir/academic_data.py. A run that goes wrong stops with a RUNTIME diagnostic and its source line.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from ..semantic import types as T
from .academic_data import ACADEMIC_COMMANDS, run_command
from .tac import Const, Name, TacProgram, Temp, apply_binary, apply_relop, convert, show

MAX_STEPS = 200_000


class TacRuntimeError(Exception):
    def __init__(self, message: str, line: int):
        super().__init__(message)
        self.message, self.line = message, line

    def __str__(self) -> str:
        return f"RUNTIME line {self.line}: {self.message}"


@dataclass
class RunOutput:
    output: list[str] = field(default_factory=list)
    error: TacRuntimeError | None = None
    steps: int = 0

    @property
    def text(self) -> str:
        return "\n".join(self.output)


def parse_input(value: str, type_: str):
    """An ACCEPT value as the target's type."""
    s = str(value).strip()
    try:
        if type_ == T.NUM:
            return int(s)
        if type_ == T.DEC:
            return float(s)
        if type_ == T.PRECISE:
            return Decimal(s)
        if type_ == T.FLAG:
            if s.upper() in ("TRUE", "FALSE"):
                return s.upper() == "TRUE"
            raise ValueError
        if type_ == T.LETTER:
            if len(s) != 1:
                raise ValueError
            return s
        return s
    except (ValueError, InvalidOperation):
        raise ValueError(f"the input {s!r} is not a {type_} value") from None


class _Frame:
    def __init__(self):
        self.names: dict[int, object] = {}
        self.temps: dict[int, object] = {}


class TacMachine:
    def __init__(self, program: TacProgram, inputs: list | None = None):
        self.prog = program
        self.code = program.instrs
        self.inputs = list(inputs or [])
        self.out: list[str] = []
        self.globals = _Frame()
        self.steps = 0
        self.at_label = {id(x.label): i for i, x in enumerate(self.code) if x.op == "label"}
        self.func_at = {x.name: i for i, x in enumerate(self.code) if x.op == "func"}

    # ---------------------------------------------------------------- storage
    def _home(self, sym, frame: _Frame) -> _Frame:
        return frame if (sym.scope is not None and sym.scope.function is not None) else self.globals

    def _array(self, a: Name, frame: _Frame, line: int) -> list:
        home = self._home(a.sym, frame)
        if id(a.sym) not in home.names:
            home.names[id(a.sym)] = [None] * (a.sym.size or 0)
        return home.names[id(a.sym)]

    def get(self, a, frame: _Frame, line: int):
        if isinstance(a, Const):
            return a.value
        if isinstance(a, Temp):
            return frame.temps[a.n]
        if isinstance(a, Name):
            home = self._home(a.sym, frame)
            if id(a.sym) not in home.names or home.names[id(a.sym)] is None:
                raise TacRuntimeError(f"'{a.sym.name}' is read before it has a value", line)
            return home.names[id(a.sym)]
        raise TypeError(a)

    def set(self, a, value, frame: _Frame) -> None:
        if isinstance(a, Temp):
            frame.temps[a.n] = value
        else:
            self._home(a.sym, frame).names[id(a.sym)] = value

    def _element(self, a: Name, offset, line: int) -> int:
        width = T.WIDTH[a.sym.type]
        k = offset // width
        if not 0 <= k < (a.sym.size or 0):
            raise TacRuntimeError(f"index {k} is outside the array '{a.sym.name}' (0 .. {a.sym.size - 1})", line)
        return k

    # ---------------------------------------------------------------- execution
    def run(self) -> RunOutput:
        res = RunOutput(self.out)
        try:
            self._execute(0, self.globals, [], main=True)
        except TacRuntimeError as e:
            res.error = e
        res.steps = self.steps
        return res

    def _execute(self, pc: int, frame: _Frame, params: list, main: bool = False):
        """Run from pc until `return` / `endfunc` (a function) or the first `func` (the main program)."""
        pending: list = []                 # param values for the next call
        code = self.code
        while pc < len(code):
            x = code[pc]
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise TacRuntimeError(f"stopped after {MAX_STEPS} instructions (an endless loop?)", x.line)
            op = x.op
            pc += 1
            if op == "label":
                continue
            if op == "func":
                if main:
                    return None
                continue
            if op == "endfunc":
                return None
            g = lambda a: self.get(a, frame, x.line)        # noqa: E731
            try:
                if op == "binop":
                    self.set(x.result, apply_binary(x.oper, g(x.arg1), g(x.arg2)), frame)
                elif op == "unop":
                    self.set(x.result, -g(x.arg1), frame)
                elif op == "copy":
                    self.set(x.result, g(x.arg1), frame)
                elif op == "conv":
                    self.set(x.result, convert(g(x.arg1), x.oper), frame)
                elif op == "goto":
                    pc = self.at_label[id(x.label)]
                elif op == "if":
                    if apply_relop(x.oper, g(x.arg1), g(x.arg2)):
                        pc = self.at_label[id(x.label)]
                elif op == "iftrue":
                    if g(x.arg1):
                        pc = self.at_label[id(x.label)]
                elif op == "iffalse":
                    if not g(x.arg1):
                        pc = self.at_label[id(x.label)]
                elif op == "param":
                    pending.append(g(x.arg1))
                elif op == "call":
                    args, pending = pending[len(pending) - x.n:], pending[:len(pending) - x.n]
                    value = self._call(x, args)
                    if x.result is not None:
                        self.set(x.result, value, frame)
                elif op == "return":
                    return g(x.arg1) if x.arg1 is not None else None
                elif op == "index_get":
                    arr = self._array(x.arg1, frame, x.line)
                    k = self._element(x.arg1, g(x.arg2), x.line)
                    if arr[k] is None:
                        raise TacRuntimeError(f"'{x.arg1.sym.name}[{k}]' is read before it has a value", x.line)
                    self.set(x.result, arr[k], frame)
                elif op == "index_set":
                    arr = self._array(x.result, frame, x.line)
                    arr[self._element(x.result, g(x.arg1), x.line)] = g(x.arg2)
                elif op == "read":
                    if not self.inputs:
                        raise TacRuntimeError("ACCEPT needs an input value, but there are no more inputs", x.line)
                    target_type = x.result.type
                    try:
                        value = parse_input(self.inputs.pop(0), target_type)
                    except ValueError as e:
                        raise TacRuntimeError(str(e), x.line) from None
                    self.set(x.result, value, frame)
                elif op == "print":
                    self.out.append(show(g(x.arg1)))
                else:
                    raise TacRuntimeError(f"unknown instruction {x}", x.line)
            except ZeroDivisionError as e:
                raise TacRuntimeError(str(e), x.line) from None
        return None

    def _call(self, x, args: list):
        if x.name in ACADEMIC_COMMANDS:
            return run_command(x.name, args, self.out)
        start = self.func_at[x.name]
        frame = _Frame()
        for name, value in zip(self.code[start].params, args):
            frame.names[id(name.sym)] = value
        return self._execute(start + 1, frame, args)


def run_tac(program: TacProgram, inputs: list | None = None) -> RunOutput:
    return TacMachine(program, inputs).run()
