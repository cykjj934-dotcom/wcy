"""表达式多维同构校验。

不只是化简比对，而是从多个维度交叉验证等价性：代数化简、随机数值敏感度、
特殊值、形式归一化。多维交叉可有效避免「看起来像但实际不等价」的假阳性，
也避免化简器偶发失败导致的假阴性。

注意：代数化简证明 diff==0 时是**严格证明**（置信度 1.0）；当化简无法判定、
仅靠数值采样全部通过时给出的是**高置信度**结论（约 0.97）而非绝对证明——
有限个有理采样点无法排除所有反例（如仅在无理点或定义域边界处相异的情形），
且数值法对**实数定义域差异不敏感**（例如 log(x^2) 与 2*log(x) 在 x>0 处恒等、
但 x<0 时定义域不同，会被判为等价）。需要严格定义域判定时应结合 error_diagnosis。
"""

from __future__ import annotations

import random

import sympy as sp

from .exceptions import EquivalenceError
from .models import EquivalenceResult
from .parser import parse_expression

# 数值测试容差。
_TOL = 1e-9
# 随机采样组数。
_NUM_SAMPLES = 12
# 特殊值集合。
_SPECIAL_VALUES = [sp.Integer(0), sp.Integer(1), sp.Integer(-1), sp.Integer(2),
                   sp.Rational(1, 2), sp.pi / 2, sp.pi]


def _as_expr(value: object) -> sp.Expr:
    if isinstance(value, sp.Basic):
        return value  # type: ignore[return-value]
    return parse_expression(str(value))


def check_equivalence(
    expr1: object,
    expr2: object,
    method: str = "auto",
) -> EquivalenceResult:
    """多维同构校验，判断两个表达式是否等价。

    Args:
        expr1: 表达式一（str 或 SymPy 表达式）。
        expr2: 表达式二。
        method: ``auto`` / ``algebraic`` / ``numeric`` / ``both``。

    Returns:
        :class:`EquivalenceResult`，含是否等价、置信度、各维度详情与反例。

    Raises:
        EquivalenceError: 解析或校验过程异常。

    Examples:
        >>> r = check_equivalence("sin(x)**2 + cos(x)**2", "1")
        >>> r.is_equivalent
        True
        >>> r.confidence
        1.0
    """
    try:
        e1 = _as_expr(expr1)
        e2 = _as_expr(expr2)
    except Exception as exc:  # noqa: BLE001
        raise EquivalenceError(f"表达式解析失败：{exc}") from exc

    details: dict[str, object] = {}
    diff = sp.together(e1 - e2)

    algebraic_eq: bool | None = None
    if method in ("auto", "algebraic", "both"):
        algebraic_eq = _algebraic_zero(diff, details)

    numeric_eq: bool | None = None
    counter: tuple[object, ...] | None = None
    if method in ("auto", "numeric", "both") or algebraic_eq is not True:
        numeric_eq, counter = _numeric_equal(e1, e2, details)

    if method == "algebraic":
        return _finalize(algebraic_eq, None, None, "algebraic", details)
    if method == "numeric":
        return _finalize(None, numeric_eq, counter, "numeric", details)

    return _finalize(algebraic_eq, numeric_eq, counter, method, details)


def _algebraic_zero(diff: sp.Expr, details: dict[str, object]) -> bool | None:
    """尝试用多种化简手段证明 diff == 0。返回 True/False/None(无法确定)。"""
    attempts = (
        ("simplify", sp.simplify),
        ("trigsimp", sp.trigsimp),
        ("ratsimp", sp.ratsimp),
        ("expand", sp.expand),
        ("factor", sp.factor),
    )
    for name, fn in attempts:
        try:
            simplified = fn(diff)
        except Exception:  # noqa: BLE001 - 某些化简器对特定输入会抛错
            continue
        if simplified == 0:
            details["algebraic"] = {"passed": True, "method": name}
            return True
    details["algebraic"] = {"passed": False}
    return None  # 化简未能证明为 0，不代表一定不等（交给数值）


def _numeric_equal(
    e1: sp.Expr, e2: sp.Expr, details: dict[str, object]
) -> tuple[bool | None, tuple[object, ...] | None]:
    """随机数值 + 特殊值测试。返回 (是否数值相等, 反例)。"""
    symbols = sorted(e1.free_symbols | e2.free_symbols, key=lambda s: s.name)
    rng = random.Random(20260621)  # 固定种子，保证可重现

    tested = 0
    passed = 0
    special_passed = 0

    # 1) 特殊值（仅单变量时逐一代入，多变量时所有变量取同一特殊值）
    for val in _SPECIAL_VALUES:
        subs = {s: val for s in symbols}
        ok = _compare_at(e1, e2, subs)
        if ok is True:
            special_passed += 1
            tested += 1
            passed += 1
        elif ok is False:
            details["special_values"] = {"passed": False, "counter": str(subs)}
            return False, (subs, "special")
        # ok is None -> 该点无定义，跳过

    # 2) 随机采样
    for _ in range(_NUM_SAMPLES):
        subs = {s: sp.Rational(rng.randint(-50, 50), rng.randint(1, 7)) for s in symbols}
        ok = _compare_at(e1, e2, subs)
        if ok is True:
            tested += 1
            passed += 1
        elif ok is False:
            v1 = _safe_eval(e1, subs)
            v2 = _safe_eval(e2, subs)
            details["numeric"] = {"passed": False, "samples": tested}
            return False, (subs, v1, v2)

    details["numeric"] = {
        "passed": tested > 0 and passed == tested,
        "samples_tested": tested,
        "special_passed": special_passed,
    }
    if tested == 0:
        return None, None  # 没有有效采样点
    return (passed == tested), None


def _compare_at(e1: sp.Expr, e2: sp.Expr, subs: dict) -> bool | None:
    """在给定代入下比较两表达式。相等 True / 不等 False / 无定义 None。"""
    v1 = _safe_eval(e1, subs)
    v2 = _safe_eval(e2, subs)
    if v1 is None or v2 is None:
        return None
    try:
        if v1.is_finite is False or v2.is_finite is False:
            return None
        delta = abs(complex(v1) - complex(v2))
        scale = 1.0 + abs(complex(v1)) + abs(complex(v2))
        return delta <= _TOL * scale
    except (TypeError, ValueError):
        return None


def _safe_eval(expr: sp.Expr, subs: dict) -> sp.Expr | None:
    """代入并数值求值；遇到奇点/复数无定义返回 None。"""
    try:
        value = expr.subs(subs)
        numeric = value.evalf()
        if numeric.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
            return None
        # 出现非零虚部说明该实数点上无定义（如 sqrt(负)、log(负)）
        if numeric.is_real is False:
            im = sp.im(numeric)
            if im != 0 and abs(complex(im)) > _TOL:
                return None
        return numeric
    except Exception:  # noqa: BLE001
        return None


def _finalize(
    algebraic_eq: bool | None,
    numeric_eq: bool | None,
    counter: tuple[object, ...] | None,
    method: str,
    details: dict[str, object],
) -> EquivalenceResult:
    """综合代数与数值结论，给出最终判定与置信度。"""
    # 代数证明为 0：最强证据。
    if algebraic_eq is True and numeric_eq is not False:
        return EquivalenceResult(True, 1.0, f"{method}:algebraic", details)
    # 数值发现反例：明确不等。
    if numeric_eq is False:
        return EquivalenceResult(False, 0.99, f"{method}:numeric", details, counter)
    # 数值全通过但代数未证：极高置信度等价。
    if numeric_eq is True:
        conf = 0.97 if algebraic_eq is None else 1.0
        return EquivalenceResult(True, conf, f"{method}:numeric", details)
    # 仅代数判定模式且证明为 0。
    if algebraic_eq is True:
        return EquivalenceResult(True, 1.0, f"{method}:algebraic", details)
    # 都无法确定。
    return EquivalenceResult(False, 0.3, f"{method}:inconclusive", details, counter)


def are_equivalent(expr1: object, expr2: object) -> bool:
    """便捷布尔判断：两个表达式是否等价。"""
    return check_equivalence(expr1, expr2).is_equivalent
