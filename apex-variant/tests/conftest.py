"""apex-variant 测试公共夹具。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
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
def job_manager(db: Database) -> Iterator[Any]:
    """每个测试用独立的任务管理器（自带 :memory: 任务库），避免全局单例跨测试污染。

    任务库与业务 ``db`` 分离：``shutdown(wait=True)`` 只关自己的任务库并 join 工作线程，
    不会误关业务 db；且在 db 夹具拆除之前 join，杜绝「关库后后台线程仍在写」的竞态。
    """
    from apex_jobqueue import JobManager, set_default_manager

    manager = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(manager)
    yield manager
    manager.shutdown(wait=True)
    set_default_manager(JobManager(db_path=":memory:", max_workers=1))


@pytest.fixture()
def original_id(db: Database) -> int:
    """一道经典定义域原题，返回其 id。"""
    return questions_crud.create(
        db,
        Question(
            content=r"求 y = log2(x^2 - 2x - 3) 的定义域",
            answer="(-inf,-1)U(3,+inf)",
            category="函数",
            sub_category="定义域",
            difficulty=0.5,
        ),
    )


@pytest.fixture()
def make_client(tmp_path: Path) -> Callable[[list[Any]], DeepSeekClient]:
    """构造按脚本依次返回 JSON 的离线 AI 客户端。

    传入若干「响应负载」（dict 或 list），每个会被序列化为一条 ScriptedTransport 响应。
    """

    cfg = AppConfig(data_dir=tmp_path / "apex", daily_api_budget=100.0)

    def _factory(payloads: list[Any]) -> DeepSeekClient:
        responses = []
        for payload in payloads:
            content = json.dumps(payload, ensure_ascii=False)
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


@pytest.fixture()
def variant_payload() -> list[dict[str, Any]]:
    """两道差异化良好的定义域变式（AI 出题人返回）。"""
    return [
        {
            "content": r"求 y = 1/(\sqrt{3 - x}) + \ln(x + 1) 的定义域",
            "answer": "(-1, 3)",
            "difficulty": 0.6,
            "trap": "分母下根号>0 且 对数真数>0",
            "knowledge_points": ["定义域"],
            "solution_method": "联立不等式",
        },
        {
            "content": r"求 y = \sqrt{\log_2(x - 1)} 的定义域",
            "answer": "[2, +inf)",
            "difficulty": 0.65,
            "trap": "根号下对数 ≥ 0",
            "knowledge_points": ["定义域"],
            "solution_method": "log≥0 → 真数≥1",
        },
    ]
