"""XP 计算与防刷机制测试（精简版：3 参数）。"""

from __future__ import annotations

import pytest

from apex_xp import (
    InvalidXPError,
    calculate_xp,
    detect_anomaly,
    difficulty_weight,
)


def test_difficulty_weight() -> None:
    assert difficulty_weight(0.2) == 0.7  # 简单
    assert difficulty_weight(0.5) == 1.0  # 中等
    assert difficulty_weight(0.8) == 1.5  # 困难
    assert difficulty_weight(0.95) == 2.0  # 压轴


def test_correct_vs_wrong() -> None:
    correct = calculate_xp(is_correct=True, difficulty=0.5)
    wrong = calculate_xp(is_correct=False, difficulty=0.5)
    assert wrong.xp < correct.xp  # 答错 XP 远低于答对
    assert wrong.is_wrong is True  # 标记为答错
    assert wrong.xp == 1  # 答错仅给 1 XP 经验分


def test_difficulty_affects_xp() -> None:
    easy = calculate_xp(is_correct=True, difficulty=0.2)
    hard = calculate_xp(is_correct=True, difficulty=0.95)
    assert hard.xp > easy.xp  # 鼓励挑战难题


def test_anomaly_detection() -> None:
    assert detect_anomaly(5) is True
    assert detect_anomaly(15) is False
    assert detect_anomaly(None) is False


def test_anomaly_halves_xp() -> None:
    normal = calculate_xp(is_correct=True, duration_seconds=60)
    fast = calculate_xp(is_correct=True, duration_seconds=3)
    assert fast.xp == pytest.approx(normal.xp * 0.5, abs=1)


def test_negative_base_rejected() -> None:
    with pytest.raises(InvalidXPError):
        calculate_xp(is_correct=True, base_xp=-1)


def test_xp_never_negative() -> None:
    r = calculate_xp(is_correct=False)
    assert r.xp >= 0


def test_breakdown_transparent() -> None:
    r = calculate_xp(is_correct=True, difficulty=0.9)
    assert r.breakdown["difficulty_weight"] == 2.0
    assert r.breakdown["anomaly_factor"] == 1.0
