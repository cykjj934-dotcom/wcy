"""apex-classifier 测试公共夹具。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_deepseek import DeepSeekClient
from apex_deepseek.transport import ScriptedTransport


def _response_with(content: str) -> dict[str, Any]:
    return {
        "content": content, "reasoning_content": "",
        "usage": {"prompt_tokens": 40, "completion_tokens": 20,
                  "completion_tokens_details": {"reasoning_tokens": 30}},
        "model": "deepseek-reasoner", "finish_reason": "stop",
    }


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def ai_client(tmp_path: Path) -> Callable[..., DeepSeekClient]:
    """工厂：给定 JSON 对象/异常，构建返回这些结构化输出的离线客户端。"""
    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=10.0)

    def _factory(*payloads: Any) -> DeepSeekClient:
        responses = []
        for p in payloads:
            if isinstance(p, Exception):
                responses.append(p)
            elif isinstance(p, str):
                responses.append(_response_with(p))
            else:
                responses.append(_response_with(json.dumps(p, ensure_ascii=False)))
        return DeepSeekClient(config=cfg, transport=ScriptedTransport(responses),
                              sleep_func=lambda _s: None)

    return _factory
