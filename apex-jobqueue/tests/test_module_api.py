"""模块级便捷函数（默认管理器）测试。"""

from __future__ import annotations

import pytest

from apex_jobqueue import (
    JobManager,
    JobStatus,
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
from jq_helpers import wait_terminal


@pytest.fixture(autouse=True)
def _use_memory_default():
    """把默认管理器替换为内存库实例，避免污染 ~/.apex/jobs.db。"""
    mgr = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(mgr)
    yield
    mgr.shutdown(wait=False)


def test_get_default_manager_singleton() -> None:
    assert get_default_manager() is get_default_manager()


def test_module_submit_and_get() -> None:
    job_id = submit_job("demo", lambda: {"ok": 1})
    mgr = get_default_manager()
    assert wait_terminal(mgr, job_id) == JobStatus.COMPLETED
    assert get_job(job_id).result_data == {"ok": 1}
    assert get_job_status(job_id) == JobStatus.COMPLETED


def test_module_list_and_cleanup() -> None:
    jid = submit_job("demo", lambda: {"ok": 1})
    wait_terminal(get_default_manager(), jid)
    assert len(list_jobs()) >= 1
    # 刚完成的不会被 7 天清理删除
    assert cleanup_old_jobs(days=7) == 0


def test_module_cancel_and_retry() -> None:
    counter = {"n": 0}

    def flaky() -> dict:
        counter["n"] += 1
        if counter["n"] == 1:
            raise RuntimeError("fail once")
        return {"n": counter["n"]}

    jid = submit_job("flaky", flaky)
    mgr = get_default_manager()
    assert wait_terminal(mgr, jid) == JobStatus.FAILED
    new_id = retry_job(jid)
    assert wait_terminal(mgr, new_id) == JobStatus.COMPLETED
    # 一个已完成的任务取消应返回 False
    assert cancel_job(new_id) is False
