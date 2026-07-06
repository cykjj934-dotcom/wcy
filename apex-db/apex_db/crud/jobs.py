"""后台批处理任务（jobs）CRUD。

注意：这里的 jobs 表面向「批处理记录」（导入/分析/生成的进度与结果文件），
与 apex-jobqueue 的低层执行队列（job_queue 表）是两个不同的关注点。
"""

from __future__ import annotations

from ..database import Database
from ..models import Job
from . import _engine as E

_TABLE = "jobs"


def create(db: Database, job: Job) -> int:
    """创建后台任务记录，自动填充创建时间，返回新 id。"""
    job.created_at = job.created_at or E.now_iso()
    return E.insert(db, _TABLE, job)


def get(db: Database, job_id: int) -> Job | None:
    """按 id 获取任务。"""
    return E.get_by_id(db, _TABLE, Job, job_id)


def update(db: Database, job_id: int, **changes: object) -> bool:
    """更新任务字段。"""
    return E.update_fields(db, _TABLE, job_id, dict(changes))


def mark_running(db: Database, job_id: int) -> bool:
    """标记任务开始执行。"""
    return update(db, job_id, status="running", started_at=E.now_iso())


def mark_completed(db: Database, job_id: int, *, result_path: str | None = None) -> bool:
    """标记任务完成。"""
    return update(
        db, job_id, status="completed", progress=1.0,
        completed_at=E.now_iso(), result_path=result_path,
    )


def mark_failed(db: Database, job_id: int, error: str) -> bool:
    """标记任务失败并记录错误。"""
    return update(
        db, job_id, status="failed", error_log=error, completed_at=E.now_iso()
    )


def update_progress(db: Database, job_id: int, progress: float) -> bool:
    """更新任务进度（0-1）。"""
    return update(db, job_id, progress=max(0.0, min(1.0, progress)))


def delete(db: Database, job_id: int) -> bool:
    """删除任务记录。"""
    return E.delete_by_id(db, _TABLE, job_id)


def list_by_status(db: Database, status: str, *, limit: int | None = None) -> list[Job]:
    """按状态列出任务。"""
    return E.list_rows(
        db, _TABLE, Job, where="status = ?", params=(status,),
        order_by="created_at DESC", limit=limit,
    )


def list_recent(db: Database, *, limit: int = 20) -> list[Job]:
    """最近的任务列表。"""
    return E.list_rows(db, _TABLE, Job, order_by="created_at DESC", limit=limit)
