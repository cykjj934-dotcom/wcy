"""CJK 字体渲染回归测试。

三层检测，杜绝"测试绿但图片全是方框"的假阳性（旧版只查 PNG 魔数和文件大小，
乱码图一样能通过）：
  1. 字形级：选定字体的文件真的包含中文字形（FT2Font 字符表）
  2. 渲染级：真实画一张中文图，捕获 matplotlib 的缺字形告警，必须为零
  3. 阳性对照：强制用无中文字形的 DejaVu 渲染，必须能捕获到缺字告警——
     保证第 2 层的检测通道本身没有失效（matplotlib 改日志格式时这里会红）
"""

from __future__ import annotations

import io
import logging
import warnings

import pytest

from apex_graphics._backend import (
    CJK_FONT_NAME,
    _font_file_has_cjk,
    apex_style,
    check_cjk_font,
    plt,
    rcParams,
)
from matplotlib import font_manager


def _render_chinese(sans_serif: list[str] | None = None) -> tuple[list[str], list[str]]:
    """画一张含中文标题/轴标签的图，返回 (日志告警, warnings 告警) 中与缺字形相关的条目。"""
    logs: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            logs.append(record.getMessage())

    handler = _Capture(level=logging.WARNING)
    mpl_logger = logging.getLogger("matplotlib")
    old_level = mpl_logger.level
    mpl_logger.addHandler(handler)
    mpl_logger.setLevel(logging.WARNING)
    try:
        with warnings.catch_warnings(record=True) as wlist:
            warnings.simplefilter("always")
            old = dict(rcParams)
            try:
                if sans_serif is not None:
                    rcParams["font.family"] = "sans-serif"
                    rcParams["font.sans-serif"] = sans_serif
                with apex_style():
                    fig, ax = plt.subplots(figsize=(4, 3))
                ax.plot([0, 1], [0, 1])
                ax.set_title("三棱柱沿中点折叠（中文标题）")
                ax.set_xlabel("横轴：数量")
                fig.savefig(io.BytesIO(), format="png", dpi=100)
                plt.close(fig)
            finally:
                rcParams.update(old)
    finally:
        mpl_logger.removeHandler(handler)
        mpl_logger.setLevel(old_level)

    needle = "missing from font"
    return (
        [m for m in logs if needle in m.lower()],
        [str(w.message) for w in wlist if needle in str(w.message).lower()],
    )


def test_selected_font_really_has_cjk_glyphs():
    """启动时选定的 CJK 字体必须存在，且其文件经字形级验证含中文。"""
    assert CJK_FONT_NAME, (
        "未解析到任何 CJK 字体——本机图片中文将全部变方框。"
        "修复：安装 fonts-noto-cjk，或把 OFL 字体放入 apex_graphics/fonts/，"
        "或设 APEX_CJK_FONT。"
    )
    assert rcParams["font.sans-serif"][0] == CJK_FONT_NAME
    path = font_manager.findfont(CJK_FONT_NAME, fallback_to_default=False)
    assert _font_file_has_cjk(path), f"{CJK_FONT_NAME} 的文件 {path} 竟不含中文字形"
    assert check_cjk_font() == 0


def test_chinese_render_produces_no_missing_glyph_warning():
    """真实渲染一张中文图：不允许出现任何缺字形告警。"""
    logs, warns = _render_chinese()
    assert not logs and not warns, f"渲染中文出现缺字形告警：logs={logs} warns={warns}"


def test_missing_glyph_detection_channel_alive():
    """阳性对照：强制 DejaVu（无中文）渲染必须触发缺字告警，证明检测通道有效。"""
    logs, warns = _render_chinese(sans_serif=["DejaVu Sans"])
    assert logs or warns, (
        "用 DejaVu 渲染中文竟未捕获到缺字形告警——matplotlib 告警通道变了，"
        "test_chinese_render_produces_no_missing_glyph_warning 已失去保护力，需同步更新检测方式"
    )


def test_svg_output_bakes_text_as_paths():
    """SVG 配图必须把文字烤成路径（svg.fonttype=path 默认值），保证任何客户端显示一致。"""
    assert rcParams["svg.fonttype"] == "path"
    with apex_style():
        fig, ax = plt.subplots(figsize=(3, 2))
    ax.set_title("中文")
    buf = io.BytesIO()
    fig.savefig(buf, format="svg")
    plt.close(fig)
    svg = buf.getvalue().decode("utf-8")
    assert "<text" not in svg, "SVG 出现 <text> 元素——文字将依赖客户端字体，跨端不一致"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
