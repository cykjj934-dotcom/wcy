"""每用户偏好设置（主题 / 每日 XP 目标 / 推理显示）。

存在各自数据库的 system_config 表（学生个人库 / 管理员主库均有该表），
键加 pref: 前缀与密码锁等系统配置隔离。读取时用户值优先，缺省回退全局配置。
AI 模型等服务器级配置仍走 apex_config（仅管理员可改）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from apex_db import Database

_PREFIX = "pref:"

# 学生可自改的偏好键 → 类型转换
USER_PREF_KEYS = {
    "ui_theme": str,
    "daily_xp_goal": int,
    "show_reasoning": str,
    # 高考年份：0 = 按年级自动推算（见 core/dashboard.gaokao_countdown）
    "gaokao_year": int,
    # 训练舱引导模式（苏格拉底式追问）
    "guided_mode": str,
}


def get_pref(db: Database, key: str, default: Any = None) -> Any:
    try:
        row = db.query_one(
            "SELECT value FROM system_config WHERE key = ?", (_PREFIX + key,))
        if row is None:
            return default
        caster = USER_PREF_KEYS.get(key, str)
        return caster(row["value"])
    except Exception:  # noqa: BLE001
        return default


def set_pref(db: Database, key: str, value: Any) -> None:
    db.execute(
        "INSERT INTO system_config (key, value, updated_at) VALUES (?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (_PREFIX + key, str(value), datetime.now(timezone.utc).isoformat()),
    )


def effective(db: Database, key: str, config: Any, config_attr: str, default: Any) -> Any:
    """用户偏好 → 全局配置 → 默认值。"""
    val = get_pref(db, key)
    if val is not None:
        return val
    return getattr(config, config_attr, default)
