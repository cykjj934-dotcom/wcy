"""链接强度计算。

自动链接的强度由四个维度加权得到：
- 知识点重合度（权重 0.4）
- 解法相似度（权重 0.3）
- 分类相似度（权重 0.2）
- 难度接近度（权重 0.1）
"""

from __future__ import annotations

from dataclasses import dataclass

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud

# 各维度权重。
W_KNOWLEDGE = 0.4
W_METHOD = 0.3
W_CATEGORY = 0.2
W_DIFFICULTY = 0.1


@dataclass(slots=True)
class StrengthBreakdown:
    """强度各维度明细。"""

    knowledge: float
    method: float
    category: float
    difficulty: float
    total: float


def jaccard(a: set[str], b: set[str]) -> float:
    """两个集合的 Jaccard 相似度（都为空返回 0）。"""
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def knowledge_overlap(knowledge_a: set[str], knowledge_b: set[str]) -> float:
    """知识点重合度（Jaccard）。"""
    return jaccard(knowledge_a, knowledge_b)


def method_similarity(methods_a: set[str], methods_b: set[str]) -> float:
    """解法相似度（解法大类/名称的 Jaccard）。"""
    return jaccard(methods_a, methods_b)


def category_similarity(
    cat_a: str, cat_b: str, sub_a: str = "", sub_b: str = ""
) -> float:
    """分类相似度：二级相同 1.0，仅一级相同 0.6，否则 0。"""
    if cat_a and cat_a == cat_b:
        if sub_a and sub_a == sub_b:
            return 1.0
        return 0.6
    return 0.0


def difficulty_closeness(diff_a: float, diff_b: float) -> float:
    """难度接近度：1 - |d_a - d_b|（钳制到 [0,1]）。"""
    return max(0.0, 1.0 - abs(diff_a - diff_b))


def compute_strength(
    *,
    knowledge_a: set[str],
    knowledge_b: set[str],
    methods_a: set[str],
    methods_b: set[str],
    category_a: str,
    category_b: str,
    sub_category_a: str = "",
    sub_category_b: str = "",
    difficulty_a: float = 0.5,
    difficulty_b: float = 0.5,
) -> StrengthBreakdown:
    """综合四维度计算自动链接强度（0-1）。

    Returns:
        :class:`StrengthBreakdown`，含各维度分值与加权总分。

    Examples:
        >>> b = compute_strength(knowledge_a={"导数"}, knowledge_b={"导数"},
        ...     methods_a={"求导"}, methods_b={"求导"}, category_a="导数",
        ...     category_b="导数", difficulty_a=0.5, difficulty_b=0.5)
        >>> b.total > 0.9
        True
    """
    k = knowledge_overlap(knowledge_a, knowledge_b)
    m = method_similarity(methods_a, methods_b)
    c = category_similarity(category_a, category_b, sub_category_a, sub_category_b)
    d = difficulty_closeness(difficulty_a, difficulty_b)
    total = round(W_KNOWLEDGE * k + W_METHOD * m + W_CATEGORY * c + W_DIFFICULTY * d, 4)
    return StrengthBreakdown(round(k, 4), round(m, 4), round(c, 4), round(d, 4), total)


def question_features(db: Database, question_id: int) -> dict[str, object]:
    """从数据库提取某题用于强度计算的特征。"""
    q = questions_crud.require(db, question_id)
    kps = {t.name for t in knowledge_crud.knowledge_for_question(db, question_id)}
    sols = solutions_crud.list_for_question(db, question_id)
    methods = {s.method_category for s in sols if s.method_category}
    methods |= {s.method_name for s in sols if s.method_name}
    return {
        "knowledge": kps,
        "methods": methods,
        "category": q.category,
        "sub_category": q.sub_category,
        "difficulty": q.difficulty,
    }


def compute_strength_from_db(
    db: Database, id_a: int, id_b: int
) -> StrengthBreakdown:
    """从数据库取两题特征并计算链接强度。"""
    fa = question_features(db, id_a)
    fb = question_features(db, id_b)
    return compute_strength(
        knowledge_a=fa["knowledge"], knowledge_b=fb["knowledge"],  # type: ignore[arg-type]
        methods_a=fa["methods"], methods_b=fb["methods"],  # type: ignore[arg-type]
        category_a=str(fa["category"]), category_b=str(fb["category"]),
        sub_category_a=str(fa["sub_category"]), sub_category_b=str(fb["sub_category"]),
        difficulty_a=float(fa["difficulty"]), difficulty_b=float(fb["difficulty"]),  # type: ignore[arg-type]
    )
