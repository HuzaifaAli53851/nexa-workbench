"""Parse tree -> AST.

Works on the concrete parse tree (nexa/parse_tree.py), which is the same for LL(1), SLR(1),
CLR(1) and LALR(1). It is only called on an ACCEPTED tree; an unexpected shape is a bug and
raises ValueError.

Associativity (docs/GRAMMAR_v2.1.md section 4): the grammar has no left recursion, so
`a SUBTRACT b SUBTRACT c` is parsed as a right-leaning ArithTail chain. fold_tail() folds every
...Tail chain from LEFT to RIGHT, giving (a SUBTRACT b) SUBTRACT c.
"""
from __future__ import annotations

from . import ast_nodes as A
from .parse_tree import ParseNode


def _kids(n: ParseNode) -> list[ParseNode]:
    """Children without ε leaves."""
    return [c for c in n.children if not c.is_epsilon]


def _tok(n: ParseNode):
    if n.token is None:
        raise ValueError(f"expected a token, found {n.symbol}")
    return n.token


def _first_token(n: ParseNode):
    if n.token is not None:
        return n.token
    for c in n.children:
        t = _first_token(c)
        if t is not None:
            return t
    return None


def _pos(n: ParseNode) -> tuple[int, int]:
    t = _first_token(n)
    return (t.line, t.column) if t else (0, 0)


def _expect(n: ParseNode, symbol: str) -> list[ParseNode]:
    if n.symbol != symbol:
        raise ValueError(f"expected {symbol}, found {n.symbol}")
    return _kids(n)


# ------------------------------------------------------------------ program structure
def build_ast(tree: ParseNode) -> A.Program:
    k = _expect(tree, "Program")
    line, col = _pos(tree)
    return A.Program(line, col, [_top_item(i) for i in _list(k[1], "TopList")])


def _list(n: ParseNode, symbol: str) -> list[ParseNode]:
    """X -> Item X | ε  (TopList, StmtList): the items, in order."""
    out = []
    while True:
        k = _expect(n, symbol)
        if not k:
            return out
        out.append(k[0])
        n = k[1]


def _top_item(n: ParseNode) -> A.Node:
    (child,) = _expect(n, "TopItem")
    return _function(child) if child.symbol == "FunctionDecl" else _stmt(child)


def _type_name(n: ParseNode) -> str:
    """DataType (or ReturnType) -> its keyword, e.g. NUM / EMPTY."""
    k = _kids(n)
    return _type_name(k[0]) if k[0].token is None else k[0].token.type


def _function(n: ParseNode) -> A.FunctionDecl:
    k = _expect(n, "FunctionDecl")       # TASK ReturnType ID LPAREN ParamsOpt RPAREN Block
    task = _tok(k[0])
    params = []
    rest = _kids(k[4])                   # ParamsOpt -> Param ParamTail | ε
    while rest:
        p, tail = rest[0], rest[1]
        dt, ident = _kids(p)
        tid = _tok(ident)
        params.append(A.Param(*_pos(p), _type_name(dt), tid.lexeme, name_pos=(tid.line, tid.column)))
        rest = _kids(tail)[1:]           # ParamTail -> COMMA Param ParamTail | ε
    ident = _tok(k[2])
    return A.FunctionDecl(task.line, task.column, _type_name(k[1]), ident.lexeme, params, _block(k[6]),
                          name_pos=(ident.line, ident.column))


def _block(n: ParseNode) -> A.Block:
    k = _expect(n, "Block")              # LBRACE StmtList RBRACE
    lb = _tok(k[0])
    return A.Block(lb.line, lb.column, [_stmt(s) for s in _list(k[1], "StmtList")])


# ------------------------------------------------------------------ statements
def _stmt(n: ParseNode) -> A.Node:
    (s,) = _expect(n, "Stmt")
    k = _kids(s)
    line, col = _pos(s)
    sym = s.symbol
    if sym == "VarDecl":                 # DataType ID VarInit TERMINATOR
        init = _kids(k[2])
        ident = _tok(k[1])
        return A.VarDecl(line, col, _type_name(k[0]), ident.lexeme, _expr(init[1]) if init else None,
                         name_pos=(ident.line, ident.column))
    if sym == "ArrayDecl":               # ARRAY DataType ID LBRACKET INT_LIT RBRACKET TERMINATOR
        ident = _tok(k[2])
        return A.ArrayDecl(line, col, _type_name(k[1]), ident.lexeme, int(_tok(k[4]).value),
                           name_pos=(ident.line, ident.column))
    if sym == "IdStmt":                  # ID IdStmtTail TERMINATOR
        name = _tok(k[0]).lexeme
        t = _kids(k[1])
        first = _tok(t[0]).type
        if first == "ASSIGN":
            return A.Assign(line, col, name, _expr(t[1]))
        if first == "LBRACKET":          # LBRACKET Expr RBRACKET ASSIGN Expr
            return A.ArrayAssign(line, col, name, _expr(t[1]), _expr(t[4]))
        return A.Call(line, col, name, _args(t[1]))
    if sym == "InputStmt":               # ACCEPT LPAREN LValue RPAREN TERMINATOR
        lv = _kids(k[2])                 # LValue -> ID IndexOpt
        ident = _tok(lv[0])
        idx = _kids(lv[1])
        target = (A.ArrayRef(ident.line, ident.column, ident.lexeme, _expr(idx[1])) if idx
                  else A.VarRef(ident.line, ident.column, ident.lexeme))
        return A.Input(line, col, target)
    if sym == "OutputStmt":              # SHOW LPAREN Expr RPAREN TERMINATOR
        return A.Output(line, col, _expr(k[2]))
    if sym == "ReturnStmt":              # GIVE ReturnValue TERMINATOR
        val = _kids(k[1])
        return A.Return(line, col, _expr(val[0]) if val else None)
    if sym == "IfStmt":                  # CHECK LPAREN Expr RPAREN Block ElsePart
        node = A.If(line, col, _expr(k[2]), _block(k[4]))
        part = k[5]
        while True:
            e = _kids(part)
            if not e:
                break
            if _tok(e[0]).type == "OTHERWISE":
                node.else_ = _block(e[1])
                break
            r = _tok(e[0])               # RECHECK LPAREN Expr RPAREN Block ElsePart
            node.elifs.append(A.Elif(r.line, r.column, _expr(e[2]), _block(e[4])))
            part = e[5]
        return node
    if sym == "RepeatStmt":              # REPEAT LPAREN Expr RPAREN Block
        return A.Repeat(line, col, _expr(k[2]), _block(k[4]))
    if sym == "CountStmt":               # COUNT LPAREN CountInit SEMICOLON Expr SEMICOLON CountUpdate RPAREN Block
        ci = _kids(k[2])
        cl, cc = _pos(k[2])
        if ci[0].symbol == "DataType":   # DataType ID ASSIGN Expr
            ident = _tok(ci[1])
            init = A.VarDecl(cl, cc, _type_name(ci[0]), ident.lexeme, _expr(ci[3]),
                             name_pos=(ident.line, ident.column))
        else:                            # ID ASSIGN Expr
            init = A.Assign(cl, cc, _tok(ci[0]).lexeme, _expr(ci[2]))
        cu = _kids(k[6])                 # ID ASSIGN Expr
        update = A.Assign(*_pos(k[6]), _tok(cu[0]).lexeme, _expr(cu[2]))
        return A.Count(line, col, init, _expr(k[4]), update, _block(k[8]))
    if sym == "ExitStmt":
        return A.Exit(line, col)
    if sym == "SkipStmt":
        return A.Skip(line, col)
    if sym == "AcademicStmt":            # AcademicCall TERMINATOR
        return _academic(k[0])
    raise ValueError(f"unexpected statement {sym}")


def _args(n: ParseNode) -> list[A.Node]:
    """ArgsOpt -> Expr ArgTail | ε ;  ArgTail -> COMMA Expr ArgTail | ε"""
    out = []
    k = _expect(n, "ArgsOpt")
    if not k:
        return out
    out.append(_expr(k[0]))
    tail = _kids(k[1])
    while tail:
        out.append(_expr(tail[1]))
        tail = _kids(tail[2])
    return out


def _academic(n: ParseNode) -> A.AcademicCall:
    k = _expect(n, "AcademicCall")       # AcademicCmd LPAREN ArgsOpt RPAREN
    cmd = _tok(_kids(k[0])[0])
    return A.AcademicCall(cmd.line, cmd.column, cmd.type, _args(k[2]))


# ------------------------------------------------------------------ expressions
# level -> (operand non-terminal, tail non-terminal)
_LEVELS = {
    "OrExpr": ("AndExpr", "OrTail"),
    "AndExpr": ("RelExpr", "AndTail"),
    "RelExpr": ("ArithExpr", "RelTail"),
    "ArithExpr": ("Term", "ArithTail"),
    "Term": ("Unary", "TermTail"),
}


def _expr(n: ParseNode) -> A.Node:
    sym = n.symbol
    if sym == "Expr":
        return _expr(_kids(n)[0])
    if sym in _LEVELS:
        head, tail = _kids(n)
        return fold_tail(_expr(head), tail)
    if sym == "Unary":
        k = _kids(n)
        if k[0].symbol == "Primary":
            return _primary(k[0])
        op = _tok(k[0])                  # NOT Unary | MINUS Unary (prefix, right-nested)
        return A.UnaryOp(op.line, op.column, op.type, _expr(k[1]))
    raise ValueError(f"unexpected expression node {sym}")


def fold_tail(left: A.Node, tail: ParseNode) -> A.Node:
    """Fold  X -> op Operand XTail | ε  from LEFT to RIGHT (left associativity):
    left op1 o1 op2 o2  ==>  ((left op1 o1) op2 o2)."""
    while True:
        k = _kids(tail)
        if not k:
            return left
        op_node = k[0]
        op = _tok(_kids(op_node)[0]) if op_node.symbol == "RelOp" else _tok(op_node)
        left = A.BinaryOp(op.line, op.column, op.type, left, _expr(k[1]))
        if len(k) < 3:                   # RelTail -> RelOp ArithExpr: no further tail (non-associative)
            return left
        tail = k[2]


def _primary(n: ParseNode) -> A.Node:
    k = _expect(n, "Primary")
    first = k[0]
    if first.symbol == "AcademicCall":
        return _academic(first)
    t = _tok(first)
    if t.type == "ID":                   # ID IdSuffix
        suf = _kids(k[1])
        if not suf:
            return A.VarRef(t.line, t.column, t.lexeme)
        if _tok(suf[0]).type == "LBRACKET":
            return A.ArrayRef(t.line, t.column, t.lexeme, _expr(suf[1]))
        return A.Call(t.line, t.column, t.lexeme, _args(suf[1]))
    if t.type == "LPAREN":               # LPAREN Expr RPAREN
        return _expr(k[1])
    if t.type == "LENGTH":               # LENGTH LPAREN ID RPAREN
        ident = _tok(k[2])
        return A.Length(t.line, t.column, ident.lexeme, name_pos=(ident.line, ident.column))
    if t.type in ("TRUE", "FALSE"):
        return A.Literal(t.line, t.column, t.type, t.type == "TRUE", t.lexeme)
    return A.Literal(t.line, t.column, t.type, t.value, t.lexeme)
