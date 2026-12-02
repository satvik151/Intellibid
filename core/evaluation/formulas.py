"""Safe Decimal-only AST arithmetic evaluator for tender eligibility formulas."""

from __future__ import annotations

import ast
import operator
from decimal import Decimal, InvalidOperation

from core.contracts_v2_eval import FormulaEvaluationResult, FormulaSpec, ThreeWayStatus


class FormulaValidationError(ValueError):
    """Raised when a formula expression contains disallowed constructs or syntax errors."""


_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
}


def _eval_node(node: ast.AST, env: dict[str, Decimal]) -> Decimal:
    """Recursively evaluate whitelisted AST nodes using Decimal arithmetic only."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise FormulaValidationError(
                f"Disallowed constant type '{type(node.value).__name__}' in formula."
            )
        try:
            return Decimal(str(node.value))
        except InvalidOperation as exc:
            raise FormulaValidationError(f"Invalid numeric constant '{node.value}'.") from exc
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise FormulaValidationError(f"Undefined variable '{node.id}' in formula.")
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        val = _eval_node(node.operand, env)
        if isinstance(node.op, ast.UAdd):
            return val
        if isinstance(node.op, ast.USub):
            return -val
        raise FormulaValidationError(f"Disallowed unary operator: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Div):
            if right == Decimal("0"):
                raise ZeroDivisionError("Division by zero in formula.")
            return left / right
        fn = _BIN_OPS.get(type(node.op))
        if fn is None:
            raise FormulaValidationError(f"Disallowed binary operator: {type(node.op).__name__}")
        return fn(left, right)
    raise FormulaValidationError(f"Disallowed AST expression node: {type(node).__name__}")


def validate_formula_ast(expression: str) -> set[str]:
    """Validate expression safety and return referenced variable names."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise FormulaValidationError(f"Invalid formula syntax: {exc}") from exc

    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(
            node,
            (
                ast.Expression,
                ast.BinOp,
                ast.UnaryOp,
                ast.Add,
                ast.Sub,
                ast.Mult,
                ast.Div,
                ast.UAdd,
                ast.USub,
                ast.Load,
            ),
        ):
            continue
        if isinstance(node, ast.Name):
            names.add(node.id)
            continue
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            continue
        raise FormulaValidationError(
            f"Disallowed expression construct '{type(node).__name__}' rejected."
        )
    return names


def evaluate_formula_spec(
    spec: FormulaSpec,
    *,
    inputs: dict[str, Decimal | None],
    threshold: Decimal | None = None,
) -> FormulaEvaluationResult:
    """Deterministically compute formula output with Decimal arithmetic and no eval()."""
    referenced = validate_formula_ast(spec.expression)
    env: dict[str, Decimal] = {}
    for k, v in spec.constants.items():
        env[k] = Decimal(str(v))

    missing: list[str] = []
    inputs_used: dict[str, str | None] = {}
    for var_name in sorted(referenced):
        if var_name in env:
            inputs_used[var_name] = str(env[var_name])
            continue
        raw_val = inputs.get(var_name)
        if raw_val is None:
            missing.append(var_name)
            inputs_used[var_name] = None
        else:
            env[var_name] = Decimal(str(raw_val))
            inputs_used[var_name] = str(env[var_name])

    if missing:
        return FormulaEvaluationResult(
            formula_id=spec.formula_id,
            name=spec.name,
            expression=spec.expression,
            inputs_used=inputs_used,
            computed_value=None,
            threshold_value=threshold,
            status="Unknown",
            missing_inputs=missing,
            warnings=[f"Missing required formula input(s): {', '.join(missing)}."],
            evidence=list(spec.source_references),
        )

    try:
        tree = ast.parse(spec.expression, mode="eval")
        value = _eval_node(tree, env)
    except ZeroDivisionError:
        return FormulaEvaluationResult(
            formula_id=spec.formula_id,
            name=spec.name,
            expression=spec.expression,
            inputs_used=inputs_used,
            computed_value=None,
            threshold_value=threshold,
            status="Unknown",
            warnings=["Division by zero encountered in formula evaluation."],
            evidence=list(spec.source_references),
        )

    status: ThreeWayStatus = "Unknown"
    if threshold is not None:
        if spec.comparison_operator == "minimum":
            status = "Supported" if value >= threshold else "Not Supported"
        elif spec.comparison_operator == "maximum":
            status = "Supported" if value <= threshold else "Not Supported"
        elif spec.comparison_operator == "equal":
            status = "Supported" if value == threshold else "Not Supported"

    return FormulaEvaluationResult(
        formula_id=spec.formula_id,
        name=spec.name,
        expression=spec.expression,
        inputs_used=inputs_used,
        computed_value=value,
        threshold_value=threshold,
        status=status,
        evidence=list(spec.source_references),
    )
