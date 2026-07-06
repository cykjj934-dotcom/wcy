"""解题方法论提炼（复盘视角）。

从本期实际用到的解题方法中，提炼出几条「通用解题方法/原则」，沉淀为可复用的方法论。
复用 apex-methodology 识别方法，再映射为原则性表述。
"""

from __future__ import annotations

from apex_db import Database
from apex_deepseek import ChatMessage, DeepSeekClient, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger
from apex_methodology import methods_for_question

from .models import Period
from .statistics import period_attempts

_logger = get_logger("apex.review_engine")

# 始终给出的通用原则。
_GENERIC_PRINCIPLES = [
    "定义域优先原则：做任何函数题先写定义域",
    "结果检验三步法：代回去、看范围、想特例",
]

# 方法 → 原则性表述。
_METHOD_PRINCIPLE: dict[str, str] = {
    "分类讨论": "含参问题分类法：先看最高次项系数是否为 0，再按对称轴/判别式分类",
    "数形结合": "数形结合原则：复杂问题先画图，从直观找突破口",
    "换元法": "换元化简原则：结构复杂时先换元降阶",
    "分离参数": "分离参数原则：恒成立/有解问题分离参数后求最值",
    "配方法": "配方求最值原则：二次结构优先配方",
    "数学归纳法": "归纳证明原则：与正整数 n 有关的命题先猜后证",
    "构造法": "构造法原则：直接求解困难时构造辅助对象",
    "向量法": "向量法原则：几何关系可坐标化/向量化处理",
    "待定系数法": "待定系数原则：形式已知时设系数再求解",
    "放缩法": "放缩原则：不等式证明适当放缩，注意放缩的度",
}


def extract_period_methodology(
    db: Database, period: Period, *, client: DeepSeekClient | None = None, top: int = 3
) -> list[str]:
    """提炼本期的通用解题方法论。

    Args:
        db: 数据库。
        period: 复盘周期。
        client: 可选 DeepSeek 客户端（生成更具体的方法论）。
        top: 取使用最多的前几种方法对应的原则。

    Returns:
        方法论表述列表（含通用原则 + 本期高频方法对应原则）。
    """
    attempts = period_attempts(db, period)
    method_counts: dict[str, int] = {}
    for qid in {a.question_id for a in attempts}:
        for method in methods_for_question(db, qid):
            method_counts[method] = method_counts.get(method, 0) + 1

    top_methods = [m for m, _ in sorted(method_counts.items(), key=lambda kv: kv[1], reverse=True)]
    principles: list[str] = list(_GENERIC_PRINCIPLES)
    for method in top_methods[:top]:
        principle = _METHOD_PRINCIPLE.get(method)
        if principle and principle not in principles:
            principles.append(principle)

    if client is not None and top_methods:
        try:
            principles = _ai_principles(client, top_methods[:top], principles)
        except DeepSeekError as exc:
            _logger.warning("AI 方法论提炼失败，保留本地原则：%s", exc)
    return principles


_AI_PROMPT = """你是数学学习教练。学生本周高频使用了这些解题方法：{methods}。
请提炼 3-5 条「通用解题方法/原则」，每条一句话，具体可执行。
只输出 JSON 字符串数组：["原则1", "原则2", ...]"""


def _ai_principles(
    client: DeepSeekClient, methods: list[str], fallback: list[str]
) -> list[str]:
    data = client.chat_structured(
        [ChatMessage(Role.USER, _AI_PROMPT.format(methods="、".join(methods)))],
        call_type="deep_summary",
        validator=lambda obj: isinstance(obj, list),
    )
    principles = [str(s).strip() for s in data if str(s).strip()]
    return principles or fallback
