# Nexa Grammar v2.1 (frozen)

Supersedes the starting grammar in spec section 15. The machine-readable copy that every parser uses is
`nexa/grammar/nexa_grammar.py`. **If this document and that file disagree, that file is the source of truth.**
Any change to it must update this document, the tests, and the version number.

## 1. Decisions recorded for v2.1

| # | Topic | Decision |
|---|---|---|
| 1 | Interface | Python + PySide6 desktop app. No web stack. |
| 2 | `COUNT` header | Three parts separated by `;`: `COUNT (NUM i := 0; i LT 5; i := i ADD 1)`. `/` is still the normal statement terminator. |
| 3 | Negation | New token `-` (`MINUS`), **prefix only**: `-5`, `-x`, `-(a ADD b)`. Binary subtraction is still only `SUBTRACT`. `5 - 3` is a syntax error. |
| 4 | Declarations | `NUM x/` (no value) is allowed. Reading a variable before it has a value is an error (see 6.2). |
| 5 | Academic commands | `CHECK_ELIGIBILITY` returns `FLAG`. `SEARCH_UNIVERSITY`, `FIND_COURSE` and `FIND_SCHOLARSHIP` print the matching records and return a `NUM` (the match count). |
| 6 | `DEC` / `PRECISE` | `DEC` is a Python `float`. `PRECISE` is a Python `decimal.Decimal`. |
| 7 | Conditions | `CHECK`, `RECHECK` and `REPEAT` take **any expression**. The semantic analyzer requires it to be `FLAG`. This makes `CHECK (eligible)` legal. |
| 8 | Functions | `TASK` is allowed **only at the top level** (between `BEGIN` and `FINISH`, not inside a block). Parameters are scalars only (no array parameters in v2.1). |
| 9 | `GIVE` | `GIVE expr/` returns a value. `GIVE/` returns from an `EMPTY` function. |
| 10 | Input | `ACCEPT(x)/` and `ACCEPT(a[i])/` are both allowed. |
| 11 | Reserved words | All 42 words in spec section 6 are kept, unchanged. |

## 2. Lexical additions (to spec sections 9 and 14)

| Token | Lexeme | Notes |
|---|---|---|
| `SEMICOLON` | `;` | Used only inside the `COUNT` header. |
| `MINUS` | `-` | Unary minus only. |

* String escapes supported: `\n  \t  \"  \'  \\`. Any other escape is a LEXICAL error. Strings cannot span lines.
* A character literal must contain exactly one character or one escape.
* `12abc`, `5.` and `1.2.3` are LEXICAL errors ("malformed number"). The lexer does not split them.
* **`//` always wins over `/`** (spec section 9). As a result, `x := 1//note` has **no terminator**. Write `x := 1/ //note`.
  This is the spec's own rule, and the lexer tests cover it.

## 3. The grammar

Notation: `UpperCamel` = non-terminal, `UPPERCASE` = terminal (token type), `ε` = empty.

```
Program        -> BEGIN TopList FINISH
TopList        -> TopItem TopList | ε
TopItem        -> FunctionDecl | Stmt

FunctionDecl   -> TASK ReturnType ID LPAREN ParamsOpt RPAREN Block
ReturnType     -> DataType | EMPTY
ParamsOpt      -> Param ParamTail | ε
ParamTail      -> COMMA Param ParamTail | ε
Param          -> DataType ID

Block          -> LBRACE StmtList RBRACE
StmtList       -> Stmt StmtList | ε

Stmt           -> VarDecl | ArrayDecl | IdStmt | InputStmt | OutputStmt | ReturnStmt
                | IfStmt | RepeatStmt | CountStmt | ExitStmt | SkipStmt | AcademicStmt

VarDecl        -> DataType ID VarInit TERMINATOR
VarInit        -> ASSIGN Expr | ε
ArrayDecl      -> ARRAY DataType ID LBRACKET INT_LIT RBRACKET TERMINATOR

IdStmt         -> ID IdStmtTail TERMINATOR
IdStmtTail     -> ASSIGN Expr                              (x := e)
                | LBRACKET Expr RBRACKET ASSIGN Expr       (a[i] := e)
                | LPAREN ArgsOpt RPAREN                    (F(args))

InputStmt      -> ACCEPT LPAREN LValue RPAREN TERMINATOR
LValue         -> ID IndexOpt
IndexOpt       -> LBRACKET Expr RBRACKET | ε
OutputStmt     -> SHOW LPAREN Expr RPAREN TERMINATOR
ReturnStmt     -> GIVE ReturnValue TERMINATOR
ReturnValue    -> Expr | ε
ExitStmt       -> EXIT TERMINATOR
SkipStmt       -> SKIP TERMINATOR
AcademicStmt   -> AcademicCall TERMINATOR

IfStmt         -> CHECK LPAREN Expr RPAREN Block ElsePart
ElsePart       -> RECHECK LPAREN Expr RPAREN Block ElsePart | OTHERWISE Block | ε
RepeatStmt     -> REPEAT LPAREN Expr RPAREN Block
CountStmt      -> COUNT LPAREN CountInit SEMICOLON Expr SEMICOLON CountUpdate RPAREN Block
CountInit      -> DataType ID ASSIGN Expr | ID ASSIGN Expr
CountUpdate    -> ID ASSIGN Expr

Expr           -> OrExpr
OrExpr         -> AndExpr OrTail
OrTail         -> ANY AndExpr OrTail | ε
AndExpr        -> RelExpr AndTail
AndTail        -> ALL RelExpr AndTail | ε
RelExpr        -> ArithExpr RelTail
RelTail        -> RelOp ArithExpr | ε
ArithExpr      -> Term ArithTail
ArithTail      -> ADD Term ArithTail | SUBTRACT Term ArithTail | ε
Term           -> Unary TermTail
TermTail       -> MULTIPLY Unary TermTail | DIVIDE Unary TermTail | MOD Unary TermTail | ε
Unary          -> NOT Unary | MINUS Unary | Primary
Primary        -> ID IdSuffix | INT_LIT | DEC_LIT | STR_LIT | CHAR_LIT | TRUE | FALSE
                | LPAREN Expr RPAREN | LENGTH LPAREN ID RPAREN | AcademicCall
IdSuffix       -> LBRACKET Expr RBRACKET | LPAREN ArgsOpt RPAREN | ε
ArgsOpt        -> Expr ArgTail | ε
ArgTail        -> COMMA Expr ArgTail | ε

AcademicCall   -> AcademicCmd LPAREN ArgsOpt RPAREN
AcademicCmd    -> SEARCH_UNIVERSITY | FIND_COURSE | CHECK_ELIGIBILITY | FIND_SCHOLARSHIP
RelOp          -> EQ | NE | GT | LT | GE | LE
DataType       -> NUM | DEC | PRECISE | TEXT | LETTER | FLAG
```

Size: 112 productions, 51 non-terminals, 58 terminals. Every lexer token is used, and every non-terminal is reachable.
`python -m nexa grammar` prints the numbered productions, FIRST/FOLLOW and the validation results.

## 4. Operator precedence and associativity

| Priority (high → low) | Operators | Associativity | Grammar level |
|---|---|---|---|
| 1 | `( … )` | — | `Primary` |
| 2 | `NOT`, unary `-` | right (prefix) | `Unary` |
| 3 | `MULTIPLY DIVIDE MOD` | left | `Term` / `TermTail` |
| 4 | `ADD SUBTRACT` | left | `ArithExpr` / `ArithTail` |
| 5 | `EQ NE GT LT GE LE` | **non-associative** (cannot be chained) | `RelExpr` / `RelTail` |
| 6 | `ALL` | left | `AndExpr` / `AndTail` |
| 7 | `ANY` | left | `OrExpr` / `OrTail` |

**How associativity is achieved.** The grammar has no left recursion (LL(1) requires this), so `a SUBTRACT b SUBTRACT c` produces a
*right-leaning* `ArithTail` chain in the parse tree. The **AST builder must fold each `…Tail` chain from left to right**, giving
`(a − b) − c`. That is the standard textbook approach and does not change the language. It is a required test for the AST milestone.

**Consequences to explain to users and the instructor:**
* `NOT` binds tighter than comparison (spec section 8.4), so `NOT marks GT 50` means `(NOT marks) GT 50`, which is a type error.
  Write `NOT (marks GT 50)`.
* `1 LT 2 LT 3` is a SYNTAX error. Use `1 LT 2 ALL 2 LT 3`.
* `5 - 3` is a SYNTAX error. `-` is unary only. Use `5 SUBTRACT 3`.

## 5. Parser compatibility (generated, not hand-claimed)

Produced by `python -m nexa grammar` and checked in `tests/test_grammar_and_ll1.py`:

| Method | States | Conflicts | Result |
|---|---|---|---|
| LL(1) | — | 0 | grammar accepted |
| LR(0) | 217 | **188 shift/reduce** | **grammar has conflicts** |
| SLR(1) | 217 | 0 | grammar accepted |
| CLR(1) | 813 | 0 | grammar accepted |
| LALR(1) | 217 | 0 | grammar accepted (same state count as LR(0), as theory predicts) |

**Why LR(0) fails, honestly:** every one of the 188 conflicts is "shift vs reduce by an ε-production"
(`ArgsOpt -> ε` ×45, `TopList -> ε` ×42, `StmtList -> ε` ×40, `ReturnValue -> ε` ×15, …). Without lookahead, an LR(0) parser
cannot know when an empty list or empty tail has ended. Any grammar with optional parts written as ε-rules has this problem.
**We do not rewrite the grammar to hide it.** The workbench shows the conflicts, which is exactly the comparison spec section 16.2 asks for.
SLR(1) resolves all 188 by using FOLLOW sets.

## 6. Semantic rules this grammar leaves to the semantic analyzer

These are deliberately *not* in the grammar (they are context-sensitive):

1. Conditions of `CHECK`, `RECHECK`, `REPEAT` and the `COUNT` middle part must have type `FLAG`.
2. **Uninitialized variables:** reading a scalar or array element that has never been assigned (or `ACCEPT`ed) is a
   RUNTIME ERROR. The semantic analyzer additionally gives a WARNING when it can see the use comes before any assignment in straight-line code.
3. Declare before use, including functions (no forward calls or recursion in v2.1). No duplicate names in the same scope.
4. Only `ArrayDecl` sizes are compile-time constants (`INT_LIT` > 0). Index expressions must be `NUM`. Out-of-range indexes are RUNTIME ERRORs.
5. `LENGTH(x)` requires `x` to be an array. `a[i]` requires an array, and a plain `a` (no index) cannot be used as a value.
6. `ID IdSuffix` with `(…)` must name a user function. Argument count and types must match. A call *statement* may call any function.
   A call in an *expression* must call a non-`EMPTY` function.
7. `GIVE expr/` is only allowed inside a non-`EMPTY` `TASK` with a compatible type. `GIVE/` is only allowed in an `EMPTY` `TASK`. `GIVE` at top level is an error.
   A non-`EMPTY` function must `GIVE` on every path.
8. `EXIT` and `SKIP` are only allowed inside `REPEAT` or `COUNT`.
9. Academic command signatures:

| Command | Arguments | Returns |
|---|---|---|
| `SEARCH_UNIVERSITY` | `(TEXT location)` | `NUM` (matches printed) |
| `FIND_COURSE` | `(TEXT name)` | `NUM` (matches printed) |
| `FIND_SCHOLARSHIP` | `(TEXT category)` | `NUM` (matches printed) |
| `CHECK_ELIGIBILITY` | `(NUM\|DEC marks, NUM\|DEC minimum)` | `FLAG` (`marks GE minimum`) |

### Type rules (proposed defaults, confirmed by the project owner for Phase 3; implemented in `nexa/semantic/types.py`)
* Implicit widening `NUM → DEC → PRECISE` in assignments and arithmetic. Narrowing is not allowed.
* `TEXT ADD TEXT` concatenates. No other operator works on `TEXT` or `LETTER`, except `EQ`/`NE`.
* `DIVIDE` on two `NUM`s does integer division (Python `//`), and `MOD` is `NUM`-only. Division by zero is a RUNTIME ERROR.
* Nested block scopes. A `COUNT` init that declares a variable puts it in the loop's own scope.
* `EQ`/`NE` on two equal types or two numbers; `GT LT GE LE` on numbers (or `LETTER` vs `LETTER`); `ALL ANY NOT` on `FLAG`;
  unary minus on numbers. Widening also applies to arguments and `GIVE` values. Array indexes must be `NUM`.
  A call to an `EMPTY` function cannot be used as a value.
* Storage widths for relative addresses (textbook section 6.3.4): `NUM` 4, `DEC` 8, `PRECISE` 16, `LETTER` 1, `FLAG` 1,
  `TEXT` 8 (a reference). An array is size × element width. Offsets restart at 0 in each function (parameters first).
