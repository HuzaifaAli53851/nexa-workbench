"""Character-by-character replay of the lexer DFA (line by line, or the whole program).

The replay uses only the DFA data of nexa.lexer (TRANSITIONS, ACCEPTING, STATE_DESCRIPTIONS,
char_class, the stuck-state error texts and the escape table) and follows the same rules as
the lexer: whitespace is skipped by the start state, maximal munch, no back-tracking, SERR
consumes exactly one character, and after an error scanning restarts at the next character.
Tests check that the replay produces exactly the lexer's tokens and errors.

One step per source character:
  * whitespace outside a lexeme: S0 -> S0, "skip whitespace" / "skip whitespace (newline)";
  * a character inside a lexeme: from -> to, "continue";
  * the LAST character of a lexeme (the next character has no transition, or SERR was
    reached): its step carries the result: "accept INT_LIT '85'", "keyword check: ...",
    "comment discarded" or "ERROR: <the lexer's message>". Its `note` says why the DFA stopped.

Tokens never span lines (strings, characters and comments stop at a newline), so a line can
be replayed on its own: the steps of a line are the same in both modes.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .errors import Diagnostic
from .lexer import (_STUCK_MESSAGES, ACCEPTING, ESCAPES, NEWLINE, STATE_DESCRIPTIONS, TRANSITIONS, WS,
                    char_class)
from .tokens import RESERVED_WORDS, SINGLE_CHAR_TOKENS, Token

START = "S0"
SKIP, CONTINUE, ACCEPT, KEYWORD, COMMENT, ERROR = "skip", "continue", "accept", "keyword", "comment", "error"
_SHOWN = {" ": "␣", "\t": "→", "\n": "↵", "\r": "␍", "": "EOF"}


def show_char(ch: str) -> str:
    """Visible form of a character: space ␣, tab →, newline ↵."""
    return _SHOWN.get(ch, ch)


@dataclass
class DfaStep:
    line: int
    column: int
    char: str
    cls: str                       # character class (lexer.char_class)
    before: str                    # state before reading the character
    after: str                     # state after reading it
    action: str
    kind: str                      # skip | continue | accept | keyword | comment | error
    lexeme: str = ""               # the lexeme read so far, including this character
    lexeme_line: int = 0           # where the lexeme starts
    lexeme_col: int = 0
    token: Token | None = None     # set on the step that completes a token
    errors: list[Diagnostic] = field(default_factory=list)
    note: str = ""                 # why the DFA stopped (last step of a lexeme)

    @property
    def shown(self) -> str:
        return show_char(self.char)

    @property
    def is_newline(self) -> bool:
        return self.char == "\n"

    @property
    def ends_lexeme(self) -> bool:
        return self.kind in (ACCEPT, KEYWORD, COMMENT, ERROR)

    @property
    def failed(self) -> bool:
        """The row is shown red: the DFA got stuck, or the accepted string has a bad escape."""
        return bool(self.errors)

    @property
    def is_edge(self) -> bool:
        """A real DFA transition (whitespace skipping is not one)."""
        return self.kind != SKIP


@dataclass
class LineSummary:
    line: int
    text: str
    tokens: list[Token]
    states: list[str]              # states visited on this line, in first-visit order
    errors: list[Diagnostic]
    first_step: int | None         # index of the line's first step in the whole-program list
    steps: int                     # number of steps on the line (newline not included)

    @property
    def tokens_text(self) -> str:
        return " ".join(token_text(t) for t in self.tokens)


@dataclass
class DfaRun:
    source: str
    steps: list[DfaStep]
    tokens: list[Token]            # same as the lexer's, EOF included
    errors: list[Diagnostic]       # same as the lexer's
    state_visits: dict[str, int]   # S0 once per lexeme + every state entered (same as workbench.dfa_usage)
    edge_counts: dict[tuple[str, str], int]
    error_states: set[str]
    lines: list[LineSummary]

    def tokens_until(self, index: int) -> list[Token]:
        """Tokens completed by steps[0..index]."""
        return [s.token for s in self.steps[:index + 1] if s.token is not None]

    def line_steps(self, line: int) -> list[DfaStep]:
        return [s for s in self.steps if s.line == line and not s.is_newline]


def token_text(t: Token) -> str:
    return f"<{t.type}, {t.lexeme}>"


# ------------------------------------------------------------------ the replay
def _simulate(source: str, first_line: int = 1) -> tuple[list[DfaStep], list[Token], list[Diagnostic]]:
    steps: list[DfaStep] = []
    tokens: list[Token] = []
    errors: list[Diagnostic] = []
    pos, line, col, n = 0, first_line, 1, len(source)

    def advance() -> None:
        nonlocal pos, line, col
        if source[pos] == "\n":
            line, col = line + 1, 1
        else:
            col += 1
        pos += 1

    while True:
        while pos < n and char_class(source[pos]) in (WS, NEWLINE):
            ch = source[pos]
            steps.append(DfaStep(line, col, ch, char_class(ch), START, START,
                                 "skip whitespace (newline)" if ch == "\n" else "skip whitespace", SKIP))
            advance()
        if pos >= n:
            tokens.append(Token("EOF", "", line, col))
            return steps, tokens, errors

        start_line, start_col = line, col
        state, text, own = START, "", []
        while True:
            ch = source[pos] if pos < n else ""
            nxt = TRANSITIONS[state].get(char_class(ch))
            if nxt is None:
                break
            text += ch
            step = DfaStep(line, col, ch, char_class(ch), state, nxt, "continue", CONTINUE,
                           text, start_line, start_col)
            steps.append(step)
            own.append(step)
            advance()
            state = nxt
            if state == "SERR":                    # consume exactly one bad character
                break
        if not own:                                # S0 has a move for every non-blank character
            raise AssertionError(f"DFA could not start at line {line}, column {col}")
        last = own[-1]
        if state == "SERR":
            last.note = "SERR reads exactly one character, then the DFA stops"
        elif pos >= n:
            last.note = f"end of input: the DFA stops in {state}"
        else:
            la = source[pos]
            last.note = f"next character {show_char(la)} ({char_class(la)}) has no transition from {state}"

        if state not in ACCEPTING:
            msg = _STUCK_MESSAGES.get(state, "invalid token '{lex}'").format(lex=text)
            d = Diagnostic("LEXICAL", msg, start_line, start_col)
            errors.append(d)
            last.kind, last.action, last.errors = ERROR, f"ERROR: {msg}", [d]
            continue
        kind = ACCEPTING[state]
        if kind is None:
            last.kind, last.action = COMMENT, "comment discarded"
            continue

        value: object = None
        bad: list[Diagnostic] = []
        if kind == "ID_OR_KEYWORD":
            ttype = text if text in RESERVED_WORDS else "ID"
        elif kind in ("DELIMITER", "MINUS"):
            ttype = SINGLE_CHAR_TOKENS[text]
        elif kind == "INT_LIT":
            ttype, value = kind, int(text)
        elif kind == "DEC_LIT":
            ttype, value = kind, text
        elif kind in ("STR_LIT", "CHAR_LIT"):
            ttype = kind
            value = _decode(text[1:-1], start_line, start_col, bad)
        else:
            ttype = kind
        tok = Token(ttype, text, start_line, start_col, value)
        tokens.append(tok)
        last.token = tok
        if kind == "ID_OR_KEYWORD" and ttype != "ID":
            last.kind, last.action = KEYWORD, f"keyword check: '{text}' is a reserved word -> {ttype}"
        else:
            last.kind, last.action = ACCEPT, f"accept {ttype} '{text}'"
        if bad:
            errors.extend(bad)
            last.errors = bad
            last.action += "; " + "; ".join(f"ERROR: {d.message}" for d in bad)


def _decode(body: str, line: int, col: int, errors: list[Diagnostic]) -> str:
    """Escape sequences, with the lexer's rules (ESCAPES) and error text."""
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\":
            esc = body[i + 1]
            if esc not in ESCAPES:
                errors.append(Diagnostic("LEXICAL", f"unknown escape sequence '\\{esc}'", line, col))
            out.append(ESCAPES.get(esc, esc))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


# ------------------------------------------------------------------ public API
def dfa_steps(source: str) -> list[DfaStep]:
    """Every step of the whole program, first line to last, newlines included."""
    return _simulate(source)[0]


def dfa_steps_for_line(source: str, line_no: int) -> list[DfaStep]:
    """The steps of one line, replayed on that line's text alone (its newline is not a step)."""
    lines = source.split("\n")
    if not 1 <= line_no <= len(lines):
        raise ValueError(f"line {line_no} does not exist (the program has {len(lines)} lines)")
    return _simulate(lines[line_no - 1], first_line=line_no)[0]


def source_lines(source: str) -> list[str]:
    lines = source.split("\n")
    if len(lines) > 1 and lines[-1] == "":
        lines.pop()                    # the empty text after a final newline is not a line
    return lines


def simulate(source: str) -> DfaRun:
    steps, tokens, errors = _simulate(source)
    visits: Counter = Counter()
    edges: Counter = Counter()
    error_states: set[str] = set()
    for s in steps:
        if not s.is_edge:
            continue
        if s.before == START and s.lexeme == s.char:          # first character of a lexeme
            visits[START] += 1
        visits[s.after] += 1
        edges[(s.before, s.after)] += 1
        if s.kind == ERROR:
            error_states.add(s.after)

    first: dict[int, int] = {}
    for i, s in enumerate(steps):
        if not s.is_newline:
            first.setdefault(s.line, i)
    summaries = []
    for no, text in enumerate(source_lines(source), start=1):
        own = [s for s in steps if s.line == no and not s.is_newline]
        states: list[str] = []
        for s in own:
            if s.is_edge:
                for st in (s.before, s.after):
                    if st not in states:
                        states.append(st)
        summaries.append(LineSummary(
            no, text, [t for t in tokens if t.line == no and t.type != "EOF"], states,
            [d for d in errors if d.line == no], first.get(no), len(own)))
    return DfaRun(source, steps, tokens, errors, dict(visits), dict(edges), error_states, summaries)


# ------------------------------------------------------------------ text output (CLI)
STEP_HEADERS = ["Col", "Char", "Class", "From", "To", "Action"]
ALL_STEP_HEADERS = ["Line"] + STEP_HEADERS
SUMMARY_HEADERS = ["Line", "Tokens on the line", "States visited", "Errors"]


def step_row(s: DfaStep, with_line: bool = False) -> list[str]:
    row = [str(s.column), s.shown, s.cls, s.before, s.after, s.action]
    return ([str(s.line)] + row) if with_line else row


def summary_row(ls: LineSummary) -> list[str]:
    return [str(ls.line), ls.tokens_text, " ".join(ls.states),
            "; ".join(f"col {d.column}: {d.message}" for d in ls.errors)]


def _table(headers: list[str], rows: list[list[str]], indent: str = "  ") -> list[str]:
    widths = [max(len(r[i]) for r in [headers] + rows) for i in range(len(headers) - 1)]
    out = [indent + "  ".join(h.ljust(w) for h, w in zip(headers, widths)) + "  " + headers[-1],
           indent + "  ".join("-" * w for w in widths) + "  " + "-" * len(headers[-1])]
    out += [indent + "  ".join(c.ljust(w) for c, w in zip(r, widths)) + "  " + r[-1] for r in rows]
    return out


def line_report(source: str, line_no: int) -> str:
    steps = dfa_steps_for_line(source, line_no)
    text = source.split("\n")[line_no - 1]
    toks = [s.token for s in steps if s.token is not None]
    errs = [d for s in steps for d in s.errors]
    out = [f"Line {line_no}: {text}", ""]
    out += _table(STEP_HEADERS, [step_row(s) for s in steps]) if steps else ["  (empty line: no steps)"]
    out += ["", f"{len(steps)} steps.  Tokens: {' '.join(token_text(t) for t in toks) or 'none'}",
            f"Errors: {'; '.join(f'col {d.column}: {d.message}' for d in errs) or 'none'}"]
    return "\n".join(out)


def program_report(source: str) -> str:
    run = simulate(source)
    out = [f"WHOLE PROGRAM  ({len(run.steps)} steps, {len(run.tokens)} tokens including EOF, "
           f"{len(run.errors)} lexical error(s))", ""]
    out += _table(ALL_STEP_HEADERS, [step_row(s, True) for s in run.steps])
    out += ["", "PER-LINE SUMMARY", ""]
    out += _table(SUMMARY_HEADERS, [summary_row(ls) for ls in run.lines])
    out += ["", "STATE VISITS  (S0 once per lexeme, then every state entered)", ""]
    out += _table(["State", "Visits", "Meaning"],
                  [[st, str(run.state_visits.get(st, 0)), STATE_DESCRIPTIONS[st]
                    + ("  [LEXICAL error stopped here]" if st in run.error_states else "")]
                   for st in TRANSITIONS])
    out += ["", "EDGE COUNTS  (transitions actually taken)", ""]
    out += _table(["From", "To", "Count"],
                  [[a, b, str(c)] for (a, b), c in sorted(run.edge_counts.items(), key=lambda kv: (-kv[1], kv[0]))])
    return "\n".join(out)
