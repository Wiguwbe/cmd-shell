import pytest

from cmd_shell import eval as module_eval

"""
operators = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.div,
    ast.Pow: op.pow,
    ast.BitXor: op.xor,
    ast.BitAnd: op.and_,
    ast.BitOr: op.or_,
    ast.USub: op.neg,
}
"""

test_data = [
    # expr_str, expected_result
    # simple expressions
    ("5 + 7", 12),
    ("7 - 3", 4),
    ("2 * 3", 6),
    ("13 / 4", 3),
    ("2 ** 3", 8),
    ("2 ^ 3", 1),
    ("9 & 3", 1),
    ("5 | 6", 7),
    ("7 % 4", 3),
    ("-6", -6),
    # some complex expressions
    ("4 + 2 * 3", 10),
    ("-8 * -2", 16),
    # do parenthesis work?
    ("(4 + 2) * 3", 18),
]

@pytest.mark.parametrize("expr,expected", test_data)
def test_eval_expr(expr: str, expected: int):

    result = module_eval.eval_expr(expr, {})

    assert result == expected

test_data = [
    # expr_str, vars_dict, expected_int
    ("a + 4", {"a": 3}, 7),
    #("$var - 7", {"var": 15}, 8),
]

@pytest.mark.parametrize("expr,vars,expected", test_data)
def test_eval_vars(expr: str, vars: dict, expected: int):

    result = module_eval.eval_expr(expr, vars)

    assert result == expected

def test_eval_error():

    with pytest.raises(KeyError):
        module_eval.eval_expr("a * 6", {})

    with pytest.raises(TypeError):
        module_eval.eval_expr("'dred' * 2", {})

    with pytest.raises(TypeError):
        module_eval.eval_expr("5 and 8", {})
