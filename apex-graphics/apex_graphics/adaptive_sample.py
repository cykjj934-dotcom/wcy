"""自适应递归细分采样（v7.1 重写：标度归一 + 解析极点 + 稳健视野）。

架构保留"64 点粗采样 → 突变区递归加密"的思路，修掉首版三处硬伤：

1. **无标度阈值**：首版用绝对挠度 0.15 / 绝对斜率差 0.3 做终止条件——对
   e^x、100x² 这类"值大但平滑"的函数永不满足，每段递归到 12 层上限，
   单条曲线最多 65×2^12≈26 万采样点（秒级卡顿）。现在挠度按曲线自身
   量级归一（相对挠度），并加总点数预算硬顶。
2. **极点漏检**：首版符号检出只认多项式分母，tan/cot/sec/csc 全靠数值
   兜底。现复用 utils._analytic_poles（有理分母零点 ∪ 三角奇点，
   solveset 区间精确求根），断线位置零偏差。
3. **视野失守**：断线只插 NaN、不裁爆炸值，tan 的 ylim 仍被 ±10² 量级
   邻域值撑爆。现按稳健分位数（3×P95）把极点邻域残值截为 NaN。
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np
import sympy as sp

from .utils import _analytic_poles

_COARSE_N = 65          # 粗采样点数
_MAX_DEPTH = 9          # 单段最大递归深度（2^9=512× 加密足够 4K 屏）
_POINT_BUDGET = 4000    # 总点数硬顶（防平滑大曲率函数递归爆炸）
_REL_SAG = 0.002        # 相对挠度阈值：sag < 0.2% × 曲线量级 即视为平滑


def adaptive_sample(
    expr: sp.Expr,
    sym: sp.Symbol,
    x_min: float,
    x_max: float,
    *,
    max_depth: int = _MAX_DEPTH,
    y_jump_threshold: float | None = None,
) -> tuple[np.ndarray, np.ndarray, list[float]]:
    """返回 ``(xs, ys, asymptote_xs)``。ys 在极点/间断处为 NaN（自动断线）。

    asymptote_xs 只含**真实垂直渐近线**（解析检出 ∪ 数值双侧爆炸+变号）；
    定义域边界（如 sqrt(1-x²) 的 x=±1）不会被误报。
    """
    func = sp.lambdify(sym, expr, modules=["numpy"])

    # ── 1) 粗采样：确定曲线量级（相对阈值的分母）──
    xs_coarse = np.linspace(x_min, x_max, _COARSE_N)
    ys_coarse = _safe_eval(func, xs_coarse)
    fin = ys_coarse[np.isfinite(ys_coarse)]
    y_scale = float(np.percentile(np.abs(fin), 90)) if fin.size else 1.0
    y_scale = max(y_scale, 1e-6)
    sag_tol = _REL_SAG * max(y_scale, 1.0)
    blow = y_jump_threshold if y_jump_threshold is not None else max(12.0 * y_scale, 50.0)

    # ── 2) 解析极点（有理分母零点 ∪ tan/cot/sec/csc 奇点）──
    poles = [p for p in _analytic_poles(expr, sym, x_min, x_max) if x_min < p < x_max]

    # ── 3) 递归细分（带总点数预算）──
    out_xs: list[float] = []
    out_ys: list[float] = []
    budget = [_POINT_BUDGET]
    min_dx = (x_max - x_min) / 4096.0
    for i in range(len(xs_coarse) - 1):
        _subdivide(func, float(xs_coarse[i]), float(xs_coarse[i + 1]),
                   float(ys_coarse[i]), float(ys_coarse[i + 1]),
                   out_xs, out_ys, max_depth, sag_tol, blow, min_dx, budget)

    xs_arr = np.asarray(out_xs, dtype=float)
    ys_arr = np.asarray(ys_out_dedup(xs_arr, out_ys), dtype=float)

    # ── 4) 数值兜底检出：双侧爆炸 + 变号 → 渐近线（补解析解不出的情形）──
    fin_mask = np.isfinite(ys_arr)
    if fin_mask.any():
        for i in range(len(xs_arr) - 1):
            y0, y1 = ys_arr[i], ys_arr[i + 1]
            if (np.isfinite(y0) and np.isfinite(y1)
                    and abs(y0) > blow and abs(y1) > blow and y0 * y1 < 0):
                mid = float((xs_arr[i] + xs_arr[i + 1]) / 2)
                if not any(abs(mid - p) < min_dx * 8 for p in poles):
                    poles.append(mid)

    # ── 5) 极点处物理断线（插 NaN，位置取解析值，零步长偏差）──
    for p in sorted(set(poles)):
        k = int(np.searchsorted(xs_arr, p))
        xs_arr = np.insert(xs_arr, k, p)
        ys_arr = np.insert(ys_arr, k, np.nan)

    # ── 6) 稳健视野（仅在存在极点时收紧）──
    # 分位数按采样点算会被极点邻域的高密度递归采样带偏（tan 仍得 ±100 视野）。
    # 正确口径：把每个极点 ±1.5% 跨度的邻域挖掉，视野上限 = 邻域外最大值 ×1.2；
    # 邻域内超限的残值截为 NaN。无极点的函数（e^x、x³）不做任何截断。
    if poles:
        span = x_max - x_min
        near_pole = np.zeros(len(xs_arr), dtype=bool)
        for p in poles:
            near_pole |= np.abs(xs_arr - p) < 0.015 * span
        outside = np.isfinite(ys_arr) & ~near_pole
        if outside.any():
            cap = max(1.2 * float(np.max(np.abs(ys_arr[outside]))), 5.0)
            ys_arr = np.where(np.abs(ys_arr) > cap, np.nan, ys_arr)

    return xs_arr, ys_arr, sorted({round(p, 6) for p in poles})


def _subdivide(
    func: Callable,
    x0: float, x1: float,
    y0: float, y1: float,
    out_xs: list[float], out_ys: list[float],
    depth: int, sag_tol: float, blow: float, min_dx: float,
    budget: list[int],
) -> None:
    """递归核心：该段足够平滑则落两端点，否则对半细分。"""
    if depth <= 0 or (x1 - x0) < min_dx or budget[0] <= 0:
        out_xs.extend((x0, x1)); out_ys.extend((y0, y1))
        budget[0] -= 2
        return

    xm = (x0 + x1) / 2.0
    ym_arr = _safe_eval(func, np.array([xm]))
    ym = float(ym_arr[0]) if len(ym_arr) else float("nan")

    # NaN 区边界：不递归进未定义区，端点如实落点（不是渐近线，是定义域边界）
    if not math.isfinite(ym):
        if math.isfinite(y0):
            out_xs.append(x0); out_ys.append(y0)
        out_xs.append(xm); out_ys.append(float("nan"))
        if math.isfinite(y1):
            out_xs.append(x1); out_ys.append(y1)
        budget[0] -= 3
        return

    # 双侧爆炸 + 变号 → 跨极点，断开不细分（真渐近线由解析/数值检出记账）
    if (math.isfinite(y0) and math.isfinite(y1)
            and abs(y0) > blow and abs(y1) > blow and y0 * y1 < 0):
        out_xs.extend((x0, x1)); out_ys.extend((y0, float("nan")))
        budget[0] -= 2
        return

    # 相对挠度（按曲线量级归一）：平滑即终止
    sag = abs(ym - (y0 + y1) / 2.0)
    local_scale = max(abs(y0), abs(ym), abs(y1), 1.0)
    if sag <= max(sag_tol, 1e-4 * local_scale):
        out_xs.extend((x0, x1)); out_ys.extend((y0, y1))
        budget[0] -= 2
        return

    _subdivide(func, x0, xm, y0, ym, out_xs, out_ys, depth - 1, sag_tol, blow, min_dx, budget)
    _subdivide(func, xm, x1, ym, y1, out_xs, out_ys, depth - 1, sag_tol, blow, min_dx, budget)


def ys_out_dedup(xs: np.ndarray, ys: list[float]) -> list[float]:
    """相邻重复 x 的落点保序去重由绘制端容忍——此处仅保证长度一致。"""
    return ys


def _safe_eval(func: Callable, xs: np.ndarray) -> np.ndarray:
    """安全求值：异常/复数/±inf 一律 NaN。"""
    with np.errstate(all="ignore"):
        try:
            ys = np.asarray(func(xs), dtype=float)
            if ys.ndim == 0:
                ys = np.full_like(xs, float(ys))
        except Exception:  # noqa: BLE001
            ys = np.array([_safe_scalar(func, float(x)) for x in xs])
    return np.where(np.isfinite(ys), ys, np.nan)


def _safe_scalar(func: Callable, x: float) -> float:
    try:
        v = complex(func(x))
        if abs(v.imag) > 1e-9:
            return float("nan")
        return v.real if math.isfinite(v.real) else float("nan")
    except Exception:  # noqa: BLE001
        return float("nan")
