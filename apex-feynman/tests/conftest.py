"""apex-feynman 测试公共夹具。"""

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
def job_manager(db: Database) -> Iterator[Any]:
    """每个测试用独立的任务管理器（自带 :memory: 任务库），避免全局单例跨测试污染。"""
    from apex_jobqueue import JobManager, set_default_manager

    manager = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(manager)
    yield manager
    manager.shutdown(wait=True)
    set_default_manager(JobManager(db_path=":memory:", max_workers=1))


@pytest.fixture()
def problem() -> Problem:
    return Problem(
        content="讲讲分离参数法求参数范围",
        answer="a <= 1",
        knowledge_points=["分离参数", "最值"],
        difficulty=0.6,
        category="函数",
    )


@pytest.fixture()
def question_id(db: Database) -> int:
    return questions_crud.create(
        db,
        Question(
            content="讲讲分离参数法求参数范围",
            answer="a <= 1",
            category="函数",
            sub_category="分离参数",
            difficulty=0.6,
        ),
    )


@pytest.fixture()
def good_explanation() -> str:
    return (
        "首先，因为要求参数 a 的范围，所以把含 a 的项分离到不等式一边，"
        "这样就把含参问题转化为求另一边函数的最值问题。本质是利用 a≥f(x) 恒成立等价于 "
        "a≥f(x) 的最大值。前提条件是分离时不等号方向不变，否则需要分类讨论。"
        "推导时要注意定义域，最后回代检验。"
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
                        "prompt_tokens": 40,
                        "completion_tokens": 30,
                        "completion_tokens_details": {"reasoning_tokens": 20},
                    },
                    "model": "deepseek-reasoner",
                    "finish_reason": "stop",
                }
            )
        return DeepSeekClient(
            config=cfg, transport=ScriptedTransport(responses), sleep_func=lambda _s: None
        )

    return _factory
