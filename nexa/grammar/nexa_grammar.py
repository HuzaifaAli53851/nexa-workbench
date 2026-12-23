"""Nexa grammar version 2.1 -- the single source of truth for every parser.

Notation
  * UpperCamelCase symbols are non-terminals.
  * UPPERCASE symbols are terminals (token types produced by the lexer).
  * ``ε`` is the empty string.  ``|`` separates alternatives.

The grammar is written in a left-factored, non-left-recursive form so that the
SAME grammar can be handed to LL(1), LR(0), SLR(1), CLR(1) and LALR(1).
Left factoring and removal of left recursion change the *shape* of the
grammar, not the *language* it accepts (spec section 17.1).  Operator
precedence and associativity are encoded by the Expr -> OrExpr -> ... chain;
see docs/GRAMMAR_v2.1.md for the full explanation.

Do NOT edit this grammar to make a parser "pass".  If a parser method reports
conflicts, the workbench must show them (spec section 20).
"""

GRAMMAR_VERSION = "2.1"
START_SYMBOL = "Program"

NEXA_GRAMMAR = r"""
# ---------- Program structure ----------------------------------------------
Program        -> BEGIN TopList FINISH
TopList        -> TopItem TopList | ε
TopItem        -> FunctionDecl | Stmt

# ---------- Functions (top level only) -------------------------------------
FunctionDecl   -> TASK ReturnType ID LPAREN ParamsOpt RPAREN Block
ReturnType     -> DataType | EMPTY
ParamsOpt      -> Param ParamTail | ε
ParamTail      -> COMMA Param ParamTail | ε
Param          -> DataType ID

Block          -> LBRACE StmtList RBRACE
StmtList       -> Stmt StmtList | ε

# ---------- Statements -----------------------------------------------------
Stmt           -> VarDecl
                | ArrayDecl
                | IdStmt
                | InputStmt
                | OutputStmt
                | ReturnStmt
                | IfStmt
                | RepeatStmt
                | CountStmt
                | ExitStmt
                | SkipStmt
                | AcademicStmt

VarDecl        -> DataType ID VarInit TERMINATOR
VarInit        -> ASSIGN Expr | ε
ArrayDecl      -> ARRAY DataType ID LBRACKET INT_LIT RBRACKET TERMINATOR

# assignment, array-element assignment and procedure call all start with ID
IdStmt         -> ID IdStmtTail TERMINATOR
IdStmtTail     -> ASSIGN Expr
                | LBRACKET Expr RBRACKET ASSIGN Expr
                | LPAREN ArgsOpt RPAREN

InputStmt      -> ACCEPT LPAREN LValue RPAREN TERMINATOR
LValue         -> ID IndexOpt
IndexOpt       -> LBRACKET Expr RBRACKET | ε
OutputStmt     -> SHOW LPAREN Expr RPAREN TERMINATOR
ReturnStmt     -> GIVE ReturnValue TERMINATOR
ReturnValue    -> Expr | ε
ExitStmt       -> EXIT TERMINATOR
SkipStmt       -> SKIP TERMINATOR
AcademicStmt   -> AcademicCall TERMINATOR

# ---------- Conditions and loops -------------------------------------------
IfStmt         -> CHECK LPAREN Expr RPAREN Block ElsePart
ElsePart       -> RECHECK LPAREN Expr RPAREN Block ElsePart
                | OTHERWISE Block
                | ε
RepeatStmt     -> REPEAT LPAREN Expr RPAREN Block
CountStmt      -> COUNT LPAREN CountInit SEMICOLON Expr SEMICOLON CountUpdate RPAREN Block
CountInit      -> DataType ID ASSIGN Expr | ID ASSIGN Expr
CountUpdate    -> ID ASSIGN Expr

# ---------- Expressions (lowest precedence first) --------------------------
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
Primary        -> ID IdSuffix
                | INT_LIT | DEC_LIT | STR_LIT | CHAR_LIT | TRUE | FALSE
                | LPAREN Expr RPAREN
                | LENGTH LPAREN ID RPAREN
                | AcademicCall
IdSuffix       -> LBRACKET Expr RBRACKET | LPAREN ArgsOpt RPAREN | ε
ArgsOpt        -> Expr ArgTail | ε
ArgTail        -> COMMA Expr ArgTail | ε

AcademicCall   -> AcademicCmd LPAREN ArgsOpt RPAREN
AcademicCmd    -> SEARCH_UNIVERSITY | FIND_COURSE | CHECK_ELIGIBILITY | FIND_SCHOLARSHIP

RelOp          -> EQ | NE | GT | LT | GE | LE
DataType       -> NUM | DEC | PRECISE | TEXT | LETTER | FLAG
"""
