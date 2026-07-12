"""统一设置 matplotlib 为非交互 Agg 后端 + 专业深色主题样式。

所有子模块都从这里导入 ``plt``，确保后端在导入任何 pyplot 之前被设定。

提供 :func:`apply_apex_style` 统一的专业数学渲染风格。
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # 必须在导入 pyplot 之前设置

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, rcParams  # noqa: E402

# ── CJK 字体支持 ──────────────────────────────────────────────
_CJK_FONT_CANDIDATES = [
    "PingFang SC", "Heiti SC", "STHeiti", "Songti SC", "Arial Unicode MS",  # macOS
    "Microsoft YaHei", "SimHei", "SimSun",  # Windows
    "Noto Sans CJK SC", "Noto Sans CJK", "WenQuanYi Zen Hei", "Source Han Sans SC",  # Linux
]


def _select_cjk_font() -> str | None:
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in _CJK_FONT_CANDIDATES:
        if name in available:
            return name
    return None


_cjk = _select_cjk_font()

# 全局、永久地设置 CJK 字体（而非放进下面 apply_apex_style 的临时 rcParams 上下文里）。
# 原因：绘图函数普遍是 "with apex_style(): 创建 fig/ax" 之后，再在 with 块外部继续画
# 标题/标签/标注文字（见 geometry_plot.py/function_plot.py），而 matplotlib 的 Text
# 在创建时才捕获 rcParams 快照——一旦字体只在 with 块内临时设置，块一退出就被还原成
# 默认的 DejaVu Sans，块外创建的所有中文文字都会变成缺字方框。在此处全局设置一次，
# 就会被后续 apply_apex_style() 的 `old = dict(rcParams)` 快照收纳为"基线"的一部分，
# 不会再被临时主题切换覆盖掉。
if _cjk:
    rcParams["font.sans-serif"] = [_cjk] + [
        f for f in rcParams.get("font.sans-serif", []) if f != _cjk
    ]
rcParams["axes.unicode_minus"] = False

# ── APEX 专业深色主题 ──────────────────────────────────────────

# 品牌色板（Desmos/Brilliant inspired）
_APEX_COLORS = {
    "bg": "#0f1117",           # 图表背景（深黑）
    "axes_bg": "#151823",      # 坐标区背景
    "grid": "#2a2d3d",         # 网格线
    "grid_minor": "#1e2030",   # 次网格线
    "text": "#e4e4e7",         # 文本/标签
    "text_dim": "#8b8fa3",     # 次文本
    "axis": "#646a86",         # 坐标轴
    "zero_line": "#3d4155",    # 零线
    "curve_primary": "#3b8dd8",     # 主曲线蓝
    "curve_secondary": "#e74c3c",   # 次曲线红
    "curve_tertiary": "#2ecc71",    # 第三曲线绿
    "curve_quaternary": "#f39c12",  # 第四曲线橙
    "highlight": "#ff6b6b",         # 高亮/零点
    "max_point": "#2ecc71",         # 极大值绿
    "min_point": "#3b8dd8",         # 极小值蓝
    "intercept": "#f39c12",         # 截距橙
    "inflection": "#9b59b6",        # 拐点紫
    "surface": "#457B9D",           # 3D 曲面
    "wireframe": "#1D3557",         # 3D 线框
    "geometry": "#3b8dd8",          # 几何图形
    "geometry_fill": "#3b8dd8",     # 几何填充
    "label": "#ffd93d",            # 标注亮黄
}

# 专业多曲线色板
_CURVE_PALETTE = [
    "#3b8dd8", "#e74c3c", "#2ecc71", "#f39c12",
    "#9b59b6", "#1abc9c", "#e67e22", "#3498db",
]

# 连续色图映射
_CURVE_CMAPS = {
    "viridis": "viridis",
    "plasma": "plasma",
    "inferno": "inferno",
    "magma": "magma",
    "cividis": "cividis",
    "turbo": "plasma",  # fallback
}


def apply_apex_style(*, dark: bool = True, dpi: int = 150) -> dict:
    """应用 Apex 专业数学渲染风格，返回之前的 rcParams。

    供所有绘图函数内部调用，确保统一的专业外观。

    Args:
        dark: 深色主题（默认）。False 则用浅色学术主题。
        dpi: 默认 DPI（150 起保证高质量输出）。
    """
    old = dict(rcParams)

    if dark:
        rcParams.update({
            # 背景与画布
            "figure.facecolor": _APEX_COLORS["bg"],
            "figure.edgecolor": _APEX_COLORS["bg"],
            "axes.facecolor": _APEX_COLORS["axes_bg"],
            "axes.edgecolor": _APEX_COLORS["axis"],
            "axes.labelcolor": _APEX_COLORS["text"],
            "axes.titlecolor": _APEX_COLORS["text"],
            # 网格
            "axes.grid": True,
            "grid.color": _APEX_COLORS["grid"],
            "grid.alpha": 0.35,
            "grid.linestyle": "--",
            "grid.linewidth": 0.5,
            # 刻度
            "xtick.color": _APEX_COLORS["text_dim"],
            "ytick.color": _APEX_COLORS["text_dim"],
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "xtick.minor.size": 0,
            "ytick.minor.size": 0,
            # 文本
            "text.color": _APEX_COLORS["text"],
            "axes.titlesize": 15,
            "axes.titleweight": "bold",
            "axes.titlepad": 16,
            "axes.labelsize": 13,
            "axes.labelpad": 10,
            # 图例
            "legend.facecolor": _APEX_COLORS["axes_bg"],
            "legend.edgecolor": _APEX_COLORS["grid"],
            "legend.fontsize": 10,
            "legend.framealpha": 0.85,
            "legend.labelcolor": _APEX_COLORS["text"],
            # 线宽/抗锯齿
            "lines.linewidth": 2.0,
            "lines.antialiased": True,
            "patch.antialiased": True,
            # DPI
            "figure.dpi": dpi,
            "savefig.dpi": dpi,
            "savefig.facecolor": _APEX_COLORS["bg"],
            "savefig.edgecolor": "none",
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.1,
            # 3D
            "axes3d.grid": True,
        })
    else:
        rcParams.update({
            "figure.facecolor": "#ffffff",
            "axes.facecolor": "#fafafa",
            "axes.edgecolor": "#333333",
            "axes.labelcolor": "#222222",
            "axes.titlecolor": "#111111",
            "grid.color": "#dddddd",
            "grid.alpha": 0.6,
            "xtick.color": "#555555",
            "ytick.color": "#555555",
            "text.color": "#222222",
            "legend.facecolor": "#ffffff",
            "legend.edgecolor": "#cccccc",
            "legend.labelcolor": "#333333",
            "lines.antialiased": True,
            "patch.antialiased": True,
            "figure.dpi": dpi,
            "savefig.dpi": dpi,
        })

    return old


def get_apex_color(key: str) -> str:
    """获取 Apex 品牌色。"""
    return _APEX_COLORS.get(key, "#ffffff")


def get_curve_color(index: int) -> str:
    """获取第 index 条曲线的颜色。"""
    return _CURVE_PALETTE[index % len(_CURVE_PALETTE)]


def _make_style_context(dark: bool = True, dpi: int = 150):
    """上下文管理器：临时应用 Apex 风格，退出时恢复。"""
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        old = apply_apex_style(dark=dark, dpi=dpi)
        try:
            yield
        finally:
            rcParams.update(old)

    return _ctx()


apex_style = _make_style_context

__all__ = ["plt", "matplotlib", "apply_apex_style", "get_apex_color", "get_curve_color",
           "apex_style", "_APEX_COLORS", "_CURVE_PALETTE"]
