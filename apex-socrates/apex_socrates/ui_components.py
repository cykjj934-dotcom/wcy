"""Streamlit 交互组件（局部刷新防卡顿）。

提供两类内容：

- **纯函数**（无 streamlit 依赖，可单测）：打字机分片、对话历史 Markdown 渲染。
- **Streamlit 组件**（需安装 streamlit）：``st.fragment`` 局部刷新对话区、打字机效果、
  提示卡片。未安装 streamlit 时调用这些组件会抛 :class:`StreamlitNotAvailableError`。
"""

from __future__ import annotations

from collections.abc import Iterator

from .exceptions import StreamlitNotAvailableError
from .models import DialogSession, DialogTurn, Hint

try:  # pragma: no cover - 取决于运行环境是否安装 streamlit
    import streamlit as st  # type: ignore

    STREAMLIT_AVAILABLE = True
except ImportError:  # pragma: no cover
    st = None  # type: ignore
    STREAMLIT_AVAILABLE = False


def require_streamlit() -> None:
    """确保 streamlit 可用，否则抛出友好错误。"""
    if not STREAMLIT_AVAILABLE:  # pragma: no cover - 依安装环境
        raise StreamlitNotAvailableError(
            "未安装 streamlit，无法渲染交互界面。"
            "修复建议：pip install 'apex-socrates[ui]' 或 uv add streamlit。"
        )


# ---------------------------------------------------------------------------
# 纯函数（可单测）
# ---------------------------------------------------------------------------


def typewriter_chunks(text: str, *, size: int = 2) -> Iterator[str]:
    """把文本切成「逐步累积」的片段，供打字机效果逐帧显示。

    Args:
        text: 完整文本。
        size: 每帧新增字符数。

    Yields:
        从短到长、最终等于完整文本的累积字符串。

    Examples:
        >>> list(typewriter_chunks("abcd", size=2))
        ['ab', 'abcd']
    """
    if size < 1:
        size = 1
    for end in range(size, len(text) + size, size):
        yield text[: min(end, len(text))]


def format_turn_markdown(turn: DialogTurn) -> str:
    """把一轮对话渲染为 Markdown。"""
    lines = [f"**第 {turn.round_index} 轮** · {turn.state.value}"]
    if turn.user_input.strip():
        lines.append(f"> 🧑 {turn.user_input.strip()}")
    if turn.error_analysis is not None and not turn.error_analysis.is_correct:
        lines.append(f"> 🔍 错误类型：{turn.error_analysis.error_type.value}")
    if turn.hint is not None:
        lines.append(f"> 💡 {turn.hint.kind.value}：{turn.hint.content}")
    elif turn.ai_text:
        lines.append(f"> 🎓 {turn.ai_text}")
    return "\n".join(lines)


def format_session_markdown(session: DialogSession) -> str:
    """把整段会话渲染为 Markdown（题目 + 各轮对话 + 状态）。"""
    header = f"### {session.problem.content}\n\n状态：{session.state.value} · " + (
        f"已答错 {session.wrong_count} 次"
    )
    body = "\n\n".join(format_turn_markdown(t) for t in session.turns)
    return f"{header}\n\n{body}".strip()


# ---------------------------------------------------------------------------
# Streamlit 组件（需安装 streamlit）
# ---------------------------------------------------------------------------


def render_hint(hint: Hint) -> None:  # pragma: no cover - 需 streamlit 运行时
    """渲染一张提示卡片。"""
    require_streamlit()
    st.info(f"💡 **{hint.kind.value}（Level {hint.level}）**\n\n{hint.content}")


def typewriter(placeholder: object, text: str, *, size: int = 2, delay: float = 0.02) -> None:  # pragma: no cover
    """在给定占位符上以打字机效果显示文本。"""
    require_streamlit()
    import time

    for chunk in typewriter_chunks(text, size=size):
        placeholder.markdown(chunk)  # type: ignore[attr-defined]
        time.sleep(delay)


def render_dialog(session: DialogSession) -> None:  # pragma: no cover - 需 streamlit 运行时
    """以 ``st.fragment`` 局部刷新渲染对话区（不闪烁整页）。"""
    require_streamlit()

    @st.fragment  # type: ignore[misc]
    def _dialog_fragment() -> None:
        st.markdown(format_session_markdown(session))

    _dialog_fragment()
