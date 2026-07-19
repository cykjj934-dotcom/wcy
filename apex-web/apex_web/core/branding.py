"""机构品牌化（白标）配置。

面向 B 端私有化部署：机构把平台换成自己的名字/标语/目标考试，
存主库 system_config（键前缀 ``brand:``），仅管理员可改、全员可读
（登录页也要展示品牌，故读取端点是公开的）。全部留空即默认 Apex 高考版。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from apex_db import Database

_PREFIX = "brand:"

# 键 → (默认值, 最大长度)
BRAND_FIELDS: dict[str, tuple[str, int]] = {
    "name": ("Apex", 24),          # 机构/平台名（侧栏标题、浏览器标题）
    "tagline": ("数学满分系统", 30),  # 副标题/标语
    "exam_name": ("高考", 16),       # 目标考试名（倒计时标题）
    "exam_date": ("", 10),          # 目标考试日期 YYYY-MM-DD；空 = 按年级自动推算高考
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def get_branding(db: Database) -> dict[str, str]:
    """读取品牌配置；缺省回退默认值。"""
    result: dict[str, str] = {}
    for key, (default, _max_len) in BRAND_FIELDS.items():
        try:
            row = db.query_one(
                "SELECT value FROM system_config WHERE key = ?", (_PREFIX + key,))
            result[key] = (row["value"] if row else "") or default
        except Exception:  # noqa: BLE001
            result[key] = default
    return result


def set_branding(db: Database, updates: dict[str, Any]) -> dict[str, str]:
    """更新品牌配置（仅接受 BRAND_FIELDS 里的键）。返回更新后的完整配置。

    Raises:
        ValueError: 字段超长或 exam_date 格式非法。
    """
    now = datetime.now(timezone.utc).isoformat()
    for key, value in updates.items():
        if key not in BRAND_FIELDS:
            continue
        text = str(value or "").strip()
        _default, max_len = BRAND_FIELDS[key]
        if len(text) > max_len:
            raise ValueError(f"{key} 不能超过 {max_len} 个字符")
        if key == "exam_date" and text and not _DATE_RE.fullmatch(text):
            raise ValueError("考试日期格式应为 YYYY-MM-DD（留空则按年级自动推算高考）")
        db.execute(
            "INSERT INTO system_config (key, value, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (_PREFIX + key, text, now),
        )
    return get_branding(db)
