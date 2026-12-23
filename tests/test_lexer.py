"""Lexer tests -- covers spec section 25.1 plus the v2.1 decisions."""
import pytest

from nexa.lexer import ACCEPTING, TRANSITIONS, tokenize
from nexa.tokens import RESERVED_WORDS


def types(src):
    res = tokenize(src)
    assert res.ok, [str(e) for e in res.errors]
    return [t.type for t in res.tokens[:-1]]  # drop EOF


def errors(src):
    return [e.message for e in tokenize(src).errors]


# --- 25.1: each reserved word is recognised as the correct token ------------
@pytest.mark.parametrize("word", sorted(RESERVED_WORDS))
def test_every_reserved_word(word):
    assert types(word) == [word]


def test_reserved_word_count():
    # 2 program + 6 types + EMPTY + 2 io + 3 cond + 4 loop + 2 func + 2 bool
    # + 3 logical + 6 relational + 5 arithmetic + 2 array + 4 academic
    assert len(RESERVED_WORDS) == 42


# --- 25.1: keyword prefix stays an identifier --------------------------------
@pytest.mark.parametrize("ident", ["ADDITION", "NUMBER", "BEGINNER", "SHOWS", "COUNTER",
                                   "CHECKED", "_NUM", "NUM2", "EQUALS", "ALLOW"])
def test_keyword_prefix_is_identifier(ident):
    assert types(ident) == ["ID"]


def test_case_sensitive_keywords():
    assert types("NUM num Num") == ["NUM", "ID", "ID"]


def test_identifier_rules():
    res = tokenize("age _x student_name a1_b2")
    assert [t.lexeme for t in res.tokens[:-1]] == ["age", "_x", "student_name", "a1_b2"]
    assert all(t.type == "ID" for t in res.tokens[:-1])


# --- 25.1: literals -----------------------------------------------------------
def test_integer_and_decimal():
    res = tokenize("25 25.75 0 0.5")
    assert [(t.type, t.value) for t in res.tokens[:-1]] == [
        ("INT_LIT", 25), ("DEC_LIT", "25.75"), ("INT_LIT", 0), ("DEC_LIT", "0.5")]


def test_string_and_char():
    res = tokenize('"Hello World" \'A\' "" \' \'')
    vals = [(t.type, t.value) for t in res.tokens[:-1]]
    assert vals == [("STR_LIT", "Hello World"), ("CHAR_LIT", "A"), ("STR_LIT", ""), ("CHAR_LIT", " ")]


def test_string_escapes():
    res = tokenize(r'"a\"b\\c\nd\te" ' + r"'\''")
    assert res.ok
    assert res.tokens[0].value == 'a"b\\c\nd\te'
    assert res.tokens[1].value == "'"


def test_keywords_inside_strings_are_not_keywords():
    assert types('"BEGIN NUM / //"') == ["STR_LIT"]


def test_boolean_literals():
    assert types("TRUE FALSE") == ["TRUE", "FALSE"]


# --- 25.1: comments vs terminators -------------------------------------------
def test_comment_is_discarded():
    assert types("NUM x/ // a comment / with slashes\nSHOW(x)/") == [
        "NUM", "ID", "TERMINATOR", "SHOW", "LPAREN", "ID", "RPAREN", "TERMINATOR"]


def test_double_slash_is_comment_not_two_terminators():
    assert types("//") == []
    assert types("/ /") == ["TERMINATOR", "TERMINATOR"]


def test_terminator_directly_followed_by_comment_is_swallowed():
    # Documented v2.1 rule: '//' wins, so 'x := 1//c' has NO terminator.
    assert types("x := 1//c") == ["ID", "ASSIGN", "INT_LIT"]
    assert types("x := 1/ //c") == ["ID", "ASSIGN", "INT_LIT", "TERMINATOR"]


def test_comment_at_end_of_file_without_newline():
    assert types("SHOW(1)/ // end") == ["SHOW", "LPAREN", "INT_LIT", "RPAREN", "TERMINATOR"]


# --- symbols -------------------------------------------------------------------
def test_all_symbols():
    assert types(":= / ; - ( ) { } [ ] ,") == [
        "ASSIGN", "TERMINATOR", "SEMICOLON", "MINUS", "LPAREN", "RPAREN",
        "LBRACE", "RBRACE", "LBRACKET", "RBRACKET", "COMMA"]


def test_unary_minus_is_separate_token():
    assert types("-5 -2.5 -x") == ["MINUS", "INT_LIT", "MINUS", "DEC_LIT", "MINUS", "ID"]


def test_no_whitespace_needed_around_symbols():
    assert types("marks[0]:=85/") == ["ID", "LBRACKET", "INT_LIT", "RBRACKET", "ASSIGN", "INT_LIT", "TERMINATOR"]


def test_count_header():
    assert types("COUNT (NUM i := 0; i LT 5; i := i ADD 1)") == [
        "COUNT", "LPAREN", "NUM", "ID", "ASSIGN", "INT_LIT", "SEMICOLON", "ID", "LT", "INT_LIT",
        "SEMICOLON", "ID", "ASSIGN", "ID", "ADD", "INT_LIT", "RPAREN"]


# --- positions -----------------------------------------------------------------
def test_line_and_column_positions():
    res = tokenize("BEGIN\n  NUM age := 20/\nFINISH")
    pos = [(t.lexeme, t.line, t.column) for t in res.tokens]
    assert pos == [("BEGIN", 1, 1), ("NUM", 2, 3), ("age", 2, 7), (":=", 2, 11),
                   ("20", 2, 14), ("/", 2, 16), ("FINISH", 3, 1), ("", 3, 7)]


def test_spec_14_3_example_display():
    res = tokenize("NUM age := 20/")
    assert [str(t) for t in res.tokens[:-1]] == [
        "(DATA_TYPE, NUM)", "(IDENTIFIER, age)", "(ASSIGN, :=)", "(INTEGER, 20)", "(TERMINATOR, /)"]


def test_eof_token_always_present():
    assert [t.type for t in tokenize("").tokens] == ["EOF"]
    assert [t.type for t in tokenize("   \n\t ").tokens] == ["EOF"]


# --- 25.1: invalid characters and unterminated / malformed literals -----------
@pytest.mark.parametrize("src,fragment", [
    ('"never closed', "unterminated string"),
    ('"line one\nline two"', "unterminated string"),
    ("5.", "malformed decimal"),
    ("5.x", "malformed decimal"),
    ("12abc", "malformed numeric"),
    ("1.2.3", "malformed numeric"),
    ("''", "exactly one character"),
    ("'AB'", "missing closing"),
    ("'A", "missing closing"),
    (":", "did you mean ':='"),
    ("#", "unexpected character '#'"),
    ("x = 5", "unexpected character '='"),
    ("@", "unexpected character '@'"),
    (r'"bad \q escape"', "unknown escape"),
])
def test_lexical_errors(src, fragment):
    errs = errors(src)
    assert errs and any(fragment in e for e in errs), errs


def test_error_has_position_and_lexing_continues():
    res = tokenize("NUM a := 1/\nNUM b := 3 # 4/\nSHOW(b)/")
    assert len(res.errors) == 1
    e = res.errors[0]
    assert (e.line, e.column, e.phase) == (2, 12, "LEXICAL")
    assert "SHOW" in [t.type for t in res.tokens]  # recovered after the error


def test_multiple_errors_reported():
    assert len(errors("12abc 5. # @")) == 4


def test_unicode_letters_are_not_identifiers():
    assert errors("é")


# --- the DFA itself --------------------------------------------------------------
def test_dfa_targets_are_known_states():
    for state, trans in TRANSITIONS.items():
        for nxt in trans.values():
            assert nxt in TRANSITIONS, (state, nxt)
    for s in ACCEPTING:
        assert s in TRANSITIONS


def test_traces_record_dfa_path():
    res = tokenize("x := 2.5/ // hi")
    paths = {tr.lexeme: tr.states for tr in res.traces}
    assert paths["x"] == ["S0", "SID"]
    assert paths[":="] == ["S0", "SASSIGN", "SASSIGN_END"]
    assert paths["2.5"] == ["S0", "SINT", "SDOT", "SDEC"]
    assert paths["// hi"][:3] == ["S0", "SSLASH", "SCOMMENT"]
