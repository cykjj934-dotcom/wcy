"""内置成就定义。

涵盖连胜、题量、分类精通、特殊成就四大类，共 30+ 个，每个含名称、描述、
图标、稀有度与奖励 XP。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import gamify
from apex_db.models import Achievement

# condition_type: streak / questions / xp / correct / category / special
ACHIEVEMENTS: list[dict[str, Any]] = [
    # 连胜类
    {"name": "初出茅庐", "description": "连续学习 3 天", "icon": "🌱",
     "condition_type": "streak", "condition_value": 3, "xp_reward": 30, "rarity": "common"},
    {"name": "连斩七日", "description": "连续学习 7 天", "icon": "🔥",
     "condition_type": "streak", "condition_value": 7, "xp_reward": 70, "rarity": "rare"},
    {"name": "坚持不懈", "description": "连续学习 30 天", "icon": "💪",
     "condition_type": "streak", "condition_value": 30, "xp_reward": 300, "rarity": "epic"},
    {"name": "百日筑基", "description": "连续学习 100 天", "icon": "🏔️",
     "condition_type": "streak", "condition_value": 100, "xp_reward": 1000, "rarity": "legendary"},
    # 题量类
    {"name": "小试牛刀", "description": "累计完成 100 题", "icon": "✏️",
     "condition_type": "questions", "condition_value": 100, "xp_reward": 50, "rarity": "common"},
    {"name": "百题斩", "description": "累计完成 500 题", "icon": "⚔️",
     "condition_type": "questions", "condition_value": 500, "xp_reward": 200, "rarity": "rare"},
    {"name": "千锤百炼", "description": "累计完成 1000 题", "icon": "🛡️",
     "condition_type": "questions", "condition_value": 1000, "xp_reward": 500, "rarity": "epic"},
    {"name": "题海无涯", "description": "累计完成 5000 题", "icon": "🌊",
     "condition_type": "questions", "condition_value": 5000, "xp_reward": 2000, "rarity": "legendary"},
    # 经验/等级类
    {"name": "崭露头角", "description": "累计获得 1000 XP", "icon": "⭐",
     "condition_type": "xp", "condition_value": 1000, "xp_reward": 100, "rarity": "common"},
    {"name": "学识渊博", "description": "累计获得 10000 XP", "icon": "🌟",
     "condition_type": "xp", "condition_value": 10000, "xp_reward": 500, "rarity": "epic"},
    # 正确率类
    {"name": "百发百中", "description": "累计答对 100 题", "icon": "🎯",
     "condition_type": "correct", "condition_value": 100, "xp_reward": 80, "rarity": "rare"},
    {"name": "神枪手", "description": "累计答对 1000 题", "icon": "🏹",
     "condition_type": "correct", "condition_value": 1000, "xp_reward": 600, "rarity": "epic"},
    # 分类精通类
    {"name": "函数大师", "description": "函数分类完成 100 题", "icon": "📈",
     "condition_type": "category", "condition_value": 100, "xp_reward": 150, "rarity": "rare"},
    {"name": "几何专家", "description": "立体几何 + 解析几何完成 100 题", "icon": "📐",
     "condition_type": "category", "condition_value": 100, "xp_reward": 150, "rarity": "rare"},
    {"name": "数列达人", "description": "数列分类完成 80 题", "icon": "🔢",
     "condition_type": "category", "condition_value": 80, "xp_reward": 120, "rarity": "rare"},
    {"name": "导数王者", "description": "导数分类完成 120 题", "icon": "🧮",
     "condition_type": "category", "condition_value": 120, "xp_reward": 180, "rarity": "epic"},
    {"name": "三角宗师", "description": "三角函数完成 100 题", "icon": "📊",
     "condition_type": "category", "condition_value": 100, "xp_reward": 150, "rarity": "rare"},
    {"name": "概率统计能手", "description": "概率统计完成 80 题", "icon": "🎲",
     "condition_type": "category", "condition_value": 80, "xp_reward": 120, "rarity": "rare"},
    # 特殊成就
    {"name": "夜猫子", "description": "在凌晨 0-5 点学习", "icon": "🦉",
     "condition_type": "special", "condition_value": 1, "xp_reward": 50, "rarity": "rare"},
    {"name": "早起鸟", "description": "在清晨 5-7 点学习", "icon": "🐦",
     "condition_type": "special", "condition_value": 1, "xp_reward": 50, "rarity": "rare"},
    {"name": "马拉松", "description": "单日连续学习 7 小时", "icon": "🏃",
     "condition_type": "special", "condition_value": 25200, "xp_reward": 300, "rarity": "epic"},
    {"name": "完美一天", "description": "单日达成每日目标", "icon": "✅",
     "condition_type": "special", "condition_value": 1, "xp_reward": 40, "rarity": "common"},
    {"name": "知错能改", "description": "重做 50 道错题并答对", "icon": "🔄",
     "condition_type": "special", "condition_value": 50, "xp_reward": 100, "rarity": "rare"},
    {"name": "一题多解", "description": "为同一题记录 3 种以上解法", "icon": "💡",
     "condition_type": "special", "condition_value": 3, "xp_reward": 60, "rarity": "rare"},
    {"name": "费曼讲师", "description": "完成 20 次费曼输出", "icon": "🎓",
     "condition_type": "special", "condition_value": 20, "xp_reward": 120, "rarity": "epic"},
    {"name": "织网者", "description": "建立 100 条知识链接", "icon": "🕸️",
     "condition_type": "special", "condition_value": 100, "xp_reward": 150, "rarity": "epic"},
    {"name": "复盘大师", "description": "完成 10 次周复盘", "icon": "📝",
     "condition_type": "special", "condition_value": 10, "xp_reward": 200, "rarity": "epic"},
    {"name": "母题猎人", "description": "收集 20 道母题", "icon": "🏆",
     "condition_type": "special", "condition_value": 20, "xp_reward": 180, "rarity": "epic"},
    {"name": "满分信仰", "description": "单日正确率 100%（≥10 题）", "icon": "💯",
     "condition_type": "special", "condition_value": 1, "xp_reward": 80, "rarity": "rare"},
    {"name": "登峰造极", "description": "达到 50 级", "icon": "👑",
     "condition_type": "xp", "condition_value": 50, "xp_reward": 1000, "rarity": "legendary"},
]


def get_achievements() -> list[dict[str, Any]]:
    """返回内置成就定义。"""
    return [dict(a) for a in ACHIEVEMENTS]


def seed_achievements(db: Database) -> int:
    """把成就定义写入数据库（幂等），返回新插入数量。"""
    inserted = 0
    for a in ACHIEVEMENTS:
        new_id = gamify.create_achievement(
            db,
            Achievement(
                name=a["name"],
                description=a["description"],
                icon=a["icon"],
                condition_type=a["condition_type"],
                condition_value=int(a["condition_value"]),
                xp_reward=int(a["xp_reward"]),
                rarity=a["rarity"],
            ),
        )
        if new_id:
            inserted += 1
    return inserted


def to_records() -> list[dict[str, Any]]:
    """导出为可序列化记录（用于资源包/JSON）。"""
    return get_achievements()
