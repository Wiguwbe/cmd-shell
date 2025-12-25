import ast
import operator as op
import typing as t

operators = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    # / is actual floordir
    ast.Div: op.floordiv,
    ast.Mod: op.mod,
    # TODO also do shifts?
    ast.Pow: op.pow,
    ast.BitXor: op.xor,
    ast.BitAnd: op.and_,
    ast.BitOr: op.or_,
    ast.USub: op.neg,
}

def eval_expr(expr: str, vars: t.Mapping):
    return _eval(ast.parse(expr, mode="eval").body, vars)

def _eval(node: ast.AST, vars: t.Mapping):

    if isinstance(node, ast.Constant):
        value = node.value
        if not isinstance(value, int): # or float?
            raise TypeError(f"Can't evaluate type {value.__class__.__name__}")
        return value
    if isinstance(node, ast.Name):
        identifier = node.id
        # in theory, Python doesn't support identifiers with '$'
        if identifier.startswith("$"):
            identifier = identifier[1:]
        value_orig = vars[identifier]  # may raise keyerror
        value_int = int(value_orig)
        return value_int
    if isinstance(node, ast.BinOp):
        return operators[type(node.op)](_eval(node.left, vars), _eval(node.right, vars))
    if isinstance(node, ast.UnaryOp):
        return operators[type(node.op)](_eval(node.operand, vars))
    # else
    raise TypeError(node)

