"""apex-tags — Project Apex 标签体系。

自由标签 + 系统标签 + 智能标签：灵活组织题目，快速筛选。

典型用法::

    from apex_tags import TagManager, generate_smart_tags, filter_by_tags
    mgr = TagManager(db)
    mgr.seed_system_tags()
    t = mgr.create_tag("我的专题", color="#ff0000")
    mgr.add_tag_to_question(question_id=1, tag_id=t.id)
"""

from __future__ import annotations

from .exceptions import (
    DuplicateTagError,
    InvalidFilterError,
    SystemTagProtectedError,
    TagError,
    TagNotFoundError,
)
from .filter import filter_by_tags, search_tags, tag_cloud, tag_usage_stats
from .manager import TagManager
from .models import SmartTagResult, TagCloudEntry, TagStats
from .smart_tags import (
    SMART_TAGS,
    generate_smart_tag,
    generate_smart_tags,
    smart_tag_names,
)
from .system_tags import SYSTEM_TAGS, get_system_tags, is_system_tag

__all__ = [
    "DuplicateTagError",
    "InvalidFilterError",
    "SMART_TAGS",
    "SYSTEM_TAGS",
    "SmartTagResult",
    "SystemTagProtectedError",
    "TagCloudEntry",
    "TagError",
    "TagManager",
    "TagNotFoundError",
    "TagStats",
    "filter_by_tags",
    "generate_smart_tag",
    "generate_smart_tags",
    "get_system_tags",
    "is_system_tag",
    "search_tags",
    "smart_tag_names",
    "tag_cloud",
    "tag_usage_stats",
]

__version__ = "0.1.0"
