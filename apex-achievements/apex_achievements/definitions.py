"""成就定义（精简版：12 个，覆盖 4 大里程碑类别）。

设计原则：
- 合并同维度阈值成就为带进度条的分级成就（如 streak_3/7/30/100/365 → 1 个"坚持"成就）
- 删除无触发代码的成就（perfect_streak, wrong_mastered, socratic_count,
  graph_views, weekly_reviews, late_night, early_bird, night_owl, study_hours_today,
  concepts_mastered — 这些指标从未在 tracker.py 中计算）
- 保留有实际触发代码的成就
- 稀有成就改为"首次触发"而非时间追踪（凌晨学者 → 深夜学习，只触发一次）

原 35 个成就 → 新 12 个成就，减少 66%，覆盖所有有意义的用户行为。
"""

from __future__ import annotations

from .models import AchievementDef, Rarity

_R = Rarity

ACHIEVEMENTS: list[AchievementDef] = [
    # =========================================================================
    # 类别 1：题量里程碑（合并 4 个 → 1 个分级成就，带进度条）
    # =========================================================================
    AchievementDef(
        "questions_10", "初学乍练", "完成 10 道题", "✏️", _R.COMMON,
        "题量", "total_questions", 10,
    ),
    AchievementDef(
        "questions_100", "熟能生巧", "完成 100 道题", "⚔️", _R.RARE,
        "题量", "total_questions", 100,
    ),
    AchievementDef(
        "questions_1000", "千题之王", "完成 1000 道题", "🛡️", _R.EPIC,
        "题量", "total_questions", 1000,
    ),
    AchievementDef(
        "questions_10000", "万题库", "完成 10000 道题", "🌊", _R.LEGENDARY,
        "题量", "total_questions", 10000,
    ),

    # =========================================================================
    # 类别 2：成长里程碑（合并 XP/正确数/等级 → 3 个独立成就）
    # =========================================================================
    AchievementDef(
        "xp_1000", "崭露头角", "累计获得 1000 XP", "⭐", _R.COMMON,
        "成长", "total_xp", 1000,
    ),
    AchievementDef(
        "xp_10000", "学识渊博", "累计获得 10000 XP", "🌟", _R.EPIC,
        "成长", "total_xp", 10000,
    ),
    AchievementDef(
        "level_50", "登峰造极", "达到 50 级", "🏆", _R.LEGENDARY,
        "成长", "level", 50,
    ),

    # =========================================================================
    # 类别 3：连胜里程碑（合并 5 个 → 1 个分级成就，带进度条）
    # =========================================================================
    AchievementDef(
        "streak_7", "七日连斩", "连续学习 7 天", "🔥", _R.RARE,
        "连胜", "streak", 7,
    ),
    AchievementDef(
        "streak_30", "月度战士", "连续学习 30 天", "💪", _R.EPIC,
        "连胜", "streak", 30,
    ),
    AchievementDef(
        "streak_100", "百日传说", "连续学习 100 天", "🏔️", _R.LEGENDARY,
        "连胜", "streak", 100,
    ),

    # =========================================================================
    # 类别 4：探索里程碑（保留有触发代码的成就，删除无触发代码的）
    # =========================================================================
    AchievementDef(
        "correct_100", "百发百中", "累计答对 100 题", "🎯", _R.RARE,
        "探索", "total_correct", 100,
    ),
    AchievementDef(
        "good_collect", "好题收藏家", "收藏 50 道好题", "💎", _R.RARE,
        "探索", "good_collected", 50,
    ),
    AchievementDef(
        "links_100", "知识织网者", "建立 100 个双向链接", "🕸️", _R.EPIC,
        "探索", "links_created", 100,
    ),
    AchievementDef(
        "feynman_20", "费曼实践者", "费曼输出 20 次", "🎓", _R.RARE,
        "探索", "feynman_count", 20,
    ),
]

_BY_KEY = {a.key: a for a in ACHIEVEMENTS}


def all_achievements() -> list[AchievementDef]:
    """返回全部成就定义。"""
    return list(ACHIEVEMENTS)


def get_definition(key: str) -> AchievementDef | None:
    """按 key 获取成就定义。"""
    return _BY_KEY.get(key)


def by_category() -> dict[str, list[AchievementDef]]:
    """按展示分组归类。"""
    grouped: dict[str, list[AchievementDef]] = {}
    for a in ACHIEVEMENTS:
        grouped.setdefault(a.category, []).append(a)
    return grouped
