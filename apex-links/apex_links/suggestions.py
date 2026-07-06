"""链接发现：基于知识点/解法/分类自动推荐可能的关联题。"""

from __future__ import annotations

from dataclasses import dataclass

from apex_db import Database
from apex_db.crud import links as links_crud
from apex_db.crud import questions as questions_crud

from .strength import StrengthBreakdown, compute_strength, question_features
from .types import LinkType

# 推荐强度低于此值不推荐。
_MIN_STRENGTH = 0.2


@dataclass(slots=True)
class SuggestedLink:
    """一条推荐链接。"""

    from_question_id: int
    to_question_id: int
    link_type: str
    strength: float
    breakdown: StrengthBreakdown
    reason: str


def _candidate_ids(db: Database, question_id: int, category: str) -> set[int]:
    """收集候选关联题：共享知识点的题 + 同一级分类的题。"""
    ids: set[int] = set()
    rows = db.query_all(
        "SELECT DISTINCT qk2.question_id AS qid FROM question_knowledge qk1 "
        "JOIN question_knowledge qk2 ON qk1.knowledge_id = qk2.knowledge_id "
        "WHERE qk1.question_id = ? AND qk2.question_id != ?",
        (question_id, question_id),
    )
    ids.update(int(r["qid"]) for r in rows)
    if category:
        rows = db.query_all(
            "SELECT id FROM questions WHERE category = ? AND id != ?",
            (category, question_id),
        )
        ids.update(int(r["id"]) for r in rows)
    return ids


def _existing_targets(db: Database, question_id: int) -> set[int]:
    """已与该题相连（任意方向）的题目 id，用于排除。"""
    targets: set[int] = set()
    for r in db.query_all(
        "SELECT to_question_id AS q FROM links WHERE from_question_id = ?", (question_id,)
    ):
        targets.add(int(r["q"]))
    for r in db.query_all(
        "SELECT from_question_id AS q FROM links WHERE to_question_id = ?", (question_id,)
    ):
        targets.add(int(r["q"]))
    return targets


def _suggest_type(
    *, parent_a: int | None, parent_b: int | None, id_a: int, id_b: int,
    diff_a: float, diff_b: float, breakdown: StrengthBreakdown,
) -> tuple[str, str]:
    """根据特征推断最合适的链接类型与理由。"""
    # 母题-子题 / 变式关系。
    if parent_b == id_a or parent_a == id_b:
        return LinkType.MOTHER_CHILD.value, "存在母题-子题派生关系"
    if parent_a is not None and parent_a == parent_b:
        return LinkType.VARIANT.value, "同一母题的变式"
    # 难度差异 → 进阶/基础。
    if diff_b - diff_a >= 0.25:
        return LinkType.ADVANCED.value, f"难度更高（{diff_a:.1f}→{diff_b:.1f}）的进阶题"
    if diff_a - diff_b >= 0.25:
        return LinkType.BASIC.value, f"难度更低（{diff_a:.1f}→{diff_b:.1f}）的基础题"
    # 解法/考点。
    if breakdown.method >= 0.5:
        return LinkType.SIMILAR_METHOD.value, "解题方法高度相似"
    if breakdown.knowledge >= 0.5:
        return LinkType.SAME_POINT.value, "考察相同知识点"
    return LinkType.CONTRAST.value, "分类相近，可作对比题"


def suggest_links(
    db: Database, question_id: int, *, limit: int = 10, min_strength: float = _MIN_STRENGTH
) -> list[SuggestedLink]:
    """为某题推荐可能的关联题，按强度排序。

    Args:
        db: 数据库。
        question_id: 题目 id。
        limit: 最多推荐条数。
        min_strength: 推荐的最低强度阈值。

    Returns:
        :class:`SuggestedLink` 列表（已排除自身与已存在链接）。

    Examples:
        >>> # suggest_links(db, 1, limit=5)
        >>> True
        True
    """
    src = questions_crud.require(db, question_id)
    fa = question_features(db, question_id)
    excluded = _existing_targets(db, question_id) | {question_id}
    candidates = _candidate_ids(db, question_id, src.category) - excluded

    suggestions: list[SuggestedLink] = []
    for cid in candidates:
        cand = questions_crud.get(db, cid)
        if cand is None:
            continue
        fb = question_features(db, cid)
        breakdown = compute_strength(
            knowledge_a=fa["knowledge"], knowledge_b=fb["knowledge"],  # type: ignore[arg-type]
            methods_a=fa["methods"], methods_b=fb["methods"],  # type: ignore[arg-type]
            category_a=str(fa["category"]), category_b=str(fb["category"]),
            sub_category_a=str(fa["sub_category"]), sub_category_b=str(fb["sub_category"]),
            difficulty_a=float(fa["difficulty"]), difficulty_b=float(fb["difficulty"]),  # type: ignore[arg-type]
        )
        if breakdown.total < min_strength:
            continue
        link_type, reason = _suggest_type(
            parent_a=src.parent_id, parent_b=cand.parent_id,
            id_a=question_id, id_b=cid,
            diff_a=src.difficulty, diff_b=cand.difficulty, breakdown=breakdown,
        )
        suggestions.append(SuggestedLink(
            from_question_id=question_id, to_question_id=cid,
            link_type=link_type, strength=breakdown.total, breakdown=breakdown, reason=reason,
        ))

    suggestions.sort(key=lambda s: s.strength, reverse=True)
    return suggestions[:limit]


def confirm_suggestion(db: Database, suggestion: SuggestedLink) -> int:
    """一键确认推荐，写入链接，返回新链接 id。"""
    return links_crud.create(
        db, suggestion.from_question_id, suggestion.to_question_id,
        suggestion.link_type, strength=suggestion.strength,
        description=suggestion.reason, is_auto=True,
    )
