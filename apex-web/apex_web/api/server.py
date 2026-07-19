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
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

from apex_logger import get_logger
from apex_main import ApexApp

from apex_web import __version__
from apex_web.api.context import _app, set_app
from apex_web.api.middleware import register_middlewares
from apex_web.api.routes import router as api_router

_logger = get_logger("apex.web")


# ── Background Tasks ──────────────────────────────────────────────
# v7.0：纯云端 API，无本地模型可预热，_warmup_model 已删除。

# 开机补图线程的停止闸。必须是模块级——lifespan 关服时要能设置它。
_figure_boot_stop = threading.Event()
# 连续多少次异常判定上游不可用、整批放弃（而非逐题重试到天荒地老）
_FIGURE_BOOT_MAX_ERRORS = 3


def _auto_generate_all_missing_figures() -> None:
    """开机补图：给"如图"但无图的题批量生成配图。

    三条硬约束，都是踩过坑加的：

    * **上游挂了就整批放弃**，不要逐题重试。免费档 429 时，逐题重试意味着
      200 题 × 30s ≈ 100 分钟持续捶打限流中的额度，日志被刷屏，额度也永远
      恢复不了。判据取 AIRouter 的 429 熔断器而非本函数的异常计数——
      figure_spec.generate_figure_spec 会把 AIUpstreamError 就地吞掉并返回
      None，异常根本传不到这里，只看返回值分不出"这题画不了"和"额度没了"。
      异常计数保留作第二道防线。收工后管理员可在题库管理页手动重跑。
    * **skip 不算失败**。auto_generate_question_figure 返回 False 表示"这题
      本来就画不出图"（非"如图"型/无法解析），是正常结果。此前它和异常一起
      累加退避计数，健康状态下遇到一串画不了的题也会白等 30s。
    * **真正可中断**。停止事件必须是模块级的：此前它是函数内局部变量，外部
      无从设置，那句 `if _stop_event.is_set()` 恒为假，docstring 承诺的
      "shutdown 可提前终止"从未生效。等待也走 Event.wait 而非 sleep，
      这样关服时能立刻醒来。
    """
    try:
        from apex_web.api.context import get_main_db
        from apex_web.core.courses import auto_generate_question_figure
        from apex_web.core.practice import _FIGURE_KEYWORDS
        db = get_main_db()
        like = " OR ".join(f"content LIKE '%{kw}%'" for kw in _FIGURE_KEYWORDS)
        rows = db.query_all(
            "SELECT id, content FROM questions "
            "WHERE id NOT IN (SELECT question_id FROM question_figures) "
            f"AND ({like}) LIMIT 200"
        )
        if not rows:
            return
        _logger.info("发现 %d 道可能需配图但无图的题目，启动后台自动生成…", len(rows))
        success_count = 0
        fail_count = 0
        skip_count = 0
        consecutive_errors = 0  # 只统计异常；skip 是正常结果，不参与
        aborted = ""

        # 429 熔断器：撞过限流就说明免费额度已耗尽，本轮开机补图不再推进。
        try:
            from apex_web.core.cockpit import get_airouter
            _cooling = getattr(get_airouter(), "_api_cooling_down", None)
        except Exception:  # noqa: BLE001 - 拿不到路由器就退化为纯异常计数
            _cooling = None

        for i, r in enumerate(rows):
            if _figure_boot_stop.is_set():
                aborted = "服务关闭"
                break
            if _cooling is not None and _cooling():
                aborted = "AI 通道处于 429 限流熔断中"
                break

            try:
                if auto_generate_question_figure(db, r["id"], r["content"]):
                    success_count += 1
                else:
                    skip_count += 1
                consecutive_errors = 0
            except Exception as exc:  # noqa: BLE001
                fail_count += 1
                consecutive_errors += 1
                if consecutive_errors >= _FIGURE_BOOT_MAX_ERRORS:
                    aborted = f"AI 通道连续 {consecutive_errors} 次不可用（{exc}）"
                    break

            # 基础限速，避免打爆免费档并发。用 Event.wait 使关服时立即中断。
            if i < len(rows) - 1 and _figure_boot_stop.wait(3.0):
                aborted = "服务关闭"
                break

            if (i + 1) % 50 == 0:
                _logger.info("配图进度 %d/%d（成功 %d / 跳过 %d / 失败 %d）",
                             i + 1, len(rows), success_count, skip_count, fail_count)

        if aborted:
            _logger.warning(
                "开机补图提前结束：%s。已完成 成功 %d / 跳过 %d / 失败 %d。"
                "额度恢复后可在「题库管理 → 批量重生成配图」手动重跑。",
                aborted, success_count, skip_count, fail_count,
            )
        else:
            _logger.info(
                "开机补图完成：成功 %d 张，跳过 %d 道，失败 %d 道",
                success_count, skip_count, fail_count,
            )
    except Exception as exc:  # noqa: BLE001
        _logger.warning("后台生成配图出现异常：%s", exc)


# ── Lifespan ──────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    _logger.info("Apex Web v5 启动中…")
    # 阻塞端点全部改为普通 def 进 AnyIO 线程池执行（判题/AI/SQLite 都是同步
    # 阻塞调用，放事件循环上会一人卡全站）。默认 40 个 token 对"AI 调用动辄
    # 10s+"的负载太小，扩到 64 提高并发余量。
    try:
        from anyio import to_thread as _to_thread
        _to_thread.current_default_thread_limiter().total_tokens = 64
    except Exception:  # noqa: BLE001 - 扩容失败不影响启动
        _logger.warning("线程池扩容失败，沿用默认并发额度", exc_info=True)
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
    _figure_boot_stop.clear()
    threading.Thread(target=_auto_generate_all_missing_figures, name="apex-figures-generation", daemon=True).start()
    yield
    # 先叫停补图线程再关应用：它可能正卡在限速等待里，Event 一设就醒。
    _figure_boot_stop.set()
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
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "font-src 'self' data:; "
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
            "engine": hr.get("engine"),
            "ready": (hr.get("api") or {}).get("ready"),
            "providers_ready": hr.get("providers_ready"),
        }
    except Exception as exc:
        result["ai"] = {"status": "error", "detail": str(exc)[:200]}

    return result


# ── Static SPA ────────────────────────────────────────────────────
_HTML = None
_HTML_KEY: tuple[float, str] | None = None


def _asset_version(static_dir: str) -> str:
    """基于前端静态资源 mtime 的短哈希，作缓存破坏令牌。改了资源后哈希变化，
    浏览器（含内存缓存）会因 URL 上 ?v= 不同而重新拉取，用户不必手动硬刷新。

    js/ 与 css/ 都要纳入：令牌同时贴给 .js 和 .css 两类 URL，若只统计 js
    的 mtime，纯 CSS 改动不会改变令牌——浏览器继续用缓存里的旧样式表，
    改了样式却"看不到变化"。全站样式集中到 css/apex.css 之后尤其致命。
    """
    import hashlib
    stamps: list[str] = []
    for sub, ext in (("js", ".js"), ("css", ".css")):
        for root, _dirs, files in os.walk(os.path.join(static_dir, sub)):
            for f in files:
                if f.endswith(ext):
                    try:
                        stamps.append(str(os.path.getmtime(os.path.join(root, f))))
                    except OSError:
                        pass
    return hashlib.md5("|".join(sorted(stamps)).encode()).hexdigest()[:8] if stamps else __version__


def _load_html() -> str:
    """SPA 入口 HTML，按 (index.html mtime, 资源版本令牌) 缓存。

    旧实现进程级只读一次——改了 index.html/前端 JS 必须重启进程才生效，
    多次坑到线上排障（用户实例跑旧代码、新旧混杂）。现在 key 一变自动重建：
    mtime/令牌计算只是几十个 stat 调用，且 "/" 在 SPA 里本就低频。
    """
    global _HTML, _HTML_KEY
    import re
    static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
    index_path = os.path.join(static_dir, "index.html")
    try:
        mtime = os.path.getmtime(index_path)
    except OSError:
        mtime = 0.0
    token = _asset_version(static_dir)
    key = (mtime, token)
    if _HTML is None or key != _HTML_KEY:
        with open(index_path, encoding="utf-8") as fh:
            html = fh.read()
        # 给本地 /static 下的 .js/.css 追加 ?v=<资源哈希>，实现自动缓存破坏。
        html = re.sub(
            r'(src|href)="(/static/(?!vendor/)[^"]+\.(?:js|css))"',
            rf'\1="\2?v={token}"', html,
        )
        _HTML = html
        _HTML_KEY = key
    return _HTML


# ── PWA 资源（必须在 SPA catch-all 之前注册，否则会被 index.html 截胡）──
_PWA_STATIC_DIR = Path(os.path.join(os.path.dirname(__file__), "..", "static")).resolve()


@app.get("/manifest.webmanifest")
async def pwa_manifest():
    """PWA 清单：声明可安装、独立运行、主题色与图标。"""
    return FileResponse(
        _PWA_STATIC_DIR / "manifest.webmanifest",
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/sw.js")
async def pwa_service_worker():
    """Service Worker：负责离线缓存与独立运行。

    必须以 text/javascript 提供，且注册自根路径（/sw.js）以获得整站 scope。
    no-cache 确保发版后 SW 脚本本身能更新。
    """
    return FileResponse(
        _PWA_STATIC_DIR / "sw.js",
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "no-cache, no-store"},
    )


@app.get("/offline.html")
async def pwa_offline_page():
    """离线兜底页：断网且缓存里也没有对应页面时展示。"""
    return FileResponse(
        _PWA_STATIC_DIR / "offline.html",
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/favicon.ico")
async def pwa_favicon():
    """本地 favicon：不再依赖外链 CDN，离线也能显示。"""
    icon = _PWA_STATIC_DIR / "icons" / "icon-192.png"
    if not icon.is_file():
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return FileResponse(
        icon,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/", response_class=HTMLResponse)
@app.get("/{full_path:path}", response_class=HTMLResponse)
def index(full_path: str = ""):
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
