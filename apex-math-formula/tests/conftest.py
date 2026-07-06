"""apex-math-formula 测试配置。"""

from __future__ import annotations

import pytest


@pytest.fixture
def converter():
    """返回 FormulaConverter 实例。"""
    from apex_math_formula import FormulaConverter

    return FormulaConverter()
