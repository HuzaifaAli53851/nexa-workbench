"""Student-facing syntax-error helpers shared by the parse drivers.

The LR driver uses these functions. The LL(1) driver (nexa/parsers/ll1.py) still
has its own copy of the same two hint rules, because that file is frozen for
this milestone. tests/test_lr_driver.py checks that both produce identical text.
"""
from __future__ import annotations

from ..tokens import END_MARKER, Token


def describe_token(tok: Token) -> str:
    """'end of input' for EOF, otherwise e.g. "NUM 'NUM'"."""
    return "end of input" if tok.type == "EOF" else f"{tok.type} '{tok.lexeme}'"


def syntax_hint(expected: list[str], lookahead: str) -> str:
    """A hint suffix for a syntax error, or '' if no rule applies.

    expected  : terminals the parser could accept at this point
    lookahead : the terminal actually found ('$' for end of input)
    """
    if "TERMINATOR" in expected and lookahead != "TERMINATOR":
        return "  (hint: missing '/' at the end of the previous statement?)"
    if "RBRACE" in expected and lookahead in ("FINISH", END_MARKER):
        return "  (hint: a block is missing its closing '}')"
    return ""
