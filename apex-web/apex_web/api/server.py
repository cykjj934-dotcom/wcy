"""FastAPI 应用入口 — 薄启动层，所有路由通过 api/routes.py 统一挂载。

职责：
  1. 创建 FastAPI 实例（lifespan、CORS、版本信息）
  2. 挂载所有子路由（来自 api/routes.py）
  3. 提供 / 和 /api/health 端点
  4. 静态文件服务（SPA HTML）
"""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from apex_logger import get_logger
from apex_main import ApexApp

from apex_web import __version__
from apex_web.api.context import _app, set_app
from apex_web.api.middleware import register_middlewares
from apex_web.api.routes import router as api_router

_logger = get_logger("apex.web")


# ── Warmup ────────────────────────────────────────────────────────
def _warmup_model() -> None:
    try:
        from apex_web.core.cockpit import get_airouter
        if get_airouter().warmup():
            _logger.info("本地模型预热完成")
    except Exception as exc:
        _logger.info("本地模型预热跳过：%s", exc)


# ── Lifespan ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    _logger.info("Apex Web v5 启动中…")
    # 使用 context.py 的锁保护初始化，避免与 get_context() 竞争
    from apex_web.api.context import get_context, set_app, _app
    if _app is None:
        apex = ApexApp()
        apex.initialize()
        set_app(apex)
    threading.Thread(target=_warmup_model, name="apex-warmup", daemon=True).start()
    yield
    if _app is not None:
        _app.shutdown()


# ── App ───────────────────────────────────────────────────────────
app = FastAPI(
    title="Project Apex v5",
    version=__version__,
    description="深度学习知识引擎 · 数学满分系统",
    lifespan=lifespan,
)

# ── CORS 配置 ─────────────────────────────────────────────────────
_cors_origins_str = os.environ.get("APEX_CORS_ORIGINS", "http://localhost:7860,http://localhost:8080,http://127.0.0.1:7860,http://127.0.0.1:8080")
_cors_origins = [o.strip() for o in _cors_origins_str.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── CSP 安全头 ──────────────────────────────────────────────────
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    # CSP: 单文件 SPA 需要内联脚本，使用 'unsafe-inline' 但限制其他来源
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self'; "
        "connect-src 'self' http://localhost:11434; "
        "frame-src 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "upgrade-insecure-requests"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# ── 中间件：错误处理 + 限流 + 请求日志 ────────────────────────────
register_middlewares(app)

# ── 统一挂载所有业务路由 ──────────────────────────────────────────
app.include_router(api_router)

# ── Health ────────────────────────────────────────────────────────
@app.get("/api/health")
def health() -> dict[str, Any]:
    """多维度健康检查：版本 + DB + AI 后端。"""
    result: dict[str, Any] = {"status": "ok", "version": __version__}

    # 1) DB 健康
    try:
        from apex_db import Database
        from apex_web.api.context import get_context
        ctx = get_context()
        ok = ctx.db.integrity_check()
        result["db"] = {"status": "ok" if ok else "corrupted"}
    except Exception as exc:
        result["db"] = {"status": "error", "detail": str(exc)[:200]}

    # 2) AI 后端健康
    try:
        from apex_web.core.cockpit import get_airouter
        airouter = get_airouter()
        hr = airouter.health_report()
        result["ai"] = {
            "ollama_available": hr.get("ollama_available"),
            "deepseek_configured": hr.get("has_deepseek_key"),
            "workhorse": hr.get("workhorse_model"),
        }
    except Exception as exc:
        result["ai"] = {"status": "error", "detail": str(exc)[:200]}

    return result


# ── Static SPA ────────────────────────────────────────────────────
_HTML = None


def _load_html() -> str:
    global _HTML
    if _HTML is None:
        static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
        with open(os.path.join(static_dir, "index.html"), encoding="utf-8") as fh:
            _HTML = fh.read()
    return _HTML


@app.get("/", response_class=HTMLResponse)
def index():
    return _load_html()
