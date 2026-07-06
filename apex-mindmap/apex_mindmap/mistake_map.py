"""错题思维导图。

错题分布：按分类/知识点组织错题，显示每个环节的错题数与错误率，高亮最薄弱的环节，
一眼看出哪里错得最多。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_mistakes import mistake_question_ids, wrong_count

from .builders import accuracy_of_questions, node_for_question
from .models import Mindmap, MindmapKind, MindNode


def generate_mistake_mindmap(db: Database) -> Mindmap:
    """生成错题分布思维导图。

    Args:
        db: 数据库。

    Returns:
        :class:`Mindmap`（kind=MISTAKE）；错题最多的分类高亮 ⚠️。
    """
    root = MindNode(label="错题分布")
    qids = mistake_question_ids(db)

    by_category: dict[str, list[int]] = {}
    for qid in qids:
        q = questions_crud.get(db, qid)
        category = (q.category if q else "") or "未分类"
        by_category.setdefault(category, []).append(qid)

    # 按错题数降序，最多的在前。
    ordered = sorted(by_category.items(), key=lambda kv: len(kv[1]), reverse=True)
    root.question_count = len(qids)

    for rank, (category, cat_qids) in enumerate(ordered):
        total_wrong = sum(wrong_count(db, qid) for qid in cat_qids)
        accuracy = accuracy_of_questions(db, cat_qids)
        label = ("⚠️ " if rank == 0 else "") + category
        cat_node = MindNode(
            label=label, question_count=len(cat_qids), accuracy=accuracy,
            meta={"wrong_attempts": total_wrong,
                  "error_rate": round(1 - accuracy, 4) if accuracy is not None else None},
        )
        for qid in cat_qids:
            q = questions_crud.get(db, qid)
            if q is None:
                continue
            leaf = node_for_question(db, q)
            wc = wrong_count(db, qid)
            leaf.label = f"{leaf.label}（错{wc}次）"
            leaf.meta["wrong_count"] = wc
            cat_node.add_child(leaf)
        root.add_child(cat_node)

    return Mindmap(root=root, title="错题分布思维导图", kind=MindmapKind.MISTAKE)
