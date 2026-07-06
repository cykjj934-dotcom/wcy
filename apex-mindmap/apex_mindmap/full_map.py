"""全库思维导图。

整个题库的知识体系：一级分类 → 知识点 → 典型题目，每个节点显示题目数量、掌握程度
（颜色编码）与正确率。
"""

from __future__ import annotations

from apex_db import Database
from apex_graph import mastery_color

from .builders import all_categories, mastery_of_questions, node_for_category
from .models import Mindmap, MindmapKind, MindNode


def generate_full_mindmap(db: Database) -> Mindmap:
    """生成全库知识体系思维导图。

    Args:
        db: 数据库。

    Returns:
        :class:`Mindmap`（kind=FULL）。
    """
    root = MindNode(label="知识体系")
    all_qids: list[int] = []
    for category in all_categories(db):
        cat_node = node_for_category(db, category, with_questions=True)
        root.add_child(cat_node)
        from .builders import category_question_ids

        all_qids.extend(category_question_ids(db, category))

    root.question_count = len(all_qids)
    root.mastery = mastery_of_questions(db, all_qids)
    if root.mastery is not None:
        root.color = mastery_color(root.mastery)
    return Mindmap(root=root, title="全库知识体系思维导图", kind=MindmapKind.FULL)
