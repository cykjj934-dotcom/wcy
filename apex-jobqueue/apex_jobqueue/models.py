"""apex-jobqueue 数据模型。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class JobStatus(str, Enum):
    """任务状态。继承 str 便于直接存数据库与 JSON 序列化。"""

    PENDING = "pending"  # 排队中
    RUNNING = "running"  # 执行中
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"  # 失败
    CANCELLED = "cancelled"  # 已取消

    @property
    def is_terminal(self) -> bool:
        """是否为终止态（不会再变化）。"""
        return self in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)


@dataclass(slots=True)
class Job:
    """一个后台任务的完整状态。"""

    job_id: str
    job_type: str
    status: JobStatus = JobStatus.PENDING
    progress: int = 0  # 0-100
    progress_text: str = ""
    result_data: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_row(self) -> dict[str, Any]:
        """转换为可写入数据库的一行（dict/JSON 字段序列化为文本）。"""
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "progress": int(self.progress),
            "progress_text": self.progress_text,
            "result_data": _dump_json(self.result_data),
            "error_message": self.error_message,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "metadata": _dump_json(self.metadata),
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Job":
        """从数据库行还原 Job。"""
        return cls(
            job_id=row["job_id"],
            job_type=row["job_type"],
            status=JobStatus(row["status"]),
            progress=int(row["progress"]),
            progress_text=row["progress_text"] or "",
            result_data=_load_json(row["result_data"]),
            error_message=row["error_message"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            metadata=_load_json(row["metadata"]) or {},
        )


def _dump_json(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, default=str)


def _load_json(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        loaded = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return loaded if isinstance(loaded, dict) else {"value": loaded}
