"""方法对比。

对同一道题的多种解法做多维度对比（速度/通用性/计算量/易错程度），帮助学生理解不同
方法的优劣、培养灵活选择方法的能力。评分本地优先（基于解法的 method_type、
computation_load、difficulty 等字段），有 client 时用 AI 补充推荐说明。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Solution
from apex_deepseek import ChatMessage, DeepSeekClient, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .exceptions import NoSolutionsError
from .models import MethodComparison, SolutionComparison

_logger = get_logger("apex.methodology")

# method_type → 通用性评分。
_GENERALITY = {"通用解": 5, "暴力解": 4, "最优解": 3, "巧解": 2, "特殊解": 2}


def _clamp(value: int, low: int = 1, high: int = 5) -> int:
    return max(low, min(high, value))


def _grade_solution(sol: Solution) -> SolutionComparison:
    """从解法字段推导多维评分。"""
    load = max(0.0, min(1.0, sol.computation_load))
    computation = _clamp(round(1 + load * 4))
    speed = 6 - computation
    if sol.method_type in ("最优解", "巧解"):
        speed += 1
    if sol.method_type == "暴力解":
        speed -= 1
    speed = _clamp(speed)

    generality = _GENERALITY.get(sol.method_type, 3)

    risk = _clamp(round(1 + max(0.0, min(1.0, sol.difficulty)) * 4))
    if sol.method_type in ("巧解", "暴力解"):
        risk = _clamp(risk + 1)

    condition = sol.notes.strip() or f"{sol.method_type}：{sol.method_category or '通用'}"
    return SolutionComparison(
        method=sol.method_name,
        speed=speed,
        generality=generality,
        computation=computation,
        error_risk=risk,
        applicable_condition=condition,
        is_optimal=sol.is_optimal,
    )


def compare_methods(
    db: Database, question_id: int, *, client: DeepSeekClient | None = None
) -> MethodComparison:
    """对一道题的多种解法做对比。

    Args:
        db: 数据库。
        question_id: 题目 id。
        client: 可选 DeepSeek 客户端（补充推荐说明）。

    Returns:
        :class:`MethodComparison`。

    Raises:
        NoSolutionsError: 题目少于 2 种解法，无法对比。
    """
    solutions = solutions_crud.list_for_question(db, question_id)
    if len(solutions) < 2:
        raise NoSolutionsError(
            f"题目 {question_id} 解法不足 2 种，无法做方法对比。"
            "修复建议：先为该题补充至少 2 种解法。"
        )

    comparisons = [_grade_solution(s) for s in solutions]
    fastest = max(comparisons, key=lambda c: c.speed).method
    most_general = max(comparisons, key=lambda c: c.generality).method
    least_computation = min(comparisons, key=lambda c: c.computation).method
    least_error_prone = min(comparisons, key=lambda c: c.error_risk).method
    best = max(comparisons, key=lambda c: (c.is_optimal, c.overall))
    recommendation = (
        f"推荐用「{best.method}」：综合最优（速度 {best.speed}/5、"
        f"通用 {best.generality}/5、计算量 {best.computation}/5、易错 {best.error_risk}/5）。"
    )

    result = MethodComparison(
        question_id=question_id,
        comparisons=comparisons,
        fastest=fastest,
        most_general=most_general,
        least_computation=least_computation,
        least_error_prone=least_error_prone,
        recommendation=recommendation,
        source="local",
    )

    if client is not None:
        try:
            result.recommendation = _ai_recommendation(client, db, question_id, comparisons)
            result.source = "ai"
        except DeepSeekError as exc:
            _logger.warning("AI 方法对比说明失败，保留本地推荐：%s", exc)
    return result


_AI_PROMPT = """你是资深数学老师，请对同一道题的多种解法给出选择建议。

【题目】{content}
【各解法多维评分（1-5，速度/通用越大越好，计算量/易错越小越好）】
{ratings}

请用 2-3 句话说明：什么情况下用哪种方法最合适。只输出建议文本，不要 JSON。"""


def _ai_recommendation(
    client: DeepSeekClient, db: Database, question_id: int, comparisons: list[SolutionComparison]
) -> str:
    q = questions_crud.get(db, question_id)
    ratings = "\n".join(
        f"- {c.method}：速度{c.speed} 通用{c.generality} 计算{c.computation} 易错{c.error_risk}"
        for c in comparisons
    )
    resp = client.chat(
        [ChatMessage(Role.USER, _AI_PROMPT.format(
            content=q.content if q else f"题{question_id}", ratings=ratings))],
        call_type="deep_summary",
        use_cache=False,
    )
    return resp.content.strip() or "（AI 未给出建议）"
