"""apex-math-formula — 数学公式渲染引擎。

提供 LaTeX / SymPy / MathML 三格式互转、公式校验与标准化，
是 Project Apex 公式渲染与判题系统的基础组件。

核心类：
    :class:`FormulaConverter` — 三格式互转门面。
    :func:`validate_latex` — LaTeX 语法校验。
    :func:`normalize_latex` — LaTeX 标准化（去空格、统一命令）。
"""

from __future__ import annotations

from .converter import FormulaConverter
from .exceptions import FormulaConvertError, FormulaParseError, FormulaValidationError
from .validator import validate_latex, normalize_latex

__all__ = [
    "FormulaConverter",
    "FormulaConvertError",
    "FormulaParseError",
    "FormulaValidationError",
    "normalize_latex",
    "validate_latex",
]
