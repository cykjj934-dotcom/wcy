"""HTTP 传输层抽象。

把网络细节与客户端逻辑（重试、计费、结构化解析）解耦：
- :class:`Transport` 协议定义 ``complete`` / ``stream`` 两个方法。
- :class:`HttpxTransport` 为真实实现（懒加载 httpx）。
- 测试可注入伪传输，完全离线验证客户端逻辑。
"""

from __future__ import annotations

from typing import Any, Iterator, Protocol, runtime_checkable

from .exceptions import APIError, RateLimitError, RetryableError, TransportNotAvailableError
from .models import StreamChunk, Usage


@runtime_checkable
class Transport(Protocol):
    """传输层协议。"""

    def complete(self, payload: dict[str, Any]) -> dict[str, Any]:
        """发起一次非流式请求，返回归一化后的响应字典::

            {"content": str, "reasoning_content": str, "usage": dict,
             "model": str, "finish_reason": str}
        """
        ...

    def stream(self, payload: dict[str, Any]) -> Iterator[StreamChunk]:
        """发起一次流式请求，逐片产出 :class:`StreamChunk`。"""
        ...


class HttpxTransport:
    """基于 httpx 的真实传输实现（OpenAI 兼容接口）。"""

    def __init__(self, *, base_url: str, api_key: str, timeout: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    def _httpx(self):  # pragma: no cover - 取决于是否安装 httpx
        try:
            import httpx

            return httpx
        except ImportError as exc:
            raise TransportNotAvailableError(
                "未安装 httpx，无法发起真实 API 调用。\n"
                "修复建议：pip install httpx 或安装 apex-deepseek[http]。"
            ) from exc

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def complete(self, payload: dict[str, Any]) -> dict[str, Any]:  # pragma: no cover - 需网络
        httpx = self._httpx()
        url = f"{self._base_url}/chat/completions"
        try:
            resp = httpx.post(url, json=payload, headers=self._headers(), timeout=self._timeout)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc.response.status_code, str(exc))
        except httpx.RequestError as exc:
            raise RetryableError(f"网络请求失败：{exc}") from exc
        data = resp.json()
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        return {
            "content": message.get("content", ""),
            "reasoning_content": message.get("reasoning_content", ""),
            "usage": data.get("usage", {}),
            "model": data.get("model", payload.get("model", "")),
            "finish_reason": choice.get("finish_reason", "stop"),
        }

    def stream(self, payload: dict[str, Any]) -> Iterator[StreamChunk]:  # pragma: no cover
        import json

        httpx = self._httpx()
        url = f"{self._base_url}/chat/completions"
        body = {**payload, "stream": True, "stream_options": {"include_usage": True}}
        try:
            with httpx.stream(
                "POST", url, json=body, headers=self._headers(), timeout=self._timeout
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    chunk = line[len("data:"):].strip()
                    if chunk == "[DONE]":
                        yield StreamChunk(done=True)
                        break
                    obj = json.loads(chunk)
                    yield _parse_stream_obj(obj)
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc.response.status_code, str(exc))
        except httpx.RequestError as exc:
            raise RetryableError(f"流式请求失败：{exc}") from exc

    @staticmethod
    def _raise_for_status(status: int, detail: str) -> None:
        if status == 429:
            raise RateLimitError(f"触发速率限制（429）：{detail}")
        if status >= 500:
            raise RetryableError(f"服务端错误（{status}）：{detail}")
        raise APIError(f"API 调用失败（{status}）：{detail}")


def _parse_stream_obj(obj: dict[str, Any]) -> StreamChunk:  # pragma: no cover - 由真实流触发
    choices = obj.get("choices", [])
    usage = Usage.from_dict(obj.get("usage")) if obj.get("usage") else None
    if not choices:
        return StreamChunk(done=False, usage=usage)
    delta = choices[0].get("delta", {})
    finish = choices[0].get("finish_reason")
    return StreamChunk(
        delta_content=delta.get("content") or "",
        delta_reasoning=delta.get("reasoning_content") or "",
        done=finish is not None,
        usage=usage,
    )


class ScriptedTransport:
    """测试用伪传输：按脚本返回响应或抛出异常。"""

    def __init__(
        self,
        responses: list[Any] | None = None,
        stream_chunks: list[StreamChunk] | None = None,
    ) -> None:
        """
        Args:
            responses: 依次返回的响应；元素可以是 dict（直接返回）或
                Exception 实例（抛出，用于测试重试）。
            stream_chunks: 流式调用要产出的片段列表。
        """
        self._responses = list(responses or [])
        self._stream_chunks = list(stream_chunks or [])
        self.calls: list[dict[str, Any]] = []
        self.stream_calls: list[dict[str, Any]] = []

    def complete(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(payload)
        if not self._responses:
            raise APIError("ScriptedTransport 没有更多响应可返回。")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def stream(self, payload: dict[str, Any]) -> Iterator[StreamChunk]:
        self.stream_calls.append(payload)
        for chunk in self._stream_chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk
