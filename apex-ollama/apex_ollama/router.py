"""智能路由：本地优先，API 增强降级。"""

from __future__ import annotations

from typing import Any

from apex_config import AppConfig
from apex_logger import get_logger

from .client import OllamaClient

_logger = get_logger(__name__)


class LLMRouter:
    """本地模型优先的智能路由器。

    策略：
    - 简单任务 → 本地 Ollama
    - 复杂任务 → 优先本地，失败/质量差时回退 DeepSeek API
    - 用户配置 prefer_local_model=True 时强制本地

    用法::

        config = AppConfig()
        router = LLMRouter(config)
        answer = router.complete("解方程 x^2 = 4", task_type="math")
    """

    def __init__(self, config: AppConfig) -> None:
        """初始化路由器。

        Args:
            config: 应用全局配置。
        """
        self.config = config
        self._ollama: OllamaClient | None = None
        self._deepseek_available = bool(config.deepseek_api_key)

    @property
    def ollama(self) -> OllamaClient:
        """懒加载 Ollama 客户端。"""
        if self._ollama is None:
            self._ollama = OllamaClient(
                model=self.config.ollama_model,
                base_url=self.config.ollama_base_url,
                timeout=self.config.ollama_timeout,
            )
        return self._ollama

    def complete(self, prompt: str, *, task_type: str = "simple") -> str:
        """智能路由补全请求。

        Args:
            prompt: 提示文本。
            task_type: 任务类型（simple/complex）。

        Returns:
            模型回复文本。

        Raises:
            RuntimeError: 所有可用模型均失败。
        """
        force_local = self.config.prefer_local_model

        # 简单任务或强制本地 → 直接走 Ollama
        if task_type == "simple" or force_local:
            try:
                return self.ollama.chat(prompt)
            except RuntimeError:
                if force_local:
                    raise
                # 本地不可用，尝试 API（如果配置了）
                if self._deepseek_available:
                    _logger.info("Ollama 不可用，回退 DeepSeek API")
                    return self._complete_deepseek(prompt)

        # 复杂任务：优先本地，失败回退 API
        if task_type == "complex":
            if self._deepseek_available and not force_local:
                try:
                    return self._complete_deepseek(prompt)
                except Exception:
                    _logger.info("DeepSeek API 失败，回退 Ollama")
            # API 不可用或失败 → 本地
            return self.ollama.chat(prompt)

        return self.ollama.chat(prompt)

    def complete_structured(
        self, prompt: str, *, task_type: str = "simple"
    ) -> dict[str, Any]:
        """结构化输出路由。

        Args:
            prompt: 提示文本。
            task_type: 任务类型。

        Returns:
            解析后的 dict。

        Raises:
            RuntimeError: 所有可用模型均失败。
        """
        force_local = self.config.prefer_local_model

        if task_type == "simple" or force_local:
            try:
                return self.ollama.chat_structured(prompt)
            except RuntimeError:
                if force_local:
                    raise
                if self._deepseek_available:
                    return self._complete_deepseek_structured(prompt)
                raise

        if self._deepseek_available and not force_local:
            try:
                return self._complete_deepseek_structured(prompt)
            except Exception:
                pass
        return self.ollama.chat_structured(prompt)

    def is_ollama_available(self) -> bool:
        """本地 Ollama 是否可用。"""
        return self.ollama.is_available()

    def _complete_deepseek(self, prompt: str) -> str:
        """通过 DeepSeek API 补全（保留兼容旧模块）。"""
        try:
            from apex_deepseek import DeepSeekClient

            client = DeepSeekClient(api_key=self.config.deepseek_api_key)
            return client.chat(prompt)
        except ImportError:
            raise RuntimeError("DeepSeek API 客户端不可用，请安装 apex-deepseek。")

    def _complete_deepseek_structured(self, prompt: str) -> dict[str, Any]:
        """通过 DeepSeek API 结构化输出。"""
        try:
            from apex_deepseek import DeepSeekClient

            client = DeepSeekClient(api_key=self.config.deepseek_api_key)
            return client.chat_structured(prompt)
        except ImportError:
            raise RuntimeError("DeepSeek API 客户端不可用。")
