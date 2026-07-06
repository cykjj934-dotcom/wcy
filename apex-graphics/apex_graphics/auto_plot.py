"""题目配图自动生成。

解析题目中的数学表达式，自动选择并生成配套图形：函数题→函数图像，
含圆/椭圆的几何题→对应几何图形。无法识别时返回 None（不强行画）。
"""

from __future__ import annotations

import re

from apex_math.exceptions import ParseError
from apex_math.parser import parse_expression

from .function_plot import plot_function
from .geometry_plot import plot_circle, plot_ellipse
from .models import PlotResult

# y = ... 或 f(x) = ...（只捕获数学字符，遇到中文/标点即停止）
_FUNC_RE = re.compile(r"(?:f\s*\(\s*x\s*\)|y)\s*=\s*([0-9A-Za-z_^+\-*/().{}\[\]\\√\s]+)")
# 判断是否含中文（含中文的整段文本不作为裸表达式解析）
_CJK_RE = re.compile(r"[一-鿿]")
# 圆：x^2 + y^2 = r^2 （仅识别中心在原点的标准形式）
_CIRCLE_RE = re.compile(r"x\s*\^?\s*2\s*\+\s*y\s*\^?\s*2\s*=\s*([0-9.]+)")
# 椭圆：x^2/a^2 + y^2/b^2 = 1
_ELLIPSE_RE = re.compile(
    r"x\s*\^?\s*2\s*/\s*([0-9.]+)\s*\+\s*y\s*\^?\s*2\s*/\s*([0-9.]+)\s*=\s*1"
)


def extract_function_expr(text: str) -> str | None:
    """从文本中提取函数表达式的右端（``f(x)=`` 或 ``y=`` 之后）。"""
    m = _FUNC_RE.search(text or "")
    if not m:
        return None
    return m.group(1).strip()


def auto_plot(text: str) -> PlotResult | None:
    """根据题目文本自动生成配图。

    Args:
        text: 题目文本（含数学表达式）。

    Returns:
        :class:`PlotResult`；无法识别可绘制内容时返回 None。

    Examples:
        >>> r = auto_plot("画出 f(x)=x^2-1 的图像")
        >>> r is not None
        True
        >>> r.close()
    """
    text = text or ""

    # 1) 椭圆。
    me = _ELLIPSE_RE.search(text)
    if me:
        a2, b2 = float(me.group(1)), float(me.group(2))
        return plot_ellipse(a2**0.5, b2**0.5, title="椭圆配图")

    # 2) 圆（原点）。
    mc = _CIRCLE_RE.search(text)
    if mc:
        r2 = float(mc.group(1))
        if r2 > 0:
            return plot_circle((0, 0), r2**0.5, title="圆配图")

    # 3) 函数。
    expr = extract_function_expr(text)
    if expr:
        try:
            parse_expression(expr)  # 先验证可解析
            return plot_function(expr, title=f"y = {expr}")
        except ParseError:
            return None

    # 4) 整段文本本身就是一个表达式？（含中文的散文不尝试，避免误把文字当符号）
    if text.strip() and not _CJK_RE.search(text):
        try:
            parse_expression(text)
            return plot_function(text)
        except ParseError:
            return None
    return None


def can_auto_plot(text: str) -> bool:
    """快速判断文本是否包含可自动配图的内容。"""
    if _ELLIPSE_RE.search(text or "") or _CIRCLE_RE.search(text or ""):
        return True
    expr = extract_function_expr(text or "")
    if expr is None:
        return False
    try:
        parse_expression(expr)
        return True
    except ParseError:
        return False
