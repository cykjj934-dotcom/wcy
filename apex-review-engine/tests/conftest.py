"""apex-review-engine 测试公共夹具。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, Question
from apex_deepseek import DeepSeekClient
from apex_deepseek.transport import ScriptedTransport

# 固定的参考日期与「本周」内的时间戳（确保复盘能命中这些 attempt）。
REF_DATE = date(2026, 6, 22)  # 周一所在周：2026-06-22 是周一
IN_WEEK_TS = "2026-06-23T10:00:00"  # 该周内


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def review_db(db: Database) -> Database:
    """含知识点、题目与本周错题的数据库。"""
    k_fn = knowledge_crud.create(db, KnowledgeTag(name="函数", category="函数"))
    k_log = knowledge_crud.create(db, KnowledgeTag(name="对数函数", category="函数", parent_id=k_fn))
    q1 = questions_crud.create(db, Question(content="求 y=log2(x^2-1) 定义域", answer="",
                                            category="函数", difficulty=0.4))
    q2 = questions_crud.create(db, Question(content="对数运算化简 log", answer="",
                                            category="函数", difficulty=0.6))
    q3 = questions_crud.create(db, Question(content="分类讨论 ax^2+bx+c", answer="",
                                            category="函数", difficulty=0.7))
    for q in (q1, q2, q3):
        knowledge_crud.link_question(db, knowledge_id=k_log, question_id=q)
    # 本周作答（显式时间戳）。
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=False, mistake_type="概念错误",
                                     created_at=IN_WEEK_TS))
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=False, mistake_type="概念错误",
                                     created_at=IN_WEEK_TS))
    attempts_crud.create(db, Attempt(question_id=q2, is_correct=False, mistake_type="计算错误",
                                     created_at=IN_WEEK_TS))
    attempts_crud.create(db, Attempt(question_id=q3, is_correct=True, created_at=IN_WEEK_TS))
    db._ids = {"k_fn": k_fn, "k_log": k_log, "q1": q1, "q2": q2, "q3": q3}  # type: ignore[attr-defined]
    return db


@pytest.fixture()
def make_client(tmp_path: Path) -> Callable[[list[Any]], DeepSeekClient]:
    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=100.0)

    def _factory(payloads: list[Any]) -> DeepSeekClient:
        responses = []
        for payload in payloads:
            content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
            responses.append(
                {"content": content, "reasoning_content": "",
                 "usage": {"prompt_tokens": 40, "completion_tokens": 30,
                           "completion_tokens_details": {"reasoning_tokens": 20}},
                 "model": "deepseek-reasoner", "finish_reason": "stop"}
            )
        return DeepSeekClient(config=cfg, transport=ScriptedTransport(responses),
                              sleep_func=lambda _s: None)

    return _factory


@pytest.fixture()
def job_manager(db: Database) -> Iterator[Any]:
    from apex_jobqueue import JobManager, set_default_manager

    manager = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(manager)
    yield manager
    manager.shutdown(wait=True)
    set_default_manager(JobManager(db_path=":memory:", max_workers=1))
