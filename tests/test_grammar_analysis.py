"""Grammar Lab algorithms: left recursion, left factoring, ambiguity, make-LL(1)."""
import pytest

from nexa.grammar.analysis import (AMBIGUOUS, POSSIBLY, UNAMBIGUOUS, GrammarTextError, LabGrammar,
                                   analyze, check_ambiguity, common_prefixes, eliminate_left_recursion,
                                   find_left_recursion, first_clashes, format_report, left_factor,
                                   make_ll1, parse_grammar_text, tree_from_leftmost, tree_is_valid)
from nexa.grammar.grammar import nexa_grammar
from nexa.grammar.nexa_grammar import NEXA_GRAMMAR
from nexa.parsers.ll1 import build_ll1_table

AMBIGUOUS_EXPR = "E -> E PLUS E | E STAR E | LP E RP | ID"
LEFT_REC_EXPR = """
E -> E PLUS T | T
T -> T STAR F | F
F -> LP E RP | ID
"""
INDIRECT = """
S -> A a | b
A -> A c | S d | ε
"""
DANGLING = "S -> IF E THEN S | IF E THEN S ELSE S | OTHER\nE -> ID"
COMMON_PREFIX = "S -> ID ASSIGN E | ID LPAREN RPAREN\nE -> ID"


def G(text: str) -> LabGrammar:
    return parse_grammar_text(text)


def rules(text: str) -> dict:
    return G(text).rules


# ------------------------------------------------------------------ grammar text
def test_parse_notation_matches_nexa_grammar_py():
    lab = G("# comment\nS -> a B | ε   # trailing comment\n  | c\nB -> b\n")
    assert lab.start == "S"
    assert lab.rules == {"S": [("a", "B"), (), ("c",)], "B": [("b",)]}
    assert lab.terminals == ["a", "c", "b"]
    assert G("S -> epsilon").rules == {"S": [()]}            # the spec writes 'epsilon'
    assert G(lab.to_text()).rules == lab.rules                # round trip


@pytest.mark.parametrize("text, line, fragment", [
    ("S -> a\nthis is wrong", 2, "expected 'Name -> symbols'"),
    ("| a", 1, "before any"),
    ("S T -> a", 1, "one non-terminal"),
    (" -> a", 1, "missing the non-terminal"),
    ("S -> a ε", 1, "ε must stand alone"),
    ("S -> a || b", 1, "empty alternative"),
    ("S -> a -> b", 1, "only one '->'"),
    ("# only comments", 0, "empty"),
])
def test_grammar_text_errors_have_line_and_reason(text, line, fragment):
    with pytest.raises(GrammarTextError) as e:
        G(text)
    assert e.value.line == line and fragment in e.value.message
    assert str(e.value).startswith("GRAMMAR ERROR")


# ------------------------------------------------------------------ left recursion
def test_direct_left_recursion_detected():
    cycles = find_left_recursion(G(LEFT_REC_EXPR))
    assert [(c.path, c.kind) for c in cycles] == [(["E"], "direct"), (["T"], "direct")]
    assert cycles[0].productions == ["E -> E PLUS T"]


def test_indirect_left_recursion_detected():
    cycles = find_left_recursion(G(INDIRECT))
    kinds = {(tuple(c.path), c.kind) for c in cycles}
    assert (("S", "A"), "indirect") in kinds and (("A",), "direct") in kinds
    indirect = next(c for c in cycles if c.kind == "indirect")
    assert indirect.productions == ["S -> A a", "A -> S d"]


def test_hidden_left_recursion_through_nullable_prefix():
    cycles = find_left_recursion(G("S -> B S x | y\nB -> ε | b"))
    assert len(cycles) == 1 and cycles[0].hidden and cycles[0].path == ["S"]


def test_nexa_v21_has_no_left_recursion():
    assert find_left_recursion(LabGrammar.from_grammar(nexa_grammar())) == []


def test_elimination_gives_the_textbook_expression_grammar():
    res = eliminate_left_recursion(G(LEFT_REC_EXPR))
    assert res.grammar.rules == {
        "E": [("T", "E'")], "E'": [("PLUS", "T", "E'"), ()],
        "T": [("F", "T'")], "T'": [("STAR", "F", "T'"), ()],
        "F": [("LP", "E", "RP"), ("ID",)],
    }
    assert res.remaining == [] and len(res.steps) == 3
    assert "Remove immediate left recursion of E" in res.steps[1]
    table = build_ll1_table(res.grammar.to_grammar())
    assert table.conflicts == []                                  # the result is LL(1)


def test_elimination_of_indirect_recursion_follows_the_algorithm():
    res = eliminate_left_recursion(G(INDIRECT))
    assert res.grammar.rules == {                                  # Aho et al., Example 4.20
        "S": [("A", "a"), ("b",)],
        "A": [("b", "d", "A'"), ("A'",)],
        "A'": [("c", "A'"), ("a", "d", "A'"), ()],
    }
    assert any(s.startswith("Substitute S into A") for s in res.steps)
    assert res.remaining == []


def test_no_left_recursion_means_no_change():
    lab = G(COMMON_PREFIX)
    res = eliminate_left_recursion(lab)
    assert res.grammar.rules == lab.rules and not res.found


def test_fresh_names_never_clash():
    res = eliminate_left_recursion(G("E -> E x | y | E' z\nE' -> w"))
    assert "E''" in res.grammar.rules and res.grammar.rules["E'"] == [("w",)]


# ------------------------------------------------------------------ non-determinism + factoring
def test_common_prefix_and_first_clashes():
    pre = common_prefixes(G(COMMON_PREFIX))
    assert len(pre) == 1 and pre[0].nonterminal == "S" and pre[0].prefix == ("ID",)
    clashes = first_clashes(G("S -> A x | B y\nA -> ID\nB -> ID LP"))
    assert len(clashes) == 1 and clashes[0].terminals == ["ID"]    # no literal common prefix


def test_left_factoring_common_prefix():
    steps = []
    out = left_factor(G(COMMON_PREFIX), steps)
    assert out.rules["S"] == [("ID", "S'")]
    assert out.rules["S'"] == [("ASSIGN", "E"), ("LPAREN", "RPAREN")]
    assert len(steps) == 1 and "Factor 'ID' out of S" in steps[0]


def test_left_factoring_takes_the_longest_prefix_first_and_repeats():
    steps = []
    out = left_factor(G("A -> a b c | a b d | a e | f"), steps)
    assert out.rules == {"A": [("a", "A''"), ("f",)], "A''": [("b", "A'"), ("e",)],
                         "A'": [("c",), ("d",)]}
    assert steps[0].startswith("Factor 'a b' out of A") and steps[1].startswith("Factor 'a' out of A")


def test_make_ll1_pipeline():
    _, _, t = make_ll1(G(LEFT_REC_EXPR))
    assert t.is_ll1 and t.first["E'"] == ["PLUS", "ε"] and "$" in t.follow["E'"]
    _, fac, t = make_ll1(G("S -> A x | B y\nA -> ID\nB -> ID LP"))
    assert t.is_ll1 and t.grammar.rules["S"] == [("ID", "S'")]    # clash exposed by substitution
    assert any("substitute" in s for s in fac.steps)
    _, _, t = make_ll1(G(DANGLING))
    assert not t.is_ll1 and len(t.ll1_conflicts) == 1 and "ELSE" in t.ll1_conflicts[0]


# ------------------------------------------------------------------ ambiguity
def _check_two_trees(report, lab):
    a = report.ambiguity
    assert a.verdict == AMBIGUOUS and a.headline == "AMBIGUOUS" and a.sentence
    t1, t2 = a.trees
    assert t1.shape() != t2.shape()
    for t in (t1, t2):
        assert tree_is_valid(t, lab) and t.leaves() == a.sentence


def test_ambiguous_expression_has_a_sentence_with_two_trees():
    lab = G(AMBIGUOUS_EXPR)
    r = analyze(lab)
    _check_two_trees(r, lab)
    assert r.ambiguity.sentence == ["ID", "PLUS", "ID", "PLUS", "ID"]        # shortest one


def test_dangling_else_is_ambiguous():
    lab = G(DANGLING)
    r = analyze(lab)
    _check_two_trees(r, lab)
    assert r.ambiguity.sentence == "IF ID THEN IF ID THEN OTHER ELSE OTHER".split()


def test_unambiguous_is_only_claimed_with_a_proof():
    r = analyze(G(LEFT_REC_EXPR))                      # not LL(1) but CLR(1): proven
    assert r.ambiguity.verdict == UNAMBIGUOUS
    assert r.ambiguity.headline == "UNAMBIGUOUS (proven: every LL(1)/LR(1) grammar is unambiguous)"
    assert "CLR(1)" in r.ambiguity.explanation[0]


def test_conflicts_without_a_found_sentence_is_only_possibly_ambiguous():
    lab = G("S -> a S a | a")                          # unambiguous, but neither LL(1) nor LR(1)
    a = analyze(lab, max_length=9).ambiguity
    assert a.verdict == POSSIBLY and a.search_complete and a.searched_length == 9
    assert a.headline == ("Possibly ambiguous: conflicts exist but no ambiguous sentence found "
                          "up to length 9")
    assert any("undecidable" in line for line in a.explanation)


def test_time_limit_is_reported_honestly():
    lab = G("S -> X S X | X\nX -> a | b")              # 2^n sentences, unambiguous, not LR(1)
    a = check_ambiguity(lab, 1, 1, max_length=60, time_limit=0.2)
    assert a.verdict == POSSIBLY and not a.search_complete
    assert a.searched_length < 60 and f"up to length {a.searched_length}" in a.headline
    assert "time limit" in a.explanation[1]


def test_tree_from_leftmost_and_validation():
    lab = G(COMMON_PREFIX)
    t = tree_from_leftmost(lab, [("S", ("ID", "ASSIGN", "E")), ("E", ("ID",))])
    assert t.leaves() == ["ID", "ASSIGN", "ID"] and tree_is_valid(t, lab)
    t.children[2].children = [t.children[0]]           # E -> ID is fine, but S -> ID ASSIGN ID is not
    t.children[2].symbol = "ID"
    assert not tree_is_valid(t, lab)


# ------------------------------------------------------------------ the frozen grammar
def test_nexa_v21_is_unambiguous_and_is_never_modified():
    g = nexa_grammar()
    before = [(p.index, p.lhs, p.rhs) for p in g.productions]
    first_before = {k: set(v) for k, v in g.first.items()}
    text_before = NEXA_GRAMMAR
    r = analyze(LabGrammar.from_grammar(g), "Nexa v2.1")
    assert r.ambiguity.verdict == UNAMBIGUOUS and "LL(1)" in r.ambiguity.explanation[0]
    assert not r.left_recursion.found and not r.nondeterminism.found
    assert r.transformed.grammar.same_as(r.grammar) and r.transformed.is_ll1
    assert len(r.method("LR(0)").conflicts) == 188          # still visible, never resolved
    assert all(m.ok for m in r.methods if m.method != "LR(0)")
    assert [(p.index, p.lhs, p.rhs) for p in g.productions] == before
    assert {k: set(v) for k, v in g.first.items()} == first_before
    assert NEXA_GRAMMAR == text_before
    assert "UNAMBIGUOUS" in format_report(r)
