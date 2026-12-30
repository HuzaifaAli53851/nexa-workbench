"""Preset grammars for the Grammar Lab (python -m nexa analyze --list).

All presets are plain text in the notation of nexa_grammar.py. The first one IS the frozen
grammar text (imported, not copied), so the lab always analyses the grammar the compiler uses.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .analysis import LabGrammar, parse_grammar_text
from .nexa_grammar import GRAMMAR_VERSION, NEXA_GRAMMAR

# Transcription of docs/Nexa_Language_and_Compiler_Specification.pdf, section 15 ("Formal
# Grammar", pages 10-11), production by production and in the same order.
#
# Mapping from the spec's names to ours, applied only where the spec names a token of our lexer
# differently (nexa/tokens.py):
#     INTEGER -> INT_LIT    DECIMAL -> DEC_LIT    STRING -> STR_LIT    CHARACTER -> CHAR_LIT
# Everything else is exactly as written, including:
#   * 'epsilon' for the empty string (the lab reads it as ε);
#   * the spec's UPPER_CASE non-terminal names (a symbol is a non-terminal because it has a
#     '->' line, not because of how it is spelled);
#   * LOOP_STMT, which STATEMENT uses but section 15 never defines ("It omits complete loop
#     productions"). With no production it is read as a terminal, as the notation says.
# The eight token definitions at the end of section 15 (ASSIGN -> := ... RBRACKET -> ]) give
# the spelling of tokens, which is the lexer's job (section 14, nexa/lexer.py). As productions
# they would turn the tokens ASSIGN, TERMINATOR, ... into non-terminals, so they are kept below
# as comments.
NEXA_ORIGINAL_SPEC = r"""
PROGRAM        -> BEGIN DECL_LIST FINISH
DECL_LIST      -> DECL DECL_LIST | epsilon
DECL           -> VAR_DECL
                | ARRAY_DECL
                | FUNCTION_DECL
                | STATEMENT
VAR_DECL       -> DATA_TYPE ID ASSIGN EXPR TERMINATOR
ARRAY_DECL     -> ARRAY DATA_TYPE ID LBRACKET INT_LIT RBRACKET TERMINATOR
FUNCTION_DECL  -> TASK RETURN_TYPE ID LPAREN PARAMS_OPT RPAREN BLOCK
RETURN_TYPE    -> DATA_TYPE | EMPTY
PARAMS_OPT     -> PARAM_LIST | epsilon
PARAM_LIST     -> PARAM PARAM_TAIL
PARAM_TAIL     -> COMMA PARAM PARAM_TAIL | epsilon
PARAM          -> DATA_TYPE ID
BLOCK          -> LBRACE DECL_LIST RBRACE
STATEMENT      -> ASSIGN_STMT
                | INPUT_STMT
                | OUTPUT_STMT
                | RETURN_STMT
                | IF_STMT
                | LOOP_STMT
                | CALL_STMT
ASSIGN_STMT    -> ID ASSIGN EXPR TERMINATOR
INPUT_STMT     -> ACCEPT LPAREN ID RPAREN TERMINATOR
OUTPUT_STMT    -> SHOW LPAREN EXPR RPAREN TERMINATOR
RETURN_STMT    -> GIVE EXPR TERMINATOR
CALL_STMT      -> ID LPAREN ARGS_OPT RPAREN TERMINATOR
ARGS_OPT       -> ARG_LIST | epsilon
ARG_LIST       -> EXPR ARG_TAIL
ARG_TAIL       -> COMMA EXPR ARG_TAIL | epsilon
IF_STMT        -> CHECK LPAREN CONDITION RPAREN BLOCK ELSE_PART
ELSE_PART      -> RECHECK LPAREN CONDITION RPAREN BLOCK ELSE_PART
                | OTHERWISE BLOCK
                | epsilon
EXPR           -> TERM EXPR_TAIL
EXPR_TAIL      -> ADD TERM EXPR_TAIL
                | SUBTRACT TERM EXPR_TAIL
                | epsilon
TERM           -> FACTOR TERM_TAIL
TERM_TAIL      -> MULTIPLY FACTOR TERM_TAIL
                | DIVIDE FACTOR TERM_TAIL
                | MOD FACTOR TERM_TAIL
                | epsilon
FACTOR         -> ID
                | INT_LIT
                | DEC_LIT
                | STR_LIT
                | CHAR_LIT
                | LPAREN EXPR RPAREN
                | ARRAY_ACCESS
ARRAY_ACCESS   -> ID LBRACKET EXPR RBRACKET
CONDITION      -> EXPR REL_OP EXPR
REL_OP         -> EQ | NE | GT | LT | GE | LE
DATA_TYPE      -> NUM | DEC | PRECISE | TEXT | LETTER | FLAG

# Token spellings from the end of section 15 (lexical, handled by the DFA lexer):
#   ASSIGN -> :=    TERMINATOR -> /    LPAREN -> (    RPAREN -> )
#   LBRACE -> {     RBRACE -> }        LBRACKET -> [  RBRACKET -> ]
"""


@dataclass(frozen=True)
class Preset:
    name: str
    text: str
    description: str
    notes: tuple[str, ...] = field(default=())

    def lab_grammar(self) -> LabGrammar:
        return parse_grammar_text(self.text)


CURRENT = f"Nexa v{GRAMMAR_VERSION} (current)"
ORIGINAL = "Nexa original (spec section 15)"

PRESETS: list[Preset] = [
    Preset(CURRENT, NEXA_GRAMMAR.strip("\n"),
           "The frozen grammar the compiler uses (nexa/grammar/nexa_grammar.py)."),
    Preset(ORIGINAL, NEXA_ORIGINAL_SPEC.strip("\n"),
           "The starting grammar from section 15 of the specification, transcribed as written.",
           ("Token names mapped to ours: INTEGER -> INT_LIT, DECIMAL -> DEC_LIT, STRING -> STR_LIT, "
            "CHARACTER -> CHAR_LIT.",
            "LOOP_STMT is used but never defined in section 15, so it is read as a terminal.",
            "The token spellings at the end of section 15 (ASSIGN -> := ...) are lexical rules; "
            "they are kept as comments.")),
    Preset("Ambiguous expression", "E -> E PLUS E | E STAR E | LP E RP | ID",
           "Textbook: no precedence or associativity, so ID PLUS ID PLUS ID has two trees."),
    Preset("Left-recursive expression",
           "E -> E PLUS T | T\nT -> T STAR F | F\nF -> LP E RP | ID",
           "Textbook: unambiguous (precedence by levels) but left-recursive, so not LL(1)."),
    Preset("Indirect left recursion", "S -> A a | b\nA -> A c | S d | ε",
           "Textbook (Aho et al., Example 4.20): S => A a => S d a."),
    Preset("Dangling else", "S -> IF E THEN S | IF E THEN S ELSE S | OTHER",
           "Textbook: an ELSE can belong to either IF. E is a terminal standing for any condition."),
    Preset("Common prefix", "S -> ID ASSIGN E | ID LPAREN RPAREN\nE -> ID",
           "Both alternatives start with ID: an LL(1) parser cannot choose with one token."),
]


def preset_names() -> list[str]:
    return [p.name for p in PRESETS]


def get_preset(name: str) -> Preset:
    """Exact name (case ignored), else the only preset whose name starts with or contains it."""
    key = name.strip().lower()
    for p in PRESETS:
        if p.name.lower() == key:
            return p
    for test in (lambda n: n.startswith(key), lambda n: key in n):
        hits = [p for p in PRESETS if test(p.name.lower())]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise KeyError(f"'{name}' matches several presets: " + ", ".join(p.name for p in hits))
    raise KeyError(f"no preset called '{name}'. Presets: " + ", ".join(preset_names()))
