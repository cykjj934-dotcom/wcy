"""步骤等价校验（统一复用 apex-math 的解析器与等价引擎）。

历史包袱说明：本模块曾自带一套正则式 LaTeX→SymPy 翻译，与 apex_math.parser
高度重复，且存在两处致命缺陷——
  1. ``(r"\\left|", ...)`` 里 ``|`` 未转义，被解释为「``\\left`` 或 空串」的
     交替，空串在每个位置命中，任何输入都被搅成 ``Abs(xAbs(+...`` 乱码；
  2. ``\\log_{a}`` 规则的替换串引用了不存在的分组 ``\\2``，Python 3.12+ 在
     替换模板编译期就抛 re.PatternError。
两者叠加使 SymPy/数值两级校验从未生效，所有请求都静默降级为文本相似度。

现在的实现：
- 表达式 → apex_math.parser.parse_expression（支持 \\frac 嵌套、奇次实根、
  隐式乘法等高中写法）+ apex_math.equivalence.check_equivalence 多维校验；
- 方程 → 「恒等变形或保持解集」判定（与 apex_math.step_checker 同一口径）；
- 不等式 → 两侧移项后比值判定（正倍数同向 / 负倍数反向）；
- 自然语言步骤 → 文本相似 fallback。
"""

from __future__ import annotations

import re
from typing import Any

import sympy as sp

from apex_math.equivalence import check_equivalence
from apex_math.exceptions import EquivalenceError
from apex_math.parser import parse_expression, split_relation
# 同 workspace 内复用：方程「同解」判定与 apex_math.step_checker 保持一口径
from apex_math.step_checker import _same_solution_set

_INEQ_FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}


def _clean(expr: str) -> str:
    return (expr or "").strip().strip("$").strip()


def _looks_like_text(expr: str) -> bool:
    """判断表达式是否像自然语言（而非代数式）。"""
    cjk = re.findall(r"[一-鿿]", expr)
    return len(cjk) >= 3


def _text_equiv(e1: str, e2: str) -> dict[str, Any]:
    """纯字符串规范化对比（fallback）。"""
    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", s.lower().strip().strip("$"))

    def _tokens(s: str) -> set[str]:
        # 拉丁/数字按连续段切词；中文按字符二元组切（整句连写没有分隔符，
        # 整块当一个词元会让重叠率只剩 0% 或 100% 两个取值）
        toks = set(re.findall(r"[a-z0-9]+", s))
        cjk = re.findall(r"[一-鿿]", s)
        toks.update(a + b for a, b in zip(cjk, cjk[1:]))
        if cjk and len(cjk) == 1:
            toks.add(cjk[0])
        return toks

    n1, n2 = _norm(e1), _norm(e2)
    if n1 == n2:
        return {"equivalent": True, "method": "fallback_text", "confidence": 0.75,
                "message": "文本完全一致 ✓"}
    t1 = _tokens(n1)
    t2 = _tokens(n2)
    if not t1 or not t2:
        return {"equivalent": False, "method": "fallback_text", "confidence": 0.4,
                "message": "无法提取有效词元进行对比"}
    overlap = len(t1 & t2) / max(len(t1), len(t2))
    return {
        "equivalent": overlap >= 0.8,
        "method": "fallback_text",
        "confidence": min(0.7, overlap),
        "message": f"词元重叠率 {overlap:.0%}" + ("，近似等价 ✓" if overlap >= 0.8 else "，可能不同 ✗"),
    }


def _split_rel(text: str) -> tuple[str, str, str] | None:
    """拆出 (left, op, right)；不是关系式则返回 None。"""
    left, op, right = split_relation(text)
    if op and left.strip() and right.strip():
        return left, op, right
    return None


def _expr_equiv(e1: str, e2: str) -> dict[str, Any] | None:
    """表达式 vs 表达式的多维等价校验；解析失败返回 None。

    e1 是上一步、e2 是当前步——方向有意义：check_equivalence 只判「公共
    定义域上取值一致」，定义域差异记录在 details["domain"] 里。当前步若
    **缩小**了定义域（如 log(x²) → 2log(x) 丢掉 x<0，解方程会丢解），即使
    取值一致也判非法；反向的放大（约分、e^{ln x} → x）是老师接受的常规化简。
    孤立可去点（如约分只差 x=1 一个点）不足两处采样命中，不触发。
    """
    try:
        a = parse_expression(e1)
        b = parse_expression(e2)
    except Exception:  # noqa: BLE001 - 解析失败一律交给上层 fallback
        return None
    try:
        res = check_equivalence(a, b)
    except EquivalenceError:
        return None
    if res.is_equivalent and isinstance(res.details, dict):
        shrunk = (res.details.get("domain") or {}).get("expr2_undefined_at") or []
        if len(shrunk) >= 2:
            return {
                "equivalent": False,
                "method": "sympy_simplify",
                "confidence": 0.9,
                "message": "两式取值虽一致，但该步缩小了定义域"
                           "（如 log x² → 2log x 丢掉 x<0），解题中会丢解 ✗",
            }
    method = "sympy_simplify" if "algebraic" in res.method else "numeric_sample"
    return {
        "equivalent": bool(res.is_equivalent),
        "method": method,
        "confidence": float(res.confidence),
        "message": "SymPy 等价校验" + ("：两步等价 ✓" if res.is_equivalent else "：两步不等价 ✗"),
    }


def _equation_equiv(p: tuple[str, str], c: tuple[str, str]) -> dict[str, Any]:
    """方程 vs 方程：恒等变形或保持解集即视为等价。"""
    try:
        a1, b1 = parse_expression(p[0]), parse_expression(p[1])
        a2, b2 = parse_expression(c[0]), parse_expression(c[1])
    except Exception:  # noqa: BLE001 - 解析失败一律交给文本 fallback
        return _text_equiv(f"{p[0]}={p[1]}", f"{c[0]}={c[1]}")
    try:
        same = bool(_same_solution_set(a1, b1, a2, b2))
    except Exception:  # noqa: BLE001 - solve 对个别方程可能抛错
        same = False
    return {
        "equivalent": same,
        "method": "sympy_simplify",
        "confidence": 0.95 if same else 0.9,
        "message": "方程变形保持解集 ✓" if same else "两步方程不同解 ✗",
    }


def _inequality_equiv(
    p: tuple[str, str, str], c: tuple[str, str, str]
) -> dict[str, Any] | None:
    """不等式 vs 不等式：移项后若差式互为常数倍，按倍数符号与方向判定。

    覆盖高中最常见的合法变形：两侧同加减、乘除正数（同向）、乘除负数（反向）。
    比值非常数（如乘了含未知数的式子）时无法本地判定，返回 None 交给 fallback。
    """
    (l1, op1, r1), (l2, op2, r2) = p, c
    try:
        e1 = sp.simplify(parse_expression(l1) - parse_expression(r1))
        e2 = sp.simplify(parse_expression(l2) - parse_expression(r2))
        if e2 == 0:
            return None
        ratio = sp.simplify(e1 / e2)
    except Exception:  # noqa: BLE001
        return None
    if not (getattr(ratio, "is_number", False) and ratio.is_finite and ratio != 0):
        return None
    try:
        positive = bool(ratio > 0)
    except TypeError:
        return None
    ok = (positive and op1 == op2) or (not positive and op2 == _INEQ_FLIP.get(op1))
    return {
        "equivalent": ok,
        "method": "sympy_simplify",
        "confidence": 0.93 if ok else 0.9,
        "message": "不等式变形方向正确 ✓" if ok else "不等式变形方向或解集有误 ✗",
    }


def check_step_equivalence(
    expr_prev: str,
    expr_curr: str,
    variables: list[str] | None = None,
) -> dict[str, Any]:
    """判断 expr_curr 是否是 expr_prev 的等价变形。

    variables 参数保留以兼容旧 API 签名；apex_math 解析器自行识别符号，
    无需外部提供变量表。

    返回 StepCheckResult 兼容的 dict：
      - equivalent: bool
      - method: str（sympy_simplify / numeric_sample / fallback_text）
      - confidence: float
      - message: str
    """
    del variables  # 兼容旧签名，实际不再需要
    p, c = _clean(expr_prev), _clean(expr_curr)

    # 自然语言句子直接走 fallback，避免 SymPy 把汉字当符号
    if _looks_like_text(p) or _looks_like_text(c):
        return _text_equiv(p, c)

    rel_p, rel_c = _split_rel(p), _split_rel(c)

    if rel_p and rel_c:
        op_p, op_c = rel_p[1], rel_c[1]
        if op_p == "=" and op_c == "=":
            return _equation_equiv((rel_p[0], rel_p[2]), (rel_c[0], rel_c[2]))
        if op_p in _INEQ_FLIP and op_c in _INEQ_FLIP:
            result = _inequality_equiv(rel_p, rel_c)
            if result is not None:
                return result
        return _text_equiv(p, c)

    if rel_p or rel_c:
        # 一侧方程一侧表达式：常见于「y = x^2-1」→「(x+1)(x-1)」的链式书写，
        # 表达式与方程任一侧等价即视为承接成立（先试习惯上写值的右侧）
        rel, other = (rel_p, c) if rel_p else (rel_c, p)
        if rel[1] == "=":
            last: dict[str, Any] | None = None
            for side in (rel[2], rel[0]):
                result = _expr_equiv(side, other)
                if result and result["equivalent"]:
                    return result
                last = last or result
            return last or _text_equiv(p, c)
        return _text_equiv(p, c)

    result = _expr_equiv(p, c)
    if result is not None:
        return result
    return _text_equiv(p, c)
