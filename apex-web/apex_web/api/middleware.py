"""FastAPI 中间件：请求日志、限流、统一错误处理。

v5.2 新增：
  * RequestLoggingMiddleware — 结构化请求日志（method, path, duration, status, IP）
  * RateLimitMiddleware — 简单令牌桶限流（per-IP，可配 QPS）
  * ExceptionHandlerMiddleware — 统一错误格式（500 → 友好 JSON）
v5.3 修复：
  * CSRF token 验证改为 double-submit cookie 模式（header == cookie，hmac.compare_digest）
  * RateLimitMiddleware 线程安全（asyncio.Lock 保护令牌桶读写）
"""

from __future__ import annotations

import asyncio
import hmac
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
    """解析真实客户端 IP。

    云部署形态：nginx 反代 → uvicorn 监听 127.0.0.1，此时 request.client.host
    恒为回环地址，真实 IP 在 nginx 写入的 X-Real-IP 头里（该头由我们的 nginx
    配置用 $remote_addr 覆盖，外部无法伪造）。仅当直连方是回环地址时才信任该头，
    防止绕过 nginx 直连时伪造。
    """
    direct = request.client.host if request.client else "unknown"
    if direct in _LOOPBACK_IPS:
        real_ip = request.headers.get("X-Real-IP", "").strip()
        if real_ip:
            return real_ip
    return direct


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """结构化请求日志：每请求一行，含耗时和状态码。"""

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

        # CSRF 保护：double-submit cookie 模式（cookie 由本中间件在响应时签发，
        # 前端 api() 对写请求回传 X-CSRF-Token 头，两者一致才放行）
        # 【关键修复 v5.3.1】必须在 call_next 之前校验，否则请求已执行、副作用已落库，
        # 此时再返回 403 已无意义。安全决策必须在任何业务逻辑执行之前完成。
        if method in ("POST", "PUT", "DELETE") and not path.startswith("/api/health"):
            header_token = request.headers.get("X-CSRF-Token", "")
            cookie_token = request.cookies.get("apex_csrf", "")
            # 豁免：本机直连（本地开发）、TestClient；经 nginx 反代的公网流量不豁免
            is_local = ip in _LOOPBACK_IPS
            if not is_local:
                if not header_token or not cookie_token:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "缺少 CSRF token，请刷新页面后重试"},
                        headers={"Retry-After": "1"},
                    )
                if not hmac.compare_digest(header_token, cookie_token):
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF token 不匹配，请刷新页面后重试"},
                        headers={"Retry-After": "1"},
                    )

        response = await call_next(request)

        # 签发 CSRF cookie（httponly=False：前端 JS 需要读它回填请求头）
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
    """简单令牌桶限流（per-IP）。

    默认：每个 IP 每秒 30 次请求。超限返回 429。
    可通过 app.state.rate_limit_config 配置：
        {"qps": 30, "burst": 60, "whitelist": ["/api/health"]}
    """

    _MAX_BUCKETS = 10_000  # 公网部署防护：桶数量上限，超限时清理最久未活跃的一半

    def __init__(self, app, qps: int = 30, burst: int = 60, whitelist: list[str] | None = None) -> None:
        super().__init__(app)
        self._qps = qps
        self._burst = burst
        self._whitelist = set(whitelist or [])
        # 令牌桶状态: {ip: (last_refill_time, tokens)}
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path in self._whitelist:
            return await call_next(request)

        ip = client_ip(request)

        # 补充-检查-扣减在同一把锁内完成：拆成两次加锁时，
        # 并发请求会基于同一份 tokens 快照各自扣减，限流被击穿。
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
    """会话认证：解析 apex_session cookie → contextvar；API 未登录一律 401。

    公开路径：/api/auth/*（注册登录）、/api/health、非 /api 路径（静态 SPA，
    登录界面由前端渲染）。其余 /api/* 必须已登录。
    """

    _PUBLIC_PREFIXES = ("/api/auth/", "/api/health")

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
    """统一错误处理：将未捕获的异常转为友好的 JSON 响应。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            request_id = getattr(request.state, "request_id", "?")
            path = request.url.path

            # 记录详细错误
            tb_str = "".join(traceback.format_exception(exc))
            _logger.error(
                f"{request_id} {request.method} {path} "
                f"→ {type(exc).__name__}: {exc}\n{tb_str[:1000]}",
            )

            return JSONResponse(
                status_code=500,
                content={
                    "detail": "服务器内部错误",
                    "error": str(exc)[:500],
                    "request_id": request_id,
                },
            )


def register_middlewares(app: FastAPI) -> None:
    """将所有中间件注册到 FastAPI app。"""
    # 认证最先注册 = 最贴近路由执行（contextvar 覆盖整个业务处理期）
    app.add_middleware(AuthMiddleware)
    # 错误处理在最外层（最先拦截）
    app.add_middleware(ExceptionHandlerMiddleware)
    # 限流在中间
    app.add_middleware(
        RateLimitMiddleware,
        qps=30,
        burst=60,
        whitelist=["/api/health", "/"],
    )
    # 请求日志在最内层（最后执行，最先看到请求）
    app.add_middleware(RequestLoggingMiddleware)
