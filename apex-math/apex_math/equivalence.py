"""表达式多维同构校验。

不只是化简比对，而是从多个维度交叉验证等价性：代数化简、随机数值敏感度、
特殊值、形式归一化。多维交叉可有效避免「看起来像但实际不等价」的假阳性，
也避免化简器偶发失败导致的假阴性。

注意：代数化简证明 diff==0 时是**严格证明**（置信度 1.0）；当化简无法判定、
仅靠数值采样全部通过时给出的是**高置信度**结论（约 0.97）而非绝对证明——
有限个有理采样点无法排除所有反例（如仅在无理点或定义域边界处相异的情形）。

实数定义域差异的处理：等价判定基于**公共定义域上取值一致**（(x²-1)/(x-1)
与 x+1、exp(log(x)) 与 x 判等价——化简放大定义域是老师接受的常规操作）。
但采样中发现的「一侧有定义、另一侧无定义」的点会**完整记录**在
``details["domain"]``（expr1_undefined_at / expr2_undefined_at），由知道推导
方向的上层（如步骤校验）裁决：变形**缩小**定义域（log(x²)→2log(x) 丢 x<0）
在解题里丢解，应判非法。两侧同时无定义（公共奇点，如 tan(x) 与
sin(x)/cos(x) 在 π/2）不算差异；有定义一侧数值巨大（>1e6，可能是逼近同一
奇点的数值噪声）的点不作为证据。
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

    undef1: list[str] = []  # e1 无定义而 e2 有定义的采样点
    undef2: list[str] = []  # e2 无定义而 e1 有定义的采样点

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
        elif ok == "undef1":
            undef1.append(str(subs))
        elif ok == "undef2":
            undef2.append(str(subs))
        # ok is None -> 双方都无定义或求值故障，跳过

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
        elif ok == "undef1":
            undef1.append(str(subs))
        elif ok == "undef2":
            undef2.append(str(subs))

    details["numeric"] = {
        "passed": tested > 0 and passed == tested,
        "samples_tested": tested,
        "special_passed": special_passed,
    }
    if undef1 or undef2:
        # 定义域差异不改变「公共定义域上等价」的判定，但如实记录，
        # 供知道推导方向的上层（步骤校验）判「缩小定义域丢解」
        details["domain"] = {
            "expr1_undefined_at": undef1,
            "expr2_undefined_at": undef2,
        }
    if tested == 0:
        return None, None  # 没有有效采样点
    return (passed == tested), None


class _Undefined:
    """标记：该采样点上表达式在实数范围内明确无定义（区别于求值故障）。"""

    def __repr__(self) -> str:  # pragma: no cover - 仅用于反例展示
        return "无定义"


_UNDEFINED = _Undefined()


def _compare_at(e1: sp.Expr, e2: sp.Expr, subs: dict) -> bool | str | None:
    """在给定代入下比较两表达式。

    返回：相等 True / 取值不等 False / 无法判定 None /
    ``"undef1"``（仅 e1 无定义）/ ``"undef2"``（仅 e2 无定义）。
    两侧都无定义（公共奇点）返回 None，不算差异。
    """
    v1 = _safe_eval(e1, subs)
    v2 = _safe_eval(e2, subs)
    if v1 is None or v2 is None:
        return None  # 求值故障，不作为证据
    d1 = v1 is _UNDEFINED
    d2 = v2 is _UNDEFINED
    if d1 and d2:
        return None  # 公共无定义点，跳过
    if d1 != d2:
        defined = v2 if d1 else v1
        try:
            if abs(complex(defined)) > 1e6:
                # 有定义一侧数值巨大：两式可能只是以不同精度逼近同一奇点，
                # 数值噪声不足以断言定义域不同
                return None
        except (TypeError, ValueError):
            return None
        return "undef1" if d1 else "undef2"
    try:
        if v1.is_finite is False or v2.is_finite is False:
            return None
        delta = abs(complex(v1) - complex(v2))
        scale = 1.0 + abs(complex(v1)) + abs(complex(v2))
        return delta <= _TOL * scale
    except (TypeError, ValueError):
        return None


def _safe_eval(expr: sp.Expr, subs: dict) -> sp.Expr | _Undefined | None:
    """代入并数值求值。

    返回数值；实数范围内明确无定义（奇点/发散/非零虚部）返回 ``_UNDEFINED``；
    求值本身出故障返回 None。
    """
    try:
        value = expr.subs(subs)
        numeric = value.evalf()
        if numeric.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
            return _UNDEFINED
        # 出现非零虚部说明该实数点上无定义（如 sqrt(负)、log(负)）
        if numeric.is_real is False:
            im = sp.im(numeric)
            if im != 0 and abs(complex(im)) > _TOL:
                return _UNDEFINED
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
