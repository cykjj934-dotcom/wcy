"""成就定义（30+ 个，覆盖连胜/题量/分类精通/质量/探索/稀有六大类）。"""

from __future__ import annotations

from .models import AchievementDef, Rarity

_R = Rarity

ACHIEVEMENTS: list[AchievementDef] = [
    # ---- 连胜类 ----
    AchievementDef("streak_3", "初出茅庐", "连续学习 3 天", "🌱", _R.COMMON, "连胜", "streak", 3),
    AchievementDef("streak_7", "七日连斩", "连续学习 7 天", "🔥", _R.RARE, "连胜", "streak", 7),
    AchievementDef("streak_30", "月度战士", "连续学习 30 天", "💪", _R.EPIC, "连胜", "streak", 30),
    AchievementDef("streak_100", "百日传说", "连续学习 100 天", "🏔️", _R.LEGENDARY, "连胜", "streak", 100),
    AchievementDef("streak_365", "年度传奇", "连续学习 365 天", "👑", _R.LEGENDARY, "连胜", "streak", 365),
    # ---- 题量类 ----
    AchievementDef("q_10", "十题新手", "完成 10 题", "✏️", _R.COMMON, "题量", "total_questions", 10),
    AchievementDef("q_100", "百题斩", "完成 100 题", "⚔️", _R.RARE, "题量", "total_questions", 100),
    AchievementDef("q_1000", "千题王", "完成 1000 题", "🛡️", _R.EPIC, "题量", "total_questions", 1000),
    AchievementDef("q_10000", "万题库", "完成 10000 题", "🌊", _R.LEGENDARY, "题量", "total_questions", 10000),
    # ---- 分类精通类 ----
    AchievementDef("cat_func", "函数大师", "函数类题 100 道", "📈", _R.RARE, "分类精通", "cat:函数", 100),
    AchievementDef("cat_geo", "几何达人", "立体几何 100 道", "📐", _R.RARE, "分类精通", "cat:立体几何", 100),
    AchievementDef("cat_tri", "三角专家", "三角类题 100 道", "📊", _R.RARE, "分类精通", "cat:三角函数", 100),
    AchievementDef("cat_all", "全能选手", "所有分类都 ≥ 50 道", "🎯", _R.EPIC, "分类精通", "all_categories_min", 50),
    # ---- 质量类 ----
    AchievementDef("perfect_20", "完美主义者", "连续 20 题全对", "💯", _R.EPIC, "质量", "perfect_streak", 20),
    AchievementDef("wrong_master", "错题终结者", "把一道错题连对 5 次", "🔄", _R.RARE, "质量", "wrong_mastered", 1),
    AchievementDef("good_collect", "好题收藏家", "收藏 50 道好题", "💎", _R.RARE, "质量", "good_collected", 50),
    AchievementDef("socratic_50", "深度思考者", "使用苏格拉底模式 50 次", "🧠", _R.EPIC, "质量", "socratic_count", 50),
    # ---- 探索类 ----
    AchievementDef("links_100", "知识织网者", "建立 100 个双向链接", "🕸️", _R.EPIC, "探索", "links_created", 100),
    AchievementDef("graph_10", "图谱探险家", "查看知识图谱 10 次", "🗺️", _R.RARE, "探索", "graph_views", 10),
    AchievementDef("feynman_20", "费曼实践者", "费曼输出 20 次", "🎓", _R.RARE, "探索", "feynman_count", 20),
    AchievementDef("review_10", "复盘大师", "完成 10 次周总结", "📝", _R.EPIC, "探索", "weekly_reviews", 10),
    # ---- 稀有成就（时间/单日行为，布尔指标）----
    AchievementDef("late_scholar", "凌晨学者", "凌晨 2-5 点学习", "🌌", _R.RARE, "稀有", "late_night", 1),
    AchievementDef("early_bird", "早起鸟儿", "早上 6 点前学习", "🐦", _R.RARE, "稀有", "early_bird", 1),
    AchievementDef("night_owl", "夜猫子", "凌晨 1 点后学习", "🦉", _R.RARE, "稀有", "night_owl", 1),
    AchievementDef("marathon", "马拉松", "单日学习 4 小时以上", "🏃", _R.EPIC, "稀有", "study_hours_today", 4),
    # ---- XP / 正确数 / 等级 ----
    AchievementDef("xp_1000", "崭露头角", "累计获得 1000 XP", "⭐", _R.COMMON, "成长", "total_xp", 1000),
    AchievementDef("xp_5000", "勤学不辍", "累计获得 5000 XP", "✨", _R.RARE, "成长", "total_xp", 5000),
    AchievementDef("xp_10000", "学识渊博", "累计获得 10000 XP", "🌟", _R.EPIC, "成长", "total_xp", 10000),
    AchievementDef("correct_100", "百发百中", "累计答对 100 题", "🎯", _R.RARE, "成长", "total_correct", 100),
    AchievementDef("correct_1000", "神枪手", "累计答对 1000 题", "🏹", _R.EPIC, "成长", "total_correct", 1000),
    AchievementDef("level_50", "登峰造极", "达到 50 级", "🏆", _R.LEGENDARY, "成长", "level", 50),
    AchievementDef("review_500", "复习达人", "累计复习 500 次", "🔁", _R.RARE, "成长", "reviews_done", 500),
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
