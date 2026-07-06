"""apex-socrates 测试公共夹具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_deepseek import DeepSeekClient, Problem
from apex_deepseek.transport import ScriptedTransport


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def problem() -> Problem:
    return Problem(
        content="求 f(x) = x^2 的导数",
        answer="2*x",
        knowledge_points=["导数"],
        difficulty=0.4,
        category="导数",
    )


@pytest.fixture()
def question_id(db: Database) -> int:
    return questions_crud.create(
        db,
        Question(
            content="求 f(x) = x^2 的导数",
            answer="2*x",
            category="导数",
            sub_category="求导法则",
            difficulty=0.4,
        ),
    )


@pytest.fixture()
def make_client(tmp_path: Path) -> Callable[[list[Any]], DeepSeekClient]:
    """构造按脚本依次返回 JSON/文本的离线 AI 客户端。"""
    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=100.0)

    def _factory(payloads: list[Any]) -> DeepSeekClient:
        responses = []
        for payload in payloads:
            content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
            responses.append(
                {
                    "content": content,
                    "reasoning_content": "",
                    "usage": {
                        "prompt_tokens": 30,
                        "completion_tokens": 20,
                        "completion_tokens_details": {"reasoning_tokens": 10},
                    },
                    "model": "deepseek-reasoner",
                    "finish_reason": "stop",
                }
            )
        return DeepSeekClient(
            config=cfg, transport=ScriptedTransport(responses), sleep_func=lambda _s: None
        )

    return _factory
