"""Settings API：个人偏好 + 引擎状态。

多用户语义：
  * 主题 / 每日 XP 目标 / 推理显示 → 每人一份（存各自库的 system_config，pref: 前缀）
  * AI 主力模型（ollama_model）→ 服务器级，仅管理员可改（apex_config 持久化）
  * 学习阶段（年级）→ 存 users 表，走 /api/auth/grade 修改，此处一并返回
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ..core import user_settings
from ..core.cockpit import get_airouter
from .context import get_current_user, get_db
from .models import SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/")
async def get_settings() -> dict[str, Any]:
    from .context import get_config

    cfg = get_config()
    db = get_db()
    user = get_current_user() or {}
    return {
        "daily_xp_goal": int(user_settings.effective(db, "daily_xp_goal", cfg, "daily_xp_goal", 100)),
        "theme": user_settings.effective(db, "ui_theme", cfg, "ui_theme", "dark"),
        "show_reasoning": user_settings.effective(db, "show_reasoning", cfg, "show_reasoning", "auto"),
        "gaokao_year": int(user_settings.get_pref(db, "gaokao_year", 0) or 0),
        "ollama_model": getattr(cfg, "ollama_model", "qwen3:30b-a3b"),
        "grade": user.get("grade", "高三"),
        "role": user.get("role", "student"),
        "username": user.get("username", ""),
        # 使用全局单例，缓存和监控数据跨请求持久化
        **get_airouter().health_report(),
    }


@router.post("/")
async def update_settings(req: SettingsUpdate) -> dict[str, Any]:
    import apex_config

    db = get_db()
    user = get_current_user() or {}
    changed: list[str] = []
    errors: list[str] = []

    # 个人偏好：写进当前用户自己的库
    if req.daily_xp_goal is not None:
        user_settings.set_pref(db, "daily_xp_goal", max(10, min(2000, int(req.daily_xp_goal))))
        changed.append("daily_xp_goal")
    if req.theme is not None and req.theme in ("dark", "light"):
        user_settings.set_pref(db, "ui_theme", req.theme)
        changed.append("theme")
    if req.show_reasoning is not None and req.show_reasoning in ("auto", "always", "never"):
        user_settings.set_pref(db, "show_reasoning", req.show_reasoning)
        changed.append("show_reasoning")
    if req.gaokao_year is not None:
        # 0 = 恢复按年级自动推算；否则限制在 [今年, 今年+6]
        year = int(req.gaokao_year)
        import datetime as _dt
        if year != 0:
            year = max(_dt.date.today().year, min(_dt.date.today().year + 6, year))
        user_settings.set_pref(db, "gaokao_year", year)
        changed.append("gaokao_year")

    # 服务器级：仅管理员
    if req.ollama_model is not None and req.ollama_model.strip():
        if user.get("role") == "admin":
            try:
                apex_config.update_config(ollama_model=req.ollama_model.strip())
                changed.append("ollama_model")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"保存模型设置失败：{exc}")
        else:
            errors.append("AI 模型为服务器设置，仅管理员可修改")

    return {"ok": not errors, "changed": changed, "errors": errors}
