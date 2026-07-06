"""月度学习思维导图。

本月学习内容：新增知识点、已掌握内容、薄弱内容、好题精选。
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_graph import knowledge_mastery as _kn_mastery
from apex_graph import mastery_color

from .builders import node_for_question
from .exceptions import MindmapError
from .models import Mindmap, MindmapKind, MindNode

MASTERED_THRESHOLD = 0.80
WEAK_THRESHOLD = 0.60


def _month_range(year: int, month: int) -> tuple[str, str]:
    if not 1 <= month <= 12:
        raise MindmapError(
            f"非法月份：{month}。修复建议：month 取 1-12。"
        )
    start = date(year, month, 1)
    last = calendar.monthrange(year, month)[1]
    end_exclusive = date(year, month, last) + timedelta(days=1)
    return start.isoformat(), end_exclusive.isoformat()


def _month_question_ids(db: Database, year: int, month: int) -> list[int]:
    """本月作答过或新增的题目 id。"""
    start, end = _month_range(year, month)
    rows = db.query_all(
        "SELECT DISTINCT question_id AS qid FROM attempts WHERE created_at >= ? AND created_at < ? "
        "UNION SELECT id AS qid FROM questions WHERE created_at >= ? AND created_at < ?",
        (start, end, start, end),
    )
    return [int(r["qid"]) for r in rows]


def generate_monthly_mindmap(db: Database, year: int, month: int) -> Mindmap:
    """生成某月学习思维导图。

    Args:
        db: 数据库。
        year: 年份。
        month: 月份 1-12。

    Returns:
        :class:`Mindmap`（kind=MONTHLY），含新增知识点/已掌握/薄弱/好题精选四支。

    Raises:
        MindmapError: 月份越界。
    """
    qids = _month_question_ids(db, year, month)
    # 本月涉及的知识点。
    knowledge_ids: set[int] = set()
    for qid in qids:
        for tag in knowledge_crud.knowledge_for_question(db, qid):
            if tag.id is not None:
                knowledge_ids.add(tag.id)

    root = MindNode(label=f"{year} 年 {month} 月学习", question_count=len(qids))
    new_branch = root.add_child(MindNode(label="新增知识点"))
    mastered_branch = root.add_child(MindNode(label="已掌握"))
    weak_branch = root.add_child(MindNode(label="薄弱内容"))
    premium_branch = root.add_child(MindNode(label="好题精选"))

    for kid in sorted(knowledge_ids):
        tag = knowledge_crud.get(db, kid)
        if tag is None:
            continue
        mastery = _kn_mastery(db, kid)
        node = MindNode(label=tag.name, mastery=mastery, color=mastery_color(mastery),
                        knowledge_id=kid)
        new_branch.add_child(MindNode(label=tag.name, mastery=mastery,
                                      color=mastery_color(mastery), knowledge_id=kid))
        if mastery >= MASTERED_THRESHOLD:
            mastered_branch.add_child(node)
        elif mastery < WEAK_THRESHOLD:
            weak_branch.add_child(node)

    for qid in qids:
        q = questions_crud.get(db, qid)
        if q is not None and q.is_premium:
            premium_branch.add_child(node_for_question(db, q))

    return Mindmap(root=root, title=f"{year} 年 {month} 月学习思维导图", kind=MindmapKind.MONTHLY)
