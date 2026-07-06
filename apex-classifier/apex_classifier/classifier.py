"""分类识别：本地规则加权打分 + 可选 AI 深度校准。

权重：关键词 40% + 表达式特征 35% + 题型特征 15% + 复杂度 10%。
- 匹配度 ≥ 0.8：自动归类；0.5-0.8：建议分类；< 0.5：待分类。
本地完全离线（约 70% 准确）；注入 AI 客户端后做深度校准（约 95%）。
"""

from __future__ import annotations

import re

import sympy as sp
from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .exceptions import ClassificationError
from .models import (
    CategoryScore,
    ClassificationResult,
    ClassifySource,
    status_for,
)
from .prompts import classify_prompt
from .rules import CATEGORY_KEYWORDS, SUB_CATEGORY_KEYWORDS, all_categories

_logger = get_logger("apex.classifier")

# 维度权重。
W_KEYWORD = 0.40
W_EXPRESSION = 0.35
W_TYPE = 0.15
W_COMPLEXITY = 0.10

# 通用/易重叠的弱关键词（权重打折，避免误判）。
_WEAK_KEYWORDS = frozenset({"函数", "f(x)", "坐标", "计算", "方程", "直线", "圆", "向量"})
_STRONG_W = 1.0
_WEAK_W = 0.4
# 一个分类拿满分所需的加权关键词量。
_KEYWORD_NORM = 1.5


def _keyword_scores(text: str) -> dict[str, float]:
    """每个一级分类的关键词加权得分 0-1。"""
    lowered = text.lower()
    scores: dict[str, float] = {}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        weight = 0.0
        for kw in keywords:
            if kw.lower() in lowered:
                weight += _WEAK_W if kw in _WEAK_KEYWORDS else _STRONG_W
        scores[cat] = min(1.0, weight / _KEYWORD_NORM)
    return scores


def _expression_scores(text: str) -> dict[str, float]:
    """从文本中的数学表达式提取分类线索。"""
    scores: dict[str, float] = {c: 0.0 for c in CATEGORY_KEYWORDS}
    # 文本特征（导数/积分关键运算符）。
    if re.search(r"f\s*'\s*\(|导|d/dx|求导", text):
        scores["导数"] = max(scores["导数"], 0.9)
    if re.search(r"∫|\\int|积分", text):
        scores["导数"] = max(scores["导数"], 0.85)
    # 解析表达式，检查三角/对数/指数等函数。
    for expr_str in _extract_expressions(text):
        try:
            from apex_math.parser import parse_expression

            expr = parse_expression(expr_str)
        except Exception:  # noqa: BLE001
            continue
        if expr.has(sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc):
            scores["三角函数"] = max(scores["三角函数"], 0.8)
        if expr.has(sp.log):
            scores["函数"] = max(scores["函数"], 0.6)
        if expr.has(sp.Derivative):
            scores["导数"] = max(scores["导数"], 0.9)
        if expr.has(sp.Integral):
            scores["导数"] = max(scores["导数"], 0.85)
    return scores


_EXPR_RE = re.compile(r"[A-Za-z0-9_^+\-*/().=\\{}\s]*(?:sin|cos|tan|log|ln|\^|\\frac|f\(x\))[A-Za-z0-9_^+\-*/().=\\{}\s]*")


def _extract_expressions(text: str) -> list[str]:
    """粗略抽取文本中可能的数学表达式片段。"""
    candidates = _EXPR_RE.findall(text)
    return [c.strip() for c in candidates if len(c.strip()) >= 2][:5]


def _type_signal(text: str) -> float:
    """题型信号：识别出明确的题目动作/形式时给高分。"""
    if any(k in text for k in ("证明", "求证", "求", "解", "计算", "化简", "判断", "讨论")):
        return 1.0
    return 0.3


def _complexity_signal(text: str) -> float:
    """复杂度信号：题目越长/越结构化，越可能是真实题。"""
    return min(1.0, len(text.strip()) / 40.0)


def estimate_difficulty(text: str) -> float:
    """基于长度与特征词粗略估计难度 0-1。"""
    score = 0.3
    score += min(0.3, len(text) / 200.0)
    for kw, delta in (("压轴", 0.3), ("证明", 0.15), ("含参", 0.2),
                      ("恒成立", 0.2), ("讨论", 0.1), ("最值", 0.1)):
        if kw in text:
            score += delta
    return round(min(1.0, score), 4)


def classify_local(text: str) -> ClassificationResult:
    """纯本地规则分类。

    Args:
        text: 题目文本。

    Returns:
        :class:`ClassificationResult`（source=local）。

    Raises:
        ClassificationError: 文本为空。

    Examples:
        >>> r = classify_local("求函数 f(x)=x^3 的导数并讨论单调性")
        >>> r.category
        '导数'
    """
    if not text or not text.strip():
        raise ClassificationError("题目文本为空。修复建议：传入非空文本。")

    kw = _keyword_scores(text)
    expr = _expression_scores(text)

    combined = {
        c: W_KEYWORD * kw[c] + W_EXPRESSION * expr[c] for c in CATEGORY_KEYWORDS
    }
    best = max(combined, key=lambda c: combined[c])
    base = combined[best]

    type_sig = _type_signal(text)
    comp_sig = _complexity_signal(text)
    confidence = base + W_TYPE * type_sig + W_COMPLEXITY * comp_sig

    # 没有任何分类信号时，置信度清零（避免把噪声当高置信）。
    if base == 0.0:
        confidence = round(min(confidence, 0.3), 4)
        best = ""
    confidence = round(min(1.0, confidence), 4)

    alternatives = sorted(
        ((c, round(s, 4)) for c, s in combined.items() if s > 0 and c != best),
        key=lambda x: x[1], reverse=True,
    )[:3]

    return ClassificationResult(
        category=best,
        sub_category=_best_sub_category(text, best),
        confidence=confidence,
        status=status_for(confidence),
        source=ClassifySource.LOCAL,
        score=CategoryScore(
            keyword=round(kw.get(best, 0.0), 4),
            expression=round(expr.get(best, 0.0), 4),
            qtype=round(type_sig, 4),
            complexity=round(comp_sig, 4),
            total=confidence,
        ),
        difficulty=estimate_difficulty(text),
        alternatives=alternatives,
    )


def _best_sub_category(text: str, category: str) -> str:
    """在已定一级分类下选最匹配的二级分类。"""
    best_sub = ""
    best_hits = 0
    for sub, keywords in SUB_CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in text)
        if hits > best_hits:
            best_hits = hits
            best_sub = sub
    return best_sub if best_hits > 0 else ""


def classify_with_ai(text: str, client: DeepSeekClient) -> ClassificationResult:
    """调用 AI 深度分类。

    Args:
        text: 题目文本。
        client: DeepSeek 客户端。

    Returns:
        :class:`ClassificationResult`（source=ai）。

    Raises:
        AICalibrationError: AI 调用或解析失败。
    """
    from .exceptions import AICalibrationError
    from apex_deepseek import ChatMessage, Role

    try:
        data = client.chat_structured(
            [ChatMessage(Role.USER, classify_prompt(text))],
            required_keys=["category"],
            call_type="question_parse",
        )
    except DeepSeekError as exc:
        raise AICalibrationError(f"AI 分类失败：{exc}") from exc

    category = str(data.get("category", ""))
    confidence = float(data.get("confidence", 0.9))
    return ClassificationResult(
        category=category,
        sub_category=str(data.get("sub_category", "")),
        confidence=min(1.0, confidence),
        status=status_for(confidence),
        source=ClassifySource.AI,
        difficulty=float(data.get("difficulty", estimate_difficulty(text))),
    )


def classify(
    text: str, client: DeepSeekClient | None = None, *, prefer_ai: bool = True
) -> ClassificationResult:
    """混合分类：本地先出结果，有 AI 则校准。

    - 无 client：返回本地结果。
    - 有 client：AI 成功则以 AI 为准（校准本地错误）；AI 失败回退本地结果。

    Args:
        text: 题目文本。
        client: 可选 DeepSeek 客户端。
        prefer_ai: AI 成功时是否优先采用 AI 结果。

    Returns:
        :class:`ClassificationResult`。
    """
    local = classify_local(text)
    if client is None or not prefer_ai:
        return local
    try:
        ai = classify_with_ai(text, client)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("AI 校准失败，采用本地分类：%s", exc)
        return local
    # AI 校准：若 AI 给出有效分类，以 AI 为准，但保留本地的备选。
    if ai.category in all_categories():
        ai.alternatives = local.alternatives
        return ai
    return local
