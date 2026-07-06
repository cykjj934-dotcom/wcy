"""重复检测：文本相似度 + 数学等价性双重检测。"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from apex_db import Database
from apex_db.models import Question

from .models import DuplicateMatch

# 提取 $...$ / $$...$$ 中的 LaTeX 公式。
_MATH_RE = re.compile(r"\$\$?(.+?)\$\$?", re.DOTALL)
_PUNCT_RE = re.compile(r"[\s，。；：、,.;:!?（）()\[\]【】]+")


def normalize_text(text: str) -> str:
    """规范化文本（去空白与标点），用于相似度比较。"""
    return _PUNCT_RE.sub("", (text or "")).lower()


def text_similarity(a: str, b: str) -> float:
    """两段文本的相似度 0-1（基于序列匹配，比较规范化后文本）。"""
    na, nb = normalize_text(a), normalize_text(b)
    if not na and not nb:
        return 1.0
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def extract_math_expressions(text: str) -> list[str]:
    """提取文本中的数学表达式（$...$ 包裹的部分）。"""
    return [m.strip() for m in _MATH_RE.findall(text or "") if m.strip()]


def math_equivalent(text_a: str, text_b: str) -> bool:
    """判断两题中的数学表达式是否存在等价对（SymPy 校验）。"""
    from apex_math import check_equivalence
    from apex_math.exceptions import MathError

    exprs_a = extract_math_expressions(text_a)
    exprs_b = extract_math_expressions(text_b)
    if not exprs_a or not exprs_b:
        return False
    for ea in exprs_a:
        for eb in exprs_b:
            try:
                if check_equivalence(ea, eb).is_equivalent:
                    return True
            except MathError:
                continue
    return False


def find_duplicates(
    db: Database,
    question_text: str,
    *,
    threshold: float = 0.9,
    check_math: bool = True,
    exclude_id: int | None = None,
) -> list[DuplicateMatch]:
    """在题库中查找与给定题干重复/高相似的题目。

    先做文本相似度判定；未命中再尝试数学等价性判定（若启用）。

    Args:
        db: 数据库。
        question_text: 待查题干。
        threshold: 文本相似度阈值（≥ 视为重复）。
        check_math: 是否启用数学等价检测。
        exclude_id: 排除的题目 id（更新自身时用）。

    Returns:
        :class:`DuplicateMatch` 列表，按相似度降序。

    Examples:
        >>> # find_duplicates(db, "求 $x^2$ 的导数", threshold=0.9)
        >>> True
        True
    """
    matches: list[DuplicateMatch] = []
    for q in _list_all(db):
        if exclude_id is not None and q.id == exclude_id:
            continue
        sim = text_similarity(question_text, q.content)
        if sim >= threshold:
            matches.append(DuplicateMatch(question=q, similarity=round(sim, 4), reason="text"))
        elif check_math and math_equivalent(question_text, q.content):
            matches.append(DuplicateMatch(question=q, similarity=1.0, reason="math"))
    matches.sort(key=lambda m: m.similarity, reverse=True)
    return matches


def is_duplicate(db: Database, question_text: str, *, threshold: float = 0.9) -> bool:
    """是否存在重复题（便捷布尔）。"""
    return bool(find_duplicates(db, question_text, threshold=threshold))


# 给 apex_db.crud.questions 补一个"全部题目"读取（不分页），供重复检测遍历。
def _list_all(db: Database) -> list[Question]:
    from apex_db.crud._engine import list_rows

    return list_rows(db, "questions", Question, order_by="id ASC")
