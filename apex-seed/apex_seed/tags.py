"""内置系统标签。

分为质量类、难度类、方法类、来源类四组，共 30+ 个。系统标签不可删除，
用户可选择使用。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Tag

# (名称, 颜色, 分组)
SYSTEM_TAGS: list[dict[str, str]] = [
    # 质量类
    {"name": "经典题", "color": "#E63946", "group": "质量"},
    {"name": "母题", "color": "#D62828", "group": "质量"},
    {"name": "好题", "color": "#F77F00", "group": "质量"},
    {"name": "易错题", "color": "#FCBF49", "group": "质量"},
    {"name": "陷阱题", "color": "#EAE2B7", "group": "质量"},
    # 难度类
    {"name": "送分题", "color": "#90BE6D", "group": "难度"},
    {"name": "基础题", "color": "#43AA8B", "group": "难度"},
    {"name": "中档题", "color": "#4D908E", "group": "难度"},
    {"name": "压轴题", "color": "#577590", "group": "难度"},
    # 方法类
    {"name": "数形结合", "color": "#277DA1", "group": "方法"},
    {"name": "分类讨论", "color": "#4361EE", "group": "方法"},
    {"name": "换元法", "color": "#3A0CA3", "group": "方法"},
    {"name": "构造法", "color": "#7209B7", "group": "方法"},
    {"name": "分离参数", "color": "#B5179E", "group": "方法"},
    {"name": "整体代换", "color": "#560BAD", "group": "方法"},
    {"name": "特殊值法", "color": "#480CA8", "group": "方法"},
    {"name": "放缩法", "color": "#3F37C9", "group": "方法"},
    # 来源类
    {"name": "高考真题", "color": "#06D6A0", "group": "来源"},
    {"name": "模拟题", "color": "#118AB2", "group": "来源"},
    {"name": "课本例题", "color": "#073B4C", "group": "来源"},
    {"name": "竞赛题", "color": "#EF476F", "group": "来源"},
    # 题型类
    {"name": "选择题", "color": "#8AC926", "group": "题型"},
    {"name": "填空题", "color": "#1982C4", "group": "题型"},
    {"name": "解答题", "color": "#6A4C93", "group": "题型"},
    {"name": "证明题", "color": "#FF595E", "group": "题型"},
    # 状态类
    {"name": "待复习", "color": "#FFCA3A", "group": "状态"},
    {"name": "已掌握", "color": "#52A675", "group": "状态"},
    {"name": "需精练", "color": "#FF924C", "group": "状态"},
    {"name": "收藏", "color": "#F4A261", "group": "状态"},
    {"name": "重点", "color": "#E76F51", "group": "状态"},
    {"name": "考前必看", "color": "#9B2226", "group": "状态"},
]

# 系统标签名集合，供「不可删除」判断使用。
SYSTEM_TAG_NAMES: frozenset[str] = frozenset(t["name"] for t in SYSTEM_TAGS)


def get_system_tags() -> list[dict[str, str]]:
    """返回内置系统标签定义。"""
    return [dict(t) for t in SYSTEM_TAGS]


def is_system_tag(name: str) -> bool:
    """判断某标签名是否为不可删除的系统标签。"""
    return name in SYSTEM_TAG_NAMES


def seed_tags(db: Database) -> dict[str, int]:
    """把系统标签写入数据库（幂等），并把分组信息记入系统配置。

    Returns:
        ``{标签名: tag_id}`` 映射。
    """
    name_to_id: dict[str, int] = {}
    with db.transaction() as conn:
        for tag in SYSTEM_TAGS:
            cur = conn.execute(
                "INSERT OR IGNORE INTO tags (name, color) VALUES (?, ?)",
                (tag["name"], tag["color"]),
            )
            if cur.rowcount > 0:
                name_to_id[tag["name"]] = int(cur.lastrowid)
    # 回填已存在标签的 id
    for tag in SYSTEM_TAGS:
        if tag["name"] not in name_to_id:
            row = db.query_one("SELECT id FROM tags WHERE name = ?", (tag["name"],))
            if row:
                name_to_id[tag["name"]] = int(row["id"])
    reviews_crud.set_config(db, "system_tags_seeded", "1")
    return name_to_id


def to_records() -> list[dict[str, Any]]:
    """导出为可序列化的标签记录（用于资源包/JSON）。"""
    return get_system_tags()
