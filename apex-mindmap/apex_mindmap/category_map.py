"""分类思维导图。

某个一级分类的详细思维导图：更细的知识点层级、每个知识点的典型题与关联。
"""

from __future__ import annotations

from apex_db import Database

from .builders import node_for_category
from .models import Mindmap, MindmapKind


def generate_category_mindmap(db: Database, category: str) -> Mindmap:
    """生成某一级分类的思维导图。

    Args:
        db: 数据库。
        category: 一级分类名（如「函数」）。

    Returns:
        :class:`Mindmap`（kind=CATEGORY）；分类无题时根节点为空。
    """
    root = node_for_category(db, category, with_questions=True)
    return Mindmap(root=root, title=f"{category} 思维导图", kind=MindmapKind.CATEGORY)
