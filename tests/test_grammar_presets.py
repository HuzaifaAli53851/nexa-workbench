"""Grammar Lab presets, run through the workbench (the same path the CLI and GUI use)."""
import pytest

from nexa import workbench as wb
from nexa.grammar import analysis
from nexa.grammar.analysis import AMBIGUOUS, UNAMBIGUOUS, LabGrammar, find_left_recursion, tree_is_valid
from nexa.grammar.grammar import nexa_grammar
from nexa.grammar.nexa_grammar import NEXA_GRAMMAR
from nexa.grammar.presets import CURRENT, ORIGINAL, PRESETS, get_preset, preset_names
from nexa.tokens import ALL_TOKEN_TYPES

EXPECTED = ["Nexa v2.1 (current)", "Nexa original (spec section 15)", "Ambiguous expression",
            "Left-recursive expression", "Indirect left recursion", "Dangling else", "Common prefix"]


def test_preset_names_and_lookup():
    assert preset_names() == EXPECTED
    assert get_preset("nexa original").name == ORIGINAL
    assert get_preset("dangling").name == "Dangling else"
    assert get_preset("Nexa v2.1 (current)").name == CURRENT
    with pytest.raises(KeyError, match="several presets"):
        get_preset("nexa")
    with pytest.raises(KeyError, match="no preset"):
        get_preset("pascal")


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.name)
def test_every_preset_parses(preset):
    lab = preset.lab_grammar()
    assert lab.rules and preset.description


def test_current_preset_is_the_frozen_grammar():
    p = get_preset(CURRENT)
    assert p.text == NEXA_GRAMMAR.strip("\n")
    assert p.lab_grammar().same_as(LabGrammar.from_grammar(nexa_grammar()))


def test_original_spec_transcription():
    lab = get_preset(ORIGINAL).lab_grammar()
    assert lab.start == "PROGRAM" and len(lab.rules) == 32 and lab.production_count() == 70
    assert lab.rules["PROGRAM"] == [("BEGIN", "DECL_LIST", "FINISH")]
    assert lab.rules["DECL_LIST"] == [("DECL", "DECL_LIST"), ()]
    assert lab.rules["FACTOR"][-1] == ("ARRAY_ACCESS",)
    assert lab.rules["CONDITION"] == [("EXPR", "REL_OP", "EXPR")]
    assert lab.rules["ARRAY_DECL"] == [("ARRAY", "DATA_TYPE", "ID", "LBRACKET", "INT_LIT", "RBRACKET", "TERMINATOR")]
    # token spellings stay lexical, LOOP_STMT stays undefined (a terminal), names are mapped
    assert not lab.is_nt("ASSIGN") and not lab.is_nt("LOOP_STMT") and "LOOP_STMT" in lab.terminals
    assert not {"INTEGER", "DECIMAL", "STRING", "CHARACTER"} & set(lab.terminals)
    assert set(lab.terminals) - ALL_TOKEN_TYPES == {"LOOP_STMT"}


# ------------------------------------------------------------------ the checks on the presets
def test_left_recursion_on_presets():
    def kinds(name):
        return {c.kind for c in find_left_recursion(get_preset(name).lab_grammar())}
    assert kinds("Left-recursive expression") == {"direct"}
    assert kinds("Ambiguous expression") == {"direct"}
    assert kinds("Indirect left recursion") == {"direct", "indirect"}
    for name in (CURRENT, ORIGINAL, "Dangling else", "Common prefix"):
        assert kinds(name) == set(), name


def test_left_recursive_expression_becomes_ll1():
    r = wb.lab_preset_report("Left-recursive expression")
    t = r.transformed
    assert t.grammar.rules["E"] == [("T", "E'")] and t.grammar.rules["E'"] == [("PLUS", "T", "E'"), ()]
    assert t.is_ll1 and t.ll1_conflicts == []
    assert len(r.method("LL(1)").conflicts) > 0                  # the original was not LL(1)


def test_common_prefix_is_left_factored():
    r = wb.lab_preset_report("Common prefix")
    assert r.factoring.grammar.rules["S"] == [("ID", "S'")]
    assert r.factoring.grammar.rules["S'"] == [("ASSIGN", "E"), ("LPAREN", "RPAREN")]
    assert r.transformed.is_ll1


@pytest.mark.parametrize("name, sentence", [
    ("Ambiguous expression", "ID PLUS ID PLUS ID"),
    ("Dangling else", "IF E THEN IF E THEN OTHER ELSE OTHER"),
])
def test_ambiguous_presets_show_a_sentence_and_two_real_trees(name, sentence):
    r = wb.lab_preset_report(name)
    a = r.ambiguity
    assert a.verdict == AMBIGUOUS and " ".join(a.sentence) == sentence
    t1, t2 = a.trees
    assert t1.shape() != t2.shape()
    lab = get_preset(name).lab_grammar()
    for t in a.trees:                                    # both trees really derive the sentence
        assert tree_is_valid(t, lab) and t.leaves() == a.sentence
    assert next(c for c in r.checks if c.name == "Ambiguity").status == "problem"


@pytest.mark.parametrize("name", [CURRENT, ORIGINAL, "Left-recursive expression",
                                  "Indirect left recursion", "Common prefix"])
def test_unambiguous_presets_are_proven(name):
    a = wb.lab_preset_report(name).ambiguity
    assert a.verdict == UNAMBIGUOUS and a.headline.startswith("UNAMBIGUOUS (proven")


def test_original_spec_findings_and_comparison():
    r = wb.lab_preset_report(ORIGINAL)
    assert not r.left_recursion.found
    clashes = {(c.nonterminal, tuple(c.terminals)) for c in r.nondeterminism.clashes}
    assert clashes == {("STATEMENT", ("ID",)), ("FACTOR", ("ID",))}
    assert r.transformed.is_ll1
    assert r.transformed.grammar.rules["STATEMENT"][0] == ("ID", "STATEMENT'")
    assert r.transformed.grammar.rules["FACTOR"][0] == ("ID", "FACTOR'")
    assert any("LOOP_STMT" in n for n in r.notes)
    lines = wb.lab_original_vs_current()
    assert "FIRST/FIRST clashes: original 2, v2.1 0." in lines
    assert "LL(1) conflicts: original 2, v2.1 0." in lines
    assert lines[-1].startswith("v2.1 has no left recursion and no non-determinism")


def test_frozen_grammar_reuses_the_cached_tables(monkeypatch):
    wb._lab_cache.clear()
    monkeypatch.setattr(analysis, "build_tables", lambda g: pytest.fail("tables rebuilt"))
    r = wb.lab_preset_report(CURRENT)
    assert len(r.method("LR(0)").conflicts) == len(wb.lr_tables()["LR(0)"].conflicts) == 188
    wb._lab_cache.clear()


def test_presets_never_change_the_frozen_grammar():
    g = nexa_grammar()
    before = [(p.index, p.lhs, p.rhs) for p in g.productions]
    follow_before = {k: set(v) for k, v in g.follow.items()}
    wb._lab_cache.clear()
    for p in PRESETS:
        wb.lab_preset_report(p.name)
    assert [(p.index, p.lhs, p.rhs) for p in g.productions] == before
    assert {k: set(v) for k, v in g.follow.items()} == follow_before
    assert wb.ll1_table().conflicts == []
