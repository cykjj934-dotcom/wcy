"""apex-parser 测试公共夹具。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from apex_config import AppConfig
from apex_deepseek import DeepSeekClient
from apex_deepseek.transport import ScriptedTransport


def _response_with(content: str) -> dict[str, Any]:
    return {
        "content": content,
        "reasoning_content": "",
        "usage": {"prompt_tokens": 50, "completion_tokens": 30,
                  "completion_tokens_details": {"reasoning_tokens": 40}},
        "model": "deepseek-reasoner",
        "finish_reason": "stop",
    }


@pytest.fixture()
def config(tmp_path: Path) -> AppConfig:
    return AppConfig(data_dir=tmp_path / "apex", daily_api_budget=10.0)


@pytest.fixture()
def ai_client(config: AppConfig) -> Callable[..., DeepSeekClient]:
    """工厂：给定若干 JSON 对象（或异常），构建返回这些结构化输出的离线客户端。"""

    def _factory(*payloads: Any) -> DeepSeekClient:
        responses = []
        for p in payloads:
            if isinstance(p, Exception):
                responses.append(p)
            elif isinstance(p, str):
                responses.append(_response_with(p))
            else:
                responses.append(_response_with(json.dumps(p, ensure_ascii=False)))
        tp = ScriptedTransport(responses)
        return DeepSeekClient(config=config, transport=tp, sleep_func=lambda _s: None)

    return _factory
