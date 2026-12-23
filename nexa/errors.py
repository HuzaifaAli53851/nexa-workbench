"""Diagnostics shared by all compiler phases."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Diagnostic:
    phase: str      # LEXICAL | SYNTAX | GRAMMAR | SEMANTIC | RUNTIME
    message: str
    line: int = 0
    column: int = 0

    def __str__(self) -> str:
        where = f" at line {self.line}, column {self.column}" if self.line else ""
        return f"{self.phase} ERROR{where}: {self.message}"


class NexaError(Exception):
    def __init__(self, diagnostic: Diagnostic):
        super().__init__(str(diagnostic))
        self.diagnostic = diagnostic
