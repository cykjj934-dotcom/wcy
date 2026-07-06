"""统一设置 matplotlib 为非交互 Agg 后端（无显示、本地可用、可测试）。

所有子模块都从这里导入 ``plt``，确保后端在导入任何 pyplot 之前被设定。
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # 必须在导入 pyplot 之前设置

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

# 候选中文字体（跨平台）。
_CJK_FONT_CANDIDATES = [
    "PingFang SC", "Heiti SC", "STHeiti", "Songti SC", "Arial Unicode MS",  # macOS
    "Microsoft YaHei", "SimHei", "SimSun",  # Windows
    "Noto Sans CJK SC", "Noto Sans CJK", "WenQuanYi Zen Hei", "Source Han Sans SC",  # Linux
]


def _select_cjk_font() -> str | None:
    """返回系统中第一个可用的中文字体名（找不到返回 None）。"""
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in _CJK_FONT_CANDIDATES:
        if name in available:
            return name
    return None


# 配置中文字体：系统有则使用（中文标注正常显示），无则保持默认（仅可能显示方块）。
_cjk = _select_cjk_font()
if _cjk:
    plt.rcParams["font.sans-serif"] = [_cjk, *plt.rcParams.get("font.sans-serif", [])]
plt.rcParams["axes.unicode_minus"] = False  # 负号正常显示

__all__ = ["plt", "matplotlib"]
