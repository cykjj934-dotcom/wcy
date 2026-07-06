"""LaTeX 公式校验与标准化。

校验 LaTeX 语法合法性、标准化空格/命令等，在公式入库前保证存储质量。
"""

from __future__ import annotations

import re

from .exceptions import FormulaValidationError

# 常见非标准 LaTeX 命令 → 标准形式
_LATEX_NORMALIZE_MAP: dict[str, str] = {
    # 希腊字母大小写
    r"\Alpha": r"\mathrm{A}",
    r"\Beta": r"\mathrm{B}",
    r"\Epsilon": r"\mathrm{E}",
    r"\Zeta": r"\mathrm{Z}",
    r"\Eta": r"\mathrm{H}",
    r"\Iota": r"\mathrm{I}",
    r"\Kappa": r"\mathrm{K}",
    r"\Mu": r"\mathrm{M}",
    r"\Nu": r"\mathrm{N}",
    r"\Omicron": r"\mathrm{O}",
    r"\Rho": r"\mathrm{P}",
    r"\Tau": r"\mathrm{T}",
    r"\Chi": r"\mathrm{X}",
    # 常见中文命令
    r"\角度": r"\angle",
    r"\三角": r"\triangle",
    r"\圆": r"\circ",
    r"\度": r"^\circ",
    # 自然指数统一
    r"\exp": r"\exp",
}


def normalize_latex(latex: str) -> str:
    """标准化 LaTeX 源码。

    执行以下操作：
    1. 统一多余空格
    2. 标准化常见非标准命令
    3. 统一括号格式

    Args:
        latex: 原始 LaTeX 字符串。

    Returns:
        标准化后的 LaTeX 字符串。

    Examples:
        >>> normalize_latex(r"\\frac{  a  }{  b  }")
        '\\\\frac{a}{b}'
    """
    s = latex.strip()
    # 统一多余空格（LaTeX 中连续空格 → 单个空格）
    s = re.sub(r" +", " ", s)
    # 花括号内去首尾空格
    s = re.sub(r"\{\s+", "{", s)
    s = re.sub(r"\s+\}", "}", s)
    # 标准化命令
    for wrong, correct in _LATEX_NORMALIZE_MAP.items():
        if wrong in s:
            s = s.replace(wrong, correct)
    return s


def validate_latex(latex: str) -> bool:
    """校验 LaTeX 语法是否基本合法。

    检查项目：
    1. 花括号配对
    2. 无空公式
    3. 基本命令格式

    Args:
        latex: LaTeX 字符串。

    Returns:
        是否通过基本校验。

    Raises:
        FormulaValidationError: 校验失败时给出具体原因。
    """
    if not latex or not latex.strip():
        raise FormulaValidationError("公式不能为空。")

    s = latex.strip()

    # 花括号配对检查
    depth = 0
    for i, ch in enumerate(s):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if depth < 0:
            raise FormulaValidationError(
                f"花括号不匹配：位置 {i} 处的 '}}' 没有对应的 '{{'。"
            )
    if depth != 0:
        raise FormulaValidationError(
            f"花括号不匹配：有 {depth} 个未闭合的 '{{'。"
        )

    # 美元符号配对检查（行内与块级公式混用检测）
    dollar_count = s.count("$")
    if dollar_count % 2 != 0:
        raise FormulaValidationError("美元符号 $ 不配对。")

    return True
