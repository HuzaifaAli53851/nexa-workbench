"""Data behind the GUI's DFA diagram and LR States tab (also used by the CLI)."""
from nexa import workbench as wb
from nexa.__main__ import main
from nexa.lexer import TRANSITIONS, tokenize


def test_dfa_edges_cover_every_transition_once():
    edges = wb.dfa_edges()
    pairs = [(e.src, e.dst) for e in edges]
    assert len(pairs) == len(set(pairs))                      # one edge per state pair
    covered = {(e.src, c): e.dst for e in edges for c in e.classes}
    expected = {(s, c): d for s, t in TRANSITIONS.items() for c, d in t.items()}
    assert covered == expected


def test_dfa_edge_labels():
    by_pair = {(e.src, e.dst): e for e in wb.dfa_edges()}
    assert by_pair[("SID", "SID")].label == "letter, digit"
    assert by_pair[("SSTR", "SSTR")].label == 'any except ", \\, newline'
    assert by_pair[("SCOMMENT", "SCOMMENT")].label == "any except newline"
    assert "dquote" not in by_pair[("SSTR", "SSTR")].full_label.split(", ")


def test_dfa_usage_and_error_states():
    u = wb.dfa_usage(tokenize("BEGIN NUM x := 5./ # FINISH"))
    assert u.edges[("SID", "SID")] > 0
    assert u.error_states == {"SDOT", "SERR"}
    assert "SSTR" not in u.states


def test_dfa_path_text():
    traces = tokenize("NUM marks := 1/ // hi").traces
    texts = [wb.dfa_path_text(t) for t in traces]
    assert "marks: S0 -> SID x5 -> accept ID" in texts
    assert texts[-1].endswith("accept, comment discarded")
    bad = tokenize("12abc").traces[0]
    assert wb.dfa_path_text(bad) == "12abc: S0 -> SINT x2 -> SBADNUM x3 -> stuck in SBADNUM (LEXICAL error)"


def test_lr_states_listing():
    for method, n in [("LR(0)", 217), ("SLR(1)", 217), ("CLR(1)", 813), ("LALR(1)", 217)]:
        infos = wb.lr_states(method)
        assert len(infos) == n
    i0 = wb.lr_states("SLR(1)")[0]
    assert i0.kernel == ["Program' -> • Program"]
    assert ("BEGIN", 1) in i0.transitions
    clr0 = wb.lr_states("CLR(1)")[0]
    assert clr0.kernel == ["Program' -> • Program , $"]


def test_cli_states_and_dfa(capsys):
    assert main(["states", "--parser", "LALR(1)", "--find", "I0"]) == 0
    out = capsys.readouterr().out
    assert "LALR(1) ITEM SETS (217 states" in out and "Program' -> • Program" in out
    assert main(["dfa", "examples/invalid/lexical_errors.nx"]) == 0
    out = capsys.readouterr().out
    assert "stuck in SBADNUM (LEXICAL error)" in out and "error states: SBADNUM, SDOT, SERR, SSTR" in out


# ------------------------------------------------------------- token stream
BASIC = """BEGIN
NUM student_marks := 85/
TEXT s := "a b"/
FINISH"""


def test_token_pair_format():
    toks = tokenize(BASIC).tokens
    assert [wb.token_pair(t) for t in toks[:6]] == [
        "<BEGIN>", "<NUM>", "<ID, student_marks>", "<ASSIGN>", "<INT_LIT, 85>", "<TERMINATOR>"]
    assert wb.token_pair(toks[-1]) == "<EOF>"


def test_only_identifiers_and_literals_show_a_lexeme():
    toks = tokenize("BEGIN\nDEC d := 1.5/\nLETTER c := 'x'/\nFLAG f := TRUE ALL NOT FALSE/\n"
                    "SHOW(LENGTH(a) ADD -2)/\nFINISH").tokens
    pairs = {t.type: wb.token_pair(t) for t in toks}
    assert pairs["DEC_LIT"] == "<DEC_LIT, 1.5>" and pairs["CHAR_LIT"] == "<CHAR_LIT, 'x'>"
    assert pairs["ID"].startswith("<ID, ")
    for t in toks:
        if t.type not in wb.LEXEME_TOKEN_TYPES:
            assert wb.token_pair(t) == f"<{t.type}>", t
    assert {"TRUE", "FALSE", "NOT", "ALL", "MINUS", "LENGTH", "LPAREN"} <= set(pairs)


def test_token_stream_text_one_row_per_source_line():
    assert wb.token_stream_text(tokenize(BASIC).tokens).split("\n") == [
        "1 | <BEGIN>",
        "2 | <NUM> <ID, student_marks> <ASSIGN> <INT_LIT, 85> <TERMINATOR>",
        '3 | <TEXT> <ID, s> <ASSIGN> <STR_LIT, "a b"> <TERMINATOR>',
        "4 | <FINISH> <EOF>",       # no newline after FINISH, so EOF is on line 4
    ]
    assert wb.token_stream_text(tokenize(BASIC + "\n").tokens).split("\n")[-1] == "5 | <EOF>"


def test_token_stream_spans_point_at_each_token():
    for path in ["examples/03_array_function.nx", "examples/05_loops.nx"]:
        toks = tokenize(open(path, encoding="utf-8").read()).tokens
        text, spans = wb.token_stream_layout(toks)
        rows = text.split("\n")
        assert [s.token_index for s in spans] == list(range(len(toks)))
        for s in spans:
            assert rows[s.row][s.start:s.end] == wb.token_pair(toks[s.token_index])
        # line numbers are right-aligned to the widest one, so the pairs line up
        assert len({r.index("|") for r in rows}) == 1


def test_cli_tokens_stream(capsys):
    assert main(["tokens", "examples/01_basic.nx", "--stream"]) == 0
    out = capsys.readouterr().out
    assert "3 | <NUM> <ID, age> <ASSIGN> <INT_LIT, 20> <TERMINATOR>" in out
    assert "<ID, student_name>" in out and "<EOF>" in out
    assert "CATEGORY" not in out                        # stream mode replaces the table


def test_cli_tokens_stream_with_lexical_errors(capsys):
    assert main(["tokens", "examples/invalid/lexical_errors.nx", "--stream"]) == 1
    out = capsys.readouterr().out
    assert "<ID, a>" in out and "LEXICAL ERROR at line 2, column 10" in out
