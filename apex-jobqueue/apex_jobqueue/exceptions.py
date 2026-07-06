"""apex-jobqueue 自定义异常类。"""

from __future__ import annotations


class JobQueueError(Exception):
    """任务队列异常基类。"""


class JobNotFoundError(JobQueueError):
    """按 job_id 查不到任务。"""


class JobCancelledError(JobQueueError):
    """任务在执行中被取消（协作式取消时由进度回调抛出）。"""


class JobRetryError(JobQueueError):
    """任务无法重试（原始任务函数已不在内存注册表中）。"""


class StreamlitNotAvailableError(JobQueueError):
    """未安装 streamlit，无法使用 UI 集成组件。"""
