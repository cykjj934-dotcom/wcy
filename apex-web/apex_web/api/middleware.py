"""FastAPI 中间件：请求日志、限流、统一错误处理。

v6.2 安全加固：
  * CSRF：SameSite=Lax + double-submit 双层防护。写请求必须携带
    X-CSRF-Token 头且与 apex_csrf cookie **恒时比较一致**（此前只查 cookie
    存在性，等于没校验）。cookie 必须 httponly=False——double-submit 模式
    要求前端 JS 能读它回填请求头，这是该模式的定义而非疏漏；token 本身
    不是会话凭证，被 XSS 读走时攻击者已能直接发请求，不构成额外暴露面。
  * 500 响应不再回传 str(exc)（SQL 报错会泄露表名/列名/服务器绝对路径），
    只留 request_id 供对照服务端日志。
  * CSP：connect-src 'self'，无 CDN 白名单（KaTeX/D3 本地化）。
"""

from __future__ import annotations

import asyncio
import secrets
import time
import traceback
import uuid
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from apex_logger import get_logger

_logger = get_logger("apex.web.middleware")

_LOOPBACK_IPS = ("127.0.0.1", "::1", "localhost", "testclient")


def client_ip(request: Request) -> str:
    """解析真实客户端 IP。"""
    direct = request.client.host if request.client else "unknown"
    if direct in _LOOPBACK_IPS:
        real_ip = request.headers.get("X-Real-IP", "").strip()
        if real_ip:
            return real_ip
    return direct


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """结构化请求日志 + CSRF 保护（v5.9：SameSite=Lax 单模式）。"""

    _REQUEST_ID_HEADER = "X-Request-ID"

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.monotonic()
        request_id = request.headers.get(
            self._REQUEST_ID_HEADER, uuid.uuid4().hex[:8],
        )
        request.state.request_id = request_id

        method = request.method
        path = request.url.path
        ip = client_ip(request)

        # CSRF 保护：double-submit 校验（cookie ↔ X-CSRF-Token 头恒时比较）。
        # SameSite=Lax 是第一层；这里是第二层——旧浏览器、子域投毒、
        # 以及 Lax 放行的顶级导航 GET 之外的兜底。
        # 仅对非回环 IP 校验（经 nginx 反代的公网流量；本机开发/测试不拦）。
        if method in ("POST", "PUT", "DELETE", "PATCH") and not path.startswith("/api/health"):
            is_local = ip in _LOOPBACK_IPS
            if not is_local:
                cookie_token = request.cookies.get("apex_csrf", "")
                header_token = request.headers.get("X-CSRF-Token", "")
                if not cookie_token or not secrets.compare_digest(cookie_token, header_token):
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF 校验失败，请刷新页面后重试"},
                        headers={"Retry-After": "1"},
                    )

        response = await call_next(request)

        # 签发 CSRF cookie（SameSite=Lax，非 HttpOnly——前端需要读它回填）
        if "apex_csrf" not in request.cookies:
            response.set_cookie(
                "apex_csrf", secrets.token_hex(16),
                samesite="lax", httponly=False,
                secure=request.headers.get("X-Forwarded-Proto", "") == "https",
            )

        duration_ms = (time.monotonic() - start) * 1000
        status = response.status_code

        log_msg = f"{request_id} {method} {path} {status} {duration_ms:6.1f}ms  {ip}"
        if status >= 500:
            _logger.error(log_msg)
        elif status >= 400:
            _logger.warning(log_msg)
        else:
            _logger.info(log_msg)

        response.headers[self._REQUEST_ID_HEADER] = request_id

        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """简单令牌桶限流（per-IP）。"""

    _MAX_BUCKETS = 10_000

    def __init__(self, app, qps: int = 30, burst: int = 60, whitelist: list[str] | None = None) -> None:
        super().__init__(app)
        self._qps = qps
        self._burst = burst
        self._whitelist = set(whitelist or [])
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path in self._whitelist:
            return await call_next(request)

        ip = client_ip(request)

        async with self._lock:
            now = time.monotonic()
            if len(self._buckets) >= self._MAX_BUCKETS and ip not in self._buckets:
                stale = sorted(self._buckets.items(), key=lambda kv: kv[1][0])
                for k, _ in stale[: self._MAX_BUCKETS // 2]:
                    del self._buckets[k]
            last_time, tokens = self._buckets.get(ip, (now, float(self._burst)))
            elapsed = now - last_time
            tokens = min(self._burst, tokens + elapsed * self._qps)
            if tokens < 1:
                self._buckets[ip] = (now, tokens)
                allowed = False
            else:
                self._buckets[ip] = (now, tokens - 1)
                allowed = True

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后再试"},
                headers={"Retry-After": "1"},
            )
        return await call_next(request)


class AuthMiddleware(BaseHTTPMiddleware):
    """会话认证：解析 apex_session cookie → contextvar。"""

    _PUBLIC_PREFIXES = ("/api/auth/", "/api/health", "/api/branding")

    async def dispatch(self, request: Request, call_next) -> Response:
        from .context import get_main_db, reset_current_user, set_current_user

        user = None
        token = request.cookies.get("apex_session", "")
        if token:
            try:
                from apex_web.core.auth import session_user
                user = session_user(get_main_db(), token)
            except Exception as exc:  # noqa: BLE001
                _logger.warning("会话解析失败：%s", exc)
                user = None

        path = request.url.path
        is_api = path.startswith("/api")
        is_public = any(path.startswith(p) for p in self._PUBLIC_PREFIXES)
        if is_api and not is_public and user is None:
            return JSONResponse(status_code=401, content={"detail": "请先登录"})

        ctx_token = set_current_user(user)
        try:
            return await call_next(request)
        finally:
            reset_current_user(ctx_token)


class ExceptionHandlerMiddleware(BaseHTTPMiddleware):
    """统一错误处理。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            request_id = getattr(request.state, "request_id", "?")
            path = request.url.path

            tb_str = "".join(traceback.format_exception(exc))
            _logger.error(
                f"{request_id} {request.method} {path} "
                f"→ {type(exc).__name__}: {exc}\n{tb_str[:1000]}",
            )

            # 不回传 str(exc)：SQLite/框架报错原文会泄露表名、列名与服务器
            # 绝对路径。排障用 request_id 对照服务端日志。
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "服务器内部错误，请稍后再试",
                    "request_id": request_id,
                },
            )


def register_middlewares(app: FastAPI) -> None:
    """将所有中间件注册到 FastAPI app。"""
    app.add_middleware(AuthMiddleware)
    app.add_middleware(ExceptionHandlerMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        qps=30,
        burst=60,
        whitelist=["/api/health", "/"],
    )
    app.add_middleware(RequestLoggingMiddleware)
