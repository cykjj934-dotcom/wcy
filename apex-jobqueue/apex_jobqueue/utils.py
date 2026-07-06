"""apex-jobqueue 工具函数。"""

from __future__ import annotations

import inspect
import uuid
from typing import Callable


def new_job_id(job_type: str) -> str:
    """生成任务唯一 ID（含类型前缀，便于肉眼识别）。"""
    return f"{job_type}-{uuid.uuid4().hex[:12]}"


def accepts_kwarg(func: Callable[..., object], name: str) -> bool:
    """判断函数是否接受某个关键字参数（用于决定是否注入回调）。

    若函数声明了 ``**kwargs``，也视为接受。

    Args:
        func: 目标可调用对象。
        name: 关键字参数名。

    Returns:
        是否接受该关键字参数。
    """
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    for param in sig.parameters.values():
        if param.kind is inspect.Parameter.VAR_KEYWORD:
            return True
        if param.name == name and param.kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            return True
    return False
