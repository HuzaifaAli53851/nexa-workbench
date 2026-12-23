"""Concrete parse tree shared by all parser methods."""
from __future__ import annotations

from dataclasses import dataclass, field

from .tokens import Token


@dataclass
class ParseNode:
    symbol: str
    token: Token | None = None          # set for terminal leaves
    children: list["ParseNode"] = field(default_factory=list)
    is_epsilon: bool = False

    @property
    def label(self) -> str:
        if self.is_epsilon:
            return "ε"
        if self.token is not None:
            return f"{self.symbol}  '{self.token.lexeme}'"
        return self.symbol

    def render(self, prefix: str = "", is_last: bool = True, root: bool = True) -> str:
        """ASCII tree for terminal output."""
        lines = [self.label if root else prefix + ("└── " if is_last else "├── ") + self.label]
        child_prefix = "" if root else prefix + ("    " if is_last else "│   ")
        for i, c in enumerate(self.children):
            lines.append(c.render(child_prefix, i == len(self.children) - 1, False))
        return "\n".join(lines)

    def count(self) -> int:
        return 1 + sum(c.count() for c in self.children)
