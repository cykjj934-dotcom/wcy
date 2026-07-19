"""统一设置 matplotlib 为非交互 Agg 后端 + 专业深色主题样式。

所有子模块都从这里导入 ``plt``，确保后端在导入任何 pyplot 之前被设定。

提供 :func:`apply_apex_style` 统一的专业数学渲染风格。

CJK 字体解析顺序（全部经过**字形级验证**——真的含有中文字形才算可用）：
  1. 环境变量 ``APEX_CJK_FONT``（字体文件路径或已安装字体族名）
  2. 随包字体目录 ``apex_graphics/fonts/``（放入任意 .ttf/.otf/.ttc 即自动注册，
     推荐 OFL 授权的 Noto Sans SC——白标交付镜像可安全分发）
  3. 系统已装候选（PingFang/YaHei/Noto CJK 等按平台优先级）
  4. 全字体库兜底扫描（任何名字含 CJK 特征且验证通过的字体）
找不到时**只告警不退出**：图形库无权终止宿主进程，字体安装交给部署层
（云端运行环境需预装 fonts-noto-cjk 字体包）。
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # 必须在导入 pyplot 之前设置

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, rcParams  # noqa: E402
from matplotlib.ft2font import FT2Font  # noqa: E402

_logger = logging.getLogger(__name__)  # 日志配置属于宿主应用，库内绝不 basicConfig

# ── CJK 字体支持 ──────────────────────────────────────────────
_CJK_FONT_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "WenQuanYi Zen Hei",  # Linux/服务器
    "PingFang SC", "Hiragino Sans GB", "Heiti SC", "STHeiti", "Songti SC", "Arial Unicode MS",  # macOS
    "Microsoft YaHei", "SimHei", "SimSun",  # Windows
]

# 判定"真能画中文"的探针字符（覆盖常用汉字区）
_CJK_PROBE = "中数图"

# 随包字体目录：把任意 CJK 字体文件丢进来即被注册（部署零配置的兜底通道）
_BUNDLED_FONT_DIR = Path(__file__).parent / "fonts"

#: 最终选定的 CJK 字体族名（None = 未找到，中文会变方框）。诊断/测试用。
CJK_FONT_NAME: str | None = None
#: 选定字体的来源：env / bundled / system / sweep / none
CJK_FONT_SOURCE: str = "none"


def _font_file_has_cjk(path: str | Path) -> bool:
    """字形级验证：字体文件真的包含中文字形才返回 True。

    这是与旧实现的本质区别——findfont 永远会兜底返回某个文件（哪怕是
    DejaVu），仅凭"找到文件"判断可用性必然误报；ttflist 里有名字也不代表
    文件仍然存在（macOS 按需字体资产会被系统回收）。
    """
    try:
        font = FT2Font(str(path))
        return all(font.get_char_index(ord(ch)) != 0 for ch in _CJK_PROBE)
    except Exception:  # 文件缺失/损坏/格式不支持
        return False


def _register_font_file(path: Path) -> str | None:
    """把字体文件注册进 matplotlib 并返回族名；无中文字形或注册失败返回 None。"""
    if not _font_file_has_cjk(path):
        return None
    try:
        font_manager.fontManager.addfont(str(path))
        return font_manager.FontProperties(fname=str(path)).get_name()
    except Exception as exc:  # noqa: BLE001
        _logger.debug("注册字体 %s 失败：%s", path, exc)
        return None


def _lookup_installed(name: str) -> str | None:
    """在 fontManager 已登记字体里精确找族名，并验证其文件真含中文字形。"""
    for entry in font_manager.fontManager.ttflist:
        if entry.name == name and _font_file_has_cjk(entry.fname):
            return name
    return None


def _resolve_cjk_font() -> tuple[str | None, str]:
    """按 env > 随包 > 系统候选 > 全库扫描 的顺序解析可用 CJK 字体。"""
    # 1) 环境变量：文件路径或族名
    env = os.environ.get("APEX_CJK_FONT", "").strip()
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            name = _register_font_file(p)
            if name:
                return name, "env"
        else:
            name = _lookup_installed(env)
            if name:
                return name, "env"
        _logger.warning("APEX_CJK_FONT=%r 无效（文件不存在或不含中文字形），继续自动探测", env)

    # 2) 随包字体目录
    if _BUNDLED_FONT_DIR.is_dir():
        for path in sorted(_BUNDLED_FONT_DIR.iterdir()):
            if path.suffix.lower() in (".ttf", ".otf", ".ttc"):
                name = _register_font_file(path)
                if name:
                    return name, "bundled"

    # 3) 系统已装候选
    for cand in _CJK_FONT_CANDIDATES:
        if _lookup_installed(cand):
            return cand, "system"

    # 4) 兜底：全字体库里扫任何疑似 CJK 的字体（排除 Last Resort 这类占位字体）
    suspects = ("CJK", "PingFang", "Hiragino", "Heiti", "YaHei", "SimHei", "SimSun",
                "Song", "Kai", "Ming", "WenQuanYi", "Sarasa", "Han Sans", "Unicode MS")
    for entry in font_manager.fontManager.ttflist:
        if "resort" in entry.name.lower():
            continue
        if any(s.lower() in entry.name.lower() for s in suspects) and _font_file_has_cjk(entry.fname):
            return entry.name, "sweep"

    return None, "none"


def check_cjk_font() -> int:
    """诊断入口：0 = 已有经字形验证的可用 CJK 字体；1 = 没有（中文将变方框）。

    只诊断、只打日志，**绝不退出进程**——供部署脚本/健康检查/测试调用。
    """
    if CJK_FONT_NAME:
        _logger.info("CJK 字体正常：%s（来源 %s）", CJK_FONT_NAME, CJK_FONT_SOURCE)
        return 0
    _logger.error(
        "未找到任何含中文字形的字体，图片中文将显示为方框。修复任选其一：\n"
        "  ① Debian/Ubuntu: apt-get install -y fonts-noto-cjk && rm -rf ~/.cache/matplotlib\n"
        "  ② 把 Noto Sans SC 等 OFL 字体文件放入 apex_graphics/fonts/\n"
        "  ③ 设环境变量 APEX_CJK_FONT=/path/to/font.otf"
    )
    return 1


# 全局、永久地设置 CJK 字体（而非放进下面 apply_apex_style 的临时 rcParams 上下文里）。
# 原因：绘图函数普遍是 "with apex_style(): 创建 fig/ax" 之后，再在 with 块外部继续画
# 标题/标签/标注文字（见 geometry_plot.py/function_plot.py），而 matplotlib 的 Text
# 在创建时才捕获 rcParams 快照——一旦字体只在 with 块内临时设置，块一退出就被还原成
# 默认的 DejaVu Sans，块外创建的所有中文文字都会变成缺字方框。在此处全局设置一次，
# 就会被后续 apply_apex_style() 的 `old = dict(rcParams)` 快照收纳为"基线"的一部分，
# 不会再被临时主题切换覆盖掉。
CJK_FONT_NAME, CJK_FONT_SOURCE = _resolve_cjk_font()
if CJK_FONT_NAME:
    rcParams["font.family"] = "sans-serif"
    rcParams["font.sans-serif"] = [CJK_FONT_NAME] + [
        f for f in rcParams.get("font.sans-serif", []) if f != CJK_FONT_NAME
    ]
else:
    check_cjk_font()  # 打出带修复指引的告警，但绝不 sys.exit——那会杀死整个 Web 服务
rcParams["axes.unicode_minus"] = False  # 负号用 ASCII 连字符，避免 U+2212 缺字形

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


def apply_apex_style(*, dark: bool = True, dpi: int = 200) -> dict:
    """应用 Apex 专业数学渲染风格，返回之前的 rcParams。

    供所有绘图函数内部调用，确保统一的专业外观。

    Args:
        dark: 深色主题（默认）。False 则用浅色学术主题。
        dpi: 默认 DPI（200 起保证高质量输出）。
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


def _make_style_context(dark: bool = True, dpi: int = 200):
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
           "apex_style", "_APEX_COLORS", "_CURVE_PALETTE",
           "CJK_FONT_NAME", "CJK_FONT_SOURCE", "check_cjk_font"]
