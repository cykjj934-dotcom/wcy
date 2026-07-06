"""渲染引擎：把 Figure 导出为 PNG/SVG 字节或保存到文件。"""

from __future__ import annotations

import io
from pathlib import Path

from ._backend import plt
from .exceptions import RenderError, UnsupportedFormatError
from .models import OutputFormat, PlotResult


def _figure_of(target: PlotResult | object) -> object:
    return target.figure if isinstance(target, PlotResult) else target


def to_png(target: PlotResult | object, *, dpi: int = 120) -> bytes:
    """渲染为 PNG 字节。

    Args:
        target: :class:`PlotResult` 或 matplotlib Figure。
        dpi: 分辨率。

    Returns:
        PNG 二进制数据。
    """
    fig = _figure_of(target)
    buf = io.BytesIO()
    try:
        fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    except Exception as exc:  # noqa: BLE001
        raise RenderError(f"PNG 渲染失败：{exc}") from exc
    return buf.getvalue()


def to_svg(target: PlotResult | object) -> str:
    """渲染为 SVG 文本。"""
    fig = _figure_of(target)
    buf = io.BytesIO()
    try:
        fig.savefig(buf, format="svg", bbox_inches="tight")
    except Exception as exc:  # noqa: BLE001
        raise RenderError(f"SVG 渲染失败：{exc}") from exc
    return buf.getvalue().decode("utf-8")


def save(
    target: PlotResult | object,
    path: Path | str,
    *,
    fmt: OutputFormat | str | None = None,
    dpi: int = 120,
) -> Path:
    """把图形保存到文件。

    Args:
        target: PlotResult 或 Figure。
        path: 目标路径（后缀决定格式，除非显式指定 fmt）。
        fmt: 输出格式，缺省按文件后缀推断。
        dpi: PNG 分辨率。

    Returns:
        实际写入路径。

    Raises:
        UnsupportedFormatError: 格式不支持。
    """
    path = Path(path)
    fmt_value = _resolve_format(path, fmt)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = to_png(target, dpi=dpi) if fmt_value == "png" else to_svg(target).encode("utf-8")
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
