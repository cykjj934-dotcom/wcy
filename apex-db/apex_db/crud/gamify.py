"""游戏化数据 CRUD：用户统计、成就、每日记录。"""

from __future__ import annotations

from ..database import Database
from ..models import Achievement, DailyRecord, UserStats
from . import _engine as E


# ---------------------------------------------------------------------------
# 用户统计（单行表，id=1）
# ---------------------------------------------------------------------------


def get_stats(db: Database) -> UserStats:
    """获取用户统计；首次调用自动创建初始行。"""
    rows = E.list_rows(db, "user_stats", UserStats, order_by="id ASC", limit=1)
    if rows:
        return rows[0]
    stats = UserStats()
    new_id = E.insert(db, "user_stats", stats)
    stats.id = new_id
    return stats


def update_stats(db: Database, **changes: object) -> bool:
    """更新用户统计字段。"""
    stats = get_stats(db)
    return E.update_fields(db, "user_stats", stats.id, dict(changes))  # type: ignore[arg-type]


def add_xp(db: Database, amount: int) -> UserStats:
    """增加经验值，并按规则（每 100 XP 升一级）更新等级与今日 XP。

    使用 SQL 级原子增量防止并发竞态：两个同时的 add_xp(10) 不会互相覆盖。
    先确保 user_stats 行存在（INSERT OR IGNORE），再原子更新。
    """
    # 确保行存在（首次调用时创建默认行）
    db.execute("INSERT OR IGNORE INTO user_stats (id) VALUES (1)")

    with db.transaction() as conn:
        conn.execute(
            "UPDATE user_stats SET "
            "total_xp = total_xp + ?, "
            "today_xp = today_xp + ?, "
            "level = MAX(1, (total_xp + ?) / 100 + 1) "
            "WHERE id = 1",
            (amount, amount, amount),
        )
    return get_stats(db)


# ---------------------------------------------------------------------------
# 成就
# ---------------------------------------------------------------------------


def create_achievement(db: Database, achievement: Achievement) -> int:
    """创建成就定义，返回新 id（名称冲突时返回 0）。"""
    with db.transaction() as conn:
        data = (
            achievement.name, achievement.description, achievement.icon,
            achievement.condition_type, achievement.condition_value,
            achievement.xp_reward, achievement.rarity,
        )
        cur = conn.execute(
            "INSERT OR IGNORE INTO achievements "
            "(name, description, icon, condition_type, condition_value, xp_reward, rarity) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            data,
        )
        return int(cur.lastrowid) if cur.rowcount > 0 else 0


def get_achievement(db: Database, achievement_id: int) -> Achievement | None:
    """按 id 获取成就。"""
    return E.get_by_id(db, "achievements", Achievement, achievement_id)


def unlock_achievement(db: Database, achievement_id: int) -> bool:
    """解锁成就（标记 is_unlocked 并记录解锁时间）。"""
    return E.update_fields(
        db, "achievements", achievement_id,
        {"is_unlocked": 1, "unlocked_at": E.now_iso()},
    )


def list_achievements(db: Database, *, unlocked: bool | None = None) -> list[Achievement]:
    """列出成就，可按是否解锁过滤。"""
    if unlocked is None:
        return E.list_rows(db, "achievements", Achievement, order_by="id ASC")
    return E.list_rows(
        db, "achievements", Achievement, where="is_unlocked = ?",
        params=(int(unlocked),), order_by="id ASC",
    )


# ---------------------------------------------------------------------------
# 每日记录
# ---------------------------------------------------------------------------


def upsert_daily(db: Database, record: DailyRecord) -> int:
    """插入或累加某天的学习记录，返回记录 id。

    使用 INSERT OR REPLACE 保证原子性，避免并发插入产生重复日期行。
    """
    with db.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO daily_records "
            "(date, xp_earned, questions_done, review_count, study_duration_seconds, is_goal_achieved) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(date) DO UPDATE SET "
            "xp_earned = daily_records.xp_earned + excluded.xp_earned, "
            "questions_done = daily_records.questions_done + excluded.questions_done, "
            "review_count = daily_records.review_count + excluded.review_count, "
            "study_duration_seconds = daily_records.study_duration_seconds + excluded.study_duration_seconds, "
            "is_goal_achieved = MAX(daily_records.is_goal_achieved, excluded.is_goal_achieved)",
            (
                record.date,
                record.xp_earned,
                record.questions_done,
                record.review_count,
                record.study_duration_seconds,
                int(record.is_goal_achieved),
            ),
        )
        row_id = cur.lastrowid
    return int(row_id)


def get_daily(db: Database, date: str) -> DailyRecord | None:
    """获取某天的学习记录。"""
    rows = E.list_rows(
        db, "daily_records", DailyRecord, where="date = ?", params=(date,), limit=1
    )
    return rows[0] if rows else None


def list_daily(db: Database, *, limit: int = 30) -> list[DailyRecord]:
    """列出最近 N 天的学习记录（用于连胜与趋势统计）。"""
    return E.list_rows(db, "daily_records", DailyRecord, order_by="date DESC", limit=limit)
