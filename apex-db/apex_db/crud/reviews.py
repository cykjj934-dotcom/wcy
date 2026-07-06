"""复盘总结（reviews）与系统配置（system_config）、API 用量（api_usage）CRUD。"""

from __future__ import annotations

from ..database import Database
from ..models import ApiUsage, Review, SystemConfig
from . import _engine as E

_TABLE = "reviews"


# ---------------------------------------------------------------------------
# 复盘
# ---------------------------------------------------------------------------


def create(db: Database, review: Review) -> int:
    """创建复盘记录，自动填充生成时间，返回新 id。"""
    review.generated_at = review.generated_at or E.now_iso()
    return E.insert(db, _TABLE, review)


def get(db: Database, review_id: int) -> Review | None:
    """按 id 获取复盘。"""
    return E.get_by_id(db, _TABLE, Review, review_id)


def update(db: Database, review_id: int, **changes: object) -> bool:
    """更新复盘字段。"""
    return E.update_fields(db, _TABLE, review_id, dict(changes))


def delete(db: Database, review_id: int) -> bool:
    """删除复盘。"""
    return E.delete_by_id(db, _TABLE, review_id)


def list_by_type(db: Database, review_type: str, *, limit: int | None = None) -> list[Review]:
    """按类型（weekly/monthly）列出复盘。"""
    return E.list_rows(
        db, _TABLE, Review, where="review_type = ?", params=(review_type,),
        order_by="period_start DESC", limit=limit,
    )


def latest(db: Database, review_type: str) -> Review | None:
    """获取某类型最新一期复盘。"""
    rows = list_by_type(db, review_type, limit=1)
    return rows[0] if rows else None


# ---------------------------------------------------------------------------
# 系统配置（键值对）
# ---------------------------------------------------------------------------


def set_config(db: Database, key: str, value: str) -> None:
    """写入/更新一个系统配置项。"""
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO system_config (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (key, value, E.now_iso()),
        )


def get_config(db: Database, key: str, default: str | None = None) -> str | None:
    """读取系统配置项，不存在返回 default。"""
    row = db.query_one("SELECT value FROM system_config WHERE key = ?", (key,))
    return row["value"] if row else default


def all_config(db: Database) -> dict[str, str]:
    """返回全部系统配置为字典。"""
    rows = db.query_all("SELECT key, value FROM system_config")
    return {r["key"]: r["value"] for r in rows}


# ---------------------------------------------------------------------------
# API 用量
# ---------------------------------------------------------------------------


def record_api_usage(
    db: Database, date: str, model: str, *, calls: int = 1, tokens_in: int = 0,
    tokens_out: int = 0, reasoning_tokens: int = 0, cost: float = 0.0,
) -> None:
    """累加某天某模型的 API 用量（按 date+model 唯一约束 upsert）。"""
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO api_usage "
            "(date, model, calls_count, tokens_in, tokens_out, reasoning_tokens, cost_estimate) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(date, model) DO UPDATE SET "
            "calls_count = calls_count + excluded.calls_count, "
            "tokens_in = tokens_in + excluded.tokens_in, "
            "tokens_out = tokens_out + excluded.tokens_out, "
            "reasoning_tokens = reasoning_tokens + excluded.reasoning_tokens, "
            "cost_estimate = cost_estimate + excluded.cost_estimate",
            (date, model, calls, tokens_in, tokens_out, reasoning_tokens, cost),
        )


def usage_for_date(db: Database, date: str) -> list[ApiUsage]:
    """获取某天所有模型的用量。"""
    return E.list_rows(db, "api_usage", ApiUsage, where="date = ?", params=(date,))


def total_cost(db: Database, *, since: str | None = None) -> float:
    """统计累计 API 费用，可指定起始日期。"""
    if since:
        row = db.query_one(
            "SELECT COALESCE(SUM(cost_estimate), 0) AS c FROM api_usage WHERE date >= ?",
            (since,),
        )
    else:
        row = db.query_one("SELECT COALESCE(SUM(cost_estimate), 0) AS c FROM api_usage")
    return round(float(row["c"]), 6) if row else 0.0
