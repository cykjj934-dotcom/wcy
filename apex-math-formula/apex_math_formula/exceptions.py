"""apex-math-formula 自定义异常。"""

from __future__ import annotations


class FormulaError(Exception):
    """公式模块基础异常。"""


class FormulaParseError(FormulaError):
    """公式解析失败（LaTeX → SymPy 或 SymPy → LaTeX 过程出错）。"""


class FormulaConvertError(FormulaError):
    """公式格式转换失败。"""


class FormulaValidationError(FormulaError):
    """公式校验未通过（语法错误、不支持的格式等）。"""
