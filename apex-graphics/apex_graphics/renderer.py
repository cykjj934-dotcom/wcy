"""渲染引擎：把 Figure 导出为 PNG/SVG 字节或保存到文件。

特性：
- 高质量 PNG（200 DPI 起，抗锯齿）
- SVG 矢量输出
- 自动 tight layout
- 支持透明/不透明背景
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from ._backend import get_apex_color, plt
from .exceptions import RenderError, UnsupportedFormatError
from .models import OutputFormat, PlotResult


def _software_tag() -> str:
    """元数据软件标识（跟随包版本，不再硬编码产品名+版本号）。"""
    from . import __version__
    return f"Apex Graphics Engine {__version__}"


def _figure_of(target: PlotResult | object) -> object:
    return target.figure if isinstance(target, PlotResult) else target


def to_png(
    target: PlotResult | object,
    *,
    dpi: int = 200,
    transparent: bool = False,
    width: int | None = None,
    height: int | None = None,
) -> bytes:
    """渲染为高质量 PNG 字节。

    Args:
        target: :class:`PlotResult` 或 matplotlib Figure。
        dpi: 分辨率（默认 200，min 150）。
        transparent: 透明背景（默认使用主题背景色）。
        width: 输出宽度（像素），None 则按 Figure 尺寸。
        height: 输出高度（像素），None 则按 Figure 尺寸。

    Returns:
        PNG 二进制数据。
    """
    fig = _figure_of(target)
    dpi = max(150, dpi)

    if width and height:
        fig_width = width / dpi
        fig_height = height / dpi
        fig.set_size_inches(fig_width, fig_height, forward=True)

    buf = io.BytesIO()
    save_kwargs: dict[str, Any] = {
        "format": "png",
        "dpi": dpi,
        "bbox_inches": "tight",
        "pad_inches": 0.1,
        "metadata": {"Software": _software_tag()},
    }
    if transparent:
        save_kwargs["transparent"] = True

    try:
        fig.savefig(buf, **save_kwargs)
    except Exception as exc:
        raise RenderError(f"PNG 渲染失败：{exc}") from exc

    return buf.getvalue()


def to_svg(
    target: PlotResult | object,
    *,
    transparent: bool = True,
) -> str:
    """渲染为高质量 SVG 文本。

    Args:
        target: PlotResult 或 Figure。
        transparent: 透明背景（默认 True）。

    Returns:
        SVG 字符串。
    """
    fig = _figure_of(target)
    buf = io.BytesIO()
    save_kwargs: dict[str, Any] = {
        "format": "svg",
        "bbox_inches": "tight",
        "pad_inches": 0.1,
        "metadata": {"Creator": _software_tag()},
    }
    if transparent:
        save_kwargs["transparent"] = True

    try:
        fig.savefig(buf, **save_kwargs)
    except Exception as exc:
        raise RenderError(f"SVG 渲染失败：{exc}") from exc

    return buf.getvalue().decode("utf-8")


def save(
    target: PlotResult | object,
    path: Path | str,
    *,
    fmt: OutputFormat | str | None = None,
    dpi: int = 200,
    transparent: bool = False,
) -> Path:
    """把图形保存到文件。

    Args:
        target: PlotResult 或 Figure。
        path: 目标路径（后缀决定格式，除非显式指定 fmt）。
        fmt: 输出格式，缺省按文件后缀推断。
        dpi: PNG 分辨率。
        transparent: 透明背景。

    Returns:
        实际写入路径。

    Raises:
        UnsupportedFormatError: 格式不支持。
    """
    path = Path(path)
    fmt_value = _resolve_format(path, fmt)

    if fmt_value == "png":
        data = to_png(target, dpi=dpi, transparent=transparent)
    else:
        data = to_svg(target, transparent=transparent).encode("utf-8")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _resolve_format(path: Path, fmt: OutputFormat | str | None) -> str:
    if fmt is not None:
        value = fmt.value if isinstance(fmt, OutputFormat) else str(fmt).lower()
    else:
        value = path.suffix.lstrip(".").lower()
    if value not in ("png", "svg"):
        raise UnsupportedFormatError(
            f"不支持的输出格式：{value!r}。修复建议：使用 png 或 svg。"
        )
    return value


def close_all() -> None:
    """关闭所有打开的 Figure，释放内存。"""
    plt.close("all")
