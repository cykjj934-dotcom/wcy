"""绘图工具函数测试。"""

from __future__ import annotations

import math

import numpy as np
import sympy as sp

from apex_graphics.models import KeyPointType
from apex_graphics.utils import (
    _eval,
    _safe_point,
    auto_range,
    find_key_points,
    main_symbol,
    sample,
    to_expr,
)


def test_to_expr_passthrough() -> None:
    e = sp.Symbol("x") ** 2
    assert to_expr(e) is e


def test_main_symbol_constant() -> None:
    assert main_symbol(sp.Integer(3)).name == "x"


def test_main_symbol_non_x() -> None:
    assert main_symbol(sp.Symbol("t") ** 2).name == "t"


def test_main_symbol_prefers_x() -> None:
    expr = sp.Symbol("x") + sp.Symbol("a")
    assert main_symbol(expr).name == "x"


def test_sample_constant_function() -> None:
    x = sp.Symbol("x")
    xs, ys, _ = sample(sp.Integer(5), x, -2, 2, 10)
    assert len(ys) == 10
    assert np.allclose(ys, 5.0)


def test_sample_with_singularity() -> None:
    x = sp.Symbol("x")
    xs, ys, _ = sample(1 / x, x, -2, 2, 51)  # x=0 处无定义 -> NaN
    assert np.isnan(ys).any()


def test_find_key_points_no_zeros() -> None:
    x = sp.Symbol("x")
    pts = find_key_points(x**2 + 1, x, -3, 3)  # 无实零点
    kinds = {p.kind for p in pts}
    assert KeyPointType.Y_INTERCEPT in kinds
    assert KeyPointType.EXTREMUM_MIN in kinds
    assert KeyPointType.ZERO not in kinds


def test_find_key_points_zeros() -> None:
    x = sp.Symbol("x")
    pts = find_key_points(x**2 - 4, x, -5, 5)
    zeros = sorted(p.x for p in pts if p.kind is KeyPointType.ZERO)
    assert zeros == [-2.0, 2.0]


def test_safe_point_complex_returns_nan() -> None:
    func = sp.lambdify(sp.Symbol("x"), sp.sqrt(sp.Symbol("x")), modules=["numpy"])
    assert math.isnan(_safe_point(func, -1))  # sqrt(-1) 复数 -> nan


def test_safe_point_raises_returns_nan() -> None:
    def boom(_x):
        raise ValueError("nope")

    assert math.isnan(_safe_point(boom, 1.0))


def test_eval_undefined_returns_none() -> None:
    x = sp.Symbol("x")
    assert _eval(sp.log(x), x, -1) is None  # log(负) 无定义
    assert _eval(x**2, x, 3) == 9


def test_auto_range_no_points() -> None:
    assert auto_range([]) == (-10, 10)


def test_auto_range_single_point() -> None:
    from apex_graphics.models import KeyPoint

    lo, hi = auto_range([KeyPoint(2.0, 0.0, KeyPointType.ZERO)])
    assert lo < 2 < hi
