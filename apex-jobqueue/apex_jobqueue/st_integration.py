"""Streamlit 集成组件。

Streamlit 同步运行，长任务会卡死 UI。本模块提供 :func:`st_job_progress`：
显示进度条并按轮询间隔自动 ``st.rerun()`` 刷新，直到任务进入终止态。

streamlit 是可选依赖；未安装时仅在调用本组件时报错，不影响其余功能。
"""

from __future__ import annotations

import time
from typing import Any

from .exceptions import StreamlitNotAvailableError
from .manager import JobManager, get_default_manager
from .models import Job, JobStatus

# 状态 -> emoji 标识，提升可读性。
_STATUS_ICON = {
    JobStatus.PENDING: "🕒",
    JobStatus.RUNNING: "⚙️",
    JobStatus.COMPLETED: "✅",
    JobStatus.FAILED: "❌",
    JobStatus.CANCELLED: "🚫",
}


def _import_streamlit() -> Any:
    try:
        import streamlit as st  # type: ignore

        return st
    except ImportError as exc:  # pragma: no cover - 取决于是否安装 streamlit
        raise StreamlitNotAvailableError(
            "未安装 streamlit，无法使用进度组件。\n"
            "修复建议：pip install streamlit，或安装 apex-jobqueue[streamlit]。"
        ) from exc


def st_job_progress(
    job_id: str,
    poll_interval: float = 1.0,
    auto_rerun: bool = True,
    *,
    manager: JobManager | None = None,
    st_module: Any | None = None,
) -> Job | None:
    """显示任务进度条并自动轮询刷新。

    用法::

        job_id = submit_job(...)
        job = st_job_progress(job_id)
        if job and job.status == JobStatus.COMPLETED:
            st.write(job.result_data)

    Args:
        job_id: 要展示的任务 ID。
        poll_interval: 轮询间隔（秒）。
        auto_rerun: 任务未结束时是否自动 ``st.rerun()`` 刷新页面。
        manager: 任务管理器，缺省用默认管理器。
        st_module: streamlit 模块，缺省自动导入（测试可注入替身）。

    Returns:
        当前 :class:`Job`；任务不存在返回 None。
    """
    st = st_module or _import_streamlit()
    mgr = manager or get_default_manager()

    job = mgr.storage.get(job_id)
    if job is None:
        st.warning(f"找不到任务 {job_id}（可能已被清理）")
        return None

    icon = _STATUS_ICON.get(job.status, "•")
    label = f"{icon} {job.progress_text or job.status.value}"
    st.progress(min(max(job.progress, 0), 100) / 100.0, text=label)

    if job.status == JobStatus.FAILED:
        st.error(f"任务失败：{job.error_message}")
    elif job.status == JobStatus.CANCELLED:
        st.info("任务已取消")
    elif job.status == JobStatus.COMPLETED:
        st.success("任务完成")
    elif auto_rerun:
        # 仍在进行中：等待后刷新页面，让进度持续更新。
        time.sleep(poll_interval)
        st.rerun()

    return job


def st_job_badge(job: Job, *, st_module: Any | None = None) -> None:
    """以紧凑徽章形式渲染任务状态（用于列表场景）。"""
    st = st_module or _import_streamlit()
    icon = _STATUS_ICON.get(job.status, "•")
    st.write(f"{icon} `{job.job_id}` · {job.status.value} · {job.progress}%")
