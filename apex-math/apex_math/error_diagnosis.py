"""错误类型智能诊断。

不只判对错，还指出错在哪、为什么错。基于 SymPy 对用户答案与标准答案做
结构化对比，识别常见错误模式（遗漏常数、符号错、系数错、定义域等）。
无法本地判定的（几何证明等）标记为需 AI 核查。
"""

from __future__ import annotations

import sympy as sp

from .equivalence import check_equivalence
from .exceptions import ParseError
from .models import ErrorDiagnosis, ErrorType
from .parser import parse_expression

# 常被用作积分常数的符号名。
_CONST_NAMES = {"C", "c", "C_1", "C1"}


def diagnose(
    user_answer: str,
    correct_answer: str,
    *,
    problem_text: str | None = None,
    knowledge_point: str | None = None,
) -> ErrorDiagnosis:
    """诊断用户答案的错误类型。

    Args:
        user_answer: 用户答案（LaTeX/文本）。
        correct_answer: 标准答案。
        problem_text: 可选题干（辅助诊断）。
        knowledge_point: 可选相关知识点。

    Returns:
        :class:`ErrorDiagnosis`。

    Examples:
        >>> d = diagnose("x**2", "x**2 + C")
        >>> d.has_error, d.error_type.value
        (True, '公式记错')
    """
    try:
        user = parse_expression(user_answer)
        correct = parse_expression(correct_answer)
    except ParseError:
        # 无法解析为代数式（如几何证明）：交给 AI。
        return ErrorDiagnosis(
            has_error=True,
            error_type=ErrorType.UNKNOWN,
            detail="无法用代数方式校验该答案，建议转 AI 逻辑核查。",
            correct_answer=correct_answer,
            knowledge_point=knowledge_point,
            suggestions=["该题型可能需要 AI 逻辑核查（几何证明/构造法等）。"],
        )

    if check_equivalence(user, correct).is_equivalent:
        return ErrorDiagnosis(
            has_error=False,
            error_type=ErrorType.NONE,
            detail="答案正确，与标准答案等价。",
            correct_answer=correct_answer,
            knowledge_point=knowledge_point,
        )

    diff = sp.simplify(user - correct)

    # 1) 遗漏积分常数：差为单独的常数符号（如 -C）。
    const_syms = {s for s in diff.free_symbols if s.name in _CONST_NAMES}
    correct_only = correct.free_symbols - user.free_symbols
    if const_syms or (correct_only and correct_only <= {sp.Symbol(n) for n in _CONST_NAMES}):
        return _make(
            ErrorType.FORMULA,
            "不定积分结果需要加常数 C，用户遗漏了积分常数。",
            correct_answer, knowledge_point,
            ["不定积分的定义：原函数族相差一个常数。", "记得在不定积分结果后加 +C。"],
        )

    # 2) 符号错误：user + correct == 0（整体差一个负号）。
    if sp.simplify(user + correct) == 0:
        return _make(
            ErrorType.CALCULATION,
            "答案与标准答案相差一个负号，可能是符号运算出错。",
            correct_answer, knowledge_point,
            ["检查移项、求导/积分的符号。"],
        )

    # 3) 系数/倍数错误：user/correct 为非 1 常数。
    if correct != 0:
        ratio = sp.simplify(user / correct)
        if ratio.is_number and ratio not in (0, 1) and ratio.is_finite:
            return _make(
                ErrorType.CALCULATION,
                f"答案与标准答案相差常数倍（{ratio}），可能是系数计算错误。",
                correct_answer, knowledge_point,
                ["检查系数、链式法则因子或求和系数。"],
            )

    # 4) 定义域线索：差在某些点无定义（如丢失绝对值）。
    if _looks_like_domain_issue(user, correct):
        return _make(
            ErrorType.DOMAIN,
            "答案在部分取值上与标准答案不一致，可能忽略了定义域/绝对值。",
            correct_answer, knowledge_point,
            ["检查变量取值范围，如 √(x²)=|x|、对数真数为正等。"],
        )

    # 5) 兜底：计算错误。
    return _make(
        ErrorType.CALCULATION,
        "答案与标准答案不等价，存在计算或推导错误。",
        correct_answer, knowledge_point,
        ["逐步重算，核对每一步的运算。"],
    )


def _make(
    etype: ErrorType,
    detail: str,
    correct: str,
    kp: str | None,
    suggestions: list[str],
) -> ErrorDiagnosis:
    return ErrorDiagnosis(
        has_error=True,
        error_type=etype,
        detail=detail,
        correct_answer=correct,
        knowledge_point=kp,
        suggestions=suggestions,
    )


def _looks_like_domain_issue(user: sp.Expr, correct: sp.Expr) -> bool:
    """粗略判断是否为定义域类错误：在部分实数点一方有定义一方无。"""
    syms = sorted(user.free_symbols | correct.free_symbols, key=lambda s: s.name)
    if len(syms) != 1:
        return False
    sym = syms[0]
    mismatches = 0
    for point in (-2, -1, sp.Rational(-1, 2)):
        try:
            uv = user.subs(sym, point).evalf()
            cv = correct.subs(sym, point).evalf()
        except Exception:  # noqa: BLE001
            continue
        u_def = uv.is_real is not False
        c_def = cv.is_real is not False
        if u_def != c_def:
            mismatches += 1
    return mismatches > 0
