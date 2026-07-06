"""apex-jobqueue 测试公共夹具。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

import pytest

# importlib 导入模式下不会自动把测试目录加入 sys.path，
# 这里手动加入，使同目录的 jq_helpers 可被导入。
sys.path.insert(0, str(Path(__file__).parent))

from apex_jobqueue import JobManager


@pytest.fixture()
def manager() -> Iterator[JobManager]:
    """内存库 + 2 线程的任务管理器。"""
    mgr = JobManager(db_path=":memory:", max_workers=2)
    yield mgr
    mgr.shutdown(wait=False)
