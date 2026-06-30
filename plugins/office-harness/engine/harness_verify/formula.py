"""Safe arithmetic formula evaluator (안전한 수식 평가기).

Lets non-coders express metric definitions as plain arithmetic over named
source columns (e.g. ``(nps_promoters - nps_detractors) / nps_responses * 100``)
without ever shipping executable Python per task. Only +, -, *, /, %, **,
parentheses, numeric literals, and column names are allowed — no function
calls, attribute access, subscripts, or names that are not source columns.

이 평가기 덕분에 작업마다 새 코드를 짤 필요가 없다. 사용자는 config 안에
산술식만 적고, 엔진이 출처 컬럼 값을 대입해 안전하게 계산한다.
"""

from __future__ import annotations

import ast
import operator

_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class FormulaError(Exception):
    """Raised for a malformed or disallowed formula — surfaced as ESCALATE."""


def evaluate(expr: str, variables: dict) -> float:
    """Evaluate ``expr`` with ``variables`` (column name -> number).

    Raises FormulaError on syntax errors, unknown columns, or any construct
    outside the arithmetic whitelist.
    """
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"syntax error in formula {expr!r}: {exc}") from exc
    return _eval_node(tree.body, variables, expr)


def _eval_node(node, variables: dict, expr: str) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise FormulaError(f"non-numeric literal in formula {expr!r}")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise FormulaError(
                f"unknown column {node.id!r} in formula {expr!r}; "
                f"available: {sorted(variables)}"
            )
        try:
            return float(variables[node.id])
        except (TypeError, ValueError) as exc:
            raise FormulaError(
                f"column {node.id!r} is not numeric: {variables[node.id]!r}"
            ) from exc
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left = _eval_node(node.left, variables, expr)
        right = _eval_node(node.right, variables, expr)
        try:
            result = _BINOPS[type(node.op)](left, right)
        except ZeroDivisionError as exc:
            raise FormulaError(f"division by zero in formula {expr!r}") from exc
        except (OverflowError, ValueError) as exc:
            # e.g. a runaway ``**`` (2.0 ** 1e9) — ESCALATE, don't crash the engine.
            raise FormulaError(f"numeric overflow in formula {expr!r}: {exc}") from exc
        if isinstance(result, complex):
            # e.g. a fractional power of a negative base; not a real metric value.
            raise FormulaError(f"non-real result in formula {expr!r}")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARYOPS:
        return _UNARYOPS[type(node.op)](_eval_node(node.operand, variables, expr))
    raise FormulaError(
        f"disallowed expression in formula {expr!r}: only +,-,*,/,%,**, "
        f"parentheses, numbers and column names are permitted"
    )
