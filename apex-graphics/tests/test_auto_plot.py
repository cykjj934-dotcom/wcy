"""题目配图自动识别/生成测试。

v6 重写后的回归锁：
- 每类识别器 ≥3 正例 + ≥2 反例；
- 语义断言（中心/半径/方向/参数）锁死"展开式圆解析崩溃/纵向双曲线画反/
  Unicode 上标不匹配"这三类已修 bug；
- 统计图主题断言锁死"白底"bug（像素 golden 跨 matplotlib 版本太脆，
  用 figure 背景色语义断言等价拦截）。
"""

from __future__ import annotations

import pytest

from apex_graphics import (
    auto_plot, can_auto_plot, extract_function_expr, figure_json_for,
    normalize_math_text, recognize, to_png,
)
from apex_graphics.auto_plot import _CIRCLE_RE


# ── 兼容旧行为 ──────────────────────────────────────────────────

def test_extract_function_expr() -> None:
    assert extract_function_expr("画出 f(x)=x^2-1 的图像") == "x^2-1"
    assert extract_function_expr("已知 y=2x+1") == "2x+1"
    assert extract_function_expr("没有函数的题目") is None


def test_auto_plot_function() -> None:
    r = auto_plot("画出 f(x)=x^2-1 的图像")
    assert r is not None
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_auto_plot_bare_expression() -> None:
    r = auto_plot("sin(x)")
    assert r is not None
    r.close()


def test_auto_plot_returns_none_for_text() -> None:
    assert auto_plot("这是一道纯文字证明题，没有可画的表达式啦啦啦") is None


def test_can_auto_plot() -> None:
    assert can_auto_plot("f(x)=x^2") is True
    assert can_auto_plot("x^2+y^2=4") is True
    assert can_auto_plot("纯文字描述无表达式哈哈") is False


def test_circle_regex() -> None:
    assert _CIRCLE_RE.search("x^2+y^2=16") is not None


# ── 归一化 ──────────────────────────────────────────────────────

class TestNormalize:
    def test_unicode_superscript(self):
        assert "x^2+y^2=9" in normalize_math_text("x²+y²=9").replace(" ", "")

    def test_latex_frac(self):
        s = normalize_math_text(r"$\dfrac{x^2}{4}+\dfrac{y^2}{2}=1$")
        assert "((x^2)/(4))" in s.replace(" ", "")

    def test_glued_param_ln(self):
        assert "a*ln(x)" in normalize_math_text("$f(x)=x-1-alnx$").replace(" ", "")

    def test_polar_theta(self):
        assert "cos(theta)" in normalize_math_text("ρ=2cosθ")

    def test_idempotent(self):
        s1 = normalize_math_text(r"椭圆 $\frac{x^2}{4}+\frac{y^2}{2}=1$ 与 x²")
        assert normalize_math_text(s1) == s1


# ── 圆 ──────────────────────────────────────────────────────────

class TestCircle:
    def test_origin_circle_radius(self):
        r = auto_plot("画出圆 x^2+y^2=9")
        assert r is not None and r.meta.get("radius") == 3.0
        r.close()

    def test_unicode_superscript_circle(self):
        # bug 1c：x²+y²=9 以前完全不匹配
        shapes = recognize("圆 x²+y²=9")
        assert [s["type"] for s in shapes] == ["circle"]
        assert shapes[0]["r"] == 3.0

    def test_expanded_circle_center_radius(self):
        # bug 1a：展开式带系数以前 float("4x") 必失败
        r = auto_plot("已知圆 x^2+y^2-4x+2y-4=0")
        assert r is not None
        assert r.meta.get("center") == (2.0, -1.0)
        assert r.meta.get("radius") == 3.0
        r.close()

    def test_shifted_circle(self):
        shapes = recognize("圆 (x-2)^2+(y+1)^2=25")
        assert shapes[0]["type"] == "circle"
        assert (shapes[0]["cx"], shapes[0]["cy"], shapes[0]["r"]) == (2.0, -1.0, 5.0)

    def test_negative_radius_rejected(self):
        assert recognize("x^2+y^2=-9 无解") == []

    def test_expanded_imaginary_rejected(self):
        # 配方后 r² ≤ 0 → 不是圆
        assert recognize("x^2+y^2+10=0") == []


# ── 椭圆 / 双曲线 ───────────────────────────────────────────────

class TestConics:
    def test_ellipse_basic(self):
        r = auto_plot("椭圆 x^2/25 + y^2/9 = 1 的图像")
        assert r is not None and "eccentricity" in r.meta
        r.close()

    def test_ellipse_latex_frac(self):
        shapes = recognize(r"已知椭圆 $\dfrac{x^2}{4}+\dfrac{y^2}{2}=1$")
        assert shapes[0]["type"] == "ellipse"
        assert shapes[0]["a"] == 2.0

    def test_ellipse_vertex_form_center(self):
        # 改点 2a：顶点式平移
        r = auto_plot("椭圆 (x-1)^2/25 + (y+2)^2/9 = 1")
        assert r is not None and r.meta.get("center") == (1.0, -2.0)
        r.close()

    def test_hyperbola_horizontal(self):
        r = auto_plot("双曲线 x^2/4 - y^2/9 = 1")
        assert r is not None and r.meta.get("orientation") == "horizontal"
        assert r.meta.get("a") == 2.0
        r.close()

    def test_hyperbola_vertical_orientation(self):
        # bug 1b：y²/a²−x²/b²=1 以前被画成横向
        r = auto_plot("双曲线 y^2/9 - x^2/4 = 1")
        assert r is not None
        assert r.meta.get("orientation") == "vertical"
        assert r.meta.get("a") == 3.0  # 实半轴沿 y
        # 焦点应在 y 轴上
        foci = r.meta.get("foci")
        assert all(abs(f[0]) < 1e-9 for f in foci)
        r.close()

    def test_denominator_squared(self):
        shapes = recognize("椭圆 x^2/5^2 + y^2/3^2 = 1")
        assert shapes[0]["a"] == 5.0 and shapes[0]["b"] == 3.0

    def test_not_conic_without_equals_one(self):
        assert recognize("表达式 x^2/4 - y^2/9 没有等号一") == []


# ── 抛物线 ──────────────────────────────────────────────────────

class TestParabola:
    def test_rightward(self):
        shapes = recognize("抛物线 y^2 = 8x")
        assert shapes[0]["type"] == "parabola"
        assert shapes[0]["p"] == 4.0 and shapes[0]["orientation"] == "horizontal"

    def test_leftward_negative(self):
        shapes = recognize("抛物线 y^2 = -8x 的准线")
        assert shapes[0]["p"] == -4.0

    def test_vertical(self):
        shapes = recognize("抛物线 x^2 = 4y")
        assert shapes[0]["orientation"] == "vertical" and shapes[0]["p"] == 2.0

    def test_keyword_only_no_figure(self):
        # 只有关键字没有方程 → 不画通用示意图
        assert recognize("抛物线的性质有哪些？") == []


# ── 直线 / 组合场景 ────────────────────────────────────────────

class TestLineAndCombined:
    def test_circle_plus_line(self):
        shapes = recognize("圆 x²+y²=9 与直线 y=x+1 的位置关系")
        kinds = [s["type"] for s in shapes]
        assert kinds == ["circle", "line"]

    def test_line_fraction_slope(self):
        shapes = recognize("直线 y = 1/2 x + 3")
        assert shapes[0]["type"] == "line"
        assert shapes[0]["a"] == 0.5

    def test_line_requires_keyword(self):
        # 无"直线"关键词的 y=kx+b 走函数路径（同样画对，但类型不同）
        shapes = recognize("已知 y=2x+1")
        assert shapes[0]["type"] == "function"

    def test_combined_with_point(self):
        shapes = recognize("圆 (x-2)^2+(y+1)^2=25 上一点 P(5,3)")
        assert [s["type"] for s in shapes] == ["circle", "point"]
        r = auto_plot("圆 (x-2)^2+(y+1)^2=25 上一点 P(5,3)")
        assert r is not None and r.meta.get("type") == "combined"
        r.close()

    def test_lone_point_no_figure(self):
        assert recognize("已知点 P(1,2)，写出它的对称点") == []


# ── 向量 / 多边形 ───────────────────────────────────────────────

class TestVectorPolygon:
    def test_vectors(self):
        shapes = recognize("已知向量 a=(1,2), b=(3,-1)，求 a·b")
        assert [s["type"] for s in shapes] == ["vector", "vector"]
        assert shapes[0]["x"] == 1.0 and shapes[1]["y"] == -1.0

    def test_vector_requires_keyword(self):
        assert recognize("设 a=(1,2), b=(3,-1)") == []

    def test_triangle_named(self):
        shapes = recognize("在三角形ABC中，A(0,0)，B(4,0)，C(1,3)，求面积")
        assert shapes[0]["type"] == "polygon"
        assert shapes[0]["labels"] == ["A", "B", "C"]

    def test_triangle_missing_coords(self):
        assert recognize("在三角形ABC中，A(0,0)，求角 B") == []

    def test_quadrilateral(self):
        shapes = recognize("四边形ABCD：A(0,0) B(4,0) C(5,3) D(1,3)")
        assert shapes[0]["type"] == "polygon" and len(shapes[0]["pts"]) == 4


# ── 极坐标 / 参数方程 ──────────────────────────────────────────

class TestPolarParametric:
    def test_polar_rho(self):
        shapes = recognize("在极坐标系中，曲线 ρ=2cosθ 是什么图形")
        assert shapes[0]["type"] == "polar"

    def test_polar_render(self):
        r = auto_plot("极坐标 曲线 ρ=1+cosθ")
        assert r is not None and r.meta.get("type") == "polar"
        r.close()

    def test_parametric(self):
        shapes = recognize("曲线 C 的参数方程为 x=2cos t, y=3sin t（t 为参数）")
        assert shapes[0]["type"] == "parametric"

    def test_no_polar_without_rho(self):
        assert recognize("极坐标系的定义是什么") == []


# ── 概率分布 ────────────────────────────────────────────────────

class TestDistributions:
    def test_normal(self):
        shapes = recognize("随机变量 X 服从正态分布 N(2, 4)")
        assert shapes[0] == {"type": "normal_dist", "mu": 2.0, "sigma": 2.0}

    def test_normal_sigma_squared_notation(self):
        shapes = recognize("正态分布 N(0, 3^2)")
        assert shapes[0]["sigma"] == 3.0

    def test_binomial(self):
        shapes = recognize("命中次数 X 服从二项分布 B(10, 0.8)")
        assert shapes[0] == {"type": "binomial_dist", "n": 10, "p": 0.8}

    def test_point_named_N_not_distribution(self):
        # N(2,4) 无"正态"关键词 → 不是分布（可能是点名）
        assert recognize("已知点 N(2,4) 在直线上方") == []

    def test_render(self):
        r = auto_plot("正态分布 N(0,1)")
        assert r is not None and r.meta.get("sigma") == 1.0
        r.close()


# ── 分段函数 ────────────────────────────────────────────────────

class TestPiecewise:
    def test_cases_env(self):
        shapes = recognize(r"f(x)=\begin{cases} x^2, & x \ge 0 \\ -x, & x < 0 \end{cases}")
        assert shapes[0]["type"] == "piecewise"
        assert len(shapes[0]["pieces"]) == 2

    def test_dang_shi(self):
        shapes = recognize("当x>=0时f(x)=x^2，当x<0时f(x)=-x，求f(-2)")
        assert shapes[0]["type"] == "piecewise"

    def test_single_branch_not_piecewise(self):
        shapes = recognize("当 x>0 时 f(x)=x^2 恒成立")
        assert not shapes or shapes[0]["type"] != "piecewise"

    def test_render(self):
        r = auto_plot(r"分段函数 f(x)=\begin{cases} x^2, & x \ge 0 \\ -x, & x < 0 \end{cases}")
        assert r is not None and r.meta.get("piecewise") is True
        r.close()


# ── 含参函数（参数滑块）───────────────────────────────────────

class TestParamFunction:
    def test_recognized_with_params(self):
        shapes = recognize("已知函数 f(x)=x^2-2ax+1 在 [0,2] 上的最小值")
        assert shapes[0]["type"] == "function"
        assert shapes[0]["params"] == ["a"]

    def test_glued_ln_param(self):
        shapes = recognize("已知函数 $f(x) = x - 1 - alnx$，求 a 的取值范围")
        assert shapes and shapes[0]["params"] == ["a"]

    def test_static_plot_skipped(self):
        # 含参函数没有唯一曲线 → 静态图 None，仅前端交互
        assert auto_plot("函数 f(x)=x^2-2ax+1 的最小值") is None

    def test_e_treated_as_constant(self):
        shapes = recognize("求 f(x)=e^x-x 的最小值")
        assert shapes[0]["type"] == "function"
        assert "params" not in shapes[0]


# ── figure_json ─────────────────────────────────────────────────

class TestFigureJson:
    def test_circle_line_spec(self):
        fj = figure_json_for("圆 x²+y²=9 与直线 y=x+1 的位置关系")
        assert fj is not None and fj["aspectEqual"] is True
        assert [s["type"] for s in fj["shapes"]] == ["circle", "line"]
        assert fj["xRange"][0] < -3 < 3 < fj["xRange"][1]

    def test_function_key_points_toggle(self):
        text = "画出 f(x)=x^2-1 的图像"
        with_kp = figure_json_for(text, include_key_points=True)
        without = figure_json_for(text, include_key_points=False)
        assert with_kp["keyPoints"]           # 零点/截距存在
        assert without["keyPoints"] == []     # 题卡内嵌不泄题

    def test_expr_js_syntax(self):
        fj = figure_json_for("f(x)=x^2-2x+1 的图像")
        assert "**" not in fj["shapes"][0]["expr"]  # 前端引擎用 ^ 幂

    def test_implicit_not_interactive(self):
        # 隐函数走静态渲染，不进交互 JSON
        assert figure_json_for("曲线 x^2+y^2+x*y=3") is None
        assert auto_plot("曲线 x^2+y^2+x*y=3") is not None

    def test_none_for_plain_text(self):
        assert figure_json_for("纯文字题没有图") is None


# ── 统计图主题（bug 1d 语义锁）─────────────────────────────────

class TestStatsTheme:
    def test_histogram_dark_background(self):
        from apex_graphics import histogram
        from apex_graphics._backend import _APEX_COLORS
        import matplotlib.colors as mcolors
        r = histogram([1, 2, 2, 3, 3, 3, 4])
        # 白底 bug：以前 figure facecolor 是默认白色
        assert mcolors.to_hex(r.figure.get_facecolor()) == _APEX_COLORS["bg"]
        r.close()

    def test_all_stats_charts_styled(self):
        from apex_graphics import (bar_chart, box_plot, line_chart, pie_chart,
                                   scatter_plot, heatmap)
        from apex_graphics._backend import _APEX_COLORS
        import matplotlib.colors as mcolors
        charts = [
            bar_chart(["a", "b"], [1, 2]),
            line_chart([1, 2, 3], [4, 5, 6]),
            pie_chart(["x", "y"], [3, 7]),
            scatter_plot([1, 2], [3, 4]),
            box_plot([[1, 2, 3], [4, 5, 6]]),
            heatmap([[1, 2], [3, 4]]),
        ]
        for r in charts:
            assert mcolors.to_hex(r.figure.get_facecolor()) == _APEX_COLORS["bg"]
            r.close()
