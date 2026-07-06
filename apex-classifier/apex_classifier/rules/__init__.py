"""apex-classifier 本地规则库。"""

from __future__ import annotations

from .categories import CATEGORY_KEYWORDS, SUB_CATEGORY_KEYWORDS, all_categories
from .knowledge_points import KNOWLEDGE_KEYWORDS
from .methods import METHOD_KEYWORDS

__all__ = [
    "CATEGORY_KEYWORDS",
    "KNOWLEDGE_KEYWORDS",
    "METHOD_KEYWORDS",
    "SUB_CATEGORY_KEYWORDS",
    "all_categories",
]
