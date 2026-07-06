"""Streamlit 集成组件测试（用替身 st，不依赖真正安装 streamlit）。"""

from __future__ import annotations

import pytest

from apex_jobqueue import JobManager, JobStatus, st_job_badge, st_job_progress
from apex_jobqueue.models import Job


class FakeSt:
    """记录调用的 streamlit 替身。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple, dict]] = []
        self.rerun_count = 0

    def progress(self, value, text=None):
        self.calls.append(("progress", (value,), {"text": text}))

    def success(self, msg):
        self.calls.append(("success", (msg,), {}))

    def error(self, msg):
        self.calls.append(("error", (msg,), {}))

    def info(self, msg):
        self.calls.append(("info", (msg,), {}))

    def warning(self, msg):
        self.calls.append(("warning", (msg,), {}))

    def write(self, msg):
        self.calls.append(("write", (msg,), {}))

    def rerun(self):
        self.rerun_count += 1

    def kinds(self) -> set[str]:
        return {c[0] for c in self.calls}


@pytest.fixture()
def manager():
    mgr = JobManager(db_path=":memory:", max_workers=1)
    yield mgr
    mgr.shutdown(wait=False)


def test_missing_job_warns(manager: JobManager) -> None:
    st = FakeSt()
    result = st_job_progress("ghost", manager=manager, st_module=st)
    assert result is None
    assert "warning" in st.kinds()


def test_completed_shows_success(manager: JobManager) -> None:
    manager.storage.insert(
        Job(job_id="c", job_type="t", status=JobStatus.COMPLETED, progress=100,
            progress_text="完成")
    )
    st = FakeSt()
    job = st_job_progress("c", manager=manager, st_module=st)
    assert job.status == JobStatus.COMPLETED
    assert "progress" in st.kinds()
    assert "success" in st.kinds()
    assert st.rerun_count == 0  # 终止态不刷新


def test_failed_shows_error(manager: JobManager) -> None:
    manager.storage.insert(
        Job(job_id="f", job_type="t", status=JobStatus.FAILED, error_message="炸了")
    )
    st = FakeSt()
    st_job_progress("f", manager=manager, st_module=st)
    assert "error" in st.kinds()


def test_cancelled_shows_info(manager: JobManager) -> None:
    manager.storage.insert(Job(job_id="x", job_type="t", status=JobStatus.CANCELLED))
    st = FakeSt()
    st_job_progress("x", manager=manager, st_module=st)
    assert "info" in st.kinds()


def test_running_triggers_rerun(manager: JobManager) -> None:
    manager.storage.insert(
        Job(job_id="r", job_type="t", status=JobStatus.RUNNING, progress=40,
            progress_text="进行中")
    )
    st = FakeSt()
    job = st_job_progress("r", poll_interval=0.0, auto_rerun=True, manager=manager, st_module=st)
    assert job.status == JobStatus.RUNNING
    assert st.rerun_count == 1


def test_running_no_rerun_when_disabled(manager: JobManager) -> None:
    manager.storage.insert(Job(job_id="r2", job_type="t", status=JobStatus.RUNNING))
    st = FakeSt()
    st_job_progress("r2", auto_rerun=False, manager=manager, st_module=st)
    assert st.rerun_count == 0


def test_progress_value_normalized(manager: JobManager) -> None:
    manager.storage.insert(Job(job_id="p", job_type="t", status=JobStatus.RUNNING, progress=60))
    st = FakeSt()
    st_job_progress("p", auto_rerun=False, manager=manager, st_module=st)
    prog_call = next(c for c in st.calls if c[0] == "progress")
    assert prog_call[1][0] == pytest.approx(0.6)


def test_badge(manager: JobManager) -> None:
    st = FakeSt()
    job = Job(job_id="b", job_type="t", status=JobStatus.RUNNING, progress=30)
    st_job_badge(job, st_module=st)
    assert "write" in st.kinds()
