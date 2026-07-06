"""好题深度分析（AI + 本地兜底），结果结构化存储。"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import reviews as reviews_crud
from apex_db.crud import solutions as solutions_crud
from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .exceptions import AnalysisNotFoundError
from .models import PremiumAnalysis

_logger = get_logger("apex.premium")

_ANALYSIS_PROMPT = """你是资深高中数学老师，请对下面这道好题做深度分析。

【题目】
{content}

【已知解法】
{solutions}

请严格按以下 JSON 输出（不要多余文字）：
{{"background": str, "core_knowledge": [str], "solutions": [{{"name": str, "content": str}}],
"optimal_solution": str, "approach": str, "common_errors": [str], "variants": [str],
"methodology": str}}"""


def analyze_premium(
    db: Database, question_id: int, client: DeepSeekClient | None = None
) -> PremiumAnalysis:
    """对好题做深度分析（AI 优先，失败/无 client 时本地兜底），并持久化。

    Args:
        db: 数据库。
        question_id: 题目 id。
        client: 可选 DeepSeek 客户端。

    Returns:
        :class:`PremiumAnalysis`。

    Raises:
        QuestionNotFoundError: 题目不存在。
    """
    q = questions_crud.require(db, question_id)
    sols = solutions_crud.list_for_question(db, question_id)

    if client is not None:
        try:
            analysis = _ai_analyze(client, q, sols)
        except DeepSeekError as exc:
            _logger.warning("AI 好题分析失败，回退本地：%s", exc)
            analysis = _local_analyze(db, question_id, q, sols)
    else:
        analysis = _local_analyze(db, question_id, q, sols)

    save_analysis(db, analysis)
    return analysis


def _ai_analyze(client: DeepSeekClient, q, sols) -> PremiumAnalysis:
    from apex_deepseek import ChatMessage, Role

    sol_text = "\n".join(f"- {s.method_name}: {s.content}" for s in sols) or "（无）"
    data = client.chat_structured(
        [ChatMessage(Role.USER, _ANALYSIS_PROMPT.format(content=q.content, solutions=sol_text))],
        required_keys=["core_knowledge", "approach"],
        call_type="deep_summary",
    )
    return PremiumAnalysis(
        question_id=q.id,
        background=str(data.get("background", "")),
        core_knowledge=list(data.get("core_knowledge", [])),
        solutions=list(data.get("solutions", [])),
        optimal_solution=str(data.get("optimal_solution", "")),
        approach=str(data.get("approach", "")),
        common_errors=list(data.get("common_errors", [])),
        variants=list(data.get("variants", [])),
        methodology=str(data.get("methodology", "")),
        source="ai",
    )


def _local_analyze(db: Database, qid: int, q, sols) -> PremiumAnalysis:
    """本地兜底：用已有解法、知识点、链接拼出基础分析。"""
    kps = [k.name for k in knowledge_crud.knowledge_for_question(db, qid)]
    solutions = [{"name": s.method_name, "content": s.content} for s in sols]
    optimal = next((s.content for s in sols if s.is_optimal), "")
    related = []
    try:
        from apex_links import LinkManager

        related = [v.other_id for v in LinkManager(db).get_links(qid, "both")]
    except Exception:  # noqa: BLE001
        related = []
    return PremiumAnalysis(
        question_id=qid,
        background=f"分类：{q.category}；难度：{q.difficulty}",
        core_knowledge=kps,
        solutions=solutions,
        optimal_solution=optimal,
        approach="（本地分析）请参考各解法的关键步骤，建议接入 AI 获取深度思路。",
        common_errors=[],
        variants=[],
        related_questions=related,
        methodology="；".join({s.method_category for s in sols if s.method_category}),
        source="local",
    )


def save_analysis(db: Database, analysis: PremiumAnalysis) -> None:
    """把分析结果存入 system_config。"""
    reviews_crud.set_config(
        db, f"premium:analysis:{analysis.question_id}",
        json.dumps(analysis.to_dict(), ensure_ascii=False),
    )


def get_analysis(db: Database, question_id: int) -> PremiumAnalysis:
    """读取已保存的好题分析。

    Raises:
        AnalysisNotFoundError: 尚未分析。
    """
    raw = reviews_crud.get_config(db, f"premium:analysis:{question_id}", "")
    if not raw:
        raise AnalysisNotFoundError(f"题目 {question_id} 尚无深度分析。")
    return PremiumAnalysis.from_dict(json.loads(raw))


def has_analysis(db: Database, question_id: int) -> bool:
    """是否已有深度分析。"""
    return bool(reviews_crud.get_config(db, f"premium:analysis:{question_id}", ""))
