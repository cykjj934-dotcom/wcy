"""LaTeX → SymPy 解析器。

将 LaTeX 数学表达式解析为 SymPy 表达式树，支持高中数学全部公式类型。
"""

from __future__ import annotations

import re

import sympy as sp

from .exceptions import FormulaParseError

# ── 预处理：LaTeX → Python（供 sp.sympify 使用）────────────────────────────

# LaTeX 命令 → Python 函数名（sympify 原生识别：sin/cos/sqrt/log/exp/Abs 等）
_LATEX_CMD_MAP: dict[str, str] = {
    r"\frac": "",  # 去掉 frac，交给 {num}{den} → (num)/(den)
    r"\sqrt": "sqrt",
    r"\sin": "sin",
    r"\cos": "cos",
    r"\tan": "tan",
    r"\cot": "cot",
    r"\sec": "sec",
    r"\csc": "csc",
    r"\arcsin": "asin",
    r"\arccos": "acos",
    r"\arctan": "atan",
    r"\ln": "log",
    r"\log": "log",
    r"\exp": "exp",
    r"\left|": "Abs(",
    r"\right|": ")",
    r"\pi": "pi",
    r"\alpha": "alpha",
    r"\beta": "beta",
    r"\gamma": "gamma",
    r"\theta": "theta",
    r"\lambda": "lambda",
    r"\mu": "mu",
    r"\sigma": "sigma",
    r"\omega": "omega",
    r"\infty": "oo",
    r"\cdot": "*",
    r"\times": "*",
    r"\div": "/",
    r"\pm": "PM_SYMBOL",  # ± 暂不支持 sympify，留作字符串标记
}


def _preprocess_latex(latex: str) -> str:
    """将 LaTeX 源码预处理为 sp.sympify 可接受的 Python 表达式。

    Args:
        latex: 原始 LaTeX 字符串。

    Returns:
        可传入 ``sp.sympify()`` 的 Python 数学表达式字符串。
    """
    s = latex.strip()
    # 去掉外层 $...$ 或 $$...$$ 包裹
    s = re.sub(r"^\$\$?\s*", "", s)
    s = re.sub(r"\s*\$\$?$", "", s)

    # 规范化 fraction：去 command 和 arguments 间的空格及中间的空格 (例如 \frac {a} {b} -> \frac{a}{b})
    s = re.sub(r"\\frac\s+", r"\\frac", s)
    s = re.sub(r"\}\s*\{", "}{", s)

    # 替换 LaTeX 命令（长命令优先，避免 \sin 与 \sinh 冲突）
    for latex_cmd in sorted(_LATEX_CMD_MAP, key=len, reverse=True):
        s = s.replace(latex_cmd, _LATEX_CMD_MAP[latex_cmd])

    # 处理 \frac{num}{den} → (num)/(den)：在 { 已处理完后，
    # 从 {num}{den} 经 }{ → )/( 和 {/} → (/) 得到 (num)/(den)
    s = s.replace("}{", ")/(")

    # 花括号 → 圆括号
    s = s.replace("{", "(")
    s = s.replace("}", ")")

    # 隐式乘法
    s = re.sub(r"(\d)([a-zA-Z])", r"\1*\2", s)   # 2x → 2*x
    s = re.sub(r"\)(\()", r")*(", s)               # )( → )*(
    s = re.sub(r"\)(\d)", r")*\1", s)              # )2 → )*2
    s = re.sub(r"\)([a-zA-Z])", r")*\1", s)        # )x → )*x

    # 幂运算符
    s = s.replace("^", "**")

    return s


def latex_to_sympy(latex: str) -> sp.Expr:
    """将 LaTeX 数学表达式解析为 SymPy 表达式。

    支持高中数学全部公式类型：多项式、三角函数、指数对数、
    分数根号、绝对值、希腊字母等。

    注意：
        ``e`` 一律按符号处理（如椭圆离心率），不会被当成自然常数。
        自然指数请使用 ``\\exp(x)``。

    Args:
        latex: LaTeX 数学表达式字符串（可带 $...$ 包裹）。

    Returns:
        SymPy 表达式对象。

    Raises:
        FormulaParseError: 解析失败。

    Examples:
        >>> latex_to_sympy(r"x^2 + 2x + 1")
        x**2 + 2*x + 1
        >>> latex_to_sympy(r"\\sin(x) + \\cos(x)")
        sin(x) + cos(x)
        >>> latex_to_sympy(r"\\frac{x^2}{2}")
        x**2/2
    """
    try:
        processed = _preprocess_latex(latex)
        # sympify 自动将未知名称转为 Symbol，通过 locals 确保 e 不被识别为 E
        expr = sp.sympify(processed, locals={"e": sp.Symbol("e")})
        return expr
    except Exception as exc:
        raise FormulaParseError(
            f"LaTeX 解析失败：{latex!r}\n"
            f"原因：{exc}\n"
            f"修复建议：检查公式语法，确认命令与括号正确。"
        ) from exc


def sympy_to_latex(expr: sp.Expr) -> str:
    """将 SymPy 表达式转换为 LaTeX 字符串。

    使用 SymPy 内置的 ``sp.latex()`` 生成标准 LaTeX。

    Args:
        expr: SymPy 表达式。

    Returns:
        LaTeX 字符串（不带 $...$ 包裹）。

    Examples:
        >>> sympy_to_latex(sp.Symbol('x')**2 + 2*sp.Symbol('x') + 1)
        'x^{2} + 2 x + 1'
    """
    return sp.latex(expr, mode="plain")
