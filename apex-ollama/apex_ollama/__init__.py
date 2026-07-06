"""apex-ollama — 本地 LLM 客户端。

Ollama 集成 + 智能路由 + 本地优先降级。
"""

from __future__ import annotations

from .client import OllamaClient
from .router import LLMRouter

__all__ = ["LLMRouter", "OllamaClient"]
