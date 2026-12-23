"""Table-driven DFA lexer for Nexa (grammar v2.1, spec section 14).

The DFA is defined explicitly as data (``TRANSITIONS`` / ``ACCEPTING``) so the
workbench can display it. The driver uses *maximal munch*: it follows
transitions while one exists, then

* emits a token if it stopped in an accepting state, or
* reports a LEXICAL error if it stopped in a non-accepting state
  (no back-tracking, so ``5.`` and ``12abc`` are errors, as the spec requires).

The ``//`` comment opener is recognised before the ``/`` terminator because
state SSLASH has a transition on '/' to SCOMMENT (spec section 9).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .errors import Diagnostic
from .tokens import RESERVED_WORDS, SINGLE_CHAR_TOKENS, Token

# ---------------------------------------------------------------------------
# Character classes
# ---------------------------------------------------------------------------
LETTER, DIGIT, DOT, DQUOTE, SQUOTE, BACKSLASH = "letter", "digit", "dot", "dquote", "squote", "backslash"
COLON, EQUALS, SLASH, MINUS, DELIM = "colon", "equals", "slash", "minus", "delim"
WS, NEWLINE, OTHER, EOF = "whitespace", "newline", "other", "eof"

CHAR_CLASSES = [LETTER, DIGIT, DOT, DQUOTE, SQUOTE, BACKSLASH, COLON, EQUALS,
                SLASH, MINUS, DELIM, WS, NEWLINE, OTHER, EOF]

_DELIM_CHARS = set("(){}[],;")


def char_class(ch: str) -> str:
    if ch == "":
        return EOF
    if ch.isascii() and (ch.isalpha() or ch == "_"):
        return LETTER
    if ch.isascii() and ch.isdigit():
        return DIGIT
    return {
        ".": DOT, '"': DQUOTE, "'": SQUOTE, "\\": BACKSLASH, ":": COLON,
        "=": EQUALS, "/": SLASH, "-": MINUS, " ": WS, "\t": WS, "\r": WS,
        "\n": NEWLINE,
    }.get(ch, DELIM if ch in _DELIM_CHARS else OTHER)


# ---------------------------------------------------------------------------
# DFA states (names follow spec section 14.2, with a few helper states)
# ---------------------------------------------------------------------------
STATE_DESCRIPTIONS = {
    "S0": "Start state; inspect next character",
    "SID": "Identifier or keyword candidate (checks reserved-word table)",
    "SINT": "Integer literal",
    "SDOT": "Decimal point read; a digit must follow",
    "SDEC": "Decimal literal",
    "SBADNUM": "Malformed number (letter or extra '.' attached to a number)",
    "SSTR": "Inside a double-quoted string",
    "SSTR_ESC": "Backslash read inside a string",
    "SSTR_END": "Closing double quote read",
    "SCHAR": "Opening single quote read",
    "SCHAR_ESC": "Backslash read inside a character literal",
    "SCHAR_BODY": "One character read; closing quote must follow",
    "SCHAR_END": "Closing single quote read",
    "SASSIGN": "':' read; '=' must follow to complete ':='",
    "SASSIGN_END": "':=' complete",
    "SSLASH": "'/' read: statement terminator unless another '/' follows",
    "SCOMMENT": "Inside a // comment until end of line",
    "SDELIM": "Single-character delimiter ( ) { } [ ] , ;",
    "SOP": "Operator symbol '-' (unary minus)",
    "SERR": "Invalid character",
}

_NOT_STR_END = [c for c in CHAR_CLASSES if c not in (DQUOTE, BACKSLASH, NEWLINE, EOF)]
_ANY_ON_LINE = [c for c in CHAR_CLASSES if c not in (NEWLINE, EOF)]

TRANSITIONS: dict[str, dict[str, str]] = {
    "S0": {LETTER: "SID", DIGIT: "SINT", DQUOTE: "SSTR", SQUOTE: "SCHAR",
           COLON: "SASSIGN", SLASH: "SSLASH", DELIM: "SDELIM", MINUS: "SOP",
           DOT: "SERR", BACKSLASH: "SERR", EQUALS: "SERR", OTHER: "SERR"},
    "SID": {LETTER: "SID", DIGIT: "SID"},
    "SINT": {DIGIT: "SINT", DOT: "SDOT", LETTER: "SBADNUM"},
    "SDOT": {DIGIT: "SDEC"},
    "SDEC": {DIGIT: "SDEC", LETTER: "SBADNUM", DOT: "SBADNUM"},
    "SBADNUM": {LETTER: "SBADNUM", DIGIT: "SBADNUM", DOT: "SBADNUM"},
    "SSTR": {**{c: "SSTR" for c in _NOT_STR_END}, BACKSLASH: "SSTR_ESC", DQUOTE: "SSTR_END"},
    "SSTR_ESC": {c: "SSTR" for c in _ANY_ON_LINE},
    "SSTR_END": {},
    "SCHAR": {**{c: "SCHAR_BODY" for c in _ANY_ON_LINE if c not in (SQUOTE, BACKSLASH)},
              BACKSLASH: "SCHAR_ESC"},
    "SCHAR_ESC": {c: "SCHAR_BODY" for c in _ANY_ON_LINE},
    "SCHAR_BODY": {SQUOTE: "SCHAR_END"},
    "SCHAR_END": {},
    "SASSIGN": {EQUALS: "SASSIGN_END"},
    "SASSIGN_END": {},
    "SSLASH": {SLASH: "SCOMMENT"},
    "SCOMMENT": {c: "SCOMMENT" for c in _ANY_ON_LINE},
    "SDELIM": {},
    "SOP": {},
    "SERR": {},
}

# Accepting state -> what it produces (None = discarded, e.g. comments)
ACCEPTING: dict[str, str | None] = {
    "SID": "ID_OR_KEYWORD",
    "SINT": "INT_LIT",
    "SDEC": "DEC_LIT",
    "SSTR_END": "STR_LIT",
    "SCHAR_END": "CHAR_LIT",
    "SASSIGN_END": "ASSIGN",
    "SSLASH": "TERMINATOR",
    "SCOMMENT": None,
    "SDELIM": "DELIMITER",
    "SOP": "MINUS",
}

# Error message when the DFA gets stuck in a non-accepting state.
_STUCK_MESSAGES = {
    "SDOT": "malformed decimal literal '{lex}': a digit must follow '.'",
    "SBADNUM": "malformed numeric literal '{lex}'",
    "SSTR": "unterminated string literal {lex}",
    "SSTR_ESC": "unterminated string literal {lex}",
    "SCHAR": "malformed character literal {lex}: must contain exactly one character",
    "SCHAR_ESC": "unterminated character literal {lex}",
    "SCHAR_BODY": "malformed character literal {lex}: missing closing ' or more than one character",
    "SASSIGN": "invalid symbol ':' (did you mean ':=' ?)",
    "SERR": "unexpected character '{lex}'",
}

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}


@dataclass
class TokenTrace:
    """DFA path followed to recognise one lexeme (for visualisation)."""
    lexeme: str
    line: int
    column: int
    states: list[str]
    result: str  # token type, 'COMMENT', or 'ERROR'


@dataclass
class LexResult:
    tokens: list[Token] = field(default_factory=list)
    errors: list[Diagnostic] = field(default_factory=list)
    traces: list[TokenTrace] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1

    def _peek(self) -> str:
        return self.src[self.pos] if self.pos < len(self.src) else ""

    def _advance(self) -> str:
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def tokenize(self) -> LexResult:
        result = LexResult()
        while True:
            # whitespace is skipped by the start state
            while char_class(self._peek()) in (WS, NEWLINE):
                self._advance()
            if self._peek() == "":
                result.tokens.append(Token("EOF", "", self.line, self.col))
                return result
            self._scan_one(result)

    def _scan_one(self, result: LexResult) -> None:
        start_line, start_col = self.line, self.col
        state = "S0"
        states = [state]
        lexeme: list[str] = []
        while True:
            nxt = TRANSITIONS[state].get(char_class(self._peek()))
            if nxt is None:
                break
            lexeme.append(self._advance())
            state = nxt
            states.append(state)
            if state == "SERR":  # consume exactly one bad character
                break
        text = "".join(lexeme)

        if state not in ACCEPTING:
            msg = _STUCK_MESSAGES.get(state, "invalid token '{lex}'").format(lex=text)
            result.errors.append(Diagnostic("LEXICAL", msg, start_line, start_col))
            result.traces.append(TokenTrace(text, start_line, start_col, states, "ERROR"))
            return

        kind = ACCEPTING[state]
        if kind is None:  # comment
            result.traces.append(TokenTrace(text, start_line, start_col, states, "COMMENT"))
            return

        value: object = None
        if kind == "ID_OR_KEYWORD":
            ttype = text if text in RESERVED_WORDS else "ID"
        elif kind == "DELIMITER" or kind == "MINUS":
            ttype = SINGLE_CHAR_TOKENS[text]
        elif kind == "INT_LIT":
            ttype, value = kind, int(text)
        elif kind == "DEC_LIT":
            ttype, value = kind, text  # kept as text; runtime decides float/Decimal
        elif kind in ("STR_LIT", "CHAR_LIT"):
            ttype = kind
            value = self._decode(text[1:-1], start_line, start_col, result)
        else:
            ttype = kind
        result.tokens.append(Token(ttype, text, start_line, start_col, value))
        result.traces.append(TokenTrace(text, start_line, start_col, states, ttype))

    @staticmethod
    def _decode(body: str, line: int, col: int, result: LexResult) -> str:
        out, i = [], 0
        while i < len(body):
            ch = body[i]
            if ch == "\\":
                esc = body[i + 1]
                if esc not in ESCAPES:
                    result.errors.append(Diagnostic(
                        "LEXICAL", f"unknown escape sequence '\\{esc}'", line, col))
                out.append(ESCAPES.get(esc, esc))
                i += 2
            else:
                out.append(ch)
                i += 1
        return "".join(out)


def tokenize(source: str) -> LexResult:
    return Lexer(source).tokenize()


def transition_table_rows() -> list[tuple[str, str, str]]:
    """(state, character class, next state) rows for display."""
    rows = []
    for state, trans in TRANSITIONS.items():
        for cls in CHAR_CLASSES:
            if cls in trans:
                rows.append((state, cls, trans[cls]))
    return rows
