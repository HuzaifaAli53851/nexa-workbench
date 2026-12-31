"""Glue used by both the terminal CLI and the PySide6 GUI.

Keeping this logic here means the GUI never contains compiler logic; it only
displays what these functions return.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ast_nodes
from .ast_builder import build_ast
from .errors import Diagnostic
from .grammar.grammar import Grammar, nexa_grammar
from .lexer import LexResult, tokenize
from .parsers.ll1 import LL1Table, ParseResult, build_ll1_table, ll1_parse
from .parsers.lr_driver import lr_parse
from .parsers.lr_tables import LRTable, build_all
from .semantic.analyzer import SemanticResult, analyze as analyze_semantics

PARSER_METHODS = ["LL(1)", "LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"]
LR_METHODS = ["LR(0)", "SLR(1)", "CLR(1)", "LALR(1)"]
IMPLEMENTED_DRIVERS = set(PARSER_METHODS)
PREFER_SHIFT_METHOD = "LR(0)"   # the only method the prefer-shift demo applies to


@dataclass
class Compatibility:
    method: str
    states: int | None
    conflicts: list
    driver_ready: bool

    @property
    def status(self) -> str:
        return "grammar accepted" if not self.conflicts else "grammar has conflicts"


_cache: dict[str, object] = {}


def grammar() -> Grammar:
    return nexa_grammar()


def ll1_table() -> LL1Table:
    if "ll1" not in _cache:
        _cache["ll1"] = build_ll1_table(grammar())
    return _cache["ll1"]


def lr_tables() -> dict[str, LRTable]:
    """All four LR tables, built once (about 0.4 s, CLR(1) included) and then cached."""
    if "lr" not in _cache:
        _cache["lr"] = build_all(grammar())
    return _cache["lr"]


def compatibility_report() -> list[Compatibility]:
    out = [Compatibility("LL(1)", None, ll1_table().conflicts, True)]
    for name, tab in lr_tables().items():
        out.append(Compatibility(name, len(tab.states), tab.conflicts, name in IMPLEMENTED_DRIVERS))
    return out


@dataclass
class RunResult:
    method: str
    lex: LexResult
    parse: ParseResult | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    prefer_shift: bool = False      # LR(0) demo mode: shift/reduce cells resolved by shifting
    ast: ast_nodes.Program | None = None   # built from the parse tree when the parse is ACCEPTED
    semantic: SemanticResult | None = None # symbol table + SEMANTIC diagnostics (needs the AST)

    @property
    def accepted(self) -> bool:
        """The parser accepted the program (lexical + syntax phases)."""
        return self.parse is not None and self.parse.accepted and self.lex.ok

    @property
    def ok(self) -> bool:
        """Accepted and free of SEMANTIC errors (warnings allowed)."""
        return self.accepted and (self.semantic is None or self.semantic.ok)


def run(source: str, method: str = "LL(1)", prefer_shift: bool = False) -> RunResult:
    """Lex, then parse with the chosen method.

    prefer_shift is the LR(0) teaching demo: shift/reduce conflict cells are resolved by
    shifting (and labelled in the trace). It is refused for every other method."""
    if method not in PARSER_METHODS:
        raise ValueError(f"unknown parser method {method!r}; choose one of {PARSER_METHODS}")
    if prefer_shift and method != PREFER_SHIFT_METHOD:
        raise ValueError(f"prefer_shift is only valid with {PREFER_SHIFT_METHOD}, not {method}")
    lex = tokenize(source)
    res = RunResult(method, lex, diagnostics=list(lex.errors), prefer_shift=prefer_shift)
    if not lex.ok:
        return res  # do not parse a token stream that contains lexical errors
    if method == "LL(1)":
        res.parse = ll1_parse(lex.tokens, ll1_table())
    else:
        res.parse = lr_parse(lex.tokens, lr_tables()[method], prefer_shift=prefer_shift)
    if res.parse.error:
        res.diagnostics.append(res.parse.error)
    elif res.parse.accepted and not prefer_shift:
        # the prefer-shift demo is not a real parse, so it gets no AST
        res.ast = build_ast(res.parse.tree)
        res.semantic = analyze_semantics(res.ast)
        res.diagnostics.extend(res.semantic.diagnostics)
    return res


# ---------------------------------------------------------------------------
# Token stream text: <NUM> <ID, student_marks> <ASSIGN> <INT_LIT, 85> <TERMINATOR>
# (GUI "Stream view", `tokens --stream`)
# ---------------------------------------------------------------------------
# token_pair() lives in nexa/tokens.py so every view (stream, DFA line summary, simulator) shares it.
from .tokens import LEXEME_TOKEN_TYPES, token_pair  # noqa: E402,F401  (re-exported)


@dataclass
class StreamSpan:
    row: int          # 0-based row of the stream text
    start: int        # column where "<TYPE, lexeme>" starts in that row
    end: int          # column just after it
    token_index: int  # index into the token list


def token_stream_lines(tokens) -> list[tuple[int, str]]:
    """Tokens grouped by source line: [(line, "<NUM> <ID, marks> ..."), ...]."""
    lines: list[tuple[int, list[str]]] = []
    for t in tokens:
        if not lines or lines[-1][0] != t.line:
            lines.append((t.line, []))
        lines[-1][1].append(token_pair(t))
    return [(n, " ".join(parts)) for n, parts in lines]


def token_stream_layout(tokens) -> tuple[str, list[StreamSpan]]:
    """The whole stream, one source line per row ("  3 | <NUM> <ID, marks> ..."),
    plus where each token sits in it (so a click in the GUI can find the token)."""
    w = len(str(tokens[-1].line)) if tokens else 1
    rows: list[str] = []
    spans: list[StreamSpan] = []
    line = None
    for i, t in enumerate(tokens):
        if t.line != line:
            line = t.line
            rows.append(f"{line:>{w}} |")
        pair = token_pair(t)
        start = len(rows[-1]) + 1
        rows[-1] += " " + pair
        spans.append(StreamSpan(len(rows) - 1, start, start + len(pair), i))
    return "\n".join(rows), spans


def token_stream_text(tokens) -> str:
    return token_stream_layout(tokens)[0]


# ---------------------------------------------------------------------------
# Lexer DFA as a graph (used by the GUI diagram and `python -m nexa dfa`)
# ---------------------------------------------------------------------------
_CLASS_SYMBOLS = {"dquote": '"', "squote": "'", "backslash": "\\", "dot": ".", "colon": ":",
                  "equals": "=", "slash": "/", "minus": "-"}
_SHORT_LABEL_MAX = 30


@dataclass
class DfaEdge:
    src: str
    dst: str
    classes: list[str]   # character classes, in CHAR_CLASSES order

    @property
    def full_label(self) -> str:
        return ", ".join(self.classes)

    @property
    def label(self) -> str:
        """Short label for the arrow; the full class list goes in the tooltip."""
        from .lexer import CHAR_CLASSES, EOF
        if len(self.full_label) <= _SHORT_LABEL_MAX:
            return self.full_label
        missing = [c for c in CHAR_CLASSES if c not in self.classes and c != EOF]
        if len(missing) <= 3:
            return "any except " + ", ".join(_CLASS_SYMBOLS.get(c, c) for c in missing)
        return ", ".join(self.classes[:2]) + f", … (+{len(self.classes) - 2})"


def dfa_edges() -> list[DfaEdge]:
    """One edge per (from_state, to_state) pair of the lexer DFA, classes grouped."""
    from .lexer import CHAR_CLASSES, TRANSITIONS
    grouped: dict[tuple[str, str], list[str]] = {}
    for src, trans in TRANSITIONS.items():
        for cls in CHAR_CLASSES:
            if cls in trans:
                grouped.setdefault((src, trans[cls]), []).append(cls)
    return [DfaEdge(s, d, cls) for (s, d), cls in grouped.items()]


@dataclass
class DfaUsage:
    """Which DFA states / edges the lexemes of one program went through."""
    states: dict[str, int] = field(default_factory=dict)            # state -> visits
    edges: dict[tuple[str, str], int] = field(default_factory=dict)  # (src, dst) -> uses
    error_states: set[str] = field(default_factory=set)             # where the DFA got stuck


def dfa_usage(lex: LexResult) -> DfaUsage:
    u = DfaUsage()
    for tr in lex.traces:
        for s in tr.states:
            u.states[s] = u.states.get(s, 0) + 1
        for a, b in zip(tr.states, tr.states[1:]):
            u.edges[(a, b)] = u.edges.get((a, b), 0) + 1
        if tr.result == "ERROR":
            u.error_states.add(tr.states[-1])
    return u


def compress_path(states: list[str], arrow: str = " -> ") -> str:
    """S0 SID SID SID  becomes  S0 -> SID x3"""
    parts: list[list] = []
    for s in states:
        if parts and parts[-1][0] == s:
            parts[-1][1] += 1
        else:
            parts.append([s, 1])
    return arrow.join(s if n == 1 else f"{s} x{n}" for s, n in parts)


def dfa_path_text(trace) -> str:
    """e.g.  marks: S0 -> SID x5 -> accept ID"""
    if trace.result == "ERROR":
        end = f"stuck in {trace.states[-1]} (LEXICAL error)"
    elif trace.result == "COMMENT":
        end = "accept, comment discarded"
    else:
        end = f"accept {trace.result}"
    return f"{trace.lexeme}: {compress_path(trace.states)} -> {end}"


# ---------------------------------------------------------------------------
# LR item sets as text (GUI "LR States" tab and `python -m nexa states`)
# ---------------------------------------------------------------------------
@dataclass
class LRStateInfo:
    index: int
    kernel: list[str]                       # kernel items
    closure: list[str]                      # items added by closure
    transitions: list[tuple[str, int]]      # (symbol, target state)

    @property
    def items(self) -> list[str]:
        return self.kernel + self.closure

    def text(self) -> str:
        lines = [f"I{self.index}"] + [f"    {i}" for i in self.kernel]
        lines += [f"  + {i}" for i in self.closure]
        lines += [f"    on {sym} goto I{t}" for sym, t in self.transitions] or ["    (no transitions)"]
        return "\n".join(lines)


def lr_states(method: str) -> list[LRStateInfo]:
    """Item sets I0, I1, ... of an LR method with items and outgoing transitions."""
    key = f"states:{method}"
    if key in _cache:
        return _cache[key]
    from .parsers.lr_tables import LRBuilder
    builder = LRBuilder(grammar())   # only used for item_str / production numbering
    table = lr_tables()[method]
    outgoing: dict[int, list[tuple[str, int]]] = {}
    for (s, sym), t in sorted(table.transitions.items()):
        outgoing.setdefault(s, []).append((sym, t))
    infos = []
    for idx, items in enumerate(table.states):
        # group LR(1) lookaheads by core:  A -> a • b , x/y/z
        cores: dict[tuple[int, int], list[str]] = {}
        for it in items:
            las = cores.setdefault((it[0], it[1]), [])
            if len(it) == 3:
                las.append(it[2])
        kernel, closure = [], []
        for (p, d), las in sorted(cores.items()):
            text = builder.item_str((p, d)) + (f" , {'/'.join(sorted(las))}" if las else "")
            (kernel if d > 0 or p == 0 else closure).append(text)
        infos.append(LRStateInfo(idx, kernel, closure, outgoing.get(idx, [])))
    _cache[key] = infos
    return infos


# ---------------------------------------------------------------------------
# LR(0) prefer-shift experiment (`python -m nexa lr0-report`)
# ---------------------------------------------------------------------------
@dataclass
class PreferShiftRow:
    example: str
    accepted: bool
    same_tree_as_ll1: bool
    resolved: int          # conflict cells resolved by shifting
    steps: int
    error: str = ""


def _tree_shape(node):
    return (node.symbol, node.token.lexeme if node.token else None, [_tree_shape(c) for c in node.children])


def lr0_prefer_shift_report(paths) -> list[PreferShiftRow]:
    """Run LR(0) with prefer_shift=True on each file and compare with LL(1)."""
    from .parsers.lr_driver import PREFER_SHIFT_NOTE
    rows = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            source = f.read()
        ll = run(source, "LL(1)")
        res = run(source, "LR(0)", prefer_shift=True)
        steps = res.parse.steps if res.parse else []
        same = res.accepted and ll.accepted and _tree_shape(res.parse.tree) == _tree_shape(ll.parse.tree)
        rows.append(PreferShiftRow(
            example=str(path).replace("\\", "/").split("/")[-1],
            accepted=res.accepted, same_tree_as_ll1=same,
            resolved=sum(PREFER_SHIFT_NOTE in s.action for s in steps), steps=len(steps),
            error="" if res.accepted else str(res.diagnostics[0])))
    return rows


def lr0_prefer_shift_markdown(rows: list[PreferShiftRow]) -> str:
    yn = {True: "yes", False: "no"}
    lines = [
        "# LR(0) with \"prefer shift\": results",
        "",
        "Generated by `python -m nexa lr0-report`. Do not edit by hand; run the command again instead.",
        "",
        f"LR(0) has {len(lr_tables()['LR(0)'].conflicts)} shift/reduce conflicts on grammar v2.1, so a real "
        "LR(0) parse stops at the first",
        "conflicting cell it reaches. The demo mode (`--prefer-shift` / GUI checkbox) instead takes the",
        "shift in every shift/reduce cell. **That is not LR(0) parsing**: it is an extra rule the table does",
        "not contain. This file records what happens when that rule is applied to each valid example.",
        "",
        "| Example | Accepted | Tree identical to LL(1) | Conflict cells resolved by shifting | Parser steps | Error |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| `{r.example}` | {yn[r.accepted]} | {yn[r.same_tree_as_ll1]} | {r.resolved} | "
                     f"{r.steps} | {r.error} |")
    n_acc = sum(r.accepted for r in rows)
    n_same = sum(r.same_tree_as_ll1 for r in rows)
    lines += [
        "",
        f"**Summary:** {n_acc}/{len(rows)} accepted, {n_same}/{len(rows)} with a tree identical to LL(1).",
        "",
        "Why this can work here: every one of the conflicts is \"shift a token vs reduce by an",
        "ε-production\". Shifting is right whenever the token can start the optional part; when it",
        "cannot, the cell holds only the reduce, so there is no conflict to resolve. Preferring shift",
        "is still a heuristic. It is not guaranteed for other grammars or programs, and it does not change",
        "the fact that grammar v2.1 is **not LR(0)**.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- semantic analysis
def semantic_status(result: RunResult) -> str:
    """'ACCEPTED - 0 semantic errors' / 'SEMANTIC ERRORS: n' (GUI status line and CLI)."""
    sem = result.semantic
    if sem is None:
        return "NOT ANALYSED: the program was not accepted by the parser"
    if sem.errors:
        return f"SEMANTIC ERRORS: {len(sem.errors)}"
    warn = f", {len(sem.warnings)} warning(s)" if sem.warnings else ""
    return f"ACCEPTED - 0 semantic errors{warn}"


# ---------------------------------------------------------------- phase status
@dataclass(frozen=True)
class PhaseStatus:
    """The badge of one compiler phase: state = ok | error | none (not run) | soon (does not exist yet)."""
    state: str
    count: int = 0          # errors (state "error"), or warnings (state "ok")
    note: str = ""          # one line, e.g. "45 tokens, 0 errors"

    @property
    def badge(self) -> str:
        return {"ok": "✓", "error": f"✗ {self.count}", "none": "–", "soon": "soon"}[self.state]


def phase_status(result: RunResult, numbers=(1, 2, 3, 4, 5, 6)) -> dict[int, PhaseStatus]:
    """Badges of the six phases for one run (GUI phase bar and `python -m nexa phases`).
    result.method == "" means no parser was chosen: phases 2 and 3 have not run."""
    lex = result.lex
    out: dict[int, PhaseStatus] = {}
    n_lex = len(lex.errors)
    out[1] = PhaseStatus("error" if n_lex else "ok", n_lex,
                         f"{len(lex.tokens)} tokens, {n_lex} lexical error{'s' if n_lex != 1 else ''}")
    if not result.method:
        out[2] = PhaseStatus("none", note="no parser chosen")
    elif not lex.ok:
        out[2] = PhaseStatus("none", note="not run: fix the lexical errors first")
    elif result.accepted:
        demo = ", prefer-shift demo" if result.prefer_shift else ""
        out[2] = PhaseStatus("ok", note=f"ACCEPTED ({result.method}{demo})")
    else:
        n_syn = sum(1 for d in result.diagnostics if d.phase == "SYNTAX") or 1
        out[2] = PhaseStatus("error", n_syn, f"REJECTED ({result.method})")
    sem = result.semantic
    if sem is None:
        why = ("no parser chosen" if not result.method else
               "not run: fix the lexical errors first" if not lex.ok else
               "not run: the prefer-shift demo is not a real parse" if result.accepted else
               "not run: the parser rejected the program")
        out[3] = PhaseStatus("none", note=why)
    else:
        e, w = len(sem.errors), len(sem.warnings)
        note = f"{e} semantic error{'s' if e != 1 else ''}, {w} warning{'s' if w != 1 else ''}"
        out[3] = PhaseStatus("error", e, note) if e else PhaseStatus("ok", w, note)
    for n in (4, 5, 6):
        out[n] = PhaseStatus("soon", note="coming soon")
    return {n: out[n] for n in numbers}


def symbols_text(result: RunResult) -> str:
    """Scopes + symbol table + SEMANTIC diagnostics, as printed by `python -m nexa symbols`."""
    from .semantic.symbols import TABLE_HEADERS, symbol_row
    sem = result.semantic
    out = ["SCOPES  (name, level, symbols declared there)"]
    out += ["  " + line for line in sem.table.scope_lines()]
    rows = [TABLE_HEADERS] + [symbol_row(s) for s in sem.table.symbols()]
    widths = [max(len(r[i]) for r in rows) for i in range(len(TABLE_HEADERS) - 1)]
    out.append("")
    out.append("SYMBOL TABLE  (Used at: r = read, w = write, call = called)")
    for k, r in enumerate(rows):
        out.append("  " + "  ".join(c.ljust(w) for c, w in zip(r, widths)) + "  " + r[-1])
        if k == 0:
            out.append("  " + "  ".join("-" * w for w in widths) + "  " + "-" * 7)
    out.append("")
    out.append(f"SEMANTIC DIAGNOSTICS  ({len(sem.errors)} error(s), {len(sem.warnings)} warning(s))")
    out += [f"  {d}" for d in sem.diagnostics] or ["  none"]
    out.append("")
    out.append(semantic_status(result))
    return "\n".join(out)


def types_text(result: RunResult) -> str:
    """Every typed expression (E.type) and the type errors, as printed by `python -m nexa types`."""
    from .ast_nodes import source_text
    from .semantic import types as T
    sem = result.semantic
    out = ["TYPE RULES  (docs/GRAMMAR_v2.1.md section 6; nexa/semantic/types.py)",
           "  widening NUM -> DEC -> PRECISE is implicit; narrowing is an error",
           "  ADD SUBTRACT MULTIPLY DIVIDE: numbers -> the wider type (NUM DIVIDE NUM = integer division); "
           "MOD: NUM; TEXT ADD TEXT: TEXT",
           "  EQ NE: equal types or two numbers; GT LT GE LE: numbers or two LETTERs -> FLAG; "
           "ALL ANY NOT: FLAG; unary minus: a number",
           "  conditions (CHECK RECHECK REPEAT, COUNT test) must be FLAG; array indexes must be NUM",
           f"  widths: {', '.join(f'{k} {v}' for k, v in T.WIDTH.items())}  (arrays: size x element width)",
           "", "TYPED EXPRESSIONS  (line:col  type  expression; '?' = not typed because of an error)"]
    for n in sorted(expression_nodes(result.ast), key=lambda n: (n.line, n.col)):
        out.append(f"  {n.line:>3}:{n.col:<3}  {(n.etype or '?'):<8} {source_text(n)}")
    type_errors = [d for d in sem.errors if d.message.startswith("type error:")]
    other = [d for d in sem.diagnostics if d not in type_errors]
    out += ["", f"TYPE ERRORS  ({len(type_errors)})"] + ([f"  {d}" for d in type_errors] or ["  none"])
    out += ["", f"OTHER SEMANTIC DIAGNOSTICS  ({len(other)})"] + ([f"  {d}" for d in other] or ["  none"])
    out += ["", semantic_status(result)]
    return "\n".join(out)


_EXPR_KINDS = {"BinaryOp", "UnaryOp", "Literal", "VarRef", "ArrayRef", "Length", "Call", "AcademicCall"}


def expression_nodes(program) -> list:
    """The AST's expression nodes (each has a type, E.type). A call written as a statement
    (F(x)/, FIND_COURSE("CS")/) is a statement: its value, if any, is not used."""
    from . import ast_nodes as A
    statements = {id(s) for n in program.walk() for s in (
        n.items if isinstance(n, A.Program) else n.stmts if isinstance(n, A.Block) else [])}
    return [n for n in program.walk() if type(n).__name__ in _EXPR_KINDS and id(n) not in statements]


# ---------------------------------------------------------------- grammar lab
# Left recursion, non-determinism and ambiguity checks (nexa/grammar/analysis.py) on the
# frozen grammar or on any grammar typed in the lab. The frozen grammar is only read.
_lab_cache: dict[tuple, object] = {}
_LAB_CACHE_SIZE = 32


def lab_presets():
    from .grammar.presets import PRESETS
    return PRESETS


def lab_report(text: str, name: str = "", max_length: int | None = None,
               time_limit: float | None = None, notes: tuple[str, ...] = ()):
    """Analyse grammar text (raises GrammarTextError). Results are cached per text and limits."""
    from .grammar.analysis import DEFAULT_MAX_LENGTH, DEFAULT_TIME_LIMIT, LabGrammar, analyze, parse_grammar_text
    max_length = DEFAULT_MAX_LENGTH if max_length is None else max_length
    time_limit = DEFAULT_TIME_LIMIT if time_limit is None else time_limit
    key = (text, name, max_length, time_limit, notes)
    if key in _lab_cache:
        return _lab_cache[key]
    lab = parse_grammar_text(text)
    frozen = LabGrammar.from_grammar(grammar())
    tables = (ll1_table(), lr_tables()) if lab.same_as(frozen) else None   # reuse the cached tables
    report = analyze(lab, name, max_length, time_limit, tables)
    report.notes[:0] = list(notes)
    if len(_lab_cache) >= _LAB_CACHE_SIZE:
        _lab_cache.pop(next(iter(_lab_cache)))
    _lab_cache[key] = report
    return report


def lab_preset_report(preset_name: str, max_length: int | None = None, time_limit: float | None = None):
    from .grammar.presets import get_preset
    p = get_preset(preset_name)
    return lab_report(p.text, p.name, max_length, time_limit, p.notes)


def lab_original_vs_current(max_length: int | None = None, time_limit: float | None = None) -> list[str]:
    """'Original spec -> v2.1' comparison lines."""
    from .grammar.analysis import compare_reports
    from .grammar.presets import CURRENT, ORIGINAL
    return compare_reports(lab_preset_report(ORIGINAL, max_length, time_limit),
                           lab_preset_report(CURRENT, max_length, time_limit))


# ---------------------------------------------------------------- SDD, annotated parse tree, TAC (phase 3)
def ir_blocker(result: RunResult) -> str | None:
    """Why the SDD cannot be evaluated (None: it can). It needs an accepted, error-free program."""
    if not result.method:
        return "No parser chosen: choose one and press Run."
    if not result.lex.ok:
        return f"Not generated: fix the {len(result.lex.errors)} lexical error(s) first."
    if result.prefer_shift:
        return "Not generated: the LR(0) prefer-shift demo is not a real parse."
    if not result.accepted:
        return "Not generated: the parser rejected the program (see Phase 2)."
    if result.semantic is not None and result.semantic.errors:
        n = len(result.semantic.errors)
        return f"Not generated: fix the {n} semantic / type error{'s' if n != 1 else ''} first (Semantic Errors tab)."
    return None


def annotate_program(result: RunResult):
    """The annotated parse tree (nexa.ir.annotate.Annotation) of an error-free run; None otherwise."""
    if ir_blocker(result) is not None:
        return None
    from .ir.annotate import annotate
    return annotate(result.parse.tree, result.semantic.table)


def sdd_text(find: str | None = None) -> str:
    """The SDD, one block per production (`python -m nexa sdd [--find TEXT]`)."""
    from .ir.sdd import entries
    from .ir.sdd import find as find_entries
    rows = find_entries(find) if find else entries()
    out = [f"SYNTAX-DIRECTED DEFINITION  ({len(rows)} of {len(entries())} productions"
           + (f" matching {find!r}" if find else "") + ")",
           "S = synthesized, I = inherited, local = a rule-local value; evaluated depth first, left to right"]
    for e in rows:
        out.append("")
        out.append(f"  {e.index:>3}  {e.head}")
        for r in e.rules:
            kind = {"S": "S", "I": "I", "local": "L"}[r.kind]
            out.append(f"         [{kind}] {r.text}")
        out.append(f"         attributes: {e.kinds_text}")
    return "\n".join(out)


@dataclass
class TacGroup:
    """Consecutive instructions that come from one source line (Three-Address Code tab, `tac`)."""
    line: int
    source: str                                     # that line of the program, stripped
    rows: list[tuple[int, str, str, int]]           # (number, labels, instruction, line)


def tac_groups(program, source: str) -> list[TacGroup]:
    src = source.splitlines()
    groups: list[TacGroup] = []
    for row in program.rows():
        line = row[3]
        if not groups or groups[-1].line != line:
            text = src[line - 1].strip() if 0 < line <= len(src) else ""
            groups.append(TacGroup(line, text, []))
        groups[-1].rows.append(row)
    return groups


def tac_export_text(program, source: str, title: str = "") -> str:
    """The Three-Address Code tab's Copy / Export .txt text (the `tac` command prints the same lines)."""
    out = [f"// three-address code{(' of ' + title) if title else ''}  ({program.summary})"]
    for g in tac_groups(program, source):
        out.append(f"        // line {g.line}: {g.source}")
        out += [f"  {k or '':>4}  {labels:<8}{instr}".rstrip() for k, labels, instr, _ in g.rows]
    return "\n".join(out)
