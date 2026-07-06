"""题目配图自动生成测试。"""

from __future__ import annotations

from apex_graphics import auto_plot, can_auto_plot, extract_function_expr, to_png
from apex_graphics.auto_plot import _CIRCLE_RE


def test_extract_function_expr() -> None:
    assert extract_function_expr("画出 f(x)=x^2-1 的图像") == "x^2-1"
    assert extract_function_expr("已知 y=2x+1") == "2x+1"
    assert extract_function_expr("没有函数的题目") is None


def test_auto_plot_function() -> None:
    r = auto_plot("画出 f(x)=x^2-1 的图像")
    assert r is not None
    assert to_png(r)[:4] == b"\x89PNG"


def test_auto_plot_circle() -> None:
    r = auto_plot("画出圆 x^2+y^2=9")
    assert r is not None
    assert r.meta.get("radius") == 3.0


def test_auto_plot_ellipse() -> None:
    r = auto_plot("椭圆 x^2/25 + y^2/9 = 1 的图像")
    assert r is not None
    assert "eccentricity" in r.meta


def test_auto_plot_bare_expression() -> None:
    r = auto_plot("sin(x)")
    assert r is not None


def test_auto_plot_returns_none_for_text() -> None:
    assert auto_plot("这是一道纯文字证明题，没有可画的表达式啦啦啦") is None


def test_can_auto_plot() -> None:
    assert can_auto_plot("f(x)=x^2") is True
    assert can_auto_plot("x^2+y^2=4") is True
    assert can_auto_plot("纯文字描述无表达式哈哈") is False


def test_circle_regex() -> None:
    assert _CIRCLE_RE.search("x^2+y^2=16") is not None
