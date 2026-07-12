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


# ── Warmup & Background Tasks ─────────────────────────────────────
def _warmup_model() -> None:
    try:
        from apex_web.core.cockpit import get_airouter
        if get_airouter().warmup():
            _logger.info("本地模型预热完成")
    except Exception as exc:
        _logger.info("本地模型预热跳过：%s", exc)


def _auto_generate_all_missing_figures() -> None:
    try:
        from apex_web.api.context import get_main_db
        from apex_web.core.courses import auto_generate_question_figure
        db = get_main_db()
        # 找出所有包含 "如图/如右图/如下图/如上图/见图/图中/如图所示" 的题目，且目前没有配图的
        rows = db.query_all(
            "SELECT id, content FROM questions "
            "WHERE (content LIKE '%如图%' OR content LIKE '%如右图%' OR content LIKE '%如下图%' "
            "OR content LIKE '%如上图%' OR content LIKE '%见图%' OR content LIKE '%图中%' "
            "OR content LIKE '%如图所示%') "
            "AND id NOT IN (SELECT question_id FROM question_figures) LIMIT 1000"
        )
        if not rows:
            return
        _logger.info("发现 %d 道可能需配图但无图的题目，启动后台自动生成…", len(rows))
        success_count = 0
        for r in rows:
            if auto_generate_question_figure(db, r["id"], r["content"]):
                success_count += 1
        if success_count > 0:
            _logger.info("后台自动生成配图完成，成功绘制了 %d 张图形", success_count)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("后台生成配图出现异常：%s", exc)


# ── Lifespan ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    _logger.info("Apex Web v5 启动中…")
    # 使用 context.py 的锁保护初始化，避免与 get_context() 竞争
    from apex_web.api.context import get_context, get_main_db, set_app, _app
    if _app is None:
        apex = ApexApp()
        apex.initialize()
        set_app(apex)
    # 内容库增量建表（课程/留言/笔记/配图/账号）——只能在主库上执行，
    # 学生连接上建表会遮蔽 ATTACH 的共享表（见 core/courses.py 注释）
    from apex_web.core.auth import ensure_schema as ensure_auth_schema
    from apex_web.core.courses import ensure_content_schema
    ensure_content_schema(get_main_db())
    ensure_auth_schema(get_main_db())
    threading.Thread(target=_warmup_model, name="apex-warmup", daemon=True).start()
    threading.Thread(target=_auto_generate_all_missing_figures, name="apex-figures-generation", daemon=True).start()
    yield
    if _app is not None:
        _app.shutdown()


# ── App ───────────────────────────────────────────────────────────
app = FastAPI(
    title="Project Apex · 数学满分引擎",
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
    # CSP：允许 KaTeX 字体（data: URI）、CDN 资源、内联脚本。
    # 已移除 'unsafe-eval'（单文件 SPA 不使用 eval/new Function，留着只会放大 XSS 面）。
    # 保留 'unsafe-inline'：SPA 全部脚本内联在 index.html；不要引入 nonce——
    # script-src 里出现 nonce 会让浏览器忽略 'unsafe-inline'，未注入 nonce 的内联脚本会全部被拦。
    # 浏览器所有请求（含 AI）都只打到本站 API，Ollama 仅由服务端访问，connect-src 收紧为 'self'。
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com 'unsafe-inline'; "
        "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
        "img-src 'self' data: blob: https:; "
        "media-src 'self' blob:; "
        "font-src 'self' data: https://cdn.jsdelivr.net; "
        "connect-src 'self'; "
        "frame-src 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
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
            "workhorse": hr.get("workhorse_model"),
            "workhorse_ready": hr.get("workhorse_ready"),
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
@app.get("/{full_path:path}", response_class=HTMLResponse)
async def index(full_path: str = ""):
    """SPA catch-all：所有非 API 路径返回 index.html，由前端路由接管。"""
    # 排除 /api/ 路径和 /static/ 路径
    if full_path.startswith("api/"):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    if full_path.startswith("static/"):
        from pathlib import Path

        from fastapi.responses import JSONResponse

        static_root = Path(os.path.join(os.path.dirname(__file__), "..", "static")).resolve()
        try:
            resolved = (static_root / full_path.removeprefix("static/")).resolve()
        except (OSError, ValueError):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        # 路径遍历防护：解析后的真实路径必须仍在 static 目录内
        if not resolved.is_relative_to(static_root) or not resolved.is_file():
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        from fastapi.responses import FileResponse
        media_type = None
        if resolved.suffix == ".js":
            media_type = "application/javascript; charset=utf-8"
        elif resolved.suffix == ".css":
            media_type = "text/css; charset=utf-8"
        return FileResponse(resolved, media_type=media_type)
    return _load_html()
