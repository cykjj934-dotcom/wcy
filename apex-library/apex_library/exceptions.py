"""apex-library 自定义异常类。"""

from __future__ import annotations


class LibraryError(Exception):
    """题库子系统异常基类。"""


class QuestionNotFoundError(LibraryError):
    """题目不存在。"""


class DuplicateQuestionError(LibraryError):
    """重复题目（添加时检测到高相似度）。"""


class InvalidSearchError(LibraryError):
    """非法的搜索/筛选条件。"""
