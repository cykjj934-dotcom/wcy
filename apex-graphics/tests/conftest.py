"""apex-graphics 测试公共夹具。"""

from __future__ import annotations

import pytest

from apex_graphics import close_all


@pytest.fixture(autouse=True)
def _cleanup_figures():
    """每个用例后关闭所有 Figure，避免内存堆积与警告。"""
    yield
    close_all()
