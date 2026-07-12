"""Settings API：个人偏好 + AI 引擎配置 + 引擎状态。

多用户语义：
  * 主题 / 每日 XP 目标 / 推理显示 → 每人一份（存各自库的 system_config，pref: 前缀）
  * AI 引擎（API 供应商/Key/模型、本地模型、预算）→ 服务器级，仅管理员可改
  * 学习阶段（年级）→ 存 users 表，走 /api/auth/grade 修改，此处一并返回

安全：API Key 走 apex_config.set_api_key 加密落盘（api_key.enc /
vision_key.enc），绝不进 config.json 明文；GET 返回仅含掩码后的 Key。
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter

from ..core import user_settings
from ..core.cockpit import get_airouter
from .context import get_current_user, get_db
from .models import SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])

# 供应商选项（前端下拉直接用；custom 需手填 base_url 与模型名）
_PROVIDERS = [
    {"id": "deepseek", "name": "DeepSeek（推荐）", "hint": "deepseek-v4-flash，约 ¥1/M 输入 ¥2/M 输出"},
    {"id": "zhipu", "name": "智谱 GLM", "hint": "glm-4.7-flash 免费；glm-4v-flash 视觉免费"},
    {"id": "dashscope", "name": "阿里云百炼", "hint": "qwen-plus / qwen-flash"},
    {"id": "siliconflow", "name": "SiliconFlow", "hint": "聚合平台，需手填模型名"},
    {"id": "custom", "name": "自定义（OpenAI 兼容）", "hint": "需填 base_url 与模型名"},
]


def _mask(secret: str) -> str:
    from apex_config import mask_secret
    return mask_secret(secret or "")


@router.get("/")
async def get_settings() -> dict[str, Any]:
    from .context import get_config

    cfg = get_config()
    db = get_db()
    user = get_current_user() or {}
    airouter = get_airouter()
    payload: dict[str, Any] = {
        "daily_xp_goal": int(user_settings.effective(db, "daily_xp_goal", cfg, "daily_xp_goal", 100)),
        "theme": user_settings.effective(db, "ui_theme", cfg, "ui_theme", "dark"),
        "show_reasoning": user_settings.effective(db, "show_reasoning", cfg, "show_reasoning", "auto"),
        "gaokao_year": int(user_settings.get_pref(db, "gaokao_year", 0) or 0),
        "ollama_model": getattr(cfg, "ollama_model", "qwen2.5-math:7b"),
        "grade": user.get("grade", "高三"),
        "role": user.get("role", "student"),
        "username": user.get("username", ""),
        # 使用全局单例，缓存和监控数据跨请求持久化
        **airouter.health_report(),
    }
    # AI 引擎配置详情仅管理员可见（Key 已掩码）
    if user.get("role") == "admin":
        payload["ai_config"] = {
            "api_enabled": bool(getattr(cfg, "api_enabled", True)),
            "api_provider": getattr(cfg, "api_provider", "deepseek"),
            "api_key_masked": _mask(getattr(cfg, "api_key", "")),
            "api_base_url": getattr(cfg, "api_base_url", ""),
            "api_model": getattr(cfg, "api_model", ""),
            "api_model_fast": getattr(cfg, "api_model_fast", ""),
            "api_monthly_budget": float(getattr(cfg, "api_monthly_budget", 200.0)),
            "prefer_local_model": bool(getattr(cfg, "prefer_local_model", False)),
            "vision_provider": getattr(cfg, "vision_provider", ""),
            "vision_api_key_masked": _mask(getattr(cfg, "vision_api_key", "")),
            "vision_model": getattr(cfg, "vision_model", ""),
            "providers": _PROVIDERS,
        }
    return payload


@router.post("/")
async def update_settings(req: SettingsUpdate) -> dict[str, Any]:
    import apex_config

    db = get_db()
    user = get_current_user() or {}
    is_admin = user.get("role") == "admin"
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

    # ---- 服务器级（仅管理员） ----
    server_hot: dict[str, Any] = {}
    if req.ollama_model is not None and req.ollama_model.strip():
        server_hot["ollama_model"] = req.ollama_model.strip()
    if req.api_enabled is not None:
        server_hot["api_enabled"] = bool(req.api_enabled)
    if req.api_provider is not None:
        provider = req.api_provider.strip()
        if provider in {p["id"] for p in _PROVIDERS}:
            server_hot["api_provider"] = provider
        else:
            errors.append(f"未知供应商：{provider}")
    if req.api_base_url is not None:
        server_hot["api_base_url"] = req.api_base_url.strip()
    if req.api_model is not None:
        server_hot["api_model"] = req.api_model.strip()
    if req.api_model_fast is not None:
        server_hot["api_model_fast"] = req.api_model_fast.strip()
    if req.api_monthly_budget is not None:
        server_hot["api_monthly_budget"] = max(0.0, float(req.api_monthly_budget))
    if req.prefer_local_model is not None:
        server_hot["prefer_local_model"] = bool(req.prefer_local_model)
    if req.vision_provider is not None:
        server_hot["vision_provider"] = req.vision_provider.strip()
    if req.vision_model is not None:
        server_hot["vision_model"] = req.vision_model.strip()

    wants_key_update = req.api_key is not None or req.vision_api_key is not None
    if server_hot or wants_key_update:
        if not is_admin:
            errors.append("AI 引擎为服务器设置，仅管理员可修改")
        else:
            if server_hot:
                try:
                    apex_config.update_config(**server_hot)
                    changed.extend(sorted(server_hot))
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"保存 AI 设置失败：{exc}")
            # Key 走加密通道；空串 = 清除
            if req.api_key is not None:
                try:
                    apex_config.set_api_key(req.api_key.strip(), kind="api")
                    changed.append("api_key")
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"保存 API Key 失败：{exc}")
            if req.vision_api_key is not None:
                try:
                    apex_config.set_api_key(req.vision_api_key.strip(), kind="vision")
                    changed.append("vision_api_key")
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"保存视觉 Key 失败：{exc}")

    return {"ok": not errors, "changed": changed, "errors": errors}


@router.post("/ai-test")
async def test_ai_connection() -> dict[str, Any]:
    """管理员：实测当前 API 配置能否连通（一次最小补全，计入用量）。"""
    user = get_current_user() or {}
    if user.get("role") != "admin":
        return {"ok": False, "error": "仅管理员可测试连接"}

    airouter = get_airouter()
    if not airouter.api_ready:
        return {"ok": False, "error": "API 未就绪：请确认已启用、已填 Key、模型可解析"}

    import asyncio

    def _probe() -> tuple[str, float]:
        start = time.monotonic()
        text, _ = airouter._complete_api(  # noqa: SLF001
            airouter.api_model, "请只回复两个字：就绪", "", 0.0, timeout=20)
        return text, time.monotonic() - start

    try:
        text, latency = await asyncio.to_thread(_probe)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:300]}
    return {
        "ok": True,
        "model": airouter.api_model,
        "provider": airouter.api_provider,
        "latency_ms": int(latency * 1000),
        "reply": (text or "")[:50],
    }
