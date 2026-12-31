# Phase 3 report: semantic analysis and intermediate code

Generated from the CLI. Every listing below is the program's own output on the files named; nothing is typed by hand.
Method: Aho, Lam, Sethi, Ullman, *Compilers* (2nd ed.), chapters 5 and 6. Decisions: see README, section
"SDD, annotated parse tree and three-address code (phase 3)".

## Tests

```
665 passed in 42.93s
```

## `python -m nexa tac examples/02_condition.nx --run`

```
Nexa grammar v2.1 | parser: LL(1) | file: examples/02_condition.nx

=== THREE-ADDRESS CODE  (15 instructions, 1 temporary, 6 labels) ==========
        // line 3: NUM marks := 85/
     1          marks = 85
        // line 4: NUM bonus := 5/
     2          bonus = 5
        // line 5: NUM total := marks ADD bonus/
     3          t1 = marks + bonus
     4          total = t1
        // line 6: CHECK (total GE 90 ALL marks GT 0)
     5          if total >= 90 goto L1
     6          goto L2
     7  L1:     if marks > 0 goto L3
     8          goto L2
        // line 8: SHOW("High score")/
     9  L3:     print "High score"
        // line 10: RECHECK (total GE 60)
    10          goto L4
    11  L2:     if total >= 60 goto L5
    12          goto L6
        // line 12: SHOW("Good")/
    13  L5:     print "Good"
        // line 14: OTHERWISE
    14          goto L4
        // line 16: SHOW("Keep improving")/
    15  L6:     print "Keep improving"
        // line 6: CHECK (total GE 90 ALL marks GT 0)
        L4:

=== OUTPUT  (input: none) =================================================
High score
```

## `python -m nexa tac examples/05_loops.nx --run --input 5`

```
Nexa grammar v2.1 | parser: LL(1) | file: examples/05_loops.nx

=== THREE-ADDRESS CODE  (40 instructions, 10 temporaries, 15 labels) ======
        // line 3: NUM count := 1/
     1          count = 1
        // line 4: REPEAT (count LE 5)
     2  L1:     if count <= 5 goto L2
     3          goto L3
        // line 6: SHOW(count)/
     4  L2:     print count
        // line 7: count := count ADD 1/
     5          t1 = count + 1
     6          count = t1
        // line 4: REPEAT (count LE 5)
     7          goto L1
        // line 10: COUNT (NUM i := 0; i LT 10; i := i ADD 1)
     8  L3:     i = 0
     9  L4:     if i < 10 goto L5
    10          goto L6
        // line 12: CHECK (i MOD 2 EQ 0) { SKIP/ }
    11  L5:     t2 = i % 2
    12          if t2 == 0 goto L7
    13          goto L8
    14  L7:     goto L9
        // line 13: CHECK (i GT 7) { EXIT/ }
    15  L8:     if i > 7 goto L10
    16          goto L11
    17  L10:    goto L6
        // line 14: SHOW(i)/
    18  L11:    print i
        // line 10: COUNT (NUM i := 0; i LT 10; i := i ADD 1)
    19  L9:     t3 = i + 1
    20          i = t3
    21          goto L4
        // line 18: ACCEPT(x)/
    22  L6:     read x
        // line 19: DEC ratio := -2.5 MULTIPLY (x DIVIDE 4)/
    23          t4 = minus 2.5
    24          t5 = x / 4
    25          t6 = (DEC) t5
    26          t7 = t4 * t6
    27          ratio = t7
        // line 20: FLAG ok := NOT (ratio LT 0) ANY x EQ 0/
    28          t8 = (DEC) 0
    29          if ratio < t8 goto L12
    30          goto L13
    31  L12:    if x == 0 goto L13
    32          goto L14
    33  L13:    t9 = TRUE
    34          goto L15
    35  L14:    t9 = FALSE
    36  L15:    ok = t9
        // line 21: LETTER grade := 'A'/
    37          grade = 'A'
        // line 22: PRECISE fee := 125000.75/
    38          t10 = (PRECISE) 125000.75
    39          fee = t10
        // line 23: SHOW(ratio)/
    40          print ratio

=== OUTPUT  (input: 5) ====================================================
1
2
3
4
5
1
3
5
7
-2.5
```

## `python -m nexa types examples/invalid/type_errors.nx`

```
Nexa grammar v2.1 | parser: LL(1) | file: examples/invalid/type_errors.nx
TYPE RULES  (docs/GRAMMAR_v2.1.md section 6; nexa/semantic/types.py)
  widening NUM -> DEC -> PRECISE is implicit; narrowing is an error
  ADD SUBTRACT MULTIPLY DIVIDE: numbers -> the wider type (NUM DIVIDE NUM = integer division); MOD: NUM; TEXT ADD TEXT: TEXT
  EQ NE: equal types or two numbers; GT LT GE LE: numbers or two LETTERs -> FLAG; ALL ANY NOT: FLAG; unary minus: a number
  conditions (CHECK RECHECK REPEAT, COUNT test) must be FLAG; array indexes must be NUM
  widths: NUM 4, DEC 8, PRECISE 16, LETTER 1, FLAG 1, TEXT 8  (arrays: size x element width)

TYPED EXPRESSIONS  (line:col  type  expression; '?' = not typed because of an error)
    6:10   NUM      7
    7:10   DEC      2.5
    8:11   TEXT     "text"
    9:11   FLAG     TRUE
   14:10   NUM      x
   14:12   NUM      x DIVIDE 2
   14:19   NUM      2
   19:10   DEC      1.5
   24:10   TEXT     "hello"
   27:10   DEC      2.5
   28:6    DEC      d
   29:11   NUM      5
   30:3    NUM      0
   30:9    TEXT     "x"
   31:3    DEC      d
   31:9    NUM      1
   32:6    TEXT     s
   32:8    ?        s SUBTRACT "a"
   32:17   TEXT     "a"
   33:6    TEXT     s
   33:8    ?        s ADD 1
   33:12   NUM      1
   34:6    DEC      d
   34:8    ?        d MOD 2
   34:12   NUM      2
   35:6    TEXT     s
   35:8    ?        s EQ 1
   35:11   NUM      1
   36:6    TEXT     s
   36:8    ?        s GT "b"
   36:11   TEXT     "b"
   37:6    NUM      n
   37:8    ?        n ALL f
   37:12   FLAG     f
   38:6    ?        NOT n
   38:10   NUM      n
   39:6    ?        -f
   39:7    FLAG     f
   40:8    NUM      n
   40:18   NUM      1
   41:9    NUM      n
   41:11   NUM      n ADD 1
   41:15   NUM      1
   42:17   NUM      0
   42:20   NUM      i
   42:28   NUM      i
   42:30   NUM      i ADD 1
   42:34   NUM      1
   42:44   NUM      i
   43:10   NUM      half(2.5)
   43:15   DEC      2.5
   44:6    ?        hello()
   45:19   NUM      5
   46:11   FLAG     CHECK_ELIGIBILITY("85", 80)
   46:29   TEXT     "85"
   46:35   NUM      80

TYPE ERRORS  (21)
  SEMANTIC ERROR at line 19, column 10: type error: cannot give a DEC value from 'bad_give', which returns NUM (DEC -> NUM is narrowing: only NUM -> DEC -> PRECISE is automatic)
  SEMANTIC ERROR at line 27, column 10: type error: cannot assign a DEC value to the NUM variable 'm' (DEC -> NUM is narrowing: only NUM -> DEC -> PRECISE is automatic)
  SEMANTIC ERROR at line 28, column 6: type error: cannot assign a DEC value to the NUM variable 'n' (DEC -> NUM is narrowing: only NUM -> DEC -> PRECISE is automatic)
  SEMANTIC ERROR at line 29, column 11: type error: cannot assign a NUM value to the TEXT variable 't'
  SEMANTIC ERROR at line 30, column 9: type error: cannot assign a TEXT value to an element of the NUM array 'a'
  SEMANTIC ERROR at line 31, column 3: type error: an array index must be NUM, but it is DEC
  SEMANTIC ERROR at line 32, column 8: type error: SUBTRACT needs two numbers (NUM, DEC or PRECISE), not TEXT and TEXT
  SEMANTIC ERROR at line 33, column 8: type error: ADD adds two numbers or joins two TEXT values, not TEXT and NUM
  SEMANTIC ERROR at line 34, column 8: type error: MOD needs two NUM values, not DEC and NUM
  SEMANTIC ERROR at line 35, column 8: type error: EQ compares two values of the same type (or two numbers), not TEXT and NUM
  SEMANTIC ERROR at line 36, column 8: type error: GT compares two numbers (or two LETTERs), not TEXT and TEXT
  SEMANTIC ERROR at line 37, column 8: type error: ALL needs two FLAG values, not NUM and FLAG
  SEMANTIC ERROR at line 38, column 6: type error: NOT needs a FLAG value, not NUM (write NOT (a GT b), not NOT a GT b)
  SEMANTIC ERROR at line 39, column 6: type error: unary minus needs a number, not FLAG
  SEMANTIC ERROR at line 40, column 8: type error: the condition of CHECK must be FLAG, but it is NUM
  SEMANTIC ERROR at line 41, column 11: type error: the condition of REPEAT must be FLAG, but it is NUM
  SEMANTIC ERROR at line 42, column 20: type error: the condition of the COUNT test (its middle part) must be FLAG, but it is NUM
  SEMANTIC ERROR at line 43, column 15: type error: cannot pass a DEC value to parameter 1 of 'half' (NUM x) (DEC -> NUM is narrowing: only NUM -> DEC -> PRECISE is automatic)
  SEMANTIC ERROR at line 44, column 6: type error: 'hello' is an EMPTY function: it gives no value, so it cannot be used in an expression (call it as a statement: hello(...)/)
  SEMANTIC ERROR at line 45, column 19: type error: argument 1 of SEARCH_UNIVERSITY (TEXT location) must be TEXT, but it is NUM
  SEMANTIC ERROR at line 46, column 29: type error: argument 1 of CHECK_ELIGIBILITY (NUM|DEC marks) must be a number, but it is TEXT

OTHER SEMANTIC DIAGNOSTICS  (0)
  none

SEMANTIC ERRORS: 21
```

## `python -m nexa sdd --find ArithTail`

```
SYNTAX-DIRECTED DEFINITION  (4 of 112 productions matching 'ArithTail')
S = synthesized, I = inherited, local = a rule-local value; evaluated depth first, left to right

   66  ArithExpr -> Term ArithTail
         [I] ArithTail.inh = Term   (the left operand)
         [S] ArithExpr.type = ArithTail.syn.type
         [S] ArithExpr.val = ArithTail.syn.val
         [S] ArithExpr.node = ArithTail.syn.node
         [S] ArithExpr.addr = ArithTail.syn.addr
         [S] ArithExpr.code = ArithTail.syn.code
         attributes: S: ArithExpr.{addr, code, node, type, val}; I: ArithTail.inh

   67  ArithTail -> ADD Term ArithTail1
         [I] ArithTail1.inh = t = new Temp(); gen(t '=' ArithTail.inh.addr '+' Term.addr)   (t.type = max of the two, operands widened: Fig. 6.27)
         [S] ArithTail.syn = ArithTail1.syn
         attributes: S: ArithTail.syn; I: ArithTail1.inh

   68  ArithTail -> SUBTRACT Term ArithTail1
         [I] ArithTail1.inh = t = new Temp(); gen(t '=' ArithTail.inh.addr '-' Term.addr)   (t.type = max of the two, operands widened: Fig. 6.27)
         [S] ArithTail.syn = ArithTail1.syn
         attributes: S: ArithTail.syn; I: ArithTail1.inh

   69  ArithTail -> ε
         [S] ArithTail.syn = ArithTail.inh
         attributes: S: ArithTail.syn
```

## `python -m nexa annotate examples/02_condition.nx --order`

```
Nexa grammar v2.1 | parser: LL(1) | file: examples/02_condition.nx

=== EVALUATION ORDER  (756 steps: depth first, left to right; inherited before a child, synthesized after) 
#1    BEGIN.lexeme = BEGIN   (rule: from the lexer)
#2    TopList.next = unused label   (rule: Program -> BEGIN TopList FINISH: TopList.next = newlabel())
#3    TopItem.next = unused label   (rule: TopList -> TopItem TopList1: TopItem.next = newlabel())
#4    Stmt.next = unused label   (rule: TopItem -> Stmt: Stmt.next = TopItem.next)
#5    Stmt.break = none   (rule: TopItem -> Stmt: Stmt.break = none  (not inside a loop))
#6    Stmt.continue = none   (rule: TopItem -> Stmt: Stmt.continue = none)
#7    VarDecl.next = unused label   (rule: Stmt -> VarDecl: VarDecl.next = Stmt.next)
#8    NUM.lexeme = NUM   (rule: from the lexer)
#9    DataType.type = NUM   (rule: DataType -> NUM: DataType.type = NUM)
#10   DataType.width = 4   (rule: DataType -> NUM: DataType.width = 4   (Fig. 6.15))
#11   ID.lexeme = marks   (rule: from the lexer)
#12   ID.entry = marks   (rule: symbol table: top.get(id.lexeme))
#13   VarInit.inh = marks   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarInit.inh = ID.entry)
#14   ASSIGN.lexeme = :=   (rule: from the lexer)
#15   INT_LIT.lexeme = 85   (rule: from the lexer)
#16   Primary.type = NUM   (rule: Primary -> INT_LIT: Primary.type = NUM)
#17   Primary.val = 85   (rule: Primary -> INT_LIT: Primary.val = INT_LIT.lexval)
#18   Primary.node = none   (rule: Primary -> INT_LIT: Primary.node = none)
#19   Primary.addr = 85   (rule: Primary -> INT_LIT: Primary.addr = the constant INT_LIT.lexval)
#20   Primary.code = ''   (rule: Primary -> INT_LIT: Primary.code = '' (a constant needs no code))
#21   Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#22   Unary.val = 85   (rule: Unary -> Primary: Unary.val = Primary.val)
#23   Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#24   Unary.addr = 85   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#25   Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#26   TermTail.inh = 85   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#27   TermTail.syn = 85   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#28   Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#29   Term.val = 85   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#30   Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#31   Term.addr = 85   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#32   Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#33   ArithTail.inh = 85   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#34   ArithTail.syn = 85   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#35   ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#36   ArithExpr.val = 85   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#37   ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#38   ArithExpr.addr = 85   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#39   ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#40   RelTail.inh = 85   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#41   RelTail.syn = 85   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#42   RelExpr.type = NUM   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#43   RelExpr.val = 85   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#44   RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#45   RelExpr.addr = 85   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#46   RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#47   AndTail.inh = 85   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#48   AndTail.syn = 85   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#49   AndExpr.type = NUM   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#50   AndExpr.val = 85   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#51   AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#52   AndExpr.addr = 85   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#53   AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#54   OrTail.inh = 85   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#55   OrTail.syn = 85   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#56   OrExpr.type = NUM   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#57   OrExpr.val = 85   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#58   OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#59   OrExpr.addr = 85   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#60   OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#61   Expr.type = NUM   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#62   Expr.val = 85   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#63   Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#64   Expr.addr = 85   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#65   Expr.code = ''   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#66   VarInit.code = 1 instr   (rule: VarInit -> ASSIGN Expr: VarInit.code = Expr.code || gen(VarInit.inh '=' widen(Expr.addr, Expr.type, VarInit.inh.type))   (a FLAG condition is stored with jumping code, section 6.6.6))
#67   TERMINATOR.lexeme = /   (rule: from the lexer)
#68   VarDecl.code = 1 instr   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarDecl.code = VarInit.code   (the declaration itself needs no code: its width and offset are in the symbol table))
#69   Stmt.code = 1 instr   (rule: Stmt -> VarDecl: Stmt.code = VarDecl.code)
#70   TopItem.code = 1 instr   (rule: TopItem -> Stmt: TopItem.code = Stmt.code)
#71   TopItem.funcs = ''   (rule: TopItem -> Stmt: TopItem.funcs = '')
#72   TopList.next = unused label   (rule: TopList -> TopItem TopList1: TopList1.next = TopList.next)
#73   TopItem.next = unused label   (rule: TopList -> TopItem TopList1: TopItem.next = newlabel())
#74   Stmt.next = unused label   (rule: TopItem -> Stmt: Stmt.next = TopItem.next)
#75   Stmt.break = none   (rule: TopItem -> Stmt: Stmt.break = none  (not inside a loop))
#76   Stmt.continue = none   (rule: TopItem -> Stmt: Stmt.continue = none)
#77   VarDecl.next = unused label   (rule: Stmt -> VarDecl: VarDecl.next = Stmt.next)
#78   NUM.lexeme = NUM   (rule: from the lexer)
#79   DataType.type = NUM   (rule: DataType -> NUM: DataType.type = NUM)
#80   DataType.width = 4   (rule: DataType -> NUM: DataType.width = 4   (Fig. 6.15))
#81   ID.lexeme = bonus   (rule: from the lexer)
#82   ID.entry = bonus   (rule: symbol table: top.get(id.lexeme))
#83   VarInit.inh = bonus   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarInit.inh = ID.entry)
#84   ASSIGN.lexeme = :=   (rule: from the lexer)
#85   INT_LIT.lexeme = 5   (rule: from the lexer)
#86   Primary.type = NUM   (rule: Primary -> INT_LIT: Primary.type = NUM)
#87   Primary.val = 5   (rule: Primary -> INT_LIT: Primary.val = INT_LIT.lexval)
#88   Primary.node = none   (rule: Primary -> INT_LIT: Primary.node = none)
#89   Primary.addr = 5   (rule: Primary -> INT_LIT: Primary.addr = the constant INT_LIT.lexval)
#90   Primary.code = ''   (rule: Primary -> INT_LIT: Primary.code = '' (a constant needs no code))
#91   Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#92   Unary.val = 5   (rule: Unary -> Primary: Unary.val = Primary.val)
#93   Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#94   Unary.addr = 5   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#95   Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#96   TermTail.inh = 5   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#97   TermTail.syn = 5   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#98   Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#99   Term.val = 5   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#100  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#101  Term.addr = 5   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#102  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#103  ArithTail.inh = 5   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#104  ArithTail.syn = 5   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#105  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#106  ArithExpr.val = 5   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#107  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#108  ArithExpr.addr = 5   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#109  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#110  RelTail.inh = 5   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#111  RelTail.syn = 5   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#112  RelExpr.type = NUM   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#113  RelExpr.val = 5   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#114  RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#115  RelExpr.addr = 5   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#116  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#117  AndTail.inh = 5   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#118  AndTail.syn = 5   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#119  AndExpr.type = NUM   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#120  AndExpr.val = 5   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#121  AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#122  AndExpr.addr = 5   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#123  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#124  OrTail.inh = 5   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#125  OrTail.syn = 5   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#126  OrExpr.type = NUM   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#127  OrExpr.val = 5   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#128  OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#129  OrExpr.addr = 5   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#130  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#131  Expr.type = NUM   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#132  Expr.val = 5   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#133  Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#134  Expr.addr = 5   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#135  Expr.code = ''   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#136  VarInit.code = 1 instr   (rule: VarInit -> ASSIGN Expr: VarInit.code = Expr.code || gen(VarInit.inh '=' widen(Expr.addr, Expr.type, VarInit.inh.type))   (a FLAG condition is stored with jumping code, section 6.6.6))
#137  TERMINATOR.lexeme = /   (rule: from the lexer)
#138  VarDecl.code = 1 instr   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarDecl.code = VarInit.code   (the declaration itself needs no code: its width and offset are in the symbol table))
#139  Stmt.code = 1 instr   (rule: Stmt -> VarDecl: Stmt.code = VarDecl.code)
#140  TopItem.code = 1 instr   (rule: TopItem -> Stmt: TopItem.code = Stmt.code)
#141  TopItem.funcs = ''   (rule: TopItem -> Stmt: TopItem.funcs = '')
#142  TopList.next = unused label   (rule: TopList -> TopItem TopList1: TopList1.next = TopList.next)
#143  TopItem.next = unused label   (rule: TopList -> TopItem TopList1: TopItem.next = newlabel())
#144  Stmt.next = unused label   (rule: TopItem -> Stmt: Stmt.next = TopItem.next)
#145  Stmt.break = none   (rule: TopItem -> Stmt: Stmt.break = none  (not inside a loop))
#146  Stmt.continue = none   (rule: TopItem -> Stmt: Stmt.continue = none)
#147  VarDecl.next = unused label   (rule: Stmt -> VarDecl: VarDecl.next = Stmt.next)
#148  NUM.lexeme = NUM   (rule: from the lexer)
#149  DataType.type = NUM   (rule: DataType -> NUM: DataType.type = NUM)
#150  DataType.width = 4   (rule: DataType -> NUM: DataType.width = 4   (Fig. 6.15))
#151  ID.lexeme = total   (rule: from the lexer)
#152  ID.entry = total   (rule: symbol table: top.get(id.lexeme))
#153  VarInit.inh = total   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarInit.inh = ID.entry)
#154  ASSIGN.lexeme = :=   (rule: from the lexer)
#155  ID.lexeme = marks   (rule: from the lexer)
#156  ID.entry = marks   (rule: symbol table: top.get(id.lexeme))
#157  IdSuffix.inh = marks   (rule: Primary -> ID IdSuffix: IdSuffix.inh = ID.entry   (top.get(id.lexeme)))
#158  IdSuffix.type = NUM   (rule: IdSuffix -> ε: IdSuffix.type = IdSuffix.inh.type)
#159  IdSuffix.val = none   (rule: IdSuffix -> ε: IdSuffix.val = none)
#160  IdSuffix.node = none   (rule: IdSuffix -> ε: IdSuffix.node = none)
#161  IdSuffix.addr = marks   (rule: IdSuffix -> ε: IdSuffix.addr = IdSuffix.inh   (the variable itself))
#162  IdSuffix.code = ''   (rule: IdSuffix -> ε: IdSuffix.code = '')
#163  Primary.type = NUM   (rule: Primary -> ID IdSuffix: Primary.type = IdSuffix.type)
#164  Primary.val = none   (rule: Primary -> ID IdSuffix: Primary.val = IdSuffix.val)
#165  Primary.node = none   (rule: Primary -> ID IdSuffix: Primary.node = IdSuffix.node)
#166  Primary.addr = marks   (rule: Primary -> ID IdSuffix: Primary.addr = IdSuffix.addr)
#167  Primary.code = ''   (rule: Primary -> ID IdSuffix: Primary.code = IdSuffix.code)
#168  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#169  Unary.val = none   (rule: Unary -> Primary: Unary.val = Primary.val)
#170  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#171  Unary.addr = marks   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#172  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#173  TermTail.inh = marks   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#174  TermTail.syn = marks   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#175  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#176  Term.val = none   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#177  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#178  Term.addr = marks   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#179  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#180  ArithTail.inh = marks   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#181  ADD.lexeme = ADD   (rule: from the lexer)
#182  ID.lexeme = bonus   (rule: from the lexer)
#183  ID.entry = bonus   (rule: symbol table: top.get(id.lexeme))
#184  IdSuffix.inh = bonus   (rule: Primary -> ID IdSuffix: IdSuffix.inh = ID.entry   (top.get(id.lexeme)))
#185  IdSuffix.type = NUM   (rule: IdSuffix -> ε: IdSuffix.type = IdSuffix.inh.type)
#186  IdSuffix.val = none   (rule: IdSuffix -> ε: IdSuffix.val = none)
#187  IdSuffix.node = none   (rule: IdSuffix -> ε: IdSuffix.node = none)
#188  IdSuffix.addr = bonus   (rule: IdSuffix -> ε: IdSuffix.addr = IdSuffix.inh   (the variable itself))
#189  IdSuffix.code = ''   (rule: IdSuffix -> ε: IdSuffix.code = '')
#190  Primary.type = NUM   (rule: Primary -> ID IdSuffix: Primary.type = IdSuffix.type)
#191  Primary.val = none   (rule: Primary -> ID IdSuffix: Primary.val = IdSuffix.val)
#192  Primary.node = none   (rule: Primary -> ID IdSuffix: Primary.node = IdSuffix.node)
#193  Primary.addr = bonus   (rule: Primary -> ID IdSuffix: Primary.addr = IdSuffix.addr)
#194  Primary.code = ''   (rule: Primary -> ID IdSuffix: Primary.code = IdSuffix.code)
#195  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#196  Unary.val = none   (rule: Unary -> Primary: Unary.val = Primary.val)
#197  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#198  Unary.addr = bonus   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#199  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#200  TermTail.inh = bonus   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#201  TermTail.syn = bonus   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#202  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#203  Term.val = none   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#204  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#205  Term.addr = bonus   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#206  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#207  ArithTail.inh = t1   (rule: ArithTail -> ADD Term ArithTail1: ArithTail1.inh = t = new Temp(); gen(t '=' ArithTail.inh.addr '+' Term.addr)   (t.type = max of the two, operands widened: Fig. 6.27))
#208  ArithTail.syn = t1   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#209  ArithTail.syn = t1   (rule: ArithTail -> ADD Term ArithTail1: ArithTail.syn = ArithTail1.syn)
#210  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#211  ArithExpr.val = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#212  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#213  ArithExpr.addr = t1   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#214  ArithExpr.code = 1 instr   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#215  RelTail.inh = t1   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#216  RelTail.syn = t1   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#217  RelExpr.type = NUM   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#218  RelExpr.val = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#219  RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#220  RelExpr.addr = t1   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#221  RelExpr.code = 1 instr   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#222  AndTail.inh = t1   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#223  AndTail.syn = t1   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#224  AndExpr.type = NUM   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#225  AndExpr.val = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#226  AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#227  AndExpr.addr = t1   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#228  AndExpr.code = 1 instr   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#229  OrTail.inh = t1   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#230  OrTail.syn = t1   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#231  OrExpr.type = NUM   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#232  OrExpr.val = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#233  OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#234  OrExpr.addr = t1   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#235  OrExpr.code = 1 instr   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#236  Expr.type = NUM   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#237  Expr.val = none   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#238  Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#239  Expr.addr = t1   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#240  Expr.code = 1 instr   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#241  VarInit.code = 2 instr   (rule: VarInit -> ASSIGN Expr: VarInit.code = Expr.code || gen(VarInit.inh '=' widen(Expr.addr, Expr.type, VarInit.inh.type))   (a FLAG condition is stored with jumping code, section 6.6.6))
#242  TERMINATOR.lexeme = /   (rule: from the lexer)
#243  VarDecl.code = 2 instr   (rule: VarDecl -> DataType ID VarInit TERMINATOR: VarDecl.code = VarInit.code   (the declaration itself needs no code: its width and offset are in the symbol table))
#244  Stmt.code = 2 instr   (rule: Stmt -> VarDecl: Stmt.code = VarDecl.code)
#245  TopItem.code = 2 instr   (rule: TopItem -> Stmt: TopItem.code = Stmt.code)
#246  TopItem.funcs = ''   (rule: TopItem -> Stmt: TopItem.funcs = '')
#247  TopList.next = unused label   (rule: TopList -> TopItem TopList1: TopList1.next = TopList.next)
#248  TopItem.next = L4   (rule: TopList -> TopItem TopList1: TopItem.next = newlabel())
#249  Stmt.next = L4   (rule: TopItem -> Stmt: Stmt.next = TopItem.next)
#250  Stmt.break = none   (rule: TopItem -> Stmt: Stmt.break = none  (not inside a loop))
#251  Stmt.continue = none   (rule: TopItem -> Stmt: Stmt.continue = none)
#252  IfStmt.next = L4   (rule: Stmt -> IfStmt: IfStmt.next = Stmt.next)
#253  IfStmt.break = none   (rule: Stmt -> IfStmt: IfStmt.break = Stmt.break)
#254  IfStmt.continue = none   (rule: Stmt -> IfStmt: IfStmt.continue = Stmt.continue)
#255  CHECK.lexeme = CHECK   (rule: from the lexer)
#256  LPAREN.lexeme = (   (rule: from the lexer)
#257  Expr.true = L3   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Expr.true = newlabel())
#258  Expr.false = L2   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Expr.false = newlabel())
#259  ID.lexeme = total   (rule: from the lexer)
#260  ID.entry = total   (rule: symbol table: top.get(id.lexeme))
#261  IdSuffix.inh = total   (rule: Primary -> ID IdSuffix: IdSuffix.inh = ID.entry   (top.get(id.lexeme)))
#262  IdSuffix.type = NUM   (rule: IdSuffix -> ε: IdSuffix.type = IdSuffix.inh.type)
#263  IdSuffix.val = none   (rule: IdSuffix -> ε: IdSuffix.val = none)
#264  IdSuffix.node = none   (rule: IdSuffix -> ε: IdSuffix.node = none)
#265  IdSuffix.addr = total   (rule: IdSuffix -> ε: IdSuffix.addr = IdSuffix.inh   (the variable itself))
#266  IdSuffix.code = ''   (rule: IdSuffix -> ε: IdSuffix.code = '')
#267  Primary.type = NUM   (rule: Primary -> ID IdSuffix: Primary.type = IdSuffix.type)
#268  Primary.val = none   (rule: Primary -> ID IdSuffix: Primary.val = IdSuffix.val)
#269  Primary.node = none   (rule: Primary -> ID IdSuffix: Primary.node = IdSuffix.node)
#270  Primary.addr = total   (rule: Primary -> ID IdSuffix: Primary.addr = IdSuffix.addr)
#271  Primary.code = ''   (rule: Primary -> ID IdSuffix: Primary.code = IdSuffix.code)
#272  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#273  Unary.val = none   (rule: Unary -> Primary: Unary.val = Primary.val)
#274  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#275  Unary.addr = total   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#276  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#277  TermTail.inh = total   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#278  TermTail.syn = total   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#279  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#280  Term.val = none   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#281  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#282  Term.addr = total   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#283  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#284  ArithTail.inh = total   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#285  ArithTail.syn = total   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#286  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#287  ArithExpr.val = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#288  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#289  ArithExpr.addr = total   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#290  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#291  RelTail.inh = total   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#292  GE.lexeme = GE   (rule: from the lexer)
#293  RelOp.op = >=   (rule: RelOp -> GE: RelOp.op = '>=')
#294  INT_LIT.lexeme = 90   (rule: from the lexer)
#295  Primary.type = NUM   (rule: Primary -> INT_LIT: Primary.type = NUM)
#296  Primary.val = 90   (rule: Primary -> INT_LIT: Primary.val = INT_LIT.lexval)
#297  Primary.node = none   (rule: Primary -> INT_LIT: Primary.node = none)
#298  Primary.addr = 90   (rule: Primary -> INT_LIT: Primary.addr = the constant INT_LIT.lexval)
#299  Primary.code = ''   (rule: Primary -> INT_LIT: Primary.code = '' (a constant needs no code))
#300  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#301  Unary.val = 90   (rule: Unary -> Primary: Unary.val = Primary.val)
#302  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#303  Unary.addr = 90   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#304  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#305  TermTail.inh = 90   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#306  TermTail.syn = 90   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#307  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#308  Term.val = 90   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#309  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#310  Term.addr = 90   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#311  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#312  ArithTail.inh = 90   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#313  ArithTail.syn = 90   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#314  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#315  ArithExpr.val = 90   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#316  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#317  ArithExpr.addr = 90   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#318  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#319  RelTail.syn = total >= 90   (rule: RelTail -> RelOp ArithExpr: RelTail.syn = new Rel(RelOp.op, RelTail.inh, ArithExpr): the test 'RelTail.inh.addr relop ArithExpr.addr' (numbers widened to max of the types); its code computes both operands)
#320  RelExpr.type = FLAG   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#321  RelExpr.val = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#322  RelExpr.node = total >= 90   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#323  RelExpr.addr = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#324  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#325  AndTail.inh = total >= 90   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#326  ALL.lexeme = ALL   (rule: from the lexer)
#327  ID.lexeme = marks   (rule: from the lexer)
#328  ID.entry = marks   (rule: symbol table: top.get(id.lexeme))
#329  IdSuffix.inh = marks   (rule: Primary -> ID IdSuffix: IdSuffix.inh = ID.entry   (top.get(id.lexeme)))
#330  IdSuffix.type = NUM   (rule: IdSuffix -> ε: IdSuffix.type = IdSuffix.inh.type)
#331  IdSuffix.val = none   (rule: IdSuffix -> ε: IdSuffix.val = none)
#332  IdSuffix.node = none   (rule: IdSuffix -> ε: IdSuffix.node = none)
#333  IdSuffix.addr = marks   (rule: IdSuffix -> ε: IdSuffix.addr = IdSuffix.inh   (the variable itself))
#334  IdSuffix.code = ''   (rule: IdSuffix -> ε: IdSuffix.code = '')
#335  Primary.type = NUM   (rule: Primary -> ID IdSuffix: Primary.type = IdSuffix.type)
#336  Primary.val = none   (rule: Primary -> ID IdSuffix: Primary.val = IdSuffix.val)
#337  Primary.node = none   (rule: Primary -> ID IdSuffix: Primary.node = IdSuffix.node)
#338  Primary.addr = marks   (rule: Primary -> ID IdSuffix: Primary.addr = IdSuffix.addr)
#339  Primary.code = ''   (rule: Primary -> ID IdSuffix: Primary.code = IdSuffix.code)
#340  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#341  Unary.val = none   (rule: Unary -> Primary: Unary.val = Primary.val)
#342  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#343  Unary.addr = marks   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#344  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#345  TermTail.inh = marks   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#346  TermTail.syn = marks   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#347  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#348  Term.val = none   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#349  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#350  Term.addr = marks   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#351  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#352  ArithTail.inh = marks   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#353  ArithTail.syn = marks   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#354  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#355  ArithExpr.val = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#356  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#357  ArithExpr.addr = marks   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#358  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#359  RelTail.inh = marks   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#360  GT.lexeme = GT   (rule: from the lexer)
#361  RelOp.op = >   (rule: RelOp -> GT: RelOp.op = '>')
#362  INT_LIT.lexeme = 0   (rule: from the lexer)
#363  Primary.type = NUM   (rule: Primary -> INT_LIT: Primary.type = NUM)
#364  Primary.val = 0   (rule: Primary -> INT_LIT: Primary.val = INT_LIT.lexval)
#365  Primary.node = none   (rule: Primary -> INT_LIT: Primary.node = none)
#366  Primary.addr = 0   (rule: Primary -> INT_LIT: Primary.addr = the constant INT_LIT.lexval)
#367  Primary.code = ''   (rule: Primary -> INT_LIT: Primary.code = '' (a constant needs no code))
#368  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#369  Unary.val = 0   (rule: Unary -> Primary: Unary.val = Primary.val)
#370  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#371  Unary.addr = 0   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#372  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#373  TermTail.inh = 0   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#374  TermTail.syn = 0   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#375  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#376  Term.val = 0   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#377  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#378  Term.addr = 0   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#379  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#380  ArithTail.inh = 0   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#381  ArithTail.syn = 0   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#382  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#383  ArithExpr.val = 0   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#384  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#385  ArithExpr.addr = 0   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#386  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#387  RelTail.syn = marks > 0   (rule: RelTail -> RelOp ArithExpr: RelTail.syn = new Rel(RelOp.op, RelTail.inh, ArithExpr): the test 'RelTail.inh.addr relop ArithExpr.addr' (numbers widened to max of the types); its code computes both operands)
#388  RelExpr.type = FLAG   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#389  RelExpr.val = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#390  RelExpr.node = marks > 0   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#391  RelExpr.addr = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#392  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#393  AndTail.inh = (total >= 90) ALL (marks > 0)   (rule: AndTail -> ALL RelExpr AndTail1: AndTail1.inh = new And(AndTail.inh, RelExpr)   (a syntax-tree node for AndTail.inh ALL RelExpr, Fig. 5.13; its jumping code is made where it is used))
#394  AndTail.syn = (total >= 90) ALL (marks > 0)   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#395  AndTail.syn = (total >= 90) ALL (marks > 0)   (rule: AndTail -> ALL RelExpr AndTail1: AndTail.syn = AndTail1.syn)
#396  AndExpr.type = FLAG   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#397  AndExpr.val = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#398  AndExpr.node = (total >= 90) ALL (marks > 0)   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#399  AndExpr.addr = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#400  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#401  OrTail.inh = (total >= 90) ALL (marks > 0)   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#402  OrTail.syn = (total >= 90) ALL (marks > 0)   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#403  OrExpr.type = FLAG   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#404  OrExpr.val = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#405  OrExpr.node = (total >= 90) ALL (marks > 0)   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#406  OrExpr.addr = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#407  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#408  Expr.type = FLAG   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#409  Expr.val = none   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#410  Expr.node = (total >= 90) ALL (marks > 0)   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#411  Expr.addr = none   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#412  Expr.code = 5 instr   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#413  RPAREN.lexeme = )   (rule: from the lexer)
#414  Block.next = L4   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Block.next = IfStmt.next)
#415  Block.break = none   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Block.break = IfStmt.break)
#416  Block.continue = none   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: Block.continue = IfStmt.continue)
#417  LBRACE.lexeme = {   (rule: from the lexer)
#418  StmtList.next = L4   (rule: Block -> LBRACE StmtList RBRACE: StmtList.next = Block.next)
#419  StmtList.break = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.break = Block.break)
#420  StmtList.continue = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.continue = Block.continue)
#421  Stmt.next = unused label   (rule: StmtList -> Stmt StmtList1: Stmt.next = newlabel())
#422  Stmt.break = none   (rule: StmtList -> Stmt StmtList1: Stmt.break = StmtList.break)
#423  Stmt.continue = none   (rule: StmtList -> Stmt StmtList1: Stmt.continue = StmtList.continue)
#424  OutputStmt.next = unused label   (rule: Stmt -> OutputStmt: OutputStmt.next = Stmt.next)
#425  SHOW.lexeme = SHOW   (rule: from the lexer)
#426  LPAREN.lexeme = (   (rule: from the lexer)
#427  STR_LIT.lexeme = "High score"   (rule: from the lexer)
#428  Primary.type = TEXT   (rule: Primary -> STR_LIT: Primary.type = TEXT)
#429  Primary.val = High score   (rule: Primary -> STR_LIT: Primary.val = STR_LIT.lexval)
#430  Primary.node = none   (rule: Primary -> STR_LIT: Primary.node = none)
#431  Primary.addr = "High score"   (rule: Primary -> STR_LIT: Primary.addr = the constant STR_LIT.lexval)
#432  Primary.code = ''   (rule: Primary -> STR_LIT: Primary.code = '' (a constant needs no code))
#433  Unary.type = TEXT   (rule: Unary -> Primary: Unary.type = Primary.type)
#434  Unary.val = High score   (rule: Unary -> Primary: Unary.val = Primary.val)
#435  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#436  Unary.addr = "High score"   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#437  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#438  TermTail.inh = "High score"   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#439  TermTail.syn = "High score"   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#440  Term.type = TEXT   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#441  Term.val = High score   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#442  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#443  Term.addr = "High score"   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#444  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#445  ArithTail.inh = "High score"   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#446  ArithTail.syn = "High score"   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#447  ArithExpr.type = TEXT   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#448  ArithExpr.val = High score   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#449  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#450  ArithExpr.addr = "High score"   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#451  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#452  RelTail.inh = "High score"   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#453  RelTail.syn = "High score"   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#454  RelExpr.type = TEXT   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#455  RelExpr.val = High score   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#456  RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#457  RelExpr.addr = "High score"   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#458  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#459  AndTail.inh = "High score"   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#460  AndTail.syn = "High score"   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#461  AndExpr.type = TEXT   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#462  AndExpr.val = High score   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#463  AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#464  AndExpr.addr = "High score"   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#465  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#466  OrTail.inh = "High score"   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#467  OrTail.syn = "High score"   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#468  OrExpr.type = TEXT   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#469  OrExpr.val = High score   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#470  OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#471  OrExpr.addr = "High score"   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#472  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#473  Expr.type = TEXT   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#474  Expr.val = High score   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#475  Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#476  Expr.addr = "High score"   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#477  Expr.code = ''   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#478  RPAREN.lexeme = )   (rule: from the lexer)
#479  TERMINATOR.lexeme = /   (rule: from the lexer)
#480  OutputStmt.code = 1 instr   (rule: OutputStmt -> SHOW LPAREN Expr RPAREN TERMINATOR: OutputStmt.code = Expr.code || gen('print' Expr.addr))
#481  Stmt.code = 1 instr   (rule: Stmt -> OutputStmt: Stmt.code = OutputStmt.code)
#482  StmtList.next = L4   (rule: StmtList -> Stmt StmtList1: StmtList1.next = StmtList.next)
#483  StmtList.break = none   (rule: StmtList -> Stmt StmtList1: StmtList1.break = StmtList.break)
#484  StmtList.continue = none   (rule: StmtList -> Stmt StmtList1: StmtList1.continue = StmtList.continue)
#485  StmtList.code = ''   (rule: StmtList -> ε: StmtList.code = '')
#486  StmtList.code = 2 instr   (rule: StmtList -> Stmt StmtList1: StmtList.code = Stmt.code || label(Stmt.next) || StmtList1.code   (Fig. 6.36: S -> S1 S2))
#487  RBRACE.lexeme = }   (rule: from the lexer)
#488  Block.code = 2 instr   (rule: Block -> LBRACE StmtList RBRACE: Block.code = StmtList.code)
#489  ElsePart.inh = L2   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: ElsePart.inh = Expr.false   (where the rest of the CHECK starts))
#490  ElsePart.next = L4   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: ElsePart.next = IfStmt.next)
#491  ElsePart.break = none   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: ElsePart.break = IfStmt.break)
#492  ElsePart.continue = none   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: ElsePart.continue = IfStmt.continue)
#493  RECHECK.lexeme = RECHECK   (rule: from the lexer)
#494  LPAREN.lexeme = (   (rule: from the lexer)
#495  Expr.true = L5   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: Expr.true = newlabel())
#496  Expr.false = L6   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: Expr.false = newlabel())
#497  ID.lexeme = total   (rule: from the lexer)
#498  ID.entry = total   (rule: symbol table: top.get(id.lexeme))
#499  IdSuffix.inh = total   (rule: Primary -> ID IdSuffix: IdSuffix.inh = ID.entry   (top.get(id.lexeme)))
#500  IdSuffix.type = NUM   (rule: IdSuffix -> ε: IdSuffix.type = IdSuffix.inh.type)
#501  IdSuffix.val = none   (rule: IdSuffix -> ε: IdSuffix.val = none)
#502  IdSuffix.node = none   (rule: IdSuffix -> ε: IdSuffix.node = none)
#503  IdSuffix.addr = total   (rule: IdSuffix -> ε: IdSuffix.addr = IdSuffix.inh   (the variable itself))
#504  IdSuffix.code = ''   (rule: IdSuffix -> ε: IdSuffix.code = '')
#505  Primary.type = NUM   (rule: Primary -> ID IdSuffix: Primary.type = IdSuffix.type)
#506  Primary.val = none   (rule: Primary -> ID IdSuffix: Primary.val = IdSuffix.val)
#507  Primary.node = none   (rule: Primary -> ID IdSuffix: Primary.node = IdSuffix.node)
#508  Primary.addr = total   (rule: Primary -> ID IdSuffix: Primary.addr = IdSuffix.addr)
#509  Primary.code = ''   (rule: Primary -> ID IdSuffix: Primary.code = IdSuffix.code)
#510  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#511  Unary.val = none   (rule: Unary -> Primary: Unary.val = Primary.val)
#512  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#513  Unary.addr = total   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#514  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#515  TermTail.inh = total   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#516  TermTail.syn = total   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#517  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#518  Term.val = none   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#519  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#520  Term.addr = total   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#521  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#522  ArithTail.inh = total   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#523  ArithTail.syn = total   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#524  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#525  ArithExpr.val = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#526  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#527  ArithExpr.addr = total   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#528  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#529  RelTail.inh = total   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#530  GE.lexeme = GE   (rule: from the lexer)
#531  RelOp.op = >=   (rule: RelOp -> GE: RelOp.op = '>=')
#532  INT_LIT.lexeme = 60   (rule: from the lexer)
#533  Primary.type = NUM   (rule: Primary -> INT_LIT: Primary.type = NUM)
#534  Primary.val = 60   (rule: Primary -> INT_LIT: Primary.val = INT_LIT.lexval)
#535  Primary.node = none   (rule: Primary -> INT_LIT: Primary.node = none)
#536  Primary.addr = 60   (rule: Primary -> INT_LIT: Primary.addr = the constant INT_LIT.lexval)
#537  Primary.code = ''   (rule: Primary -> INT_LIT: Primary.code = '' (a constant needs no code))
#538  Unary.type = NUM   (rule: Unary -> Primary: Unary.type = Primary.type)
#539  Unary.val = 60   (rule: Unary -> Primary: Unary.val = Primary.val)
#540  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#541  Unary.addr = 60   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#542  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#543  TermTail.inh = 60   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#544  TermTail.syn = 60   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#545  Term.type = NUM   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#546  Term.val = 60   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#547  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#548  Term.addr = 60   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#549  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#550  ArithTail.inh = 60   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#551  ArithTail.syn = 60   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#552  ArithExpr.type = NUM   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#553  ArithExpr.val = 60   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#554  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#555  ArithExpr.addr = 60   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#556  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#557  RelTail.syn = total >= 60   (rule: RelTail -> RelOp ArithExpr: RelTail.syn = new Rel(RelOp.op, RelTail.inh, ArithExpr): the test 'RelTail.inh.addr relop ArithExpr.addr' (numbers widened to max of the types); its code computes both operands)
#558  RelExpr.type = FLAG   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#559  RelExpr.val = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#560  RelExpr.node = total >= 60   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#561  RelExpr.addr = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#562  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#563  AndTail.inh = total >= 60   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#564  AndTail.syn = total >= 60   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#565  AndExpr.type = FLAG   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#566  AndExpr.val = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#567  AndExpr.node = total >= 60   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#568  AndExpr.addr = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#569  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#570  OrTail.inh = total >= 60   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#571  OrTail.syn = total >= 60   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#572  OrExpr.type = FLAG   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#573  OrExpr.val = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#574  OrExpr.node = total >= 60   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#575  OrExpr.addr = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#576  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#577  Expr.type = FLAG   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#578  Expr.val = none   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#579  Expr.node = total >= 60   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#580  Expr.addr = none   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#581  Expr.code = 2 instr   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#582  RPAREN.lexeme = )   (rule: from the lexer)
#583  Block.next = L4   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: Block.next = ElsePart.next)
#584  Block.break = none   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: Block.break = ElsePart.break)
#585  Block.continue = none   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: Block.continue = ElsePart.continue)
#586  LBRACE.lexeme = {   (rule: from the lexer)
#587  StmtList.next = L4   (rule: Block -> LBRACE StmtList RBRACE: StmtList.next = Block.next)
#588  StmtList.break = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.break = Block.break)
#589  StmtList.continue = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.continue = Block.continue)
#590  Stmt.next = unused label   (rule: StmtList -> Stmt StmtList1: Stmt.next = newlabel())
#591  Stmt.break = none   (rule: StmtList -> Stmt StmtList1: Stmt.break = StmtList.break)
#592  Stmt.continue = none   (rule: StmtList -> Stmt StmtList1: Stmt.continue = StmtList.continue)
#593  OutputStmt.next = unused label   (rule: Stmt -> OutputStmt: OutputStmt.next = Stmt.next)
#594  SHOW.lexeme = SHOW   (rule: from the lexer)
#595  LPAREN.lexeme = (   (rule: from the lexer)
#596  STR_LIT.lexeme = "Good"   (rule: from the lexer)
#597  Primary.type = TEXT   (rule: Primary -> STR_LIT: Primary.type = TEXT)
#598  Primary.val = Good   (rule: Primary -> STR_LIT: Primary.val = STR_LIT.lexval)
#599  Primary.node = none   (rule: Primary -> STR_LIT: Primary.node = none)
#600  Primary.addr = "Good"   (rule: Primary -> STR_LIT: Primary.addr = the constant STR_LIT.lexval)
#601  Primary.code = ''   (rule: Primary -> STR_LIT: Primary.code = '' (a constant needs no code))
#602  Unary.type = TEXT   (rule: Unary -> Primary: Unary.type = Primary.type)
#603  Unary.val = Good   (rule: Unary -> Primary: Unary.val = Primary.val)
#604  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#605  Unary.addr = "Good"   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#606  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#607  TermTail.inh = "Good"   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#608  TermTail.syn = "Good"   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#609  Term.type = TEXT   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#610  Term.val = Good   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#611  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#612  Term.addr = "Good"   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#613  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#614  ArithTail.inh = "Good"   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#615  ArithTail.syn = "Good"   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#616  ArithExpr.type = TEXT   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#617  ArithExpr.val = Good   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#618  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#619  ArithExpr.addr = "Good"   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#620  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#621  RelTail.inh = "Good"   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#622  RelTail.syn = "Good"   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#623  RelExpr.type = TEXT   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#624  RelExpr.val = Good   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#625  RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#626  RelExpr.addr = "Good"   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#627  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#628  AndTail.inh = "Good"   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#629  AndTail.syn = "Good"   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#630  AndExpr.type = TEXT   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#631  AndExpr.val = Good   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#632  AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#633  AndExpr.addr = "Good"   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#634  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#635  OrTail.inh = "Good"   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#636  OrTail.syn = "Good"   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#637  OrExpr.type = TEXT   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#638  OrExpr.val = Good   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#639  OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#640  OrExpr.addr = "Good"   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#641  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#642  Expr.type = TEXT   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#643  Expr.val = Good   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#644  Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#645  Expr.addr = "Good"   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#646  Expr.code = ''   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#647  RPAREN.lexeme = )   (rule: from the lexer)
#648  TERMINATOR.lexeme = /   (rule: from the lexer)
#649  OutputStmt.code = 1 instr   (rule: OutputStmt -> SHOW LPAREN Expr RPAREN TERMINATOR: OutputStmt.code = Expr.code || gen('print' Expr.addr))
#650  Stmt.code = 1 instr   (rule: Stmt -> OutputStmt: Stmt.code = OutputStmt.code)
#651  StmtList.next = L4   (rule: StmtList -> Stmt StmtList1: StmtList1.next = StmtList.next)
#652  StmtList.break = none   (rule: StmtList -> Stmt StmtList1: StmtList1.break = StmtList.break)
#653  StmtList.continue = none   (rule: StmtList -> Stmt StmtList1: StmtList1.continue = StmtList.continue)
#654  StmtList.code = ''   (rule: StmtList -> ε: StmtList.code = '')
#655  StmtList.code = 2 instr   (rule: StmtList -> Stmt StmtList1: StmtList.code = Stmt.code || label(Stmt.next) || StmtList1.code   (Fig. 6.36: S -> S1 S2))
#656  RBRACE.lexeme = }   (rule: from the lexer)
#657  Block.code = 2 instr   (rule: Block -> LBRACE StmtList RBRACE: Block.code = StmtList.code)
#658  ElsePart.inh = L6   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: ElsePart1.inh = Expr.false)
#659  ElsePart.next = L4   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: ElsePart1.next = ElsePart.next)
#660  ElsePart.break = none   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: ElsePart1.break = ElsePart.break)
#661  ElsePart.continue = none   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: ElsePart1.continue = ElsePart.continue)
#662  OTHERWISE.lexeme = OTHERWISE   (rule: from the lexer)
#663  Block.next = L4   (rule: ElsePart -> OTHERWISE Block: Block.next = ElsePart.next)
#664  Block.break = none   (rule: ElsePart -> OTHERWISE Block: Block.break = ElsePart.break)
#665  Block.continue = none   (rule: ElsePart -> OTHERWISE Block: Block.continue = ElsePart.continue)
#666  LBRACE.lexeme = {   (rule: from the lexer)
#667  StmtList.next = L4   (rule: Block -> LBRACE StmtList RBRACE: StmtList.next = Block.next)
#668  StmtList.break = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.break = Block.break)
#669  StmtList.continue = none   (rule: Block -> LBRACE StmtList RBRACE: StmtList.continue = Block.continue)
#670  Stmt.next = unused label   (rule: StmtList -> Stmt StmtList1: Stmt.next = newlabel())
#671  Stmt.break = none   (rule: StmtList -> Stmt StmtList1: Stmt.break = StmtList.break)
#672  Stmt.continue = none   (rule: StmtList -> Stmt StmtList1: Stmt.continue = StmtList.continue)
#673  OutputStmt.next = unused label   (rule: Stmt -> OutputStmt: OutputStmt.next = Stmt.next)
#674  SHOW.lexeme = SHOW   (rule: from the lexer)
#675  LPAREN.lexeme = (   (rule: from the lexer)
#676  STR_LIT.lexeme = "Keep improving"   (rule: from the lexer)
#677  Primary.type = TEXT   (rule: Primary -> STR_LIT: Primary.type = TEXT)
#678  Primary.val = Keep improving   (rule: Primary -> STR_LIT: Primary.val = STR_LIT.lexval)
#679  Primary.node = none   (rule: Primary -> STR_LIT: Primary.node = none)
#680  Primary.addr = "Keep improving"   (rule: Primary -> STR_LIT: Primary.addr = the constant STR_LIT.lexval)
#681  Primary.code = ''   (rule: Primary -> STR_LIT: Primary.code = '' (a constant needs no code))
#682  Unary.type = TEXT   (rule: Unary -> Primary: Unary.type = Primary.type)
#683  Unary.val = Keep improving   (rule: Unary -> Primary: Unary.val = Primary.val)
#684  Unary.node = none   (rule: Unary -> Primary: Unary.node = Primary.node)
#685  Unary.addr = "Keep improving"   (rule: Unary -> Primary: Unary.addr = Primary.addr)
#686  Unary.code = ''   (rule: Unary -> Primary: Unary.code = Primary.code)
#687  TermTail.inh = "Keep improving"   (rule: Term -> Unary TermTail: TermTail.inh = Unary   (the left operand))
#688  TermTail.syn = "Keep improving"   (rule: TermTail -> ε: TermTail.syn = TermTail.inh)
#689  Term.type = TEXT   (rule: Term -> Unary TermTail: Term.type = TermTail.syn.type)
#690  Term.val = Keep improving   (rule: Term -> Unary TermTail: Term.val = TermTail.syn.val)
#691  Term.node = none   (rule: Term -> Unary TermTail: Term.node = TermTail.syn.node)
#692  Term.addr = "Keep improving"   (rule: Term -> Unary TermTail: Term.addr = TermTail.syn.addr)
#693  Term.code = ''   (rule: Term -> Unary TermTail: Term.code = TermTail.syn.code)
#694  ArithTail.inh = "Keep improving"   (rule: ArithExpr -> Term ArithTail: ArithTail.inh = Term   (the left operand))
#695  ArithTail.syn = "Keep improving"   (rule: ArithTail -> ε: ArithTail.syn = ArithTail.inh)
#696  ArithExpr.type = TEXT   (rule: ArithExpr -> Term ArithTail: ArithExpr.type = ArithTail.syn.type)
#697  ArithExpr.val = Keep improving   (rule: ArithExpr -> Term ArithTail: ArithExpr.val = ArithTail.syn.val)
#698  ArithExpr.node = none   (rule: ArithExpr -> Term ArithTail: ArithExpr.node = ArithTail.syn.node)
#699  ArithExpr.addr = "Keep improving"   (rule: ArithExpr -> Term ArithTail: ArithExpr.addr = ArithTail.syn.addr)
#700  ArithExpr.code = ''   (rule: ArithExpr -> Term ArithTail: ArithExpr.code = ArithTail.syn.code)
#701  RelTail.inh = "Keep improving"   (rule: RelExpr -> ArithExpr RelTail: RelTail.inh = ArithExpr   (the left operand))
#702  RelTail.syn = "Keep improving"   (rule: RelTail -> ε: RelTail.syn = RelTail.inh)
#703  RelExpr.type = TEXT   (rule: RelExpr -> ArithExpr RelTail: RelExpr.type = RelTail.syn.type)
#704  RelExpr.val = Keep improving   (rule: RelExpr -> ArithExpr RelTail: RelExpr.val = RelTail.syn.val)
#705  RelExpr.node = none   (rule: RelExpr -> ArithExpr RelTail: RelExpr.node = RelTail.syn.node)
#706  RelExpr.addr = "Keep improving"   (rule: RelExpr -> ArithExpr RelTail: RelExpr.addr = RelTail.syn.addr)
#707  RelExpr.code = ''   (rule: RelExpr -> ArithExpr RelTail: RelExpr.code = RelTail.syn.code)
#708  AndTail.inh = "Keep improving"   (rule: AndExpr -> RelExpr AndTail: AndTail.inh = RelExpr   (the left operand: its type, addr, code and node))
#709  AndTail.syn = "Keep improving"   (rule: AndTail -> ε: AndTail.syn = AndTail.inh)
#710  AndExpr.type = TEXT   (rule: AndExpr -> RelExpr AndTail: AndExpr.type = AndTail.syn.type)
#711  AndExpr.val = Keep improving   (rule: AndExpr -> RelExpr AndTail: AndExpr.val = AndTail.syn.val)
#712  AndExpr.node = none   (rule: AndExpr -> RelExpr AndTail: AndExpr.node = AndTail.syn.node)
#713  AndExpr.addr = "Keep improving"   (rule: AndExpr -> RelExpr AndTail: AndExpr.addr = AndTail.syn.addr)
#714  AndExpr.code = ''   (rule: AndExpr -> RelExpr AndTail: AndExpr.code = AndTail.syn.code)
#715  OrTail.inh = "Keep improving"   (rule: OrExpr -> AndExpr OrTail: OrTail.inh = AndExpr   (the left operand: its type, addr, code and node))
#716  OrTail.syn = "Keep improving"   (rule: OrTail -> ε: OrTail.syn = OrTail.inh)
#717  OrExpr.type = TEXT   (rule: OrExpr -> AndExpr OrTail: OrExpr.type = OrTail.syn.type)
#718  OrExpr.val = Keep improving   (rule: OrExpr -> AndExpr OrTail: OrExpr.val = OrTail.syn.val)
#719  OrExpr.node = none   (rule: OrExpr -> AndExpr OrTail: OrExpr.node = OrTail.syn.node)
#720  OrExpr.addr = "Keep improving"   (rule: OrExpr -> AndExpr OrTail: OrExpr.addr = OrTail.syn.addr)
#721  OrExpr.code = ''   (rule: OrExpr -> AndExpr OrTail: OrExpr.code = OrTail.syn.code)
#722  Expr.type = TEXT   (rule: Expr -> OrExpr: Expr.type = OrExpr.type)
#723  Expr.val = Keep improving   (rule: Expr -> OrExpr: Expr.val = OrExpr.val)
#724  Expr.node = none   (rule: Expr -> OrExpr: Expr.node = OrExpr.node)
#725  Expr.addr = "Keep improving"   (rule: Expr -> OrExpr: Expr.addr = OrExpr.addr)
#726  Expr.code = ''   (rule: Expr -> OrExpr: Expr.code = jump(B, Expr.true, Expr.false) when Expr is a condition B (Expr.true is set; B = OrExpr.node, or 'if OrExpr.addr' for a FLAG value; Fig. 6.37), else OrExpr.code)
#727  RPAREN.lexeme = )   (rule: from the lexer)
#728  TERMINATOR.lexeme = /   (rule: from the lexer)
#729  OutputStmt.code = 1 instr   (rule: OutputStmt -> SHOW LPAREN Expr RPAREN TERMINATOR: OutputStmt.code = Expr.code || gen('print' Expr.addr))
#730  Stmt.code = 1 instr   (rule: Stmt -> OutputStmt: Stmt.code = OutputStmt.code)
#731  StmtList.next = L4   (rule: StmtList -> Stmt StmtList1: StmtList1.next = StmtList.next)
#732  StmtList.break = none   (rule: StmtList -> Stmt StmtList1: StmtList1.break = StmtList.break)
#733  StmtList.continue = none   (rule: StmtList -> Stmt StmtList1: StmtList1.continue = StmtList.continue)
#734  StmtList.code = ''   (rule: StmtList -> ε: StmtList.code = '')
#735  StmtList.code = 2 instr   (rule: StmtList -> Stmt StmtList1: StmtList.code = Stmt.code || label(Stmt.next) || StmtList1.code   (Fig. 6.36: S -> S1 S2))
#736  RBRACE.lexeme = }   (rule: from the lexer)
#737  Block.code = 2 instr   (rule: Block -> LBRACE StmtList RBRACE: Block.code = StmtList.code)
#738  ElsePart.code = 4 instr   (rule: ElsePart -> OTHERWISE Block: ElsePart.code = gen('goto' ElsePart.next) || label(ElsePart.inh) || Block.code)
#739  ElsePart.code = 11 instr   (rule: ElsePart -> RECHECK LPAREN Expr RPAREN Block ElsePart1: ElsePart.code = gen('goto' ElsePart.next) || label(ElsePart.inh) || Expr.code || label(Expr.true) || Block.code || ElsePart1.code)
#740  IfStmt.code = 19 instr   (rule: IfStmt -> CHECK LPAREN Expr RPAREN Block ElsePart: IfStmt.code = Expr.code || label(Expr.true) || Block.code || ElsePart.code)
#741  Stmt.code = 19 instr   (rule: Stmt -> IfStmt: Stmt.code = IfStmt.code)
#742  TopItem.code = 19 instr   (rule: TopItem -> Stmt: TopItem.code = Stmt.code)
#743  TopItem.funcs = ''   (rule: TopItem -> Stmt: TopItem.funcs = '')
#744  TopList.next = unused label   (rule: TopList -> TopItem TopList1: TopList1.next = TopList.next)
#745  TopList.code = ''   (rule: TopList -> ε: TopList.code = '')
#746  TopList.funcs = ''   (rule: TopList -> ε: TopList.funcs = '')
#747  TopList.code = 20 instr   (rule: TopList -> TopItem TopList1: TopList.code = TopItem.code || label(TopItem.next) || TopList1.code)
#748  TopList.funcs = ''   (rule: TopList -> TopItem TopList1: TopList.funcs = TopItem.funcs || TopList1.funcs)
#749  TopList.code = 23 instr   (rule: TopList -> TopItem TopList1: TopList.code = TopItem.code || label(TopItem.next) || TopList1.code)
#750  TopList.funcs = ''   (rule: TopList -> TopItem TopList1: TopList.funcs = TopItem.funcs || TopList1.funcs)
#751  TopList.code = 25 instr   (rule: TopList -> TopItem TopList1: TopList.code = TopItem.code || label(TopItem.next) || TopList1.code)
#752  TopList.funcs = ''   (rule: TopList -> TopItem TopList1: TopList.funcs = TopItem.funcs || TopList1.funcs)
#753  TopList.code = 27 instr   (rule: TopList -> TopItem TopList1: TopList.code = TopItem.code || label(TopItem.next) || TopList1.code)
#754  TopList.funcs = ''   (rule: TopList -> TopItem TopList1: TopList.funcs = TopItem.funcs || TopList1.funcs)
#755  FINISH.lexeme = FINISH   (rule: from the lexer)
#756  Program.code = 28 instr   (rule: Program -> BEGIN TopList FINISH: Program.code = TopList.code || label(TopList.next) || TopList.funcs   (the main program, then the functions))
```
