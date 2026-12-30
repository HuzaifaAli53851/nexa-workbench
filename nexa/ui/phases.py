"""The compiler phases and tools shown in the sidebar and the phase bar: the ONE list to edit.

Pure Python (no Qt), so the CLI (`python -m nexa phases FILE`) can print the same names.
A phase with available=False is shown greyed out as "Coming soon".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Phase:
    number: int
    name: str            # full name: page title, tooltips
    short: str           # phase bar and sidebar label
    topics: str          # one line: what the phase covers
    available: bool = True
    coming_tabs: tuple[str, ...] = ()     # tabs of this phase that do not exist yet

    @property
    def key(self) -> str:
        return f"phase{self.number}"

    @property
    def glyph(self) -> str:
        return CIRCLED[self.number - 1]


CIRCLED = "①②③④⑤⑥⑦⑧⑨"

PHASES: list[Phase] = [
    Phase(1, "Lexical Analysis", "Lexical",
          "Tokens, lexical errors, the lexer DFA and its character-by-character simulation."),
    Phase(2, "Syntax Analysis", "Syntax",
          "Grammar, FIRST / FOLLOW, parsing tables, LR states, stack trace, parse tree and conflicts."),
    Phase(3, "Semantic Analysis & Intermediate Code", "Semantic & IC",
          "SDD, annotated parse tree, AST, symbol table -> three-address code.",
          coming_tabs=("Annotated Parse Tree", "Three-Address Code")),
    Phase(4, "TAC Forms & Backpatching", "TAC Forms",
          "Quadruples, triples, indirect triples and backpatching.", available=False),
    Phase(5, "Code Optimization", "Optimization",
          "Basic blocks, flow graph, loop detection and optimized three-address code.", available=False),
    Phase(6, "Code Generation", "Code Gen",
          "Target code generation (to be confirmed).", available=False),
]


@dataclass(frozen=True)
class Tool:
    key: str
    name: str
    glyph: str
    tip: str


TOOLS: list[Tool] = [
    Tool("lab", "Grammar Lab", "⊢", "Left recursion, non-determinism and ambiguity of a grammar"),
    Tool("simulator", "DFA Simulator", "▶", "Step through the lexer DFA character by character"),
]

COMING_SOON = "Coming soon"


def phase(number: int) -> Phase:
    return PHASES[number - 1]
