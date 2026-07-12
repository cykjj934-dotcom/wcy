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


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()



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
