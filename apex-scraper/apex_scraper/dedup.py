"""去重管线：爬虫题目入库前的重复检测。

复用 ``apex_library.duplicate`` 的 ``is_duplicate`` 和 ``find_duplicates``，
对每道抓取的题目查重，重复则跳过，不重复则入库。
"""

from __future__ import annotations

from apex_db import Database
from apex_logger import get_logger

from .models import ScrapedQuestion, ScrapeResult

_logger = get_logger("apex.scraper.dedup")


def dedup_and_insert(
    db: Database,
    questions: list[ScrapedQuestion],
    *,
    dry_run: bool = False,
    similarity_threshold: float = 0.85,
) -> ScrapeResult:
    """对抓取题目去重并入库。

    Args:
        db: 数据库连接。
        questions: 待入库题目列表。
        dry_run: 仅模拟，不实际写入数据库。
        similarity_threshold: 文本相似度阈值，≥视为重复。

    Returns:
        :class:`ScrapeResult`，含 added/skipped_duplicates/skipped_low_quality 统计。
    """
    from apex_library.duplicate import is_duplicate

    result = ScrapeResult(source_name="dedup_pipeline", total_scraped=len(questions))

    for q in questions:
        # 1) 过滤低质量题（题干太短/无实质数学内容）
        if len((q.content or "").strip()) < 20:
            result.skipped_low_quality += 1
            continue
        if "$" not in q.content and "\\" not in q.content:
            # 不含数学公式，可能不是数学题
            if len(q.content) < 50:
                result.skipped_low_quality += 1
                continue

        # 2) 去重
        if is_duplicate(db, q.content, threshold=similarity_threshold):
            result.skipped_duplicates += 1
            _logger.debug("重复题跳过: %s", q.content[:60])
            continue

        # 3) 入库
        if not dry_run:
            try:
                _insert_question(db, q)
                result.added += 1
            except Exception as exc:
                result.errors.append(f"入库失败: {exc}")
                _logger.warning("入库失败: %s", exc)
        else:
            result.added += 1  # 模拟计入

    _logger.info(
        "去重入库完成: 抓取=%d, 新增=%d, 重复跳过=%d, 低质过滤=%d",
        result.total_scraped, result.added,
        result.skipped_duplicates, result.skipped_low_quality,
    )
    return result


def _insert_question(db: Database, q: ScrapedQuestion) -> int:
    """把一道抓取的题写入数据库（同时写入解法和知识点关联）。"""
    from apex_db.crud import knowledge as knowledge_crud
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud
    from apex_db.models import Question, Solution

    qid = questions_crud.create(db, Question(
        content=q.content,
        answer=q.answer or "",
        category=q.category or "基础工具",
        sub_category=q.sub_category or "",
        difficulty=q.difficulty,
        source="scraped",
        is_classic=q.is_classic,
    ))

    # 写入解法（如果有）
    if q.solution:
        solutions_crud.create(db, Solution(
            question_id=qid,
            method_name="标准解法",
            method_type="通用解",
            content=q.solution,
            is_optimal=True,
        ))

    # 关联知识点标签
    for tag_name in q.knowledge_tags:
        kt = knowledge_crud.find_by_name(db, tag_name)
        if kt is not None:
            knowledge_crud.link_question(db, qid, kt.id)

    return qid
