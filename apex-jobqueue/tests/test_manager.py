"""任务管理器测试。"""

from __future__ import annotations

import threading
import time

import pytest

from apex_jobqueue import (
    JobManager,
    JobNotFoundError,
    JobRetryError,
    JobStatus,
)

from jq_helpers import wait_terminal


def test_submit_returns_immediately_and_completes(manager: JobManager) -> None:
    def task() -> dict:
        return {"answer": 42}

    job_id = manager.submit_job("demo", task)
    assert isinstance(job_id, str) and job_id.startswith("demo-")

    status = wait_terminal(manager, job_id)
    assert status == JobStatus.COMPLETED
    job = manager.get_job(job_id)
    assert job.result_data == {"answer": 42}
    assert job.progress == 100
    assert job.completed_at is not None


def test_submit_does_not_block_main_thread(manager: JobManager) -> None:
    release = threading.Event()

    def slow() -> str:
        release.wait(timeout=2)
        return "done"

    start = time.perf_counter()
    job_id = manager.submit_job("slow", slow)
    elapsed = time.perf_counter() - start
    # 提交应几乎瞬间返回，远小于任务时长
    assert elapsed < 0.5
    # 任务此刻还没结束
    assert not manager.get_job_status(job_id).is_terminal
    release.set()
    assert wait_terminal(manager, job_id) == JobStatus.COMPLETED


def test_progress_callback_updates(manager: JobManager) -> None:
    step = threading.Event()

    def task(progress_callback=None) -> str:
        progress_callback(25, "四分之一")
        step.wait(timeout=2)
        progress_callback(75, "四分之三")
        return "ok"

    job_id = manager.submit_job("prog", task)
    # 等待第一次进度更新
    deadline = time.time() + 2
    while time.time() < deadline and manager.get_job(job_id).progress < 25:
        time.sleep(0.005)
    job = manager.get_job(job_id)
    assert job.progress == 25
    assert job.progress_text == "四分之一"
    assert job.status == JobStatus.RUNNING
    step.set()
    assert wait_terminal(manager, job_id) == JobStatus.COMPLETED


def test_failed_task_records_error(manager: JobManager) -> None:
    def boom() -> None:
        raise ValueError("故意失败")

    job_id = manager.submit_job("fail", boom)
    assert wait_terminal(manager, job_id) == JobStatus.FAILED
    job = manager.get_job(job_id)
    assert "故意失败" in job.error_message
    assert "ValueError" in job.error_message


def test_non_dict_result_wrapped(manager: JobManager) -> None:
    job_id = manager.submit_job("scalar", lambda: "hello")
    wait_terminal(manager, job_id)
    assert manager.get_job(job_id).result_data == {"value": "hello"}


def test_cancel_pending_job() -> None:
    mgr = JobManager(db_path=":memory:", max_workers=1)
    try:
        block = threading.Event()
        # 占满唯一的工作线程
        busy_id = mgr.submit_job("busy", lambda: block.wait(timeout=2))
        # 此任务只能排队
        pending_id = mgr.submit_job("queued", lambda: {"done": True})
        # 在它开始前取消
        assert mgr.cancel_job(pending_id) is True
        assert mgr.get_job_status(pending_id) == JobStatus.CANCELLED
        block.set()
        wait_terminal(mgr, busy_id)
    finally:
        mgr.shutdown(wait=False)


def test_cancel_running_cooperative(manager: JobManager) -> None:
    started = threading.Event()

    def loop(progress_callback=None, cancel_token=None) -> str:
        started.set()
        for i in range(1000):
            progress_callback(i % 100, f"步骤 {i}")  # 取消时这里会抛出
            time.sleep(0.01)
        return "finished"

    job_id = manager.submit_job("loop", loop)
    assert started.wait(timeout=2)
    assert manager.cancel_job(job_id) is True
    assert wait_terminal(manager, job_id) == JobStatus.CANCELLED


def test_cancel_terminal_returns_false(manager: JobManager) -> None:
    job_id = manager.submit_job("quick", lambda: {"x": 1})
    wait_terminal(manager, job_id)
    assert manager.cancel_job(job_id) is False


def test_cancel_missing_raises(manager: JobManager) -> None:
    with pytest.raises(JobNotFoundError):
        manager.cancel_job("nope")


def test_retry_failed_then_succeeds(manager: JobManager) -> None:
    counter = {"n": 0}

    def flaky() -> dict:
        counter["n"] += 1
        if counter["n"] == 1:
            raise RuntimeError("第一次失败")
        return {"attempt": counter["n"]}

    job_id = manager.submit_job("flaky", flaky)
    assert wait_terminal(manager, job_id) == JobStatus.FAILED

    new_id = manager.retry_job(job_id)
    assert new_id != job_id
    assert wait_terminal(manager, new_id) == JobStatus.COMPLETED
    assert manager.get_job(new_id).result_data == {"attempt": 2}


def test_retry_unknown_job_raises(manager: JobManager) -> None:
    with pytest.raises(JobNotFoundError):
        manager.retry_job("missing")


def test_retry_without_registry_raises(manager: JobManager) -> None:
    # 直接往存储塞一条记录，绕过注册表
    from apex_jobqueue.models import Job

    manager.storage.insert(Job(job_id="orphan", job_type="x", status=JobStatus.FAILED))
    with pytest.raises(JobRetryError):
        manager.retry_job("orphan")


def test_list_jobs_filters(manager: JobManager) -> None:
    a = manager.submit_job("typeA", lambda: {"v": 1})
    b = manager.submit_job("typeB", lambda: {"v": 2})
    wait_terminal(manager, a)
    wait_terminal(manager, b)
    assert len(manager.list_jobs()) >= 2
    type_a = manager.list_jobs(job_type="typeA")
    assert all(j.job_type == "typeA" for j in type_a)
    completed = manager.list_jobs(status=JobStatus.COMPLETED)
    assert all(j.status == JobStatus.COMPLETED for j in completed)


def test_get_job_status_missing_raises(manager: JobManager) -> None:
    with pytest.raises(JobNotFoundError):
        manager.get_job_status("ghost")


def test_cleanup_old_jobs(manager: JobManager) -> None:
    from apex_jobqueue.models import Job

    # 一条很久以前完成的任务
    manager.storage.insert(
        Job(
            job_id="old",
            job_type="x",
            status=JobStatus.COMPLETED,
            created_at="2000-01-01T00:00:00",
            completed_at="2000-01-01T00:00:00",
        )
    )
    # 一条刚完成的任务
    fresh = manager.submit_job("fresh", lambda: {"v": 1})
    wait_terminal(manager, fresh)

    removed = manager.cleanup_old_jobs(days=7)
    assert removed == 1
    assert manager.storage.get("old") is None
    assert manager.storage.get(fresh) is not None
