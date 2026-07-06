"""批量自动归类：分类 + 知识点 + 方法 + 质量 + 标签，一站式处理。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_deepseek import DeepSeekClient
from apex_logger import get_logger

from .auto_tag import apply_tags, extract_methods, generate_tags
from .classifier import classify
from .knowledge import extract_knowledge_points
from .models import AutoClassifyResult
from .quality import assess_quality_local

_logger = get_logger("apex.classifier")

ProgressCallback = Callable[[int, str], None]


def auto_classify_one(
    text: str,
    client: DeepSeekClient | None = None,
    *,
    solution_count: int = 0,
) -> AutoClassifyResult:
    """对单题做完整自动归类（分类 + 知识点 + 方法 + 质量 + 标签建议）。

    Args:
        text: 题目文本。
        client: 可选 DeepSeek 客户端。
        solution_count: 已知解法数（用于质量评估）。

    Returns:
        :class:`AutoClassifyResult`。

    Examples:
        >>> r = auto_classify_one("求函数 f(x)=x^3 的导数并讨论单调性")
        >>> r.classification.category
        '导数'
    """
    classification = classify(text, client)
    knowledge_points = extract_knowledge_points(text, client)
    methods = extract_methods(text)
    quality = assess_quality_local(
        text, solution_count=solution_count, knowledge_count=len(knowledge_points),
        difficulty=classification.difficulty,
    )
    tags = generate_tags(
        classification=classification, knowledge_points=knowledge_points,
        methods=methods, quality=quality,
    )
    return AutoClassifyResult(
        classification=classification,
        knowledge_points=knowledge_points,
        methods=methods,
        tags=tags,
        quality=quality,
    )


@dataclass(slots=True)
class BatchItem:
    """批量归类中的一条结果。"""

    question_id: int
    result: AutoClassifyResult
    applied: bool = False


def batch_classify(
    db: Database,
    question_ids: list[int] | None = None,
    client: DeepSeekClient | None = None,
    *,
    only_unclassified: bool = True,
    apply: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> list[BatchItem]:
    """批量自动归类数据库中的题目。

    Args:
        db: 数据库。
        question_ids: 要处理的题目 id；None 表示全部。
        client: 可选 DeepSeek 客户端（AI 校准）。
        only_unclassified: 是否只处理未分类（category 为空）的题，避免重复浪费。
        apply: 是否把结果写回数据库（更新分类/难度 + 打标签）。
        progress_callback: 进度回调 ``(percent, text)``。

    Returns:
        :class:`BatchItem` 列表。
    """
    if question_ids is None:
        rows = db.query_all("SELECT id FROM questions ORDER BY id")
        question_ids = [int(r["id"]) for r in rows]

    items: list[BatchItem] = []
    total = len(question_ids)
    for i, qid in enumerate(question_ids):
        q = questions_crud.get(db, qid)
        if q is None:
            continue
        if only_unclassified and q.category:
            if progress_callback:
                progress_callback(int((i + 1) / total * 100), f"跳过已分类 #{qid}")
            continue

        from apex_db.crud import solutions as solutions_crud

        sol_count = len(solutions_crud.list_for_question(db, qid))
        result = auto_classify_one(q.content, client, solution_count=sol_count)

        applied = False
        if apply:
            applied = _apply_result(db, qid, result)
        items.append(BatchItem(qid, result, applied))

        if progress_callback:
            progress_callback(
                int((i + 1) / total * 100),
                f"已归类 #{qid} → {result.classification.category or '待分类'}",
            )
    return items


def _apply_result(db: Database, question_id: int, result: AutoClassifyResult) -> bool:
    """把归类结果写回：更新分类/难度，打标签。"""
    c = result.classification
    if not c.category:
        return False
    questions_crud.update(
        db, question_id,
        category=c.category, sub_category=c.sub_category, difficulty=c.difficulty,
        quality_score=result.quality.quality_score if result.quality else 0.0,
        comprehensiveness=min(1.0, len(result.knowledge_points) / 4.0),
    )
    apply_tags(db, question_id, result.tags, min_confidence=0.5)
    return True
