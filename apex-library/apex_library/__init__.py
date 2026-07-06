"""apex-library — Project Apex 题库业务层。

封装数据库操作，提供高级题库管理：CRUD、筛选搜索、批量操作、统计、重复检测。

典型用法::

    from apex_library import add_question, search_questions, SearchFilter
    qid = add_question(db, Question(content="求导", answer="2x", category="导数"))
    result = search_questions(db, "导数", filter=SearchFilter(category="导数"))
"""

from __future__ import annotations

from . import batch
from .crud import (
    add_question,
    delete_question,
    deleted_question_ids,
    get_question,
    get_question_detail,
    is_deleted,
    require_question,
    restore_question,
    update_question,
)
from .duplicate import (
    find_duplicates,
    is_duplicate,
    math_equivalent,
    text_similarity,
)
from .exceptions import (
    DuplicateQuestionError,
    InvalidSearchError,
    LibraryError,
    QuestionNotFoundError,
)
from .models import (
    BatchResult,
    DuplicateMatch,
    LibraryStats,
    QuestionDetail,
    SearchFilter,
    SearchResult,
    SortBy,
)
from .search import search_questions
from .stats import get_library_stats

__all__ = [
    "BatchResult",
    "DuplicateMatch",
    "DuplicateQuestionError",
    "InvalidSearchError",
    "LibraryError",
    "LibraryStats",
    "QuestionDetail",
    "QuestionNotFoundError",
    "SearchFilter",
    "SearchResult",
    "SortBy",
    "add_question",
    "batch",
    "delete_question",
    "deleted_question_ids",
    "find_duplicates",
    "get_library_stats",
    "get_question",
    "get_question_detail",
    "is_deleted",
    "is_duplicate",
    "math_equivalent",
    "require_question",
    "restore_question",
    "search_questions",
    "text_similarity",
    "update_question",
]

__version__ = "0.1.0"
