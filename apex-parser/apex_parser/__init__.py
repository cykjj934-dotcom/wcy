"""apex-parser — Project Apex AI 题目解析器。

把原始题目文本解析为结构化数据：题干、答案、分类、知识点、难度等。结合 AI
深度解析与本地兜底 + apex-math 校验，确保解析质量与可用性。

典型用法::

    from apex_parser import parse_question
    q = parse_question("求函数 f(x)=x^2 的导数", client)   # client 为 DeepSeekClient
    print(q.category, q.confidence, q.needs_review)
"""

from __future__ import annotations

from .ai_parser import parse_question, parse_solution
from .batch import parse_batch
from .exceptions import (
    AIParseError,
    LocalParseError,
    ParserError,
    ValidationError,
)
from .knowledge import extract_knowledge_points
from .local_parser import parse_question_local, parse_solution_local
from .models import (
    BatchItemResult,
    BatchResult,
    KnowledgeDict,
    ParseSource,
    QuestionDict,
    QuestionType,
    StepDict,
)
from .validator import check_answer_parseable, compute_confidence, validate_question

__all__ = [
    "AIParseError",
    "BatchItemResult",
    "BatchResult",
    "KnowledgeDict",
    "LocalParseError",
    "ParseSource",
    "ParserError",
    "QuestionDict",
    "QuestionType",
    "StepDict",
    "ValidationError",
    "check_answer_parseable",
    "compute_confidence",
    "extract_knowledge_points",
    "parse_batch",
    "parse_question",
    "parse_question_local",
    "parse_solution",
    "parse_solution_local",
    "validate_question",
]

__version__ = "0.1.0"
