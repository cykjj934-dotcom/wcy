"""Settings API：个人偏好 + AI 引擎配置 + 引擎状态。

多用户语义：
  * 主题 / 每日 XP 目标 / 推理显示 → 每人一份（存各自库的 system_config，pref: 前缀）
  * AI 引擎（API 供应商/Key/模型、本地模型、预算）→ 服务器级，仅管理员可改
  * 学习阶段（年级）→ 存 users 表，走 /api/auth/grade 修改，此处一并返回

安全：API Key 走 apex_config.set_api_key 加密落盘（api_key.enc /
vision_key.enc），绝不进 config.json 明文；GET 返回仅含掩码后的 Key。
"""

from __future__ import annotations

import re
import time
from typing import Any

from fastapi import APIRouter

from ..core import user_settings
from ..core.cockpit import get_airouter

# 疑似密钥的模型名：形如 `{一长串}.{一段}`（智谱）或 sk-... 或 40+ 位无空格串。
# 用于挡住"把 API Key 误填/误存进模型名字段"——否则会把 Key 当模型名发给 API，
# 每次调用都失败（且 Key 明文落进 config.json）。见 settings 保存处的门禁。
_SECRET_LOOKALIKE = re.compile(r"^([A-Za-z0-9]{20,}\.[A-Za-z0-9]{6,}|sk-[A-Za-z0-9]{20,})$")


def _looks_like_secret(value: str) -> bool:
    v = (value or "").strip()
    return bool(_SECRET_LOOKALIKE.match(v)) or (len(v) >= 40 and " " not in v and "/" not in v)


# 反向门禁：把**模型名**填进 Key 框。此前只拦了"Key 填进模型名框"这一个方向，
# 反过来无人把关——生产实测 deepseek_key.enc 里存着字面量 "deepseek-v4-flash"，
# 于是瀑布链拿这个"Key"去请求 DeepSeek，必然 401，而界面上只显示一个
# 看着挺像回事的掩码 deep***lash，排查起来毫无线索。
_MODEL_LOOKALIKE = re.compile(
    r"^(glm|deepseek|gemini|qwen|gpt|claude|moonshot|doubao|ernie)[-.\w]*$",
    re.IGNORECASE)


def _looks_like_model_name(value: str) -> bool:
    v = (value or "").strip()
    if not v or len(v) > 48:
        return False
    # 真 Key 几乎都带前缀或长随机串；模型名是"厂商-版本-档位"的短横线串
    return bool(_MODEL_LOOKALIKE.match(v)) and not v.lower().startswith("sk-")
from .context import get_current_user, get_db
from .models import SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])

# 供应商选项（前端下拉直接用；custom 需手填 base_url 与模型名）。
# v7.1 收敛：只留瀑布链在用的三家 + 自定义逃生门。dashscope/siliconflow
# 从未进过默认链路，留在下拉里只会引导用户配出一条没人测过的路径。
_PROVIDERS = [
    {"id": "zhipu", "name": "智谱 GLM（推荐·免费）", "hint": "glm-4.7-flash 永久免费；glm-4v-flash 视觉免费"},
    {"id": "deepseek", "name": "DeepSeek", "hint": "V4-Flash ≈¥1/M 输入；V4-Pro 压轴档"},
    {"id": "gemini", "name": "Google Gemini", "hint": "gemini-2.5-pro 证明兜底档"},
    {"id": "custom", "name": "自定义（OpenAI 兼容）", "hint": "需填 base_url 与模型名"},
]


def _mask(secret: str) -> str:
    from apex_config import mask_secret
    return mask_secret(secret or "")


@router.get("/")
def get_settings() -> dict[str, Any]:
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
        # 默认开启（苏格拉底引导）：直接给答案会制造"思考逃避"依赖。
        # 学生可在训练舱里自行关闭，偏好持久化。
        "guided_mode": user_settings.get_pref(db, "guided_mode", "true") == "true",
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
            "api_provider": getattr(cfg, "api_provider", "zhipu"),
            "api_key_masked": _mask(getattr(cfg, "api_key", "")),
            "api_base_url": getattr(cfg, "api_base_url", ""),
            "api_model": getattr(cfg, "api_model", ""),
            "api_model_fast": getattr(cfg, "api_model_fast", ""),
            "api_monthly_budget": float(getattr(cfg, "api_monthly_budget", 200.0)),
            # 瀑布链可选副供应商 Key（补上后压轴/证明档自动启用）
            "deepseek_api_key_masked": _mask(getattr(cfg, "deepseek_api_key", "")),
            "gemini_api_key_masked": _mask(getattr(cfg, "gemini_api_key", "")),
            "vision_provider": getattr(cfg, "vision_provider", ""),
            "vision_api_key_masked": _mask(getattr(cfg, "vision_api_key", "")),
            "vision_model": getattr(cfg, "vision_model", ""),
            "providers": _PROVIDERS,
        }
    return payload


@router.post("/")
def update_settings(req: SettingsUpdate) -> dict[str, Any]:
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
    if req.guided_mode is not None:
        user_settings.set_pref(db, "guided_mode", "true" if req.guided_mode else "false")
        changed.append("guided_mode")

    # ---- 服务器级（仅管理员） ----
    server_hot: dict[str, Any] = {}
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
    # 模型名字段门禁：疑似 API Key 一律拒收（Key 只走 api_key 加密通道）。
    # 防止把 Key 误存成模型名——那会把 Key 当模型发给 API、每次失败，且明文落盘。
    for _field, _val in (("api_model", req.api_model),
                         ("api_model_fast", req.api_model_fast),
                         ("vision_model", req.vision_model)):
        if _val is None:
            continue
        _clean = _val.strip()
        if _looks_like_secret(_clean):
            errors.append(f"{_field} 疑似填入了 API Key，已忽略——密钥请填到「API Key」框")
            continue
        server_hot[_field] = _clean
    if req.api_monthly_budget is not None:
        server_hot["api_monthly_budget"] = max(0.0, float(req.api_monthly_budget))
    if req.vision_provider is not None:
        server_hot["vision_provider"] = req.vision_provider.strip()

    wants_key_update = (req.api_key is not None or req.vision_api_key is not None
                        or req.deepseek_api_key is not None or req.gemini_api_key is not None)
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
            _KEY_LABELS = {"api": "API Key", "vision": "视觉 Key",
                           "deepseek": "DeepSeek Key", "gemini": "Gemini Key"}
            for _kind, _val in (("api", req.api_key), ("vision", req.vision_api_key),
                                ("deepseek", req.deepseek_api_key),
                                ("gemini", req.gemini_api_key)):
                if _val is None:
                    continue
                _clean = _val.strip()
                # 空串是显式"清除"，要放行；非空则先验形态
                if _clean and _looks_like_model_name(_clean):
                    errors.append(
                        f"{_KEY_LABELS[_kind]} 填的像是模型名（{_clean}），已忽略"
                        "——模型名请填到「主模型 / 轻量模型」框，这里只放密钥")
                    continue
                try:
                    apex_config.set_api_key(_clean, kind=_kind)
                    changed.append(f"{_kind}_api_key" if _kind != "api" else "api_key")
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"保存 {_KEY_LABELS[_kind]} 失败：{exc}")
            # 审计：只记改了哪些字段名，绝不落 Key/模型值
            server_changed = sorted(set(changed) - {"daily_xp_goal", "theme", "show_reasoning",
                                                    "gaokao_year", "guided_mode"})
            if server_changed:
                from ..core.audit import audit_log
                from .context import get_main_db
                audit_log(get_main_db(), user, "ai_config.update",
                          detail="修改字段：" + ",".join(server_changed))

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
            airouter.api_provider, airouter.api_model, "请只回复两个字：就绪", "", 0.0, timeout=20)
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
