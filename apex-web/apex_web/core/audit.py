"""管理操作审计日志（v6.2 新增，审计项 #45）。

学校/机构采购合规通常要求：管理员的敏感操作（改角色、重置密码、删题、
改 AI 配置、改注册准入）必须留痕可查。日志写主库 admin_audit_log 表，
只增不改；记录动作、操作者、对象与摘要，**绝不记录密码/Key 等秘密本身**。

写入永不抛异常——审计失败不能反过来打断业务操作（但会打 warning 日志）。
"""

from __future__ import annotations

import time
from typing import Any

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.audit")

_CREATE_AUDIT = """
    CREATE TABLE IF NOT EXISTS admin_audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        actor_id INTEGER,
        actor_name TEXT NOT NULL DEFAULT '',
        action TEXT NOT NULL,
        target TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        ip TEXT NOT NULL DEFAULT '-'
    )
"""

# 动作名 → 中文展示（前端审计页直接用）
ACTION_LABELS = {
    "account.reset_password": "重置密码",
    "account.toggle_active": "启用/停用账号",
    "account.promote": "提升为管理员",
    "invite.update": "修改注册准入",
    "branding.update": "修改品牌配置",
    "ai_config.update": "修改 AI 引擎配置",
    "question.create": "新增题目",
    "question.update": "编辑题目",
    "question.delete": "删除题目",
    "paper.delete": "删除试卷",
    "course.delete": "删除课程",
}


def audit_log(
    db: Database,
    actor: dict[str, Any] | None,
    action: str,
    *,
    target: str = "",
    detail: str = "",
    ip: str = "-",
) -> None:
    """写一条审计记录。任何异常只告警不上抛。

    Args:
        db: **主库**连接（审计是全局数据，不进学生个人库）。
        actor: 当前用户 dict（含 id/username），None 表示系统动作。
        action: 动作标识（见 ACTION_LABELS）。
        target: 操作对象（用户名/题目 id/试卷名…）。
        detail: 摘要。调用方负责脱敏——不要把密码/Key 放进来。
        ip: 操作来源 IP。
    """
    try:
        db.execute(_CREATE_AUDIT)
        db.execute(
            "INSERT INTO admin_audit_log (ts, actor_id, actor_name, action, target, detail, ip) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                time.time(),
                (actor or {}).get("id"),
                str((actor or {}).get("username", "system"))[:64],
                str(action)[:64],
                str(target)[:200],
                str(detail)[:500],
                str(ip)[:64],
            ),
        )
    except Exception:  # noqa: BLE001
        _logger.warning("审计日志写入失败：action=%s target=%s", action, target, exc_info=True)


def recent_audit_logs(db: Database, limit: int = 200) -> list[dict[str, Any]]:
    """最近 N 条审计记录（新→旧）。表不存在时返回空列表。"""
    try:
        db.execute(_CREATE_AUDIT)
        rows = db.query_all(
            "SELECT ts, actor_name, action, target, detail, ip "
            "FROM admin_audit_log ORDER BY id DESC LIMIT ?",
            (max(1, min(1000, limit)),),
        )
    except Exception:  # noqa: BLE001
        return []
    out = []
    for r in rows:
        out.append({
            "ts": float(r["ts"]),
            "actor": r["actor_name"],
            "action": r["action"],
            "action_label": ACTION_LABELS.get(r["action"], r["action"]),
            "target": r["target"],
            "detail": r["detail"],
            "ip": r["ip"],
        })
    return out
