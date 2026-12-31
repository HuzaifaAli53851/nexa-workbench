"""Nexa type rules (docs/GRAMMAR_v2.1.md section 6, confirmed defaults), shared by the type checker
(nexa/semantic/analyzer.py) and the SDD / three-address code (nexa/ir/).

* Numeric types widen implicitly NUM -> DEC -> PRECISE (assignment, arithmetic, arguments, GIVE);
  narrowing is an error.
* ADD SUBTRACT MULTIPLY DIVIDE: numeric operands, result = the wider type (DIVIDE on two NUMs is
  integer division). MOD: NUM only. TEXT ADD TEXT: concatenation. Nothing else on TEXT / LETTER.
* EQ NE: two equal types or two numeric types. GT LT GE LE: numeric (or LETTER vs LETTER). Result FLAG.
* ALL ANY NOT: FLAG operands. Unary MINUS: numeric.

Widths (bytes) for relative addresses in the symbol table, as in the textbook's storage layout
(Aho, Lam, Sethi, Ullman, section 6.3.4): NUM 4, DEC 8, PRECISE 16, LETTER 1, FLAG 1, TEXT 8 (a reference).
"""
from __future__ import annotations

NUM, DEC, PRECISE, TEXT, LETTER, FLAG, EMPTY = "NUM", "DEC", "PRECISE", "TEXT", "LETTER", "FLAG", "EMPTY"
NUMERIC_RANK = {NUM: 0, DEC: 1, PRECISE: 2}
WIDTH = {NUM: 4, DEC: 8, PRECISE: 16, LETTER: 1, FLAG: 1, TEXT: 8}
LITERAL_TYPE = {"INT_LIT": NUM, "DEC_LIT": DEC, "STR_LIT": TEXT, "CHAR_LIT": LETTER, "TRUE": FLAG, "FALSE": FLAG}

ARITHMETIC = ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "MOD")
EQUALITY = ("EQ", "NE")
ORDERING = ("GT", "LT", "GE", "LE")
RELATIONAL = EQUALITY + ORDERING
LOGICAL = ("ALL", "ANY")


def is_numeric(t: str | None) -> bool:
    return t in NUMERIC_RANK


def wider(a: str, b: str) -> str:
    """max(t1, t2) of the textbook's widening hierarchy."""
    return a if NUMERIC_RANK[a] >= NUMERIC_RANK[b] else b


def assignable(target: str, value: str) -> bool:
    """A value of type `value` may be stored where `target` is expected (equal, or widening)."""
    return value == target or (is_numeric(target) and is_numeric(value)
                               and NUMERIC_RANK[value] <= NUMERIC_RANK[target])


def binary_result(op: str, left: str, right: str) -> tuple[str | None, str]:
    """(result type, "") or (None, why the operands do not fit)."""
    if op in ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
        if is_numeric(left) and is_numeric(right):
            return wider(left, right), ""
        if op == "ADD" and left == TEXT and right == TEXT:
            return TEXT, ""
        if op == "ADD":
            return None, f"ADD adds two numbers or joins two TEXT values, not {left} and {right}"
        return None, f"{op} needs two numbers (NUM, DEC or PRECISE), not {left} and {right}"
    if op == "MOD":
        if left == NUM and right == NUM:
            return NUM, ""
        return None, f"MOD needs two NUM values, not {left} and {right}"
    if op in EQUALITY:
        if left == right or (is_numeric(left) and is_numeric(right)):
            return FLAG, ""
        return None, f"{op} compares two values of the same type (or two numbers), not {left} and {right}"
    if op in ORDERING:
        if (is_numeric(left) and is_numeric(right)) or (left == LETTER and right == LETTER):
            return FLAG, ""
        return None, f"{op} compares two numbers (or two LETTERs), not {left} and {right}"
    if op in LOGICAL:
        if left == FLAG and right == FLAG:
            return FLAG, ""
        return None, f"{op} needs two FLAG values, not {left} and {right}"
    raise ValueError(f"unknown operator {op}")


def unary_result(op: str, operand: str) -> tuple[str | None, str]:
    if op == "NOT":
        if operand == FLAG:
            return FLAG, ""
        return None, f"NOT needs a FLAG value, not {operand} (write NOT (a GT b), not NOT a GT b)"
    if op == "MINUS":
        if is_numeric(operand):
            return operand, ""
        return None, f"unary minus needs a number, not {operand}"
    raise ValueError(f"unknown operator {op}")
