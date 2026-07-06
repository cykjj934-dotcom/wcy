"""apex-socrates 自定义异常。

所有异常继承 :class:`SocratesError`，禁止裸 ``raise Exception``。错误信息均包含问题
原因与修复建议。
"""

from __future__ import annotations


class SocratesError(Exception):
    """apex-socrates 的异常基类。"""


class DialogClosedError(SocratesError):
    """对话已结束（答对或已给出完整答案）后仍尝试继续作答。"""


class InvalidHintLevelError(SocratesError):
    """请求的提示层级超出有效范围。"""


class SessionNotStartedError(SocratesError):
    """在未开始对话的会话上调用了需要进行中状态的方法。"""


class StreamlitNotAvailableError(SocratesError):
    """未安装 streamlit 却调用了 UI 组件。"""
