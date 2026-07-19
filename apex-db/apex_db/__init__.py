"""apex-db — Project Apex 数据库层。

SQLite + WAL、完整表结构、按实体的 CRUD、版本迁移、修复与事务支持。

典型用法::

    from apex_db import Database, migrate
    from apex_db.crud import questions
    from apex_db.models import Question

    db = Database("~/.apex/knowledge.db")
    db.initialize()
    migrate(db)
    qid = questions.create(db, Question(content="题干", answer="答案"))
"""

from __future__ import annotations

from . import crud, models
from .database import CURRENT_SCHEMA_VERSION, Database
from .exceptions import (
    ConnectionError_,
    DatabaseError,
    IntegrityCheckError,
    MigrationError,
    RecordNotFoundError,
    RepairError,
    TransactionError,
)
from .migration import migrate, needs_migration
from .models import (
    Achievement,
    ApiUsage,
    Attempt,
    DailyRecord,
    Job,
    KnowledgeTag,
    Link,
    MemoryState,
    Question,
    QuestionKnowledge,
    QuestionTag,
    Review,
    Solution,
    SystemConfig,
    Tag,
    UserStats,
    infer_question_type,
)
from .repair import RepairReport, rebuild_indexes, repair_database

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "Achievement",
    "ApiUsage",
    "Attempt",
    "ConnectionError_",
    "DailyRecord",
    "Database",
    "DatabaseError",
    "IntegrityCheckError",
    "Job",
    "KnowledgeTag",
    "Link",
    "MemoryState",
    "MigrationError",
    "Question",
    "QuestionKnowledge",
    "QuestionTag",
    "RecordNotFoundError",
    "RepairError",
    "RepairReport",
    "Review",
    "Solution",
    "SystemConfig",
    "Tag",
    "TransactionError",
    "UserStats",
    "crud",
    "infer_question_type",
    "migrate",
    "models",
    "needs_migration",
    "rebuild_indexes",
    "repair_database",
]

__version__ = "0.1.0"
