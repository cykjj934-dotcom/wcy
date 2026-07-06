"""任务存储测试。"""

from __future__ import annotations

import pytest

from apex_jobqueue import JobNotFoundError, JobStatus
from apex_jobqueue.models import Job
from apex_jobqueue.storage import JobStorage


@pytest.fixture()
def storage():
    s = JobStorage(":memory:")
    yield s
    s.close()


def test_insert_and_get(storage: JobStorage) -> None:
    storage.insert(Job(job_id="j1", job_type="demo", metadata={"k": "v"}))
    job = storage.get("j1")
    assert job is not None
    assert job.job_type == "demo"
    assert job.metadata == {"k": "v"}
    assert job.created_at is not None


def test_get_missing_returns_none(storage: JobStorage) -> None:
    assert storage.get("nope") is None


def test_require_missing_raises(storage: JobStorage) -> None:
    with pytest.raises(JobNotFoundError):
        storage.require("nope")


def test_result_data_json_roundtrip(storage: JobStorage) -> None:
    storage.insert(Job(job_id="j", job_type="t", result_data={"a": [1, 2, 3], "b": "x"}))
    job = storage.get("j")
    assert job.result_data == {"a": [1, 2, 3], "b": "x"}


def test_update_and_status(storage: JobStorage) -> None:
    storage.insert(Job(job_id="j", job_type="t"))
    assert storage.get_status("j") == JobStatus.PENDING
    storage.update("j", status=JobStatus.RUNNING.value)
    assert storage.get_status("j") == JobStatus.RUNNING


def test_update_progress_clamped(storage: JobStorage) -> None:
    storage.insert(Job(job_id="j", job_type="t"))
    storage.update_progress("j", 250, "超出范围")
    assert storage.get("j").progress == 100
    storage.update_progress("j", -5, "负数")
    assert storage.get("j").progress == 0


def test_list_filters(storage: JobStorage) -> None:
    storage.insert(Job(job_id="a", job_type="x", status=JobStatus.COMPLETED))
    storage.insert(Job(job_id="b", job_type="y", status=JobStatus.FAILED))
    assert len(storage.list()) == 2
    assert len(storage.list(job_type="x")) == 1
    assert len(storage.list(status=JobStatus.FAILED)) == 1
    assert len(storage.list(limit=1)) == 1


def test_delete(storage: JobStorage) -> None:
    storage.insert(Job(job_id="j", job_type="t"))
    assert storage.delete("j") is True
    assert storage.get("j") is None
    assert storage.delete("j") is False


def test_delete_completed_before(storage: JobStorage) -> None:
    storage.insert(
        Job(job_id="old", job_type="t", status=JobStatus.COMPLETED,
            completed_at="2000-01-01T00:00:00")
    )
    storage.insert(
        Job(job_id="new", job_type="t", status=JobStatus.COMPLETED,
            completed_at="2999-01-01T00:00:00")
    )
    storage.insert(Job(job_id="running", job_type="t", status=JobStatus.RUNNING))
    removed = storage.delete_completed_before("2026-01-01T00:00:00")
    assert removed == 1
    assert storage.get("old") is None
    assert storage.get("new") is not None
    assert storage.get("running") is not None


def test_terminal_status_property() -> None:
    assert JobStatus.COMPLETED.is_terminal
    assert JobStatus.FAILED.is_terminal
    assert JobStatus.CANCELLED.is_terminal
    assert not JobStatus.PENDING.is_terminal
    assert not JobStatus.RUNNING.is_terminal


def test_shared_database_reuse() -> None:
    from apex_db import Database

    db = Database(":memory:")
    db.initialize()
    storage = JobStorage(database=db)
    storage.insert(Job(job_id="j", job_type="t"))
    # 复用模式下 close 不应关闭外部传入的 db
    storage.close()
    assert db.integrity_check() is True
    db.close()
