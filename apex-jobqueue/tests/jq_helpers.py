"""apex-jobqueue 测试辅助函数（独立模块，避免相对导入问题）。"""

from __future__ import annotations

import time

from apex_jobqueue import JobManager, JobStatus


def wait_terminal(mgr: JobManager, job_id: str, timeout: float = 5.0) -> JobStatus:
    """轮询等待任务进入终止态，返回最终状态。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = mgr.get_job_status(job_id)
        if status.is_terminal:
            return status
        time.sleep(0.005)
    raise TimeoutError(
        f"任务 {job_id} 在 {timeout}s 内未结束（当前 {mgr.get_job_status(job_id)}）"
    )
