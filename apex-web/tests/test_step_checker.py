"""步骤等价校验回归测试。

历史教训：旧实现自带的正则 LaTeX 翻译有两处致命 bug（`\\left|` 交替空串、
`log(\\2,\\1)` 引用不存在的分组），因为零测试覆盖而长期未被发现——SymPy
校验从未生效，全部静默降级文本相似度。本文件锁住重写后的核心行为。
"""

from __future__ import annotations

from apex_web.core.step_checker import check_step_equivalence as chk


class TestExpressionSteps:
    def test_factoring_identity(self):
        r = chk("(x+1)(x-1)", "x^2-1")
        assert r["equivalent"] is True
        assert r["method"] in ("sympy_simplify", "numeric_sample")
        assert r["confidence"] >= 0.9

    def test_latex_frac_input(self):
        """LaTeX \\frac 输入必须能解析（旧实现在这里直接把输入搅成乱码）。"""
        r = chk(r"\frac{x^2-1}{x+1}", "x-1")
        assert r["equivalent"] is True
        assert r["method"] != "fallback_text"

    def test_wrong_step_detected(self):
        r = chk("x^2+1", "x^2+2")
        assert r["equivalent"] is False
        assert r["method"] != "fallback_text"

    def test_log_base_syntax_does_not_crash(self):
        """含 log 的输入不允许抛异常（旧实现的替换模板在 py3.12+ 抛 PatternError）。"""
        r = chk(r"\log(x^2)", r"\log(x^2)")
        assert isinstance(r["equivalent"], bool)


class TestEquationSteps:
    def test_equation_same_solution_set(self):
        r = chk("x^2-5x+6=0", "(x-2)(x-3)=0")
        assert r["equivalent"] is True

    def test_equation_scaled(self):
        r = chk("2x=4", "x=2")
        assert r["equivalent"] is True

    def test_equation_solution_changed(self):
        r = chk("x^2=4", "x=2")   # 丢了 x=-2
        assert r["equivalent"] is False


class TestInequalitySteps:
    def test_divide_by_positive_keeps_direction(self):
        r = chk("2x < 4", "x < 2")
        assert r["equivalent"] is True

    def test_divide_by_negative_flips_direction(self):
        r = chk("-2x < 4", "x > -2")
        assert r["equivalent"] is True

    def test_forgot_to_flip_is_wrong(self):
        r = chk("-2x < 4", "x < -2")
        assert r["equivalent"] is False


class TestDomainAwareness:
    def test_shrinking_domain_rejected(self):
        """log(x²) → 2log(x) 丢掉 x<0，解题会丢解——经典错误必须抓。"""
        r = chk(r"\log(x^2)", r"2\log(x)")
        assert r["equivalent"] is False

    def test_enlarging_domain_accepted(self):
        """2log(x) → log(x²) 与 e^{ln x} → x 是老师接受的常规化简。"""
        assert chk(r"2\log(x)", r"\log(x^2)")["equivalent"] is True
        assert chk("exp(log(x))", "x")["equivalent"] is True

    def test_cancel_removable_point_accepted(self):
        """约分只差孤立可去点（x=1），按高中口径视为等价。"""
        r = chk(r"\frac{x^2-1}{x-1}", "x+1")
        assert r["equivalent"] is True


class TestTextFallback:
    def test_chinese_sentences_use_text_path(self):
        r = chk("由已知条件得三角形全等", "由已知条件得三角形全等")
        assert r["method"] == "fallback_text"
        assert r["equivalent"] is True

    def test_different_sentences_not_equivalent(self):
        r = chk("因为 AB 平行于 CD", "所以四边形是菱形")
        assert r["equivalent"] is False
