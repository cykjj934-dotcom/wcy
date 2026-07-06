"""系统标签定义（内置常用标签，不可删除）。"""

from __future__ import annotations

# (名称, 颜色, 分组)
SYSTEM_TAGS: list[dict[str, str]] = [
    # 质量类
    {"name": "经典题", "color": "#E63946", "group": "质量"},
    {"name": "易错题", "color": "#FCBF49", "group": "质量"},
    {"name": "好题", "color": "#F77F00", "group": "质量"},
    {"name": "母题", "color": "#D62828", "group": "质量"},
    {"name": "陷阱题", "color": "#EAE2B7", "group": "质量"},
    # 来源类
    {"name": "高考真题", "color": "#06D6A0", "group": "来源"},
    {"name": "模拟题", "color": "#118AB2", "group": "来源"},
    {"name": "竞赛题", "color": "#EF476F", "group": "来源"},
    # 题型类
    {"name": "选择题", "color": "#8AC926", "group": "题型"},
    {"name": "填空题", "color": "#1982C4", "group": "题型"},
    {"name": "解答题", "color": "#6A4C93", "group": "题型"},
    {"name": "证明题", "color": "#FF595E", "group": "题型"},
]

SYSTEM_TAG_NAMES: frozenset[str] = frozenset(t["name"] for t in SYSTEM_TAGS)


def get_system_tags() -> list[dict[str, str]]:
    """返回系统标签定义（拷贝）。"""
    return [dict(t) for t in SYSTEM_TAGS]


def is_system_tag(name: str) -> bool:
    """判断某标签名是否为不可删除的系统标签。"""
    return name in SYSTEM_TAG_NAMES
