"""apex-premium 测试公共夹具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Question, Solution
from apex_deepseek import DeepSeekClient
from apex_deepseek.transport import ScriptedTransport


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def premium_db(db: Database) -> Database:
    """含若干题（部分高质量）+ 解法的数据库。"""
    q1 = questions_crud.create(db, Question(content="经典导数题", answer="2x",
                                            category="导数", difficulty=0.6, quality_score=0.9))
    q2 = questions_crud.create(db, Question(content="普通题", answer="",
                                            category="函数", difficulty=0.3, quality_score=0.4))
    q3 = questions_crud.create(db, Question(content="高质量三角题", answer="",
                                            category="三角函数", difficulty=0.7, quality_score=0.85))
    solutions_crud.create(db, Solution(question_id=q1, method_name="求导法则",
                                       method_category="导数", content="f'(x)=2x", is_optimal=True))
    solutions_crud.create(db, Solution(question_id=q1, method_name="定义法",
                                       method_category="导数", content="极限定义"))
    db._ids = {"q1": q1, "q2": q2, "q3": q3}  # type: ignore[attr-defined]
    return db


@pytest.fixture()
def ai_client(tmp_path: Path) -> Callable[..., DeepSeekClient]:
    """构造返回给定 JSON 的离线 AI 客户端。"""
    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=10.0)

    def _factory(payload: Any) -> DeepSeekClient:
        content = json.dumps(payload, ensure_ascii=False)
        resp = {"content": content, "reasoning_content": "",
                "usage": {"prompt_tokens": 40, "completion_tokens": 30,
                          "completion_tokens_details": {"reasoning_tokens": 50}},
                "model": "deepseek-reasoner", "finish_reason": "stop"}
        return DeepSeekClient(config=cfg, transport=ScriptedTransport([resp]),
                              sleep_func=lambda _s: None)

    return _factory
