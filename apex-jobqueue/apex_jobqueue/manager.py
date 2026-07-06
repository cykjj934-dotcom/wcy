"""任务管理器（核心）。

把耗时函数提交到后台线程池执行，立即返回 job_id；执行过程中通过进度
回调把状态写入数据库，UI 轮询即可看到实时进度。支持查询、取消、重试、
列表与过期清理。
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from apex_db import Database

from .executor import CancelToken, Executor
from .exceptions import JobCancelledError, JobNotFoundError, JobRetryError
from .models import Job, JobStatus
from .storage import JobStorage, now_iso
from .utils import accepts_kwarg, new_job_id

# 进度回调签名：progress_callback(percent: int, text: str) -> None
ProgressCallback = Callable[[int, str], None]


class JobManager:
    """后台任务管理器。

    支持两种任务注册方式：

    1. **临时注册**：通过 ``submit_job()`` 提交时自动注册，按 job_id 索引。
       仅当前进程有效，进程重启后不可重试。

    2. **持久注册**：通过 ``register_task_type()`` 按 job_type 注册任务函数。
       存放在模块级 ``_task_type_registry``，即使进程重启后重新注册也可重试。
       推荐所有长期使用的任务类型都在模块加载时调用。
    """

    #: 按 job_type 注册的任务函数（类级，跨实例共享，开箱可用）
    _task_type_registry: dict[str, Callable[..., Any]] = {}
    _registry_lock = threading.Lock()

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        database: Database | None = None,
        max_workers: int = 4,
    ) -> None:
        """创建任务管理器。

        Args:
            db_path: 任务库路径，缺省 ``~/.apex/jobs.db``。``":memory:"`` 用内存库。
            database: 可选，复用已有 apex-db Database（与主库共享文件）。
            max_workers: 线程池并发数。
        """
        self._storage = JobStorage(db_path, database=database)
        self._executor = Executor(max_workers=max_workers)
        # 按 job_id 的临时注册表（submit_job 时自动填充，仅限当前进程）
        self._instance_registry: dict[str, tuple[str, Callable[..., Any], tuple, dict]] = {}
        self._reg_lock = threading.Lock()

    @classmethod
    def register_task_type(cls, job_type: str, task_func: Callable[..., Any]) -> None:
        """持久注册一个任务类型，使该类型的任务在进程重启后可重试。

        应在模块加载时调用（如包级 ``__init__.py`` 或模块顶层）。

        Args:
            job_type: 任务类型标识。
            task_func: 要注册的任务函数。

        Raises:
            ValueError: 同名 job_type 已被注册。
        """
        with cls._registry_lock:
            if job_type in cls._task_type_registry:
                raise ValueError(f"任务类型 {job_type!r} 已被注册")
            cls._task_type_registry[job_type] = task_func

    @classmethod
    def get_registered_task(cls, job_type: str) -> Callable[..., Any] | None:
        """获取已注册的任务函数，未注册返回 None。"""
        with cls._registry_lock:
            return cls._task_type_registry.get(job_type)

    @property
    def storage(self) -> JobStorage:
        """底层任务存储。"""
        return self._storage

    # ---- 提交与执行 ----

    def submit_job(
        self,
        job_type: str,
        task_func: Callable[..., Any],
        *args: Any,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> str:
        """提交一个后台任务，立即返回 job_id（不阻塞）。

        如果 ``task_func`` 声明了 ``progress_callback`` 形参，会自动注入一个
        线程安全的进度回调；若声明了 ``cancel_token`` 形参，会注入取消令牌。

        Args:
            job_type: 任务类型标识（如 ``proof_check``）。
            task_func: 要执行的函数（必须线程安全）。
            *args: 传给 task_func 的位置参数。
            metadata: 附加元数据。
            **kwargs: 传给 task_func 的关键字参数。

        Returns:
            任务唯一 ID。
        """
        job_id = new_job_id(job_type)
        job = Job(
            job_id=job_id,
            job_type=job_type,
            status=JobStatus.PENDING,
            created_at=now_iso(),
            metadata=metadata or {},
        )
        self._storage.insert(job)
        with self._reg_lock:
            self._instance_registry[job_id] = (job_type, task_func, args, dict(kwargs))

        self._executor.submit(
            job_id, lambda: self._execute(job_id, task_func, args, kwargs)
        )
        return job_id

    def _execute(
        self, job_id: str, task_func: Callable[..., Any], args: tuple, kwargs: dict
    ) -> None:
        token = self._executor.token_for(job_id)
        # 提交后、真正执行前可能已被取消。
        if token is not None and token.is_cancelled():
            self._storage.update(
                job_id, status=JobStatus.CANCELLED.value, completed_at=now_iso()
            )
            return

        self._storage.update(
            job_id, status=JobStatus.RUNNING.value, started_at=now_iso()
        )

        call_kwargs = dict(kwargs)
        if accepts_kwarg(task_func, "progress_callback"):
            call_kwargs["progress_callback"] = self._make_progress_callback(job_id, token)
        if accepts_kwarg(task_func, "cancel_token"):
            call_kwargs["cancel_token"] = token

        try:
            result = task_func(*args, **call_kwargs)
        except JobCancelledError:
            self._storage.update(
                job_id, status=JobStatus.CANCELLED.value, completed_at=now_iso()
            )
            return
        except Exception as exc:  # 任务自身异常 -> 标记失败
            self._storage.update(
                job_id,
                status=JobStatus.FAILED.value,
                error_message=f"{type(exc).__name__}: {exc}",
                completed_at=now_iso(),
            )
            return

        # 非协作式任务可能已正常返回，但期间收到了取消请求。
        if token is not None and token.is_cancelled():
            self._storage.update(
                job_id, status=JobStatus.CANCELLED.value, completed_at=now_iso()
            )
            return

        self._storage.update(
            job_id,
            status=JobStatus.COMPLETED.value,
            progress=100,
            progress_text="完成",
            result_data=_normalize_result(result),
            completed_at=now_iso(),
        )

    def _make_progress_callback(
        self, job_id: str, token: CancelToken | None
    ) -> ProgressCallback:
        def callback(percent: int, text: str = "") -> None:
            # 协作式取消：被取消时在下一次进度更新点抛出，终止任务。
            if token is not None and token.is_cancelled():
                raise JobCancelledError(f"任务 {job_id} 已被取消")
            self._storage.update_progress(job_id, percent, text)

        return callback

    # ---- 查询 ----

    def get_job(self, job_id: str) -> Job:
        """查询任务状态与结果。

        Raises:
            JobNotFoundError: 任务不存在。
        """
        return self._storage.require(job_id)

    def get_job_status(self, job_id: str) -> JobStatus:
        """只查询状态（更快）。

        Raises:
            JobNotFoundError: 任务不存在。
        """
        status = self._storage.get_status(job_id)
        if status is None:
            raise JobNotFoundError(f"找不到任务 {job_id}。")
        return status

    def list_jobs(
        self,
        *,
        job_type: str | None = None,
        status: JobStatus | None = None,
        limit: int = 20,
    ) -> list[Job]:
        """列出历史任务。"""
        return self._storage.list(job_type=job_type, status=status, limit=limit)

    # ---- 取消与重试 ----

    def cancel_job(self, job_id: str) -> bool:
        """取消任务。

        - 排队中未开始：直接撤销并标记 cancelled。
        - 执行中：发出协作取消信号，并标记 cancelled（协作式任务会在下一个
          进度点停止；非协作任务会跑完，但最终状态以取消为准）。

        Returns:
            是否成功发起取消（任务已处于终止态返回 False）。
        """
        job = self._storage.get(job_id)
        if job is None:
            raise JobNotFoundError(f"找不到任务 {job_id}。")
        if job.status.is_terminal:
            return False
        outcome = self._executor.request_cancel(job_id)
        if outcome in ("pending_cancelled", "running_cancelling"):
            self._storage.update(
                job_id, status=JobStatus.CANCELLED.value, completed_at=now_iso()
            )
            return True
        return False

    def retry_job(self, job_id: str) -> str:
        """重试一个失败/取消的任务，返回新的 job_id。

        优先使用持久注册（job_type → 函数映射），其次回退到实例级临时注册（job_id → 函数）。
        若任务类型已通过 ``register_task_type()`` 注册，即使进程重启后也可重试。

        Raises:
            JobNotFoundError: 原任务不存在。
            JobRetryError: 原任务函数未在任何注册表中找到。
        """
        job = self._storage.get(job_id)
        if job is None:
            raise JobNotFoundError(f"找不到任务 {job_id}。")

        # 1) 优先用持久注册（按 job_type 查找，进程重启后仍可用）
        func = self.get_registered_task(job.job_type)
        if func is not None:
            return self.submit_job(job.job_type, func)

        # 2) 回退到实例级临时注册（仅限当前进程）
        with self._reg_lock:
            entry = self._instance_registry.get(job_id)
        if entry is None:
            raise JobRetryError(
                f"任务 {job_id}（类型 {job.job_type!r}）无法重试："
                "任务函数未在持久注册表中，且当前进程的临时注册也已过期。"
                "\n修复建议：调用 JobManager.register_task_type() 注册该任务类型。"
            )
        job_type, func, args, kwargs = entry
        return self.submit_job(job_type, func, *args, **kwargs)

    # ---- 维护 ----

    def cleanup_old_jobs(self, days: int = 7) -> int:
        """清理 N 天前已结束（完成/失败/取消）的任务，返回清理数量。"""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        return self._storage.delete_completed_before(cutoff)

    def shutdown(self, *, wait: bool = True) -> None:
        """关闭线程池与存储。"""
        self._executor.shutdown(wait=wait)
        self._storage.close()


def _normalize_result(result: Any) -> str | None:
    """把任务返回值规整为可存储的 JSON 文本。"""
    from .models import _dump_json

    if result is None:
        return None
    if isinstance(result, dict):
        return _dump_json(result)
    return _dump_json({"value": result})


# ---------------------------------------------------------------------------
# 模块级默认管理器与便捷函数
# ---------------------------------------------------------------------------

_default_manager: JobManager | None = None
_default_lock = threading.Lock()


def get_default_manager() -> JobManager:
    """获取进程级默认任务管理器（懒加载，使用 ~/.apex/jobs.db）。"""
    global _default_manager
    with _default_lock:
        if _default_manager is None:
            _default_manager = JobManager()
        return _default_manager


def set_default_manager(manager: JobManager) -> None:
    """替换默认管理器（测试或自定义配置时使用）。"""
    global _default_manager
    with _default_lock:
        _default_manager = manager


def register_task_type(job_type: str, task_func: Callable[..., Any]) -> None:
    """便捷函数：持久注册任务类型（进程重启后可重试）。"""
    JobManager.register_task_type(job_type, task_func)


def submit_job(job_type: str, task_func: Callable[..., Any], *args: Any, **kwargs: Any) -> str:
    """便捷函数：提交任务到默认管理器。"""
    return get_default_manager().submit_job(job_type, task_func, *args, **kwargs)


def get_job(job_id: str) -> Job:
    """便捷函数：查询任务。"""
    return get_default_manager().get_job(job_id)


def get_job_status(job_id: str) -> JobStatus:
    """便捷函数：查询任务状态。"""
    return get_default_manager().get_job_status(job_id)


def cancel_job(job_id: str) -> bool:
    """便捷函数：取消任务。"""
    return get_default_manager().cancel_job(job_id)


def retry_job(job_id: str) -> str:
    """便捷函数：重试任务。"""
    return get_default_manager().retry_job(job_id)


def list_jobs(
    job_type: str | None = None, status: JobStatus | None = None, limit: int = 20
) -> list[Job]:
    """便捷函数：列出任务。"""
    return get_default_manager().list_jobs(job_type=job_type, status=status, limit=limit)


def cleanup_old_jobs(days: int = 7) -> int:
    """便捷函数：清理过期任务。"""
    return get_default_manager().cleanup_old_jobs(days)
