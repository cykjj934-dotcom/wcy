"""apex-db CRUD 子包。

按实体分模块，统一以 ``Database`` 实例为第一参数。导入方式::

    from apex_db.crud import questions, links, memory
    qid = questions.create(db, Question(content="...", answer="..."))
"""

from __future__ import annotations

from . import (
    attempts,
    gamify,
    jobs,
    knowledge,
    links,
    memory,
    questions,
    reviews,
    solutions,
)

__all__ = [
    "attempts",
    "gamify",
    "jobs",
    "knowledge",
    "links",
    "memory",
    "questions",
    "reviews",
    "solutions",
]
