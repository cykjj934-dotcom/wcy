"""Ollama REST API 客户端。"""

from __future__ import annotations

import json
from typing import Any, Iterator

import httpx

from apex_logger import get_logger

_logger = get_logger(__name__)


class OllamaClient:
    """Ollama REST API 封装。

    用法::

        client = OllamaClient(model="qwen2.5-math:7b")
        answer = client.chat("解方程 x^2 - 4 = 0")
    """

    def __init__(
        self,
        model: str = "qwen2.5-math:7b",
        base_url: str = "http://localhost:11434",
        timeout: int = 120,
    ) -> None:
        """初始化 Ollama 客户端。

        Args:
            model: 模型名称（如 qwen2.5-math:7b）。
            base_url: Ollama 服务地址。
            timeout: 请求超时秒数。
        """
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _api_url(self, path: str) -> str:
        return f"{self.base_url}/api{path}"

    def chat(self, prompt: str, *, system: str = "", temperature: float = 0.3) -> str:
        """发送聊天请求，返回模型输出文本。

        Args:
            prompt: 用户提示。
            system: 系统提示（可选）。
            temperature: 温度参数。

        Returns:
            模型回复文本。

        Raises:
            RuntimeError: Ollama 服务不可用或返回错误。
        """
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }

        try:
            # trust_env=False：Ollama 是本机/内网服务，绝不走 HTTP(S)_PROXY 系统代理
            # （开着 Clash 等代理的机器上，回环请求进代理会直接连接失败）
            resp = httpx.post(
                self._api_url("/chat"),
                json=payload,
                timeout=self.timeout,
                trust_env=False,
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("message", {}).get("content", "")
        except httpx.ConnectError:
            raise RuntimeError(
                f"无法连接 Ollama 服务（{self.base_url}）。\n"
                "修复建议：确认 Ollama 已启动，执行 `ollama serve`。"
            )
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama API 返回错误 {exc.response.status_code}：{exc.response.text}"
            ) from exc

    def chat_stream(self, prompt: str, *, system: str = "", temperature: float = 0.3) -> Iterator[str]:
        """发送聊天请求，流式产生生成的文本。"""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature},
        }

        try:
            with httpx.stream(
                "POST",
                self._api_url("/chat"),
                json=payload,
                timeout=self.timeout,
                trust_env=False,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
        except httpx.ConnectError:
            raise RuntimeError(
                f"无法连接 Ollama 服务（{self.base_url}）。\n"
                "修复建议：确认 Ollama 已启动，执行 `ollama serve`。"
            )
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama API 返回错误 {exc.response.status_code}：{exc.response.text}"
            ) from exc

    def chat_structured(
        self, prompt: str, *, system: str = "", temperature: float = 0.1
    ) -> dict[str, Any]:
        """请求结构化 JSON 输出。

        使用栈式括号匹配 + json_repair 兜底，处理嵌套花括号的数学公式。
        """
        json_hint = "\n请严格以 JSON 格式输出，不要包含其他文字。"
        full_system = system + json_hint
        text = self.chat(prompt, system=full_system, temperature=temperature)
        try:
            text = text.strip()
            # 尝试直接解析
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 栈式括号匹配（正确处理嵌套花括号）
        start = text.find("{")
        if start >= 0:
            depth = 0
            end = start
            for i in range(start, len(text)):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            if end > start:
                candidate = text[start:end + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    pass

        # 兜底：使用 json_repair 修复损坏的 JSON
        try:
            from json_repair import repair_json  # type: ignore
            repaired = repair_json(text)
            if isinstance(repaired, dict):
                return repaired
        except ImportError:
            pass
        except Exception:
            pass

        raise RuntimeError(
            f"Ollama 返回了非 JSON 格式：{text[:200]}..."
        )

    def is_available(self) -> bool:
        """检查 Ollama 服务是否可用。"""
        try:
            # 增加超时到10秒，避免因系统负载高导致误判；trust_env=False 见 chat()
            resp = httpx.get(self._api_url("/tags"), timeout=10, trust_env=False)
            return resp.status_code == 200
        except Exception as exc:
            _logger.debug("Ollama 不可用：%s", exc)
            return False

    def list_models(self) -> list[str]:
        """列出已安装的模型。"""
        try:
            resp = httpx.get(self._api_url("/tags"), timeout=10, trust_env=False)
            resp.raise_for_status()
            models = resp.json().get("models", [])
            return [m["name"] for m in models]
        except Exception:
            return []

    def warmup(self) -> bool:
        """轻量级预热：发一条极简请求让模型驻留内存，降低首次对话冷启动延迟。

        Returns:
            True 如果预热成功，False 如果服务不可用或预热失败。
        """
        try:
            resp = httpx.post(
                self._api_url("/chat"),
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": "ok"}],
                    "stream": False,
                    "options": {"keep_alive": "30m"},
                },
                timeout=60,
                trust_env=False,
            )
            resp.raise_for_status()
            return True
        except Exception:
            return False
