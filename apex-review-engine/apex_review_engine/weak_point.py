"""薄弱点分析与推送。

结合知识点掌握度，对薄弱节点自动推送对应难度的练习题，并给出学习路径建议。

- 红色（掌握度 < 60%）：推送 3-5 道基础题
- 黄色（掌握度 60-80%）：推送 2-3 道提高题
- 绿色（≥ 80%）：已掌握，不推送
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_graph import knowledge_mastery as _kn_mastery
from apex_mistakes import WeakPoint, get_weak_points

from .models import WeakPointPush

RED_THRESHOLD = 0.60
YELLOW_THRESHOLD = 0.80


def mastery_level(mastery: float) -> str:
    """掌握度 → 颜色等级（red/yellow/green）。"""
    if mastery < RED_THRESHOLD:
        return "red"
    if mastery < YELLOW_THRESHOLD:
        return "yellow"
    return "green"


def analyze_weak_points(db: Database, *, top: int = 10) -> list[WeakPoint]:
    """薄弱知识点分析（复用 apex-mistakes，按错题数与正确率排序）。"""
    return get_weak_points(db, top=top)


def _recommend_questions(db: Database, knowledge_id: int, *, count: int) -> list[int]:
    """为某知识点挑选练习题（按难度由易到难）。"""
    qids = knowledge_crud.questions_for_knowledge(db, knowledge_id)
    questions = [questions_crud.get(db, qid) for qid in qids]
    questions = [q for q in questions if q is not None and q.id is not None]
    questions.sort(key=lambda q: q.difficulty)
    return [q.id for q in questions[:count]]


def push_for_weak_points(db: Database, *, top: int = 5) -> list[WeakPointPush]:
    """对薄弱知识点推送对应难度的练习题。

    Args:
        db: 数据库。
        top: 返回前 N 个薄弱点。

    Returns:
        :class:`WeakPointPush` 列表（最薄弱在前）。
    """
    rows = db.query_all("SELECT id, name FROM knowledge_tags")
    pushes: list[WeakPointPush] = []
    for r in rows:
        kid = int(r["id"])
        qids = knowledge_crud.questions_for_knowledge(db, kid)
        if not qids:
            continue
        mastery = _kn_mastery(db, kid)
        level = mastery_level(mastery)
        if level == "green":
            continue
        count = 5 if level == "red" else 3
        recommended = _recommend_questions(db, kid, count=count)
        suggestion = (
            f"掌握度仅 {mastery:.0%}，建议先做 {len(recommended)} 道基础题打牢基础。"
            if level == "red"
            else f"掌握度 {mastery:.0%}，建议做 {len(recommended)} 道提高题巩固。"
        )
        pushes.append(
            WeakPointPush(
                knowledge_id=kid, name=str(r["name"]), mastery=mastery, level=level,
                recommended_question_ids=recommended, suggestion=suggestion,
            )
        )
    pushes.sort(key=lambda p: p.mastery)
    return pushes[:top]


def recommend_path(db: Database, knowledge_id: int) -> list[str]:
    """从薄弱点出发推荐学习路径（前置知识 → 当前 → 后续）。

    Args:
        db: 数据库。
        knowledge_id: 目标知识点 id。

    Returns:
        知识点名称的有序路径列表。
    """
    target = knowledge_crud.get(db, knowledge_id)
    if target is None:
        return []
    # 前置：沿 parent 链向上。
    prereqs: list[str] = []
    cursor = target
    seen: set[int] = set()
    while cursor.parent_id is not None and cursor.parent_id not in seen:
        seen.add(cursor.parent_id)
        parent = knowledge_crud.get(db, cursor.parent_id)
        if parent is None:
            break
        prereqs.insert(0, parent.name)
        cursor = parent
    # 后续：直接子节点。
    children = [c.name for c in knowledge_crud.list_children(db, knowledge_id)]
    return [*prereqs, target.name, *children]
