"""公式互转引擎门面。

提供 LaTeX / SymPy / MathML 三格式互转的统一入口。
"""

from __future__ import annotations

import sympy as sp

from .exceptions import FormulaConvertError
from .latex_parser import latex_to_sympy, sympy_to_latex


class FormulaConverter:
    """数学公式三格式互转器。

    使用方式::

        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"x^2 + 2x + 1")
        latex_back = fc.sympy_to_latex(expr)

    注意：
        - ``e`` 一律按符号处理（如椭圆离心率），不会被当成自然常数 2.718。
        - 自然指数请使用 ``\\exp(x)``。
    """

    @staticmethod
    def latex_to_sympy(latex: str) -> sp.Expr:
        """LaTeX → SymPy 表达式。

        Args:
            latex: LaTeX 数学表达式（可带 $...$ 包裹）。

        Returns:
            SymPy 表达式。

        Raises:
            FormulaConvertError: 转换失败。
        """
        try:
            return latex_to_sympy(latex)
        except Exception as exc:
            raise FormulaConvertError(
                f"LaTeX → SymPy 转换失败：{exc}"
            ) from exc

    @staticmethod
    def sympy_to_latex(expr: sp.Expr) -> str:
        """SymPy 表达式 → LaTeX。

        Args:
            expr: SymPy 表达式。

        Returns:
            LaTeX 字符串（不带 $ 包裹）。
        """
        try:
            return sympy_to_latex(expr)
        except Exception as exc:
            raise FormulaConvertError(
                f"SymPy → LaTeX 转换失败：{exc}"
            ) from exc

    @staticmethod
    def latex_to_mathml(latex: str) -> str:
        """LaTeX → MathML。

        先将 LaTeX 转为 SymPy，再调用 ``sympy.printing.mathml()`` 生成 MathML。

        Args:
            latex: LaTeX 数学表达式。

        Returns:
            MathML 字符串。

        Raises:
            FormulaConvertError: 转换失败。
        """
        try:
            expr = latex_to_sympy(latex)
            from sympy.printing.mathml import mathml

            return mathml(expr)
        except Exception as exc:
            raise FormulaConvertError(
                f"LaTeX → MathML 转换失败：{exc}"
            ) from exc

    @staticmethod
    def mathml_to_sympy(mathml_str: str) -> sp.Expr:
        """MathML → SymPy 表达式。

        使用 SymPy 内置的 MathML 解析器（需要 lxml 依赖）。

        Args:
            mathml_str: MathML 字符串。

        Returns:
            SymPy 表达式。

        Raises:
            FormulaConvertError: 转换失败或依赖缺失。
        """
        try:
            from sympy.parsing.mathml import parse_mathml

            return parse_mathml(mathml_str)
        except ImportError:
            raise FormulaConvertError(
                "MathML → SymPy 转换需要安装 lxml。\n修复建议：pip install lxml。"
            )
        except Exception as exc:
            raise FormulaConvertError(
                f"MathML → SymPy 转换失败：{exc}"
            ) from exc

    @staticmethod
    def are_equivalent(formula_a: str, formula_b: str) -> bool:
        """判断两个 LaTeX 公式是否数学等价。

        通过 SymPy 化简后的差值是否为 0 来判断。

        Args:
            formula_a: 第一个 LaTeX 公式。
            formula_b: 第二个 LaTeX 公式。

        Returns:
            是否数学等价。

        Examples:
            >>> FormulaConverter.are_equivalent(r"x^2 - 1", r"(x-1)(x+1)")
            True
        """
        try:
            expr_a = sp.simplify(latex_to_sympy(formula_a))
            expr_b = sp.simplify(latex_to_sympy(formula_b))
            diff = sp.simplify(expr_a - expr_b)
            return diff == 0
        except Exception:
            return False
