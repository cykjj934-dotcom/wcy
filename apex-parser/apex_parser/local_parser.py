"""本地兜底解析。

API 不可用时，用正则 + apex-math 做基础解析，保证「至少能存题」。本地解析
结果统一标记 ``needs_review=True``（待人工确认），网络恢复后可重新深度解析。
"""

from __future__ import annotations

import re

from apex_math import classify
from apex_math.models import ProblemType

from .models import ParseSource, QuestionDict, QuestionType, StepDict

# apex-math 题型 -> 一级分类名。
_TYPE_TO_CATEGORY: dict[ProblemType, str] = {
    ProblemType.CALCULUS: "导数",
    ProblemType.SEQUENCE: "数列",
    ProblemType.TRIGONOMETRY: "三角函数",
    ProblemType.ANALYTIC_GEOMETRY: "解析几何",
    ProblemType.GEOMETRY_PROOF: "立体几何",
    ProblemType.INEQUALITY_PROOF: "不等式",
    ProblemType.ALGEBRA_SIMPLIFY: "函数",
    ProblemType.SOLVE_EQUATION: "函数",
    ProblemType.WORD_PROBLEM: "函数",
}

_ANSWER_MARKERS = ["答案", "答", "解得", "结果", "故"]
_METHOD_KEYWORDS = [
    "分离参数", "数形结合", "分类讨论", "换元", "构造", "求导", "因式分解",
    "配方", "待定系数", "归纳", "反证", "放缩", "辅助角", "正弦定理", "余弦定理",
]


def parse_question_local(raw_text: str) -> QuestionDict:
    """本地兜底解析单题。

    Args:
        raw_text: 原始题目文本。

    Returns:
        :class:`QuestionDict`（source=local，needs_review=True）。

    Examples:
        >>> q = parse_question_local("求函数 f(x)=x^2 的导数")
        >>> q.category
        '导数'
        >>> q.needs_review
        True
    """
    text = (raw_text or "").strip()
    content = _strip_answer(text)

    cls = classify(text)
    category = _TYPE_TO_CATEGORY.get(cls.problem_type, "")

    return QuestionDict(
        content=content,
        goal=_extract_goal(text),
        answer=_extract_answer(text),
        category=category,
        difficulty=0.5,
        question_type=_detect_type(text),
        source=ParseSource.LOCAL,
        needs_review=True,
    )


def parse_solution_local(solution_text: str) -> list[StepDict]:
    """本地把解答拆分为步骤。

    按编号、分号、换行拆分；识别关键步骤与所用方法。

    Args:
        solution_text: 解答文本。

    Returns:
        步骤列表。
    """
    raw_steps = _split_steps(solution_text)
    steps: list[StepDict] = []
    for i, content in enumerate(raw_steps):
        method = next((kw for kw in _METHOD_KEYWORDS if kw in content), "")
        is_key = bool(method) or any(m in content for m in ("所以", "因此", "得", "故"))
        steps.append(StepDict(index=i, content=content, is_key=is_key, method=method))
    return steps


def _split_steps(text: str) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    # 优先按编号 "1." "（1）" "步骤1" 拆分。
    numbered = re.split(r"(?:^|\n)\s*(?:\(\d+\)|（\d+）|\d+[\.、)）]|步骤\s*\d+[:：]?)", text)
    parts = [p.strip() for p in numbered if p.strip()]
    if len(parts) > 1:
        return parts
    # 否则按换行/分号拆。
    parts = re.split(r"[\n；;]", text)
    return [p.strip() for p in parts if p.strip()]


def _detect_type(text: str) -> QuestionType:
    if any(k in text for k in ("证明", "求证", "证：")):
        return QuestionType.PROOF
    if re.search(r"[ABCD][\.．、]", text) or "选择" in text:
        return QuestionType.CHOICE
    if "填空" in text or "___" in text or "＿" in text:
        return QuestionType.FILL
    if "求" in text or "解" in text or "计算" in text:
        return QuestionType.SOLVE
    return QuestionType.UNKNOWN


def _extract_goal(text: str) -> str:
    m = re.search(r"(求[^，。；,;\n]{1,30}|证明[^，。；,;\n]{1,30}|计算[^，。；,;\n]{1,30})", text)
    return m.group(1).strip() if m else ""


def _extract_answer(text: str) -> str:
    for marker in _ANSWER_MARKERS:
        m = re.search(rf"{marker}\s*[:：]\s*([^\n。]{{1,60}})", text)
        if m:
            return m.group(1).strip()
    return ""


def _strip_answer(text: str) -> str:
    """从题干中去掉显式的答案段，得到干净题干。"""
    for marker in _ANSWER_MARKERS:
        idx = text.find(f"{marker}：")
        if idx == -1:
            idx = text.find(f"{marker}:")
        if idx > 0:
            return text[:idx].strip()
    return text
