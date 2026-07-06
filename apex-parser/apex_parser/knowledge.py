"""考点深度提取（AI + 本地兜底）。"""

from __future__ import annotations

from typing import Any

from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import KnowledgeDict
from .prompts import knowledge_extract_prompt

_logger = get_logger("apex.parser")

# 关键词 -> 知识点名（本地兜底用）。
_KEYWORD_KNOWLEDGE: dict[str, str] = {
    "导数": "导数运算", "求导": "导数运算", "单调": "导数与单调性", "极值": "求极值与最值",
    "最值": "求极值与最值", "积分": "定积分", "极限": "极限",
    "等差": "等差数列", "等比": "等比数列", "通项": "数列通项", "求和": "数列求和方法",
    "sin": "三角函数图象与性质", "cos": "三角函数图象与性质", "tan": "三角恒等变换",
    "正弦定理": "解三角形", "余弦定理": "解三角形",
    "椭圆": "椭圆的标准方程", "双曲线": "圆锥曲线", "抛物线": "抛物线与直线",
    "不等式": "基本不等式", "向量": "数量积运算", "概率": "古典概型",
    "数学归纳": "数学归纳法", "构造": "构造法",
}


def extract_knowledge_points(
    question_text: str,
    solution_text: str = "",
    *,
    client: DeepSeekClient | None = None,
) -> list[KnowledgeDict]:
    """提取题目涉及的知识点（核心/次要/工具性/陷阱）。

    Args:
        question_text: 题干。
        solution_text: 解答（可选，辅助提取）。
        client: DeepSeek 客户端；为 None 时走本地关键词提取。

    Returns:
        知识点列表。

    Examples:
        >>> kps = extract_knowledge_points("求 f(x)=x^2 的导数并讨论单调性")
        >>> any(k.name == "导数运算" for k in kps)
        True
    """
    if client is None:
        return _local_extract(question_text, solution_text)

    try:
        data = client.chat_structured(
            _user_msg(knowledge_extract_prompt(question_text, solution_text)),
            call_type="error_analysis",
            validator=lambda o: isinstance(o, list),
        )
        return [
            KnowledgeDict(
                name=str(k.get("name", "")),
                importance=float(k.get("importance", 0.5)),
                role=str(k.get("role", "核心考点")),
            )
            for k in data
            if isinstance(k, dict) and k.get("name")
        ]
    except DeepSeekError as exc:
        _logger.warning("AI 考点提取失败，回退本地：%s", exc)
        return _local_extract(question_text, solution_text)


def _local_extract(question_text: str, solution_text: str) -> list[KnowledgeDict]:
    combined = f"{question_text} {solution_text}"
    seen: dict[str, KnowledgeDict] = {}
    for keyword, kp_name in _KEYWORD_KNOWLEDGE.items():
        if keyword in combined and kp_name not in seen:
            seen[kp_name] = KnowledgeDict(name=kp_name, importance=0.5, role="核心考点")
    return list(seen.values())


def _user_msg(prompt: str) -> list:
    from apex_deepseek import ChatMessage, Role

    return [ChatMessage(Role.USER, prompt)]
