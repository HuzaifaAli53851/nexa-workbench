"""Token definitions for Nexa (grammar v2.1).

The token *type* is the terminal name used in the grammar (e.g. ``NUM``,
``ID``, ``TERMINATOR``). The token *category* is a coarser label used only
for display (e.g. ``DATA_TYPE``, ``KEYWORD``), matching the style of the
specification section 14.3: ``(DATA_TYPE, NUM)``.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Reserved words -> display category.  Every word here is a reserved word and
# its token type is the word itself.
# ---------------------------------------------------------------------------
KEYWORD_CATEGORIES: dict[str, str] = {}


def _add(category: str, words: str) -> None:
    for w in words.split():
        KEYWORD_CATEGORIES[w] = category


_add("PROGRAM", "BEGIN FINISH")
_add("DATA_TYPE", "NUM DEC PRECISE TEXT LETTER FLAG")
_add("VOID_TYPE", "EMPTY")
_add("IO", "SHOW ACCEPT")
_add("CONDITION", "CHECK RECHECK OTHERWISE")
_add("LOOP", "REPEAT COUNT EXIT SKIP")
_add("FUNCTION", "TASK GIVE")
_add("BOOLEAN", "TRUE FALSE")
_add("LOGICAL_OP", "ALL ANY NOT")
_add("RELATIONAL_OP", "EQ NE GT LT GE LE")
_add("ARITHMETIC_OP", "ADD SUBTRACT MULTIPLY DIVIDE MOD")
_add("ARRAY", "ARRAY LENGTH")
_add("ACADEMIC", "SEARCH_UNIVERSITY FIND_COURSE CHECK_ELIGIBILITY FIND_SCHOLARSHIP")

RESERVED_WORDS = frozenset(KEYWORD_CATEGORIES)

# ---------------------------------------------------------------------------
# Non-keyword token types -> display category.
# ---------------------------------------------------------------------------
SYMBOL_CATEGORIES: dict[str, str] = {
    "ID": "IDENTIFIER",
    "INT_LIT": "INTEGER",
    "DEC_LIT": "DECIMAL",
    "STR_LIT": "STRING",
    "CHAR_LIT": "CHARACTER",
    "ASSIGN": "ASSIGN",
    "TERMINATOR": "TERMINATOR",
    "SEMICOLON": "SEPARATOR",
    "MINUS": "UNARY_MINUS",
    "LPAREN": "DELIMITER",
    "RPAREN": "DELIMITER",
    "LBRACE": "DELIMITER",
    "RBRACE": "DELIMITER",
    "LBRACKET": "DELIMITER",
    "RBRACKET": "DELIMITER",
    "COMMA": "DELIMITER",
    "EOF": "END",
}

# Single-character delimiters recognised directly from the start state.
SINGLE_CHAR_TOKENS: dict[str, str] = {
    "(": "LPAREN",
    ")": "RPAREN",
    "{": "LBRACE",
    "}": "RBRACE",
    "[": "LBRACKET",
    "]": "RBRACKET",
    ",": "COMMA",
    ";": "SEMICOLON",
    "-": "MINUS",
}

ALL_TOKEN_TYPES = frozenset(RESERVED_WORDS) | frozenset(SYMBOL_CATEGORIES)

END_MARKER = "$"  # how EOF is written in parse tables / stacks


def category_of(token_type: str) -> str:
    return KEYWORD_CATEGORIES.get(token_type) or SYMBOL_CATEGORIES.get(token_type, "UNKNOWN")


@dataclass(frozen=True)
class Token:
    type: str          # terminal name used by the grammar
    lexeme: str        # exact source text
    line: int          # 1-based
    column: int        # 1-based
    value: object = None  # decoded literal value (int, str, ...) where relevant

    @property
    def category(self) -> str:
        return category_of(self.type)

    @property
    def terminal(self) -> str:
        """Name of this token as a grammar terminal ('$' for EOF)."""
        return END_MARKER if self.type == "EOF" else self.type

    def __str__(self) -> str:  # matches spec style: (DATA_TYPE, NUM)
        return f"({self.category}, {self.lexeme})"


# Textbook token form, shared by the Stream view, the DFA line summary and the DFA simulator.
# Only these token types carry information beyond their type, so only they show a lexeme.
# For a keyword or symbol the type already says everything (<BEGIN>, <ASSIGN>, <TERMINATOR>).
LEXEME_TOKEN_TYPES = frozenset({"ID", "INT_LIT", "DEC_LIT", "STR_LIT", "CHAR_LIT"})


def token_pair(tok) -> str:
    """One token in textbook form: <ID, marks>, <INT_LIT, 85>; keywords and symbols <BEGIN>, <ASSIGN>; <EOF>."""
    return f"<{tok.type}, {tok.lexeme}>" if tok.type in LEXEME_TOKEN_TYPES else f"<{tok.type}>"
