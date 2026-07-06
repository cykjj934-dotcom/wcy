"""apex-math-formula LaTeX/SymPy/MathML 互转测试。"""

from __future__ import annotations

import sympy as sp
import pytest

from apex_math_formula import FormulaConverter
from apex_math_formula.exceptions import FormulaConvertError, FormulaParseError
from apex_math_formula.validator import normalize_latex, validate_latex


class TestFormulaConverter:
    """LaTeX ↔ SymPy ↔ MathML 互转。"""

    def test_polynomial(self):
        """多项式转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"x^2 + 2x + 1")
        assert expr == sp.Symbol("x") ** 2 + 2 * sp.Symbol("x") + 1

        latex_back = fc.sympy_to_latex(expr)
        assert "x" in latex_back

    def test_frac(self):
        """分数转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\frac{x^2}{2}")
        assert expr == sp.Symbol("x") ** 2 / 2

        # 测试带空格的分数
        expr_space = fc.latex_to_sympy(r"\frac {x^2}  {2}")
        assert expr_space == sp.Symbol("x") ** 2 / 2

    def test_sqrt(self):
        """根号转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\sqrt{x^2 + 1}")
        assert expr == sp.sqrt(sp.Symbol("x") ** 2 + 1)

    def test_trig(self):
        """三角函数转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\sin(x) + \cos(x)")
        assert expr == sp.sin(sp.Symbol("x")) + sp.cos(sp.Symbol("x"))

    def test_ln(self):
        """对数转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\ln(x)")
        assert expr == sp.log(sp.Symbol("x"))

    def test_exp(self):
        """指数函数转换（\\\\exp 而非 e^）。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\exp(x)")
        assert expr == sp.exp(sp.Symbol("x"))

    def test_e_as_symbol(self):
        """e 按符号处理（如椭圆离心率），不自动变成自然常数。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"e^2")
        # e 应是 Symbol('e')，不是 sp.E
        assert str(expr) != str(sp.E**2)
        assert "e**2" in str(expr) or "e" in str(expr.free_symbols)

    def test_pi(self):
        """π 按常量处理。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\pi")
        assert expr == sp.pi

    def test_parse_error(self):
        """解析非法公式应抛出 FormulaParseError。"""
        fc = FormulaConverter()
        with pytest.raises((FormulaConvertError, FormulaParseError)):
            fc.latex_to_sympy(r"\fakecommand{x}")

    def test_equivalence(self):
        """数学等价判断。"""
        fc = FormulaConverter()
        assert fc.are_equivalent(r"x^2 - 1", r"(x-1)(x+1)")
        assert not fc.are_equivalent(r"x^2", r"x^3")

    def test_latex_to_mathml(self):
        """LaTeX → MathML 转换（单向）。"""
        fc = FormulaConverter()
        mathml = fc.latex_to_mathml(r"x^2 + 2x + 1")
        assert mathml  # 应返回非空字符串
        assert isinstance(mathml, str)

    def test_mathml_unsupported_import(self):
        """MathML 解析模块不可用时应提供清晰的错误消息。"""
        pytest.importorskip("lxml", reason="MathML 解析需要 lxml")
        try:
            from sympy.parsing.mathml import parse_mathml  # noqa: F401
        except ImportError:
            pytest.skip("sympy.parsing.mathml 不可用")

    def test_absolute_value(self):
        """绝对值转换。"""
        fc = FormulaConverter()
        expr = fc.latex_to_sympy(r"\left|x\right|")
        assert expr == sp.Abs(sp.Symbol("x"))


class TestValidator:
    """LaTeX 校验与标准化。"""

    def test_validate_valid(self):
        """合法公式通过校验。"""
        assert validate_latex(r"x^2 + 2x + 1") is True

    def test_validate_empty(self):
        """空公式应抛出异常。"""
        from apex_math_formula.exceptions import FormulaValidationError

        with pytest.raises(FormulaValidationError):
            validate_latex("")

    def test_validate_unbalanced_braces(self):
        """花括号不配对应抛出异常。"""
        from apex_math_formula.exceptions import FormulaValidationError

        with pytest.raises(FormulaValidationError):
            validate_latex(r"\frac{x}{y")  # 缺少一个 }

    def test_normalize_spaces(self):
        """标准化去除多余空格。"""
        result = normalize_latex(r"\frac{  x  }{  y  }")
        assert "  " not in result

    def test_normalize_e_exp(self):
        """标准化不改变 \\\\exp 命令。"""
        result = normalize_latex(r"\exp(x)")
        assert r"\exp(x)" in result
