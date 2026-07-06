"""apex-math 自定义异常类。"""

from __future__ import annotations


class MathError(Exception):
    """数学引擎异常基类。"""


class ParseError(MathError):
    """表达式解析失败（非法 LaTeX/语法）。"""


class EquivalenceError(MathError):
    """等价性校验过程出错。"""


class CalculationError(MathError):
    """代数/微积分运算失败。"""


class ProofCheckError(MathError):
    """证明逻辑核查失败（如 AI 后端不可用）。"""
