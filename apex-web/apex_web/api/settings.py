"""Settings API：配置、健康、模型状态。

写入走 apex_config 的专用接口（而非已不存在的 ``cfg.save()``）：
  * DeepSeek Key → ``set_api_key``（设备密钥派生 + AES-256-GCM 加密落盘 + 刷新单例）
  * 热更新字段  → ``update_config``（白名单校验 + 持久化 + 刷新单例）
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ..core.cockpit import get_airouter
from .models import SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/")
def get_settings() -> dict[str, Any]:
    from .context import get_config

    cfg = get_config()
    return {
        "deepseek_key_set": bool(getattr(cfg, "deepseek_api_key", "")),
        "daily_xp_goal": int(getattr(cfg, "daily_xp_goal", 100)),
        "theme": getattr(cfg, "ui_theme", "dark"),
        "ollama_model": getattr(cfg, "ollama_model", "deepseek-r1:8b"),
        "prefer_local": bool(getattr(cfg, "prefer_local_model", True)),
        "show_reasoning": getattr(cfg, "show_reasoning", "auto"),
        # 使用全局单例，缓存和监控数据跨请求持久化
        **get_airouter().health_report(),
    }


@router.post("/")
def update_settings(req: SettingsUpdate) -> dict[str, Any]:
    import apex_config

    changed: list[str] = []
    errors: list[str] = []

    # 1) API Key 走加密专用接口
    if req.deepseek_key is not None and req.deepseek_key.strip():
        try:
            apex_config.set_api_key(req.deepseek_key.strip())
            changed.append("deepseek_key")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"保存 API Key 失败：{exc}")

    # 2) 其余字段走热更新（白名单 + 校验 + 持久化）
    hot: dict[str, Any] = {}
    if req.daily_xp_goal is not None:
        hot["daily_xp_goal"] = req.daily_xp_goal
    if req.theme is not None:
        hot["ui_theme"] = req.theme
    if req.ollama_model is not None and req.ollama_model.strip():
        hot["ollama_model"] = req.ollama_model.strip()
    if req.prefer_local is not None:
        hot["prefer_local_model"] = req.prefer_local
    if req.show_reasoning is not None and req.show_reasoning in ("auto", "always", "never"):
        hot["show_reasoning"] = req.show_reasoning
    if hot:
        try:
            apex_config.update_config(**hot)
            changed.extend(hot.keys())
        except Exception as exc:  # noqa: BLE001
            errors.append(f"保存设置失败：{exc}")

    return {"ok": not errors, "changed": changed, "errors": errors}
