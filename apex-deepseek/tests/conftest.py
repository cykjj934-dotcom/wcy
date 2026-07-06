"""apex-deepseek 测试公共夹具。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

import pytest

# importlib 导入模式下手动把测试目录加入 sys.path，使 ds_helpers 可被导入。
sys.path.insert(0, str(Path(__file__).parent))

from apex_config import AppConfig
from apex_deepseek import DeepSeekClient
from apex_deepseek.transport import ScriptedTransport


@pytest.fixture()
def config(tmp_path: Path) -> AppConfig:
    """使用临时 data_dir 的配置，避免污染 ~/.apex。"""
    return AppConfig(data_dir=tmp_path / "apex", daily_api_budget=2.0, monthly_cost_limit=50.0)


@pytest.fixture()
def make_client(config: AppConfig) -> Callable[..., DeepSeekClient]:
    """返回一个工厂：给定 ScriptedTransport 构建离线客户端（无 sleep）。"""

    def _factory(transport: ScriptedTransport, **kwargs: Any) -> DeepSeekClient:
        kwargs.setdefault("sleep_func", lambda _s: None)
        return DeepSeekClient(config=config, transport=transport, **kwargs)

    return _factory
