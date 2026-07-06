"""任务状态持久化。

复用 apex-db 的 :class:`Database` 做连接管理与事务，自建 ``job_queue`` 表
（避免与 apex-db 自身的 ``jobs`` 批处理表重名）。所有更新走事务，进度回调
线程安全。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from apex_db import Database

from .exceptions import JobNotFoundError
from .models import Job, JobStatus

_DEFAULT_DB_PATH = Path.home() / ".apex" / "jobs.db"

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS job_queue (
    job_id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    progress INTEGER NOT NULL DEFAULT 0,
    progress_text TEXT NOT NULL DEFAULT '',
    result_data TEXT,
    error_message TEXT,
    created_at TIMESTAMP NOT NULL,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    metadata TEXT
)
"""

_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_jobqueue_status ON job_queue(status)",
    "CREATE INDEX IF NOT EXISTS idx_jobqueue_type ON job_queue(job_type)",
    "CREATE INDEX IF NOT EXISTS idx_jobqueue_created ON job_queue(created_at)",
)


def now_iso() -> str:
    """当前时间 ISO 字符串。"""
    return datetime.now().isoformat(timespec="seconds")


class JobStorage:
    """任务状态的 SQLite 存储。

    Examples:
        >>> storage = JobStorage(":memory:")
        >>> from apex_jobqueue.models import Job
        >>> storage.insert(Job(job_id="j1", job_type="demo"))
        >>> storage.get("j1").job_type
        'demo'
    """

    def __init__(self, db_path: Path | str | None = None, *, database: Database | None = None) -> None:
        """初始化存储。

        Args:
            db_path: 数据库路径，缺省 ``~/.apex/jobs.db``。``":memory:"`` 用内存库。
            database: 可选，直接复用一个已有的 apex-db Database 实例（与主库共享）。
        """
        if database is not None:
            self._db = database
            self._owns_db = False
        else:
            self._db = Database(db_path or _DEFAULT_DB_PATH, wal_mode=(db_path != ":memory:"))
            self._owns_db = True
        self._init_schema()

    def _init_schema(self) -> None:
        with self._db.transaction() as conn:
            conn.execute(_CREATE_TABLE)
            for stmt in _INDEXES:
                conn.execute(stmt)

    @property
    def database(self) -> Database:
        """底层 apex-db Database 实例。"""
        return self._db

    def insert(self, job: Job) -> None:
        """插入一条新任务记录。"""
        job.created_at = job.created_at or now_iso()
        row = job.to_row()
        columns = ", ".join(row)
        placeholders = ", ".join(f":{k}" for k in row)
        with self._db.transaction() as conn:
            conn.execute(
                f"INSERT INTO job_queue ({columns}) VALUES ({placeholders})", row
            )

    def get(self, job_id: str) -> Job | None:
        """按 job_id 查询任务，不存在返回 None。"""
        row = self._db.query_one("SELECT * FROM job_queue WHERE job_id = ?", (job_id,))
        return Job.from_row(row) if row else None

    def require(self, job_id: str) -> Job:
        """按 job_id 查询，不存在抛 :class:`JobNotFoundError`。"""
        job = self.get(job_id)
        if job is None:
            raise JobNotFoundError(
                f"找不到任务 {job_id}。修复建议：确认 job_id 是否正确，或任务是否已被清理。"
            )
        return job

    def get_status(self, job_id: str) -> JobStatus | None:
        """只查询状态（更快）。"""
        row = self._db.query_one("SELECT status FROM job_queue WHERE job_id = ?", (job_id,))
        return JobStatus(row["status"]) if row else None

    def update(self, job_id: str, **changes: Any) -> bool:
        """更新任务字段（在事务内，线程安全）。"""
        if not changes:
            return False
        assignments = ", ".join(f"{k} = ?" for k in changes)
        with self._db.transaction() as conn:
            cur = conn.execute(
                f"UPDATE job_queue SET {assignments} WHERE job_id = ?",
                (*changes.values(), job_id),
            )
            return cur.rowcount > 0

    def update_progress(self, job_id: str, progress: int, text: str) -> bool:
        """更新进度（0-100）与进度文字。"""
        clamped = max(0, min(100, int(progress)))
        return self.update(job_id, progress=clamped, progress_text=text)

    def list(
        self,
        *,
        job_type: str | None = None,
        status: JobStatus | None = None,
        limit: int = 20,
    ) -> list[Job]:
        """列出任务，可按类型/状态过滤，按创建时间倒序。"""
        clauses: list[str] = []
        params: list[Any] = []
        if job_type is not None:
            clauses.append("job_type = ?")
            params.append(job_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._db.query_all(
            f"SELECT * FROM job_queue{where} ORDER BY created_at DESC LIMIT ?",
            (*params, int(limit)),
        )
        return [Job.from_row(r) for r in rows]

    def delete(self, job_id: str) -> bool:
        """删除一条任务记录。"""
        with self._db.transaction() as conn:
            cur = conn.execute("DELETE FROM job_queue WHERE job_id = ?", (job_id,))
            return cur.rowcount > 0

    def delete_completed_before(self, cutoff_iso: str) -> int:
        """删除在 cutoff 之前完成/失败/取消的任务，返回删除数量。"""
        with self._db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM job_queue WHERE status IN "
                "('completed', 'failed', 'cancelled') "
                "AND completed_at IS NOT NULL AND completed_at < ?",
                (cutoff_iso,),
            )
            return cur.rowcount

    def close(self) -> None:
        """关闭底层数据库（仅当本对象拥有它时）。"""
        if self._owns_db:
            self._db.close()
