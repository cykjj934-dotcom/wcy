"""思维导图节点构建的共享底层逻辑。

负责从数据库构建带掌握度/正确率/题数统计的节点，供各类思维导图复用。掌握度复用
apex-graph，正确率来自 attempts。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import KnowledgeTag, Question
from apex_graph import knowledge_mastery as _kn_mastery
from apex_graph import mastery_color
from apex_graph import question_mastery as _q_mastery

from .models import MindNode

# 每个知识点下展开的题目叶子上限（避免全库导图过大）。
DEFAULT_MAX_QUESTIONS = 12


def mastery_of_questions(db: Database, question_ids: list[int]) -> float | None:
    """一组题目的平均掌握度（0-1）；无题返回 None。"""
    if not question_ids:
        return None
    scores = [_q_mastery(db, qid) for qid in question_ids]
    return round(sum(scores) / len(scores), 4)


def accuracy_of_questions(db: Database, question_ids: list[int]) -> float | None:
    """一组题目中「有作答记录」者的平均正确率；都没作答返回 None。"""
    accs: list[float] = []
    for qid in question_ids:
        total = db.query_one(
            "SELECT COUNT(*) AS n FROM attempts WHERE question_id = ?", (qid,)
        )
        if total and int(total["n"]) > 0:
            accs.append(attempts_crud.accuracy_for_question(db, qid))
    if not accs:
        return None
    return round(sum(accs) / len(accs), 4)


def node_for_question(db: Database, question: Question) -> MindNode:
    """构建题目叶子节点。"""
    qid = question.id
    mastery = _q_mastery(db, qid) if qid is not None else None
    accuracy = accuracy_of_questions(db, [qid]) if qid is not None else None
    label = question.content[:24] + ("…" if len(question.content) > 24 else "")
    return MindNode(
        label=label, mastery=mastery, color=mastery_color(mastery) if mastery is not None else "",
        question_count=1, accuracy=accuracy, question_id=qid,
    )


def node_for_knowledge(
    db: Database,
    tag: KnowledgeTag,
    siblings: list[KnowledgeTag],
    *,
    with_questions: bool = True,
    max_questions: int = DEFAULT_MAX_QUESTIONS,
) -> MindNode:
    """构建知识点节点（递归子知识点 + 题目叶子）。

    Args:
        db: 数据库。
        tag: 当前知识点。
        siblings: 同分类的全部知识点（用于查找子节点，避免重复查库）。
        with_questions: 是否展开题目叶子。
        max_questions: 每个知识点展开的题目上限。
    """
    qids = knowledge_crud.questions_for_knowledge(db, tag.id) if tag.id is not None else []
    mastery = _kn_mastery(db, tag.id) if tag.id is not None else None
    node = MindNode(
        label=tag.name,
        mastery=mastery,
        color=mastery_color(mastery) if mastery is not None else "",
        question_count=len(qids),
        accuracy=accuracy_of_questions(db, qids),
        knowledge_id=tag.id,
    )
    # 子知识点。
    for child_tag in [t for t in siblings if t.parent_id == tag.id]:
        node.add_child(node_for_knowledge(
            db, child_tag, siblings, with_questions=with_questions, max_questions=max_questions
        ))
    # 题目叶子。
    if with_questions:
        for qid in qids[:max_questions]:
            q = questions_crud.get(db, qid)
            if q is not None:
                node.add_child(node_for_question(db, q))
    return node


def category_question_ids(db: Database, category: str) -> list[int]:
    """某一级分类下的全部题目 id。"""
    rows = db.query_all("SELECT id FROM questions WHERE category = ? ORDER BY id", (category,))
    return [int(r["id"]) for r in rows]


def node_for_category(
    db: Database, category: str, *, with_questions: bool = True
) -> MindNode:
    """构建一级分类节点（其下挂顶层知识点子树）。"""
    qids = category_question_ids(db, category)
    node = MindNode(
        label=category,
        mastery=mastery_of_questions(db, qids),
        color="",
        question_count=len(qids),
        accuracy=accuracy_of_questions(db, qids),
    )
    if node.mastery is not None:
        node.color = mastery_color(node.mastery)
    tags = knowledge_crud.list_by_category(db, category)
    tag_ids = {x.id for x in tags}
    roots = [t for t in tags if t.parent_id is None or t.parent_id not in tag_ids]
    for tag in roots:
        knode = node_for_knowledge(db, tag, tags, with_questions=with_questions)
        if tag.name == category:
            # 知识点根名与分类同名 → 合并子节点，避免「函数 → 函数」冗余层级。
            node.children.extend(knode.children)
        else:
            node.add_child(knode)
    return node


def all_categories(db: Database) -> list[str]:
    """题库中出现的全部一级分类（去重、按字母序）。"""
    rows = db.query_all(
        "SELECT DISTINCT category FROM questions WHERE category != '' ORDER BY category"
    )
    return [str(r["category"]) for r in rows]
