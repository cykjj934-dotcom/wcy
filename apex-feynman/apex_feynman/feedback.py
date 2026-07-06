"""结构化反馈生成。

不只给分，还要告诉用户哪里好、哪里有偏差、可以补充什么、怎么改进。AI 优先生成四类
反馈，失败或无 client 时按维度得分本地推导。提供 Markdown 渲染（✅❌💡🎯📊）。
"""

from __future__ import annotations

from typing import Any

from apex_deepseek import ChatMessage, DeepSeekClient, Problem, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import FeynmanFeedback, FeynmanGrade, FiveDimScore
from .scoring import feynman_xp, grade_for_score

_logger = get_logger("apex.feynman")

# 维度高分（表扬）/低分（待改进）阈值。
_STRENGTH_THRESHOLD = 16.0
_WEAK_THRESHOLD = 12.0

_STRENGTH_TEXT: dict[str, str] = {
    "准确性": "概念、公式和结论表述准确，没有硬伤。",
    "完整性": "关键步骤和前提条件交代得比较完整。",
    "清晰度": "讲解有条理，逻辑清楚。",
    "简洁性": "用自己的话表达，干净利落不啰嗦。",
    "深度理解": "讲到了本质，理解比较深入。",
}
_WEAK_TEXT: dict[str, str] = {
    "准确性": "有概念/公式表述不够准确的地方，注意核对结论。",
    "完整性": "遗漏了一些关键步骤或前提条件。",
    "清晰度": "逻辑顺序还可以更清楚，避免跳跃。",
    "简洁性": "有一些套话/口水话，可以更精炼地用自己的话讲。",
    "深度理解": "对“为什么这样做”的本质理解还不够深。",
}
_SUGGESTION_TEXT: dict[str, str] = {
    "准确性": "讲解前先在心里核对一遍关键概念与公式的准确表述。",
    "完整性": "按“条件→方法→步骤→检验”的顺序，确保不漏关键环节。",
    "清晰度": "先讲“为什么这么做”，再讲“怎么做”，让逻辑更顺。",
    "简洁性": "尽量用自己的话复述，去掉“就是说、反正”等口水词。",
    "深度理解": "每个步骤多问一句“为什么”，并尝试举一个反例或推广。",
}
_SUPPLEMENT_TEXT: dict[str, str] = {
    "准确性": "可以补充该结论成立的准确条件。",
    "完整性": "可以补充方法的适用场景与边界情况。",
    "清晰度": "可以先给出整体思路框架再展开细节。",
    "简洁性": "可以提炼出一句话的核心结论。",
    "深度理解": "可以补充一个反例，说明什么时候方法不适用。",
}


def build_feedback(
    score: FiveDimScore,
    problem: Problem,
    explanation: str,
    *,
    grade: FeynmanGrade | None = None,
    client: DeepSeekClient | None = None,
) -> FeynmanFeedback:
    """生成结构化反馈。

    Args:
        score: 五维评分。
        problem: 题目。
        explanation: 用户讲解。
        grade: 等级；缺省按总分推导。
        client: 可选 DeepSeek 客户端。

    Returns:
        :class:`FeynmanFeedback`，含四类反馈、等级与本次 XP。
    """
    grade = grade or grade_for_score(score.total)
    xp = feynman_xp(grade)

    if client is not None:
        try:
            lists = _ai_feedback(client, problem, explanation, score)
            return FeynmanFeedback(
                score=score,
                grade=grade,
                strengths=lists["strengths"],
                weaknesses=lists["weaknesses"],
                supplements=lists["supplements"],
                suggestions=lists["suggestions"],
                xp=xp,
                source="ai",
            )
        except DeepSeekError as exc:
            _logger.warning("AI 反馈生成失败，回退本地：%s", exc)

    return _local_feedback(score, grade, xp)


def _local_feedback(score: FiveDimScore, grade: FeynmanGrade, xp: float) -> FeynmanFeedback:
    mapping = score.as_mapping()
    strengths = [_STRENGTH_TEXT[d] for d, v in mapping.items() if v >= _STRENGTH_THRESHOLD]
    weak_dims = [d for d, v in mapping.items() if v <= _WEAK_THRESHOLD]
    weaknesses = [_WEAK_TEXT[d] for d in weak_dims]
    suggestions = [_SUGGESTION_TEXT[d] for d in weak_dims]
    supplements = [_SUPPLEMENT_TEXT[d] for d in score.weakest_dimensions(limit=2)]

    if not strengths:
        strengths.append("已经完成了费曼输出，迈出了“讲出来”的第一步。")
    if not weaknesses:
        weaknesses.append("没有明显短板，继续保持。")
    if not suggestions:
        suggestions.append("可以尝试更难的题目，挑战更高的费曼等级。")

    return FeynmanFeedback(
        score=score,
        grade=grade,
        strengths=strengths,
        weaknesses=weaknesses,
        supplements=supplements,
        suggestions=suggestions,
        xp=xp,
        source="local",
    )


_FEEDBACK_PROMPT = """你是费曼答辩官，请基于五维评分给学生结构化反馈。

【题目】{content}
【学生讲解】{explanation}
【五维得分】{scores}

请只输出 JSON（每项为字符串数组，可为空）：
{{"strengths": [str], "weaknesses": [str], "supplements": [str], "suggestions": [str]}}
分别表示：做得好的、理解有偏差的、可以补充的、改进建议。"""


def _ai_feedback(
    client: DeepSeekClient, problem: Problem, explanation: str, score: FiveDimScore
) -> dict[str, list[str]]:
    data: dict[str, Any] = client.chat_structured(
        [ChatMessage(Role.USER, _FEEDBACK_PROMPT.format(
            content=problem.content,
            explanation=explanation or "（空）",
            scores=score.to_dict()))],
        required_keys=["strengths", "weaknesses", "suggestions"],
        call_type="feynman_review",
    )
    return {
        "strengths": [str(s) for s in data.get("strengths", [])],
        "weaknesses": [str(s) for s in data.get("weaknesses", [])],
        "supplements": [str(s) for s in data.get("supplements", [])],
        "suggestions": [str(s) for s in data.get("suggestions", [])],
    }


def render_feedback_markdown(feedback: FeynmanFeedback) -> str:
    """把结构化反馈渲染为 Markdown（含各维度得分与主要扣分项）。"""
    score = feedback.score
    mapping = score.as_mapping()
    weak = set(score.weakest_dimensions(limit=2))

    lines: list[str] = []
    lines.append("✅ 做得好的地方：")
    lines.extend(f"- {s}" for s in feedback.strengths)
    lines.append("")
    lines.append("❌ 理解有偏差的地方：")
    lines.extend(f"- {s}" for s in feedback.weaknesses)
    lines.append("")
    lines.append("💡 可以补充的：")
    lines.extend(f"- {s}" for s in feedback.supplements)
    lines.append("")
    lines.append("🎯 改进建议：")
    lines.extend(f"{i}. {s}" for i, s in enumerate(feedback.suggestions, 1))
    lines.append("")
    lines.append("📊 各维度得分：")
    for dim, value in mapping.items():
        marker = "  ← 主要扣分项" if dim in weak and value <= _WEAK_THRESHOLD else ""
        lines.append(f"{dim}：{value:.0f}/20{marker}")
    lines.append(f"总分：{score.total:.0f}/100（{feedback.grade.value}）")
    lines.append(f"称号：{feedback.grade.title} · 费曼 XP +{feedback.xp:.0f}")
    return "\n".join(lines)
