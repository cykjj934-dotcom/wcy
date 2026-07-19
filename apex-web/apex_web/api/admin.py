"""管理员 API：班级学情看板 + 账号管理。

端点：
  GET  /api/admin/students      — 每个学生学情概览（纯 SQL 跨用户库统计）
  GET  /api/admin/class-summary  — 全班汇总统计
  GET  /api/admin/accounts       — 账号列表
  PATCH /api/admin/accounts/{username} — 重置密码 / 停用启用
"""

from __future__ import annotations

import os
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import bcrypt
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..core.audit import audit_log, recent_audit_logs
from .auth import require_admin
from .context import get_config, get_main_db
from .middleware import client_ip
from apex_logger import get_logger

_logger = get_logger("apex.admin")

router = APIRouter(prefix="/admin", tags=["admin"])


# ── 工具函数 ──────────────────────────────────────────────────────────

def _users_dir() -> Path:
    """获取用户数据库目录（v5.9：环境变量优先）。"""
    env_dir = os.environ.get("APEX_USER_DB_DIR")
    if env_dir:
        return Path(env_dir)
    data_dir = os.environ.get("APEX_DATA_DIR")
    if data_dir:
        return Path(data_dir) / "users"
    return Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "users"


def _open_user_db(user_id: int) -> sqlite3.Connection | None:
    """只读打开学生的个人库；不存在时返回 None。"""
    db_path = _users_dir() / f"u{user_id}.db"
    if not db_path.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn
    except Exception:
        return None


def _ensure_is_active_column() -> None:
    """确保 users 表有 is_active 列（迁移）。"""
    db = get_main_db()
    cols = {r["name"] for r in db.query_all("PRAGMA table_info(users)")}
    if "is_active" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")


def _ensure_display_name_column() -> None:
    """确保 users 表有 display_name 列（迁移）。"""
    db = get_main_db()
    cols = {r["name"] for r in db.query_all("PRAGMA table_info(users)")}
    if "display_name" not in cols:
        db.execute("ALTER TABLE users ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")


def _gather_student_stats(user_row: dict) -> dict[str, Any]:
    """读取单个学生的学情数据。

    个人库（u{id}.db）只有 attempts/memory_states 等用户数据，
    没有 questions/knowledge 表（那些在主库 knowledge.db 里）。
    所以 category 统计需要跨库 JOIN，用主库的 get_main_db() 完成。
    """
    user_id = user_row["id"]
    conn = _open_user_db(user_id)

    base: dict[str, Any] = {
        "username": user_row["username"],
        "display_name": user_row.get("display_name", "") or user_row["username"],
        "user_id": user_id,
        "role": user_row["role"],
        "grade": user_row.get("grade", ""),
        "last_active": None,
        "total_problems": 0,
        "correct_rate": 0.0,
        "weak_modules": [],
        "streak": 0,
        "overdue_reviews": 0,
    }

    if conn is None:
        return base

    try:
        # 最近活跃时间 + 做题量 + 正确率（个人库自有数据）
        row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(CASE WHEN is_correct = 1 THEN 1 ELSE 0 END) AS correct, "
            "MAX(created_at) AS last_active "
            "FROM attempts"
        ).fetchone()
        if row:
            total = row["total"] or 0
            correct = row["correct"] or 0
            base["total_problems"] = total
            base["correct_rate"] = round(correct / total, 4) if total > 0 else 0.0
            base["last_active"] = row["last_active"]

        # 薄弱模块 Top3：需要主库的 questions.category → JOIN 个人库 attempts
        # 个人库只有 question_id，category 在主库 questions 表里
        try:
            main_db = get_main_db()
            # 用 ATTACH 临时挂个人库到主库连接上
            attach_alias = f"user_{user_id}"
            user_db_path = _users_dir() / f"u{user_id}.db"
            main_db.execute(f"ATTACH DATABASE ? AS {attach_alias}", (str(user_db_path),))
            try:
                rows = main_db.query_all(
                    f"SELECT q.category, COUNT(*) AS cnt, "
                    f"SUM(CASE WHEN ua.is_correct = 0 THEN 1 ELSE 0 END) AS wrong "
                    f"FROM {attach_alias}.attempts ua "
                    f"JOIN questions q ON q.id = ua.question_id "
                    f"GROUP BY q.category HAVING cnt >= 2 "
                    f"ORDER BY CAST(wrong AS REAL) / cnt DESC LIMIT 3"
                )
            finally:
                # 查询失败也必须 DETACH，否则残留 ATTACH 让下次同名挂载报错
                main_db.execute(f"DETACH {attach_alias}")
            base["weak_modules"] = [
                {"module": r["category"], "error_rate": round(r["wrong"] / r["cnt"], 3) if r["cnt"] else 0}
                for r in rows
            ]
        except Exception:
            base["weak_modules"] = []

        # 连胜天数
        try:
            stats_row = conn.execute(
                "SELECT current_streak FROM user_stats LIMIT 1"
            ).fetchone()
            if stats_row:
                base["streak"] = stats_row["current_streak"] or 0
        except Exception:
            pass

        # 到期未复习 FSRS 卡片数
        # 库内时间戳是 datetime.now().isoformat() 的本地 naive 时间，比较基准必须同口径
        try:
            now_iso = datetime.now().isoformat()
            due_row = conn.execute(
                "SELECT COUNT(*) AS c FROM memory_states WHERE next_review <= ? AND is_due = 1",
                (now_iso,),
            ).fetchone()
            if due_row:
                base["overdue_reviews"] = due_row["c"] or 0
        except Exception:
            pass

    finally:
        conn.close()

    return base


# ── 端点 ──────────────────────────────────────────────────────────────

@router.get("/students")
def get_students() -> dict[str, Any]:
    """班级学情：遍历所有学生，返回每人的学情概览。"""
    require_admin()
    _ensure_is_active_column()
    _ensure_display_name_column()

    db = get_main_db()
    users = db.query_all(
        "SELECT id, username, display_name, role, grade FROM users WHERE role != 'admin' ORDER BY id"
    )
    students = [_gather_student_stats(u) for u in users]
    return {"ok": True, "students": students}


@router.get("/class-summary")
def class_summary() -> dict[str, Any]:
    """全班汇总统计。"""
    require_admin()
    _ensure_is_active_column()
    _ensure_display_name_column()

    db = get_main_db()
    users = db.query_all(
        "SELECT id, username, display_name, role, grade FROM users WHERE role != 'admin'"
    )

    total_students = len(users)
    if total_students == 0:
        return {
            "ok": True,
            "total_students": 0,
            "avg_correct_rate": 0.0,
            "common_weaknesses": [],
            "active_today": 0,
            "overdue_total": 0,
        }

    all_rates: list[float] = []
    all_weaknesses: dict[str, list[float]] = {}  # module → [error_rates]
    active_today = 0
    overdue_total = 0
    # attempts.created_at 是本地时间——用 UTC 会把 UTC+8 上午的活跃算到昨天
    today_str = datetime.now().strftime("%Y-%m-%d")

    for u in users:
        stats = _gather_student_stats(u)
        if stats["total_problems"] > 0:
            all_rates.append(stats["correct_rate"])
        for wm in stats["weak_modules"]:
            all_weaknesses.setdefault(wm["module"], []).append(wm["error_rate"])
        # 今日活跃：last_active 的日期部分等于今天
        if stats["last_active"] and stats["last_active"][:10] == today_str:
            active_today += 1
        overdue_total += stats["overdue_reviews"]

    avg_rate = round(sum(all_rates) / len(all_rates), 4) if all_rates else 0.0

    # 全班共性弱点：按出现频次 × 平均错误率排序 Top5
    weakness_scores = []
    for module, rates in all_weaknesses.items():
        avg_err = sum(rates) / len(rates)
        weakness_scores.append({"module": module, "score": round(avg_err * len(rates), 3)})
    weakness_scores.sort(key=lambda x: x["score"], reverse=True)
    common_weaknesses = weakness_scores[:5]

    return {
        "ok": True,
        "total_students": total_students,
        "avg_correct_rate": avg_rate,
        "common_weaknesses": common_weaknesses,
        "active_today": active_today,
        "overdue_total": overdue_total,
    }


# ── 账号管理 ──────────────────────────────────────────────────────────

@router.get("/accounts")
def get_accounts() -> dict[str, Any]:
    """所有账号列表。"""
    require_admin()
    _ensure_is_active_column()
    _ensure_display_name_column()

    db = get_main_db()
    rows = db.query_all(
        "SELECT id, username, display_name, role, grade, created_at, is_active FROM users ORDER BY id"
    )
    accounts = []
    for r in rows:
        accounts.append({
            "id": r["id"],
            "username": r["username"],
            "display_name": r["display_name"] or r["username"],
            "role": r["role"],
            "grade": r.get("grade", ""),
            "is_admin": r["role"] == "admin",
            "is_active": bool(r["is_active"]),
            "created_at": r.get("created_at", ""),
        })
    return {"ok": True, "accounts": accounts}


class AccountAction(BaseModel):
    action: str  # reset_password / toggle_active / promote
    new_password: str | None = None


@router.patch("/accounts/{username}")
def update_account(username: str, req: AccountAction, request: Request) -> dict[str, Any]:
    """管理员操作账号：重置密码 / 停用启用 / 提升管理员（v5.9）。

    v6.2：全部动作写审计日志；重置密码同时吊销目标用户所有会话
    （重置的常见动机就是账号疑似泄露，旧会话必须失效）。
    """
    admin = require_admin()
    _ensure_is_active_column()
    _ensure_display_name_column()

    if username == admin["username"] and req.action != "promote":
        raise HTTPException(400, "不能操作自己的账号")

    db = get_main_db()
    ip = client_ip(request)
    user_row = db.query_one("SELECT id, username, role FROM users WHERE username = ?", (username,))
    if not user_row:
        raise HTTPException(404, "用户不存在")

    if req.action == "reset_password":
        new_pwd = req.new_password
        if not new_pwd:
            new_pwd = secrets.token_urlsafe(8)
        if len(new_pwd) < 6:
            return {"ok": False, "error": "密码至少 6 位"}
        new_hash = bcrypt.hashpw(new_pwd.encode("utf-8"), bcrypt.gensalt(rounds=12)).hex()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_row["id"]))
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_row["id"],))
        audit_log(db, admin, "account.reset_password", target=username, ip=ip)
        return {"ok": True, "new_password": new_pwd if not req.new_password else None}

    elif req.action == "toggle_active":
        current = db.query_one("SELECT is_active FROM users WHERE id = ?", (user_row["id"],))
        new_val = 0 if (current and current["is_active"]) else 1
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_val, user_row["id"]))
        audit_log(db, admin, "account.toggle_active", target=username,
                  detail=("启用" if new_val else "停用"), ip=ip)
        return {"ok": True, "is_active": bool(new_val)}

    elif req.action == "promote":
        # v5.9: 提升为管理员
        db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_row["id"],))
        _logger.info("账号 %s (%d) 被提升为管理员 by %s", username, user_row["id"], admin["username"])
        audit_log(db, admin, "account.promote", target=username, ip=ip)
        return {"ok": True, "username": username, "role": "admin"}

    else:
        raise HTTPException(400, f"未知操作：{req.action}")


@router.get("/audit-log")
def get_audit_log(limit: int = 200) -> dict[str, Any]:
    """管理操作审计日志（仅管理员；采购合规要求可查）。"""
    require_admin()
    return {"ok": True, "items": recent_audit_logs(get_main_db(), limit=limit)}
