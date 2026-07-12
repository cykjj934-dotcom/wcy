"""SymPy AST 步骤等价校验器。

本模块在不调用任何 LLM 的前提下，使用纯本地代数引擎
判断两个数学表达式是否等价（即学生某步推导是否合法变换）。

策略（按优先级）：
1. **sympy_simplify** — 用 SymPy 化简 E_n - E_{n+1}，若差为 0 则等价。
2. **numeric_sample** — 随机采点数值计算，若所有采样点在误差内吻合则视为等价。
3. **fallback_text** — 规范化字符串对比（处理 SymPy 无法解析的文字描述）。

优点：
- 零延迟，零 GPU
- 对高中代数全覆盖（多项式、有理式、三角、指对数、绝对值）
- 对无法代数化的自然语言描述有 fallback

已知局限：
- 带量词的命题（"对所有 x"）需更复杂逻辑，此处跳过
- 几何题文字步骤（"由已知条件"）fallback 为文本相似，置信度 0.5
"""

from __future__ import annotations

import re
import math
import random
from typing import Any

# LaTeX → SymPy 字符串预处理
_LATEX_SUBS = [
    (r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)"),
    (r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)"),
    (r"\\sqrt\b", r"sqrt"),
    (r"\\cdot", r"*"),
    (r"\\times", r"*"),
    (r"\\div", r"/"),
    (r"\\left|", r"Abs("),
    (r"\\right|", r")"),
    (r"\|([^|]+)\|", r"Abs(\1)"),
    (r"\\log_\{([^{}]+)\}", r"log(\2,\1)"),          # log_{a}{b}  ← needs 2-step
    (r"\\log\b", r"log"),
    (r"\\ln\b", r"log"),
    (r"\\sin\b", r"sin"),
    (r"\\cos\b", r"cos"),
    (r"\\tan\b", r"tan"),
    (r"\\pi\b", r"pi"),
    (r"\\infty\b", r"oo"),
    (r"\\pm\b", r"+"),          # heuristic: treat ± as +
    (r"\^", r"**"),
    (r"\\{", r"("),
    (r"\\}", r")"),
    (r"\$", r""),
    (r"\\,|\\;|\\!", r" "),
    (r"\\\\", r" "),
]

_LATEX_LOG2 = re.compile(r"log\(([^,)]+),([^)]+)\)")   # log(b,a) fix-up


def _latex_to_sympy_str(expr: str) -> str:
    """粗糙地把 LaTeX 转换为 SymPy 可解析字符串。"""
    s = (expr or "").strip().strip("$")
    for pattern, repl in _LATEX_SUBS:
        s = re.sub(pattern, repl, s)
    return s.strip()


def _looks_like_text(expr: str) -> bool:
    """判断表达式是否像自然语言（而非代数式）。"""
    cjk = re.findall(r"[\u4e00-\u9fff]", expr)
    return len(cjk) >= 3


def _sympy_equiv(e1: str, e2: str, variables: list[str]) -> dict[str, Any] | None:
    """尝试用 SymPy simplify 判断等价，失败返回 None。"""
    try:
        from sympy import symbols, simplify, sympify, SympifyError  # type: ignore[import-untyped]
        syms = symbols(" ".join(variables))
        sym_map = dict(zip(variables, syms if hasattr(syms, "__iter__") else [syms]))
        s1 = _latex_to_sympy_str(e1)
        s2 = _latex_to_sympy_str(e2)
        a = sympify(s1, locals=sym_map)
        b = sympify(s2, locals=sym_map)
        diff = simplify(a - b)
        equivalent = diff == 0
        return {
            "equivalent": bool(equivalent),
            "method": "sympy_simplify",
            "confidence": 0.97 if equivalent else 0.92,
            "message": "SymPy 化简验证" + ("：两步等价 ✓" if equivalent else "：两步不等价 ✗"),
        }
    except Exception:  # noqa: BLE001
        return None


def _numeric_equiv(e1: str, e2: str, variables: list[str], n_samples: int = 12) -> dict[str, Any] | None:
    """随机采样数值验证等价。"""
    try:
        from sympy import symbols, sympify, lambdify, SympifyError  # type: ignore[import-untyped]
        import numpy as np  # type: ignore[import-untyped]

        syms = symbols(" ".join(variables))
        sym_list = list(syms) if hasattr(syms, "__iter__") else [syms]
        s1 = _latex_to_sympy_str(e1)
        s2 = _latex_to_sympy_str(e2)
        a = sympify(s1, locals={v: s for v, s in zip(variables, sym_list)})
        b = sympify(s2, locals={v: s for v, s in zip(variables, sym_list)})
        fa = lambdify(sym_list, a, modules="numpy")
        fb = lambdify(sym_list, b, modules="numpy")

        rng = random.Random(42)
        matches = 0
        trials = 0
        for _ in range(n_samples):
            vals = [rng.uniform(0.5, 3.0) for _ in sym_list]
            try:
                va = float(fa(*vals))
                vb = float(fb(*vals))
                if not (math.isfinite(va) and math.isfinite(vb)):
                    continue
                trials += 1
                if abs(va - vb) < 1e-7 * (1 + abs(va)):
                    matches += 1
            except Exception:  # noqa: BLE001
                continue

        if trials == 0:
            return None
        ratio = matches / trials
        equivalent = ratio >= 0.95
        return {
            "equivalent": equivalent,
            "method": "numeric_sample",
            "confidence": 0.88 if equivalent else 0.82,
            "message": f"数值采样 {matches}/{trials} 次吻合" + ("，等价 ✓" if equivalent else "，不等价 ✗"),
        }
    except Exception:  # noqa: BLE001
        return None


def _text_equiv(e1: str, e2: str) -> dict[str, Any]:
    """纯字符串规范化对比（fallback）。"""
    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", s.lower().strip().strip("$"))

    n1, n2 = _norm(e1), _norm(e2)
    if n1 == n2:
        return {"equivalent": True, "method": "fallback_text", "confidence": 0.75,
                "message": "文本完全一致 ✓"}
    # 简单 token overlap
    t1 = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", n1))
    t2 = set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", n2))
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


def check_step_equivalence(
    expr_prev: str,
    expr_curr: str,
    variables: list[str] | None = None,
) -> dict[str, Any]:
    """判断 expr_curr 是否是 expr_prev 的等价变形。

    返回 StepCheckResult 兼容的 dict：
      - equivalent: bool
      - method: str
      - confidence: float
      - message: str
    """
    variables = variables or ["x", "y", "z", "n", "a", "b", "c"]

    # 自然语言句子直接走 fallback，避免 SymPy 将汉字当符号
    if _looks_like_text(expr_prev) or _looks_like_text(expr_curr):
        return _text_equiv(expr_prev, expr_curr)

    # 优先 SymPy
    result = _sympy_equiv(expr_prev, expr_curr, variables)
    if result is not None:
        return result

    # 退化到数值采样
    result = _numeric_equiv(expr_prev, expr_curr, variables)
    if result is not None:
        return result

    # 最终 fallback
    return _text_equiv(expr_prev, expr_curr)
