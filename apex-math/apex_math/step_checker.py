"""逐行推导校验器（本地 SymPy + 可选 AI 双轨）。

用户提交完整解题步骤，逐行校验每一步：
- 恒等变形（``a = b`` 且 a≡b）→ ✅
- 方程变形（保持解集）→ 与上一步比较，等价 ✅，否则 ❌
- 纯表达式化简链 → 相邻两项等价 ✅
- SymPy 无法校验的（不等式证明、几何语言）→ ⚠️ 标记需 AI 核查
"""

from __future__ import annotations

from typing import Callable

import sympy as sp

from .exceptions import ParseError
from .models import ErrorType, StepCheckReport, StepResult, StepStatus
from .parser import parse_expression, split_relation

# AI 步骤核查接口：输入(步骤文本, 上下文)，返回是否合理。
AIStepChecker = Callable[[str, str], bool]


def check_steps(
    steps: list[str],
    *,
    context: str = "",
    ai_checker: AIStepChecker | None = None,
) -> StepCheckReport:
    """逐行校验解题步骤。

    Args:
        steps: 步骤文本列表（每个元素一行推导）。
        context: 题目背景，传给 AI 核查。
        ai_checker: 可选 AI 步骤核查器，用于解决 ⚠️ 步骤。

    Returns:
        :class:`StepCheckReport`。

    Examples:
        >>> r = check_steps(["x^2 - 5x + 6 = 0", "(x-2)(x-3) = 0", "x = 2"])
        >>> r.steps[0].status.value
        'correct'
    """
    results: list[StepResult] = []
    prev_conditional: tuple[sp.Expr, sp.Expr] | None = None
    prev_expr: sp.Expr | None = None
    prev_rhs_text: str | None = None

    for i, raw in enumerate(steps):
        text = (raw or "").strip()
        if not text:
            results.append(StepResult(i, raw, StepStatus.UNPARSEABLE, "空步骤"))
            continue

        # 续行：以 '=' 开头表示承接上一行右侧。
        if text.startswith("=") and prev_rhs_text is not None:
            text = f"{prev_rhs_text} {text}"

        left, op, right = split_relation(text)

        if op == "=" and right.strip():
            result, prev_conditional, prev_rhs_text = _check_equation(
                i, raw, left, right, prev_conditional
            )
            prev_expr = None
            results.append(result)
        elif op in ("<", ">", "<=", ">="):
            results.append(
                _resolve_ai(i, raw, "含不等式，需 AI 逻辑核查", context, ai_checker)
            )
            prev_rhs_text = right or left
        else:
            result, prev_expr = _check_expression(i, raw, text, prev_expr)
            prev_rhs_text = text
            results.append(result)

    return _build_report(results)


def _check_equation(
    i: int,
    raw: str,
    left: str,
    right: str,
    prev_conditional: tuple[sp.Expr, sp.Expr] | None,
) -> tuple[StepResult, tuple[sp.Expr, sp.Expr] | None, str]:
    try:
        a = parse_expression(left)
        b = parse_expression(right)
    except ParseError:
        return (
            StepResult(i, raw, StepStatus.NEEDS_AI, "等式无法解析为代数式，需 AI 核查"),
            prev_conditional,
            right,
        )

    # 恒等变形：两侧严格相等。
    if sp.simplify(a - b) == 0:
        return StepResult(i, raw, StepStatus.CORRECT, "恒等变形成立"), prev_conditional, right

    # 条件方程：与上一条件方程比较是否保持解集。
    if prev_conditional is None:
        # 首个条件方程视为给定。
        return StepResult(i, raw, StepStatus.CORRECT, "方程（作为已知给定）"), (a, b), right

    if _same_solution_set(prev_conditional[0], prev_conditional[1], a, b):
        return StepResult(i, raw, StepStatus.CORRECT, "方程变形保持解集"), (a, b), right

    return (
        StepResult(
            i, raw, StepStatus.INCORRECT,
            "该步方程与上一步不等价（解集发生改变）",
            ErrorType.CALCULATION,
        ),
        (a, b),
        right,
    )


def _check_expression(
    i: int, raw: str, text: str, prev_expr: sp.Expr | None
) -> tuple[StepResult, sp.Expr | None]:
    try:
        expr = parse_expression(text)
    except ParseError:
        return StepResult(i, raw, StepStatus.NEEDS_AI, "无法解析，需 AI 核查"), prev_expr

    if prev_expr is None:
        return StepResult(i, raw, StepStatus.CORRECT, "起始表达式"), expr

    if sp.simplify(expr - prev_expr) == 0:
        return StepResult(i, raw, StepStatus.CORRECT, "与上一步等价"), expr

    return (
        StepResult(
            i, raw, StepStatus.INCORRECT,
            "与上一步表达式不等价",
            ErrorType.CALCULATION,
        ),
        expr,
    )


def _resolve_ai(
    i: int, raw: str, reason: str, context: str, ai_checker: AIStepChecker | None
) -> StepResult:
    if ai_checker is None:
        return StepResult(i, raw, StepStatus.NEEDS_AI, reason)
    ok = ai_checker(raw, context)
    if ok:
        return StepResult(i, raw, StepStatus.CORRECT, "AI 逻辑核查通过")
    return StepResult(i, raw, StepStatus.INCORRECT, "AI 逻辑核查未通过", ErrorType.LOGIC_GAP)


def _same_solution_set(a1: sp.Expr, b1: sp.Expr, a2: sp.Expr, b2: sp.Expr) -> bool:
    """两个方程是否同解（解集相同）。"""
    e1 = sp.simplify(a1 - b1)
    e2 = sp.simplify(a2 - b2)
    if e1 == 0 and e2 == 0:
        return True
    if e2 != 0:
        ratio = sp.simplify(e1 / e2)
        if getattr(ratio, "is_number", False) and ratio != 0 and ratio.is_finite:
            return True
    syms = e1.free_symbols | e2.free_symbols
    if len(syms) == 1:
        sym = next(iter(syms))
        try:
            return set(sp.solve(e1, sym)) == set(sp.solve(e2, sym))
        except Exception:  # noqa: BLE001
            return False
    return False


def _build_report(results: list[StepResult]) -> StepCheckReport:
    all_correct = all(
        r.status in (StepStatus.CORRECT, StepStatus.NEEDS_AI) for r in results
    ) and any(r.status is StepStatus.CORRECT for r in results)
    needs_ai = any(r.status is StepStatus.NEEDS_AI for r in results)
    incorrect = [r for r in results if r.status is StepStatus.INCORRECT]
    if incorrect:
        summary = f"发现 {len(incorrect)} 处错误，首个错误在第 {incorrect[0].index + 1} 步。"
        all_correct = False
    elif needs_ai:
        summary = "本地校验通过，部分步骤需 AI 逻辑核查。"
    else:
        summary = "全部步骤本地校验通过。"
    return StepCheckReport(results, all_correct, needs_ai, summary)
