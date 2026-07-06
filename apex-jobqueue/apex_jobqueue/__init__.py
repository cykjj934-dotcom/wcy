"""apex-jobqueue — Project Apex 异步任务队列。

把耗时操作（AI 调用、批量导入等）放到后台线程执行，UI 通过轮询刷新进度，
彻底解决 Streamlit 同步 UI 的卡死问题。

典型用法::

    from apex_jobqueue import submit_job, get_job, JobStatus

    def heavy(progress_callback=None):
        if progress_callback:
            progress_callback(50, "处理中...")
        return {"ok": True}

    job_id = submit_job("demo", heavy)   # 立即返回，不阻塞
    job = get_job(job_id)
"""

from __future__ import annotations

from .exceptions import (
    JobCancelledError,
    JobNotFoundError,
    JobQueueError,
    JobRetryError,
    StreamlitNotAvailableError,
)
from .executor import CancelToken, Executor
from .manager import (
    JobManager,
    cancel_job,
    cleanup_old_jobs,
    get_default_manager,
    get_job,
    get_job_status,
    list_jobs,
    retry_job,
    set_default_manager,
    submit_job,
)
from .models import Job, JobStatus
from .st_integration import st_job_badge, st_job_progress
from .storage import JobStorage

__all__ = [
    "CancelToken",
    "Executor",
    "Job",
    "JobCancelledError",
    "JobManager",
    "JobNotFoundError",
    "JobQueueError",
    "JobRetryError",
    "JobStatus",
    "JobStorage",
    "StreamlitNotAvailableError",
    "cancel_job",
    "cleanup_old_jobs",
    "get_default_manager",
    "get_job",
    "get_job_status",
    "list_jobs",
    "retry_job",
    "set_default_manager",
    "st_job_badge",
    "st_job_progress",
    "submit_job",
]

__version__ = "0.1.0"
