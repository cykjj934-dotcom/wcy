"""apex-mindmap 自定义异常。

所有异常继承 :class:`MindmapError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class MindmapError(Exception):
    """apex-mindmap 的异常基类。"""


class UnknownFormatError(MindmapError):
    """请求了不支持的导出格式。"""


class EmptyMindmapError(MindmapError):
    """思维导图为空，无法导出。"""
