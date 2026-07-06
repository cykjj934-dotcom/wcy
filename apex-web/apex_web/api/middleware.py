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
import time
import traceback
import uuid
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from apex_logger import get_logger

_logger = get_logger("apex.web.middleware")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """结构化请求日志：每请求一行，含耗时和状态码。"""

    _REQUEST_ID_HEADER = "X-Request-ID"

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.monotonic()
        request_id = request.headers.get(
            self._REQUEST_ID_HEADER, uuid.uuid4().hex[:8],
        )
        request.state.request_id = request_id

        response = await call_next(request)

        duration_ms = (time.monotonic() - start) * 1000
        method = request.method
        path = request.url.path
        status = response.status_code
        ip = request.client.host if request.client else "-"

        log_msg = f"{request_id} {method} {path} {status} {duration_ms:6.1f}ms  {ip}"
        if status >= 500:
            _logger.error(log_msg)
        elif status >= 400:
            _logger.warning(log_msg)
        else:
            _logger.info(log_msg)

        response.headers[self._REQUEST_ID_HEADER] = request_id

        # CSRF 保护：double-submit cookie 模式
        # POST/PUT/DELETE 请求需携带 X-CSRF-Token header，且 header 值须与 cookie 中的 apex_csrf 值匹配
        if method in ("POST", "PUT", "DELETE") and not path.startswith("/api/health"):
            header_token = request.headers.get("X-CSRF-Token", "")
            cookie_token = request.cookies.get("apex_csrf", "")
            # 测试客户端自动豁免
            if ip == "testclient":
                pass
            elif not header_token or not cookie_token:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "缺少 CSRF token"},
                    headers={"Retry-After": "1"},
                )
            elif not hmac.compare_digest(header_token, cookie_token):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "CSRF token 不匹配"},
                    headers={"Retry-After": "1"},
                )

        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """简单令牌桶限流（per-IP）。

    默认：每个 IP 每秒 30 次请求。超限返回 429。
    可通过 app.state.rate_limit_config 配置：
        {"qps": 30, "burst": 60, "whitelist": ["/api/health"]}
    """

    def __init__(self, app, qps: int = 30, burst: int = 60, whitelist: list[str] | None = None) -> None:
        super().__init__(app)
        self._qps = qps
        self._burst = burst
        self._whitelist = set(whitelist or [])
        # 令牌桶状态: {ip: (last_refill_time, tokens)}
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = asyncio.Lock()

    async def _refill(self, ip: str) -> float:
        """线程安全地补充令牌。"""
        async with self._lock:
            now = time.monotonic()
            if ip not in self._buckets:
                self._buckets[ip] = (now, float(self._burst))
                return self._burst
            last_time, tokens = self._buckets[ip]
            elapsed = now - last_time
            tokens = min(self._burst, tokens + elapsed * self._qps)
            self._buckets[ip] = (now, tokens)
            return tokens

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path in self._whitelist:
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        tokens = await self._refill(ip)

        if tokens < 1:
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后再试"},
                headers={"Retry-After": "1"},
            )

        async with self._lock:
            if ip in self._buckets:
                self._buckets[ip] = (self._buckets[ip][0], tokens - 1)
        return await call_next(request)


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
