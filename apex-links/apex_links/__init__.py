"""apex-links — Project Apex 双向链接系统。

类似 Obsidian/RemNote 的题目互链：单行存储、反向链接自动可见、四维度强度
计算、基于相似度的关联推荐。

典型用法::

    from apex_links import LinkManager, suggest_links
    mgr = LinkManager(db)
    mgr.add_link(1, 2, "变式", strength=0.8)
    backlinks = mgr.get_links(2, direction="incoming")   # 题2的反向链接
"""

from __future__ import annotations

from .exceptions import (
    DuplicateLinkError,
    InvalidLinkTypeError,
    LinkError,
    LinkNotFoundError,
    SelfLinkError,
)
from .manager import LinkManager, LinkView
from .strength import (
    StrengthBreakdown,
    category_similarity,
    compute_strength,
    compute_strength_from_db,
    difficulty_closeness,
    jaccard,
    knowledge_overlap,
    method_similarity,
    question_features,
)
from .suggestions import SuggestedLink, confirm_suggestion, suggest_links
from .types import LinkType, all_link_types, coerce_link_type, inverse_type

__all__ = [
    "DuplicateLinkError",
    "InvalidLinkTypeError",
    "LinkError",
    "LinkManager",
    "LinkNotFoundError",
    "LinkType",
    "LinkView",
    "SelfLinkError",
    "StrengthBreakdown",
    "SuggestedLink",
    "all_link_types",
    "category_similarity",
    "coerce_link_type",
    "compute_strength",
    "compute_strength_from_db",
    "confirm_suggestion",
    "difficulty_closeness",
    "inverse_type",
    "jaccard",
    "knowledge_overlap",
    "method_similarity",
    "question_features",
    "suggest_links",
]

__version__ = "0.1.0"
