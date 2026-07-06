"""成就追踪：解锁条件检测、解锁、进度查询。

成就定义持久化到 apex-db 的 ``achievements`` 表（以名称为唯一标识），解锁状态
存于该表的 ``is_unlocked`` 字段。检测时把用户各项指标汇总为 context 后逐条评估。
"""

from __future__ import annotations

import math
from datetime import datetime

from apex_db import Database
from apex_db.crud import gamify
from apex_db.models import Achievement

from .definitions import ACHIEVEMENTS, all_achievements
from .models import AchievementDef, AchievementProgress, Rarity, UnlockResult

# 十大一级分类（用于 all_categories_min）。
_CATEGORIES = [
    "函数", "三角函数", "数列", "不等式", "立体几何",
    "解析几何", "概率统计", "导数", "向量", "集合与逻辑",
]


class AchievementTracker:
    """成就追踪器。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    def seed(self) -> int:
        """把成就定义写入数据库（幂等），返回新插入数量。"""
        inserted = 0
        for a in ACHIEVEMENTS:
            new_id = gamify.create_achievement(self._db, Achievement(
                name=a.name, description=a.description, icon=a.icon,
                condition_type=a.category, condition_value=int(a.threshold),
                xp_reward=a.xp_reward, rarity=a.rarity.value,
            ))
            if new_id:
                inserted += 1
        return inserted

    def build_context(self, **extra: float) -> dict[str, float]:
        """从数据库汇总用户指标，叠加调用方提供的额外指标（如 feynman_count）。

        Returns:
            指标 context（成就评估用）。
        """
        stats = gamify.get_stats(self._db)
        total_xp = stats.total_xp
        ctx: dict[str, float] = {
            "streak": stats.current_streak,
            "longest_streak": stats.longest_streak,
            "total_questions": stats.total_questions,
            "total_correct": stats.total_correct,
            "total_xp": total_xp,
            "level": math.floor(math.sqrt(total_xp / 100)) + 1,
            "links_created": self._count("links"),
            "reviews_done": self._sum_reviews(),
        }
        # 分类计数（已作答的不同题目数）。
        cat_rows = self._db.query_all(
            "SELECT q.category AS c, COUNT(DISTINCT a.question_id) AS n "
            "FROM attempts a JOIN questions q ON q.id = a.question_id "
            "WHERE q.category != '' GROUP BY q.category"
        )
        cat_counts = {r["c"]: int(r["n"]) for r in cat_rows}
        for c in _CATEGORIES:
            ctx[f"cat:{c}"] = cat_counts.get(c, 0)
        ctx["all_categories_min"] = min(cat_counts.get(c, 0) for c in _CATEGORIES)
        # 收藏好题数（带"好题"标签）。
        ctx["good_collected"] = self._count_tagged("好题")
        ctx.update(extra)
        return ctx

    def check_and_unlock(self, context: dict[str, float]) -> list[UnlockResult]:
        """检测并解锁满足条件的成就，返回本次新解锁列表。"""
        unlocked_names = self._unlocked_names()
        results: list[UnlockResult] = []
        for a in ACHIEVEMENTS:
            if a.name in unlocked_names:
                continue
            if self._evaluate(a, context):
                if self._unlock(a):
                    results.append(UnlockResult(
                        key=a.key, name=a.name, rarity=a.rarity, xp_reward=a.xp_reward
                    ))
        return results

    def progress(self, context: dict[str, float]) -> list[AchievementProgress]:
        """返回所有成就的进度（含已解锁）。"""
        unlocked_names = self._unlocked_names()
        out: list[AchievementProgress] = []
        for a in all_achievements():
            current = float(context.get(a.metric, 0))
            out.append(AchievementProgress(
                key=a.key, name=a.name, icon=a.icon, rarity=a.rarity,
                category=a.category, unlocked=a.name in unlocked_names,
                current=current, threshold=a.threshold,
            ))
        return out

    def near_completion(self, context: dict[str, float], *, top: int = 5) -> list[AchievementProgress]:
        """返回最接近解锁（进度最高但未解锁）的成就。"""
        pending = [p for p in self.progress(context) if not p.unlocked and p.progress < 1.0]
        pending.sort(key=lambda p: p.progress, reverse=True)
        return pending[:top]

    def recent_unlocked(self, limit: int = 10) -> list[Achievement]:
        """最近解锁的成就。"""
        rows = self._db.query_all(
            "SELECT * FROM achievements WHERE is_unlocked = 1 "
            "ORDER BY unlocked_at DESC LIMIT ?",
            (limit,),
        )
        from apex_db.models import from_row

        return [a for a in (from_row(Achievement, r) for r in rows) if a is not None]

    def unlocked_count(self) -> int:
        """已解锁成就数。"""
        return len(self._unlocked_names())

    # ---- 内部 ----

    @staticmethod
    def _evaluate(a: AchievementDef, context: dict[str, float]) -> bool:
        return float(context.get(a.metric, 0)) >= a.threshold

    def _unlock(self, a: AchievementDef) -> bool:
        row = self._db.query_one("SELECT id FROM achievements WHERE name = ?", (a.name,))
        if row is None:
            # 未 seed 的成就，补插再解锁。
            self.seed()
            row = self._db.query_one("SELECT id FROM achievements WHERE name = ?", (a.name,))
        if row is None:  # pragma: no cover - 理论不可达
            return False
        return gamify.unlock_achievement(self._db, int(row["id"]))

    def _unlocked_names(self) -> set[str]:
        rows = self._db.query_all("SELECT name FROM achievements WHERE is_unlocked = 1")
        return {r["name"] for r in rows}

    def _count(self, table: str) -> int:
        row = self._db.query_one(f"SELECT COUNT(*) AS n FROM {table}")
        return int(row["n"]) if row else 0

    def _count_tagged(self, tag_name: str) -> int:
        row = self._db.query_one(
            "SELECT COUNT(*) AS n FROM question_tags qt "
            "JOIN tags t ON t.id = qt.tag_id WHERE t.name = ?",
            (tag_name,),
        )
        return int(row["n"]) if row else 0

    def _sum_reviews(self) -> int:
        row = self._db.query_one("SELECT COALESCE(SUM(review_count), 0) AS n FROM daily_records")
        return int(row["n"]) if row else 0
