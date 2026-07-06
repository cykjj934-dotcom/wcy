"""知识点提取（本地规则 + 可选 AI）。"""

from __future__ import annotations

from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import KnowledgePoint
from .prompts import knowledge_prompt
from .rules import KNOWLEDGE_KEYWORDS

_logger = get_logger("apex.classifier")


def extract_knowledge_local(text: str) -> list[KnowledgePoint]:
    """本地关键词提取知识点（第一个命中视为核心考点）。

    Args:
        text: 题目（+解答）文本。

    Returns:
        知识点列表。

    Examples:
        >>> kps = extract_knowledge_local("求导数并讨论单调性")
        >>> any(k.name == "导数运算" for k in kps)
        True
    """
    seen: dict[str, KnowledgePoint] = {}
    for keyword, kp_name in KNOWLEDGE_KEYWORDS.items():
        if keyword in text and kp_name not in seen:
            role = "核心考点" if not seen else "次要考点"
            importance = 0.8 if not seen else 0.5
            seen[kp_name] = KnowledgePoint(name=kp_name, importance=importance, role=role)
    return list(seen.values())


def extract_knowledge_points(
    text: str, client: DeepSeekClient | None = None
) -> list[KnowledgePoint]:
    """提取知识点：有 AI 用 AI，失败或无 AI 回退本地。

    Args:
        text: 题目文本。
        client: 可选 DeepSeek 客户端。

    Returns:
        知识点列表。
    """
    if client is None:
        return extract_knowledge_local(text)
    try:
        from apex_deepseek import ChatMessage, Role

        data = client.chat_structured(
            [ChatMessage(Role.USER, knowledge_prompt(text))],
            call_type="error_analysis",
            validator=lambda o: isinstance(o, list),
        )
        return [
            KnowledgePoint(
                name=str(k.get("name", "")),
                importance=float(k.get("importance", 0.5)),
                role=str(k.get("role", "核心考点")),
            )
            for k in data
            if isinstance(k, dict) and k.get("name")
        ]
    except DeepSeekError as exc:
        _logger.warning("AI 知识点提取失败，回退本地：%s", exc)
        return extract_knowledge_local(text)
