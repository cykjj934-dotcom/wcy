"""apex-ollama 客户端测试（离线，不依赖 Ollama 服务）。"""

from __future__ import annotations

from unittest.mock import patch
import httpx


class TestOllamaClient:
    """OllamaClient 单元测试（离线）。"""

    def test_client_construction(self):
        """客户端构建不崩溃。"""
        from apex_ollama import OllamaClient

        client = OllamaClient(model="qwen2.5-math:7b")
        assert client.model == "qwen2.5-math:7b"
        assert "localhost" in client.base_url

    def test_is_available_offline(self):
        """离线时应返回 False（不抛异常）。"""
        from apex_ollama import OllamaClient

        client = OllamaClient(timeout=1)
        with patch("httpx.get", side_effect=httpx.ConnectError("Connection refused")):
            assert client.is_available() is False

    def test_list_models_offline(self):
        """离线时应返回空列表。"""
        from apex_ollama import OllamaClient

        client = OllamaClient(timeout=1)
        with patch("httpx.get", side_effect=httpx.ConnectError("Connection refused")):
            assert client.list_models() == []


class TestLLMRouter:
    """LLMRouter 路由逻辑测试。"""

    def test_router_construction(self):
        """路由器构建不崩溃。"""
        from apex_config import AppConfig
        from apex_ollama import LLMRouter

        config = AppConfig()
        router = LLMRouter(config)
        assert router.config is config

    def test_ollama_availability_check(self):
        """离线时检查应返回 False。"""
        from apex_config import AppConfig
        from apex_ollama import LLMRouter

        config = AppConfig()
        router = LLMRouter(config)
        with patch("httpx.get", side_effect=httpx.ConnectError("Connection refused")):
            assert not router.is_ollama_available()
