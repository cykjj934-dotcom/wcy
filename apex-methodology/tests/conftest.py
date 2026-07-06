"""apex-methodology 测试公共夹具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Attempt, Question, Solution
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
def seeded_db(db: Database) -> Database:
    """含函数类题（带多解法与错题记录）的数据库。"""
    q1 = questions_crud.create(
        db,
        Question(content="用换元法求 y = sqrt(x) + x 的最值", answer="", category="函数",
                 difficulty=0.6, is_premium=True, quality_score=0.9),
    )
    q2 = questions_crud.create(
        db,
        Question(content="分离参数求 a 的范围使 a >= f(x) 恒成立", answer="", category="函数",
                 difficulty=0.7, quality_score=0.5),
    )
    q3 = questions_crud.create(
        db,
        Question(content="用数学归纳法证明数列命题", answer="", category="数列", difficulty=0.65),
    )
    solutions_crud.create(db, Solution(question_id=q1, method_name="换元法", content="设 t=sqrt(x)",
                                       method_type="通用解", computation_load=0.5, difficulty=0.5))
    solutions_crud.create(db, Solution(question_id=q1, method_name="数形结合", content="画图观察",
                                       method_type="巧解", computation_load=0.2, difficulty=0.6,
                                       is_optimal=True))
    attempts_crud.create(db, Attempt(question_id=q2, is_correct=False, mistake_type="计算错误"))
    attempts_crud.create(db, Attempt(question_id=q2, is_correct=False, mistake_type="概念错误"))
    db._ids = {"q1": q1, "q2": q2, "q3": q3}  # type: ignore[attr-defined]
    return db


@pytest.fixture()
def make_client(tmp_path: Path) -> Callable[[list[Any]], DeepSeekClient]:
    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=100.0)

    def _factory(payloads: list[Any]) -> DeepSeekClient:
        responses = []
        for payload in payloads:
            content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
            responses.append(
                {
                    "content": content,
                    "reasoning_content": "",
                    "usage": {"prompt_tokens": 40, "completion_tokens": 30,
                              "completion_tokens_details": {"reasoning_tokens": 20}},
                    "model": "deepseek-reasoner",
                    "finish_reason": "stop",
                }
            )
        return DeepSeekClient(config=cfg, transport=ScriptedTransport(responses),
                              sleep_func=lambda _s: None)

    return _factory


@pytest.fixture()
def job_manager(db: Database) -> Iterator[Any]:
    """独立任务管理器（自带 :memory: 任务库），避免全局单例跨测试污染。"""
    from apex_jobqueue import JobManager, set_default_manager

    manager = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(manager)
    yield manager
    manager.shutdown(wait=True)
    set_default_manager(JobManager(db_path=":memory:", max_workers=1))
