"""Content of the "Learn Nexa" language guide (data only; nexa/ui/guide_page.py displays it).

Every example marked expect="ACCEPTED" gets a "Try it" button, and tests/test_screens.py checks
that it really is accepted by LL(1) and LALR(1). Examples of mistakes carry the outcome the
compiler must produce instead ("SYNTAX", "LEXICAL"), which the tests also check. "SEMANTIC"
marks code that parses but is a type error for the semantic analyzer (a later milestone).

Source of truth for the language: docs/GRAMMAR_v2.1.md and nexa/tokens.py.
"""
from __future__ import annotations

from dataclasses import dataclass

KEYWORD_HEADERS = ("Keyword", "Meaning", "Equivalent in C / Python", "Example")


@dataclass(frozen=True)
class Example:
    title: str
    code: str
    expect: str = "ACCEPTED"     # ACCEPTED | SYNTAX | LEXICAL | SEMANTIC
    note: str = ""

    @property
    def runnable(self) -> bool:
        """Only correct programs get a "Try it" button."""
        return self.expect == "ACCEPTED"


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    intro: str
    rows: tuple[tuple[str, ...], ...]
    examples: tuple[Example, ...]
    headers: tuple[str, ...] = KEYWORD_HEADERS
    notes: tuple[str, ...] = ()

    @property
    def is_keyword_table(self) -> bool:
        return self.headers == KEYWORD_HEADERS


SECTIONS: tuple[Section, ...] = (
    Section(
        "structure", "Program structure",
        "Every program starts with BEGIN and ends with FINISH. Each statement ends with the terminator "
        "<b>/</b>, not a semicolon. Keywords are UPPERCASE and case-sensitive: <code>begin</code> is an "
        "ordinary identifier.",
        (
            ("BEGIN", "Start of the program", "int main() {  /  (start of a script)", "BEGIN"),
            ("FINISH", "End of the program", "}  (end of main)", "FINISH"),
            ("/", "Statement terminator", ";  /  end of line", "SHOW(1)/"),
            ("//", "Comment to the end of the line", "//  /  #", "// my first program"),
            ("identifier", "Letter or _ first, then letters, digits or _ (ASCII)",
             "same rule as C / Python names", "student_marks, _tmp, x1"),
        ),
        (
            Example("Smallest program that prints something",
                    'BEGIN\n// say hello\nSHOW("Hello, Nexa")/\nFINISH'),
        ),
        notes=("Statements may appear directly between BEGIN and FINISH; TASK functions too, but only there "
               "(not inside a block).",),
    ),
    Section(
        "types", "Data types",
        "Every variable has one of six types. EMPTY is used only as the return type of a TASK that gives "
        "back nothing.",
        (
            ("NUM", "Whole number", "int", "NUM age := 20/"),
            ("DEC", "Decimal number (floating point)", "double  /  float", "DEC gpa := 3.75/"),
            ("PRECISE", "Exact decimal (for money)", "decimal.Decimal", "PRECISE fee := 125000.75/"),
            ("TEXT", "String in double quotes", "char*  /  str", 'TEXT name := "Ali"/'),
            ("LETTER", "One character in single quotes", "char  /  str of length 1", "LETTER grade := 'A'/"),
            ("FLAG", "Boolean: TRUE or FALSE", "bool", "FLAG passed := TRUE/"),
            ("EMPTY", "No value (TASK return type only)", "void  /  None", "TASK EMPTY greet() { ... }"),
        ),
        (
            Example("One variable of every type",
                    "BEGIN\nNUM age := 20/\nDEC gpa := 3.75/\nPRECISE fee := 125000.75/\n"
                    "TEXT name := \"Ali\"/\nLETTER grade := 'A'/\nFLAG passed := TRUE/\nSHOW(name)/\nFINISH"),
        ),
        notes=("Strings support the escapes \\n \\t \\\" \\' \\\\ and cannot span lines. A LETTER holds exactly "
               "one character or one escape.",
               "Numbers: 85 and 3.14 are valid; 5. and 12abc are LEXICAL errors.",),
    ),
    Section(
        "variables", "Variables and assignment",
        "Declare a variable with its type, optionally with a first value. Assign with <b>:=</b> "
        "(a single = is not an operator in Nexa).",
        (
            (":=", "Assignment", "=", "marks := 90/"),
            ("NUM x/", "Declaration without a value", "int x;", "NUM total/"),
            ("NUM x := e/", "Declaration with a value", "int x = e;", "NUM total := 0/"),
        ),
        (
            Example("Declare, then assign",
                    "BEGIN\nNUM total/\nNUM bonus := 5/\ntotal := 80 ADD bonus/\nSHOW(total)/\nFINISH"),
        ),
        notes=("Reading a variable before it has a value is an error at run time.",),
    ),
    Section(
        "io", "Input / Output",
        "SHOW prints one expression. ACCEPT reads a value from the user into a variable or an array element.",
        (
            ("SHOW", "Print a value", "printf  /  print()", 'SHOW("Total: ")/'),
            ("ACCEPT", "Read a value into a variable", "scanf  /  input()", "ACCEPT(age)/"),
        ),
        (
            Example("Read a number and print it", "BEGIN\nNUM age/\nACCEPT(age)/\nSHOW(age)/\nFINISH"),
        ),
    ),
    Section(
        "arithmetic", "Arithmetic operators",
        "Arithmetic operators are words, not symbols. The only symbol is unary minus, which can only go "
        "in front of a value.",
        (
            ("ADD", "Addition (also joins two TEXT values)", "+", "a ADD b"),
            ("SUBTRACT", "Subtraction", "-  (binary)", "a SUBTRACT b"),
            ("MULTIPLY", "Multiplication", "*", "a MULTIPLY b"),
            ("DIVIDE", "Division", "/", "a DIVIDE b"),
            ("MOD", "Remainder", "%", "a MOD 2"),
            ("-", "Unary minus (prefix only)", "-x", "-5,  -x,  -(a ADD b)"),
        ),
        (
            Example("Average of three marks",
                    "BEGIN\nNUM a := 70/\nNUM b := 80/\nNUM c := 90/\n"
                    "NUM avg := (a ADD b ADD c) DIVIDE 3/\nSHOW(avg)/\nFINISH"),
            Example("Unary minus", "BEGIN\nDEC loss := -2.5 MULTIPLY 4/\nSHOW(loss)/\nFINISH"),
        ),
    ),
    Section(
        "relational", "Relational operators",
        "Comparisons give a FLAG. They cannot be chained: write <code>1 LT x ALL x LT 3</code>, "
        "not <code>1 LT x LT 3</code>.",
        (
            ("EQ", "Equal to", "==", "a EQ b"),
            ("NE", "Not equal to", "!=", "a NE b"),
            ("GT", "Greater than", ">", "marks GT 50"),
            ("LT", "Less than", "<", "age LT 18"),
            ("GE", "Greater than or equal to", ">=", "marks GE 80"),
            ("LE", "Less than or equal to", "<=", "count LE 5"),
        ),
        (
            Example("Compare two marks",
                    "BEGIN\nNUM marks := 72/\nFLAG pass := marks GE 50/\nSHOW(pass)/\nFINISH"),
        ),
    ),
    Section(
        "logical", "Logical operators and TRUE / FALSE",
        "ALL means \"and\", ANY means \"or\". NOT binds tighter than comparisons, so put the comparison in "
        "parentheses: <code>NOT (marks GT 50)</code>.",
        (
            ("ALL", "Logical AND", "&&  /  and", "a GT 0 ALL b GT 0"),
            ("ANY", "Logical OR", "||  /  or", "x EQ 0 ANY y EQ 0"),
            ("NOT", "Logical NOT", "!  /  not", "NOT (marks GT 50)"),
            ("TRUE", "Boolean true", "true  /  True", "FLAG ok := TRUE/"),
            ("FALSE", "Boolean false", "false  /  False", "FLAG done := FALSE/"),
        ),
        (
            Example("Combine conditions",
                    "BEGIN\nNUM marks := 85/\nNUM age := 19/\nFLAG ok := marks GE 80 ALL age LT 25/\n"
                    "FLAG low := NOT (marks GT 50)/\nFLAG any := ok ANY low/\nSHOW(any)/\nFINISH"),
        ),
    ),
    Section(
        "precedence", "Operator precedence",
        "From highest to lowest (docs/GRAMMAR_v2.1.md, section 4). Operators on the same row are evaluated "
        "left to right.",
        (
            ("1", "( … )", "—", "Primary"),
            ("2", "NOT, unary -", "right (prefix)", "Unary"),
            ("3", "MULTIPLY  DIVIDE  MOD", "left", "Term / TermTail"),
            ("4", "ADD  SUBTRACT", "left", "ArithExpr / ArithTail"),
            ("5", "EQ  NE  GT  LT  GE  LE", "non-associative (cannot be chained)", "RelExpr / RelTail"),
            ("6", "ALL", "left", "AndExpr / AndTail"),
            ("7", "ANY", "left", "OrExpr / OrTail"),
        ),
        (
            Example("MULTIPLY before ADD: 2 ADD 3 MULTIPLY 4 is 14",
                    "BEGIN\nNUM r := 2 ADD 3 MULTIPLY 4/\nNUM s := (2 ADD 3) MULTIPLY 4/\nSHOW(r)/\nSHOW(s)/\nFINISH"),
        ),
        headers=("Priority", "Operators", "Associativity", "Grammar level"),
    ),
    Section(
        "conditions", "Conditions",
        "CHECK is if, RECHECK is else-if and OTHERWISE is else. The condition is in parentheses and every "
        "branch is a block in braces { }.",
        (
            ("CHECK", "If", "if (cond) { }", "CHECK (marks GE 90) { … }"),
            ("RECHECK", "Else if", "else if (cond) { }  /  elif", "RECHECK (marks GE 60) { … }"),
            ("OTHERWISE", "Else", "else { }", "OTHERWISE { … }"),
        ),
        (
            Example("Grade from marks",
                    'BEGIN\nNUM marks := 72/\nCHECK (marks GE 90)\n{\n    SHOW("A")/\n}\n'
                    'RECHECK (marks GE 60)\n{\n    SHOW("B")/\n}\nOTHERWISE\n{\n    SHOW("C")/\n}\nFINISH'),
        ),
    ),
    Section(
        "loops", "Loops",
        "REPEAT is a while loop. COUNT is a for loop whose header has three parts separated by "
        "<b>;</b> (init; condition; update). EXIT and SKIP only work inside a loop.",
        (
            ("REPEAT", "While loop", "while (cond) { }", "REPEAT (n LE 5) { … }"),
            ("COUNT", "For loop: init; condition; update", "for (i = 0; i < 5; i++)",
             "COUNT (NUM i := 0; i LT 5; i := i ADD 1) { … }"),
            ("EXIT", "Leave the loop", "break", "EXIT/"),
            ("SKIP", "Go to the next iteration", "continue", "SKIP/"),
        ),
        (
            Example("REPEAT: count to 5",
                    "BEGIN\nNUM n := 1/\nREPEAT (n LE 5)\n{\n    SHOW(n)/\n    n := n ADD 1/\n}\nFINISH"),
            Example("COUNT with SKIP and EXIT",
                    "BEGIN\nCOUNT (NUM i := 0; i LT 10; i := i ADD 1)\n{\n    CHECK (i MOD 2 EQ 0) { SKIP/ }\n"
                    "    CHECK (i GT 7) { EXIT/ }\n    SHOW(i)/\n}\nFINISH"),
        ),
    ),
    Section(
        "functions", "Functions",
        "A TASK has a return type (or EMPTY), a name and scalar parameters. GIVE returns a value; GIVE/ "
        "alone returns from an EMPTY task. Tasks are declared at the top level, before they are called.",
        (
            ("TASK", "Define a function", "int f(int a) { }  /  def f(a):", "TASK NUM twice(NUM a) { … }"),
            ("GIVE", "Return a value", "return", "GIVE a MULTIPLY 2/"),
            ("EMPTY", "Returns nothing", "void  /  None", "TASK EMPTY hello() { … }"),
        ),
        (
            Example("A function that returns a value",
                    "BEGIN\nTASK NUM add_two(NUM first, NUM second)\n{\n    GIVE first ADD second/\n}\n"
                    "NUM result := add_two(4, 5)/\nSHOW(result)/\nFINISH"),
            Example("An EMPTY task called as a statement",
                    'BEGIN\nTASK EMPTY greet()\n{\n    SHOW("Welcome to Nexa")/\n    GIVE/\n}\ngreet()/\nFINISH'),
        ),
        notes=("Parameters are scalars only (no arrays) and recursion is not allowed in v2.1.",),
    ),
    Section(
        "arrays", "Arrays",
        "Declare an array with ARRAY, its element type and a constant size. Index from 0 with [ ]. "
        "LENGTH gives the number of elements.",
        (
            ("ARRAY", "Declare a fixed-size array", "int a[3];  /  [0] * 3", "ARRAY NUM scores[3]/"),
            ("a[i]", "Element i (from 0)", "a[i]", "scores[0] := 70/"),
            ("LENGTH", "Number of elements", "sizeof(a)/sizeof(a[0])  /  len(a)", "LENGTH(scores)"),
        ),
        (
            Example("Fill and print an array",
                    "BEGIN\nARRAY NUM scores[3]/\nscores[0] := 70/\nscores[1] := 80/\nscores[2] := 90/\n"
                    "COUNT (NUM i := 0; i LT LENGTH(scores); i := i ADD 1)\n{\n    SHOW(scores[i])/\n}\nFINISH"),
        ),
    ),
    Section(
        "academic", "Academic commands",
        "Built-in commands for the admissions domain. The three search commands print the matching records "
        "and give back how many they found.",
        (
            ("SEARCH_UNIVERSITY", "Search universities by location. Arguments: (TEXT location). Returns NUM",
             "count = search_university(location)", 'SEARCH_UNIVERSITY("Pakistan")'),
            ("FIND_COURSE", "Search courses by name. Arguments: (TEXT name). Returns NUM",
             "count = find_course(name)", 'FIND_COURSE("Computer Science")'),
            ("CHECK_ELIGIBILITY", "Is marks GE minimum? Arguments: (NUM|DEC marks, NUM|DEC minimum). "
             "Returns FLAG", "marks >= minimum", "CHECK_ELIGIBILITY(85, 80)"),
            ("FIND_SCHOLARSHIP", "Search scholarships by category. Arguments: (TEXT category). Returns NUM",
             "count = find_scholarship(category)", 'FIND_SCHOLARSHIP("Merit")'),
        ),
        (
            Example("Eligibility and scholarships",
                    'BEGIN\nNUM student_marks := 85/\nNUM found := SEARCH_UNIVERSITY("Pakistan")/\n'
                    'FIND_COURSE("Computer Science")/\nFLAG eligible := CHECK_ELIGIBILITY(student_marks, 80)/\n'
                    'CHECK (eligible)\n{\n    FIND_SCHOLARSHIP("Merit")/\n}\nFINISH'),
        ),
    ),
    Section(
        "mistakes", "Common mistakes",
        "Each mistake below is shown with the error the compiler gives, followed by the correct version.",
        (
            ("5 - 3", "- is unary only; there is no binary minus symbol", "5 - 3", "5 SUBTRACT 3"),
            ("1 LT 2 LT 3", "Comparisons cannot be chained", "1 < x < 3 (Python)", "1 LT 2 ALL 2 LT 3"),
            ("x := 1//note", "// always wins over /, so the terminator is eaten by the comment",
             "—", "x := 1/ //note"),
            ("NOT marks GT 50", "Means (NOT marks) GT 50, a type error", "!marks > 50", "NOT (marks GT 50)"),
        ),
        (
            Example("Wrong: binary minus", "BEGIN\nNUM d := 5 - 3/\nFINISH", expect="SYNTAX",
                    note="SYNTAX error: unexpected MINUS"),
            Example("Right: SUBTRACT", "BEGIN\nNUM d := 5 SUBTRACT 3/\nSHOW(d)/\nFINISH"),
            Example("Wrong: chained comparison", "BEGIN\nFLAG f := 1 LT 2 LT 3/\nFINISH", expect="SYNTAX",
                    note="SYNTAX error: unexpected LT"),
            Example("Right: join the comparisons with ALL",
                    "BEGIN\nFLAG f := 1 LT 2 ALL 2 LT 3/\nSHOW(f)/\nFINISH"),
            Example("Wrong: comment right after a value", "BEGIN\nNUM x := 1//note\nSHOW(x)/\nFINISH",
                    expect="SYNTAX", note="SYNTAX error on the next line: the '/' was read as part of '//'"),
            Example("Right: terminator, a space, then the comment",
                    "BEGIN\nNUM x := 1/ //note\nSHOW(x)/\nFINISH"),
            Example("Wrong: NOT without parentheses",
                    "BEGIN\nNUM marks := 40/\nFLAG low := NOT marks GT 50/\nFINISH", expect="SEMANTIC",
                    note="Parses, but NOT is applied to a NUM: a type error once the semantic analyzer exists"),
            Example("Right: NOT around the whole comparison",
                    "BEGIN\nNUM marks := 40/\nFLAG low := NOT (marks GT 50)/\nSHOW(low)/\nFINISH"),
        ),
    ),
)


def all_examples() -> list[tuple[Section, Example]]:
    return [(s, e) for s in SECTIONS for e in s.examples]


def keywords_in_guide() -> set[str]:
    """First-column entries of every keyword table."""
    return {row[0] for s in SECTIONS if s.is_keyword_table for row in s.rows}
