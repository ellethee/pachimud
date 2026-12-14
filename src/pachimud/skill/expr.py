"""Formule dei dati YAML delle magie (es. `dice(level // 2 + 1, 4) + level // 2 + 1`), valutate senza `eval`."""

import ast
import operator
from collections.abc import Callable, Mapping
from random import randint
from typing import Any

_BINOPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_COMPARE: dict[type, Callable[[Any, Any], bool]] = {
    ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne,
}


def _dice(count: int, size: int) -> int:
    """Somma di `n` dadi a `s` facce."""
    return sum(randint(1, size) for _ in range(max(0, count)))


_FUNCTIONS: dict[str, Callable[..., int]] = {"dice": _dice, "number": randint, "min": min, "max": max}


def evaluate(expression: str | int, scope: Mapping[str, int] | None = None, /, **names: int) -> int:
    """Valuta una formula con interi, `+ - * // %`, confronti (`< <= > >= == !=`, valgono 1 o 0), `and`, `or`, `not`,
    `a if condizione else b`, `dice()`, `number()`, `min()`, `max()` e le variabili date (es. `level`), per nome o in `scope`
    (letta solo per i nomi che la formula usa). Qualsiasi altra cosa (attributi, import, stringhe) e' un errore: le formule
    arrivano da file di contenuti."""
    if isinstance(expression, int):
        return expression

    def walk(node: ast.AST) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.Name) and scope is not None and node.id in scope:
            return scope[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return int(not walk(node.operand))
        if isinstance(node, ast.Compare) and all(type(op) in _COMPARE for op in node.ops):
            left = walk(node.left)
            for op, right in zip(node.ops, map(walk, node.comparators)):  # `a < b < c` come in Python
                if not _COMPARE[type(op)](left, right):
                    return 0
                left = right
            return 1
        if isinstance(node, ast.BoolOp):  # come in Python: `a or b` vale il primo vero, `a and b` il primo falso
            value = 0
            for item in node.values:
                value = walk(item)
                if bool(value) is isinstance(node.op, ast.Or):
                    return value
            return value
        if isinstance(node, ast.IfExp):
            return walk(node.body) if walk(node.test) else walk(node.orelse)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords:
            return _FUNCTIONS[node.func.id](*(walk(a) for a in node.args))
        raise ValueError(f"formula non ammessa: {ast.dump(node)[:60]}")

    return walk(ast.parse(expression, mode="eval").body)


def variables(expression: str | int) -> set[str]:
    """I nomi di variabile che la formula usa, in tutti i rami (per `validate`); solleva `ValueError` (o `SyntaxError`) se la formula
    contiene qualcosa che `evaluate` non ammette, anche in un ramo che a un dato uso non si valuterebbe."""
    if isinstance(expression, int):
        return set()
    allowed = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.USub, ast.Not, ast.Compare, ast.BoolOp, ast.And,
               ast.Or, ast.IfExp, ast.Call, *_BINOPS, *_COMPARE)
    tree = ast.parse(expression, mode="eval")
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, allowed) or (isinstance(node, ast.Constant) and not isinstance(node.value, int)) or (
                isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS or node.keywords)):
            raise ValueError(f"formula non ammessa: {ast.dump(node)[:60]}")
        if isinstance(node, ast.Name) and id(node) not in called:
            found.add(node.id)
    return found
