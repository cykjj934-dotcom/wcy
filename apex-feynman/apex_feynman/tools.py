"""讲解辅助工具。

提供费曼讲解时的辅助能力：提纲模式、公式插入/提取、语音转文字接口。语音识别本身需
外部 ASR 引擎，本模块只定义可注入的 :class:`Transcriber` 协议（不内置 ASR），保证诚实
可测、零隐藏依赖。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .exceptions import FeynmanError

_FORMULA = re.compile(r"\$(.+?)\$")


def build_outline(points: list[str]) -> str:
    """把要点列表渲染为编号提纲（提纲模式）。

    Args:
        points: 要点列表。

    Returns:
        编号提纲字符串。

    Examples:
        >>> build_outline(["先讲条件", "再讲方法"])
        '1. 先讲条件\\n2. 再讲方法'
    """
    items = [p.strip() for p in points if p.strip()]
    return "\n".join(f"{i}. {p}" for i, p in enumerate(items, 1))


def parse_outline(text: str) -> list[str]:
    """从提纲文本解析出要点列表（支持 ``1.`` / ``-`` / ``①`` 等前缀）。"""
    points: list[str] = []
    for line in (text or "").splitlines():
        cleaned = re.sub(r"^\s*(?:\d+[.、)]|[-*]|[①-⑩])\s*", "", line).strip()
        if cleaned:
            points.append(cleaned)
    return points


def wrap_latex(latex: str) -> str:
    """把 LaTeX 片段包裹为行内公式 ``$...$``（已包裹则原样返回）。"""
    latex = (latex or "").strip()
    if not latex:
        return ""
    if latex.startswith("$") and latex.endswith("$"):
        return latex
    return f"${latex}$"


def insert_formula(text: str, latex: str, *, placeholder: str = "[公式]") -> str:
    """把公式插入讲解文本：替换首个占位符，无占位符则追加到末尾。

    Args:
        text: 讲解文本。
        latex: LaTeX 公式。
        placeholder: 占位符标记。

    Returns:
        插入公式后的文本。
    """
    formula = wrap_latex(latex)
    if not formula:
        return text
    if placeholder in text:
        return text.replace(placeholder, formula, 1)
    return f"{text} {formula}".strip()


def extract_formulas(text: str) -> list[str]:
    """提取讲解中的行内公式（``$...$`` 内的 LaTeX）。"""
    return [m.group(1).strip() for m in _FORMULA.finditer(text or "")]


@runtime_checkable
class Transcriber(Protocol):
    """语音转文字协议（由外部 ASR 引擎实现）。"""

    def transcribe(self, audio: bytes) -> str:  # pragma: no cover - 协议
        ...


def voice_to_text(audio: bytes, transcriber: Transcriber | None) -> str:
    """把语音转为文字（需注入 :class:`Transcriber`）。

    Args:
        audio: 音频字节。
        transcriber: ASR 实现；为 None 时抛出友好错误。

    Returns:
        识别出的文本。

    Raises:
        FeynmanError: 未提供 transcriber。
    """
    if transcriber is None:
        raise FeynmanError(
            "未配置语音识别引擎（Transcriber）。"
            "修复建议：注入实现了 transcribe(audio)->str 的 ASR，或改用文字/提纲输入。"
        )
    return transcriber.transcribe(audio)


@dataclass(slots=True)
class ExplanationDraft:
    """讲解草稿：提纲 + 正文 + 公式，辅助分步组织讲解。"""

    outline: list[str] = field(default_factory=list)
    body: str = ""
    formulas: list[str] = field(default_factory=list)

    def compose(self) -> str:
        """把草稿合成为完整讲解文本。"""
        parts: list[str] = []
        if self.outline:
            parts.append(build_outline(self.outline))
        if self.body.strip():
            parts.append(self.body.strip())
        if self.formulas:
            parts.append("涉及公式：" + "，".join(wrap_latex(f) for f in self.formulas))
        return "\n\n".join(parts).strip()
