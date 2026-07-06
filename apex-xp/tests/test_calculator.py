"""XP 计算与防刷机制测试。"""

from __future__ import annotations

import pytest

from apex_xp import (
    InvalidXPError,
    calculate_xp,
    detect_anomaly,
    difficulty_weight,
    new_card_decay,
    repeat_factor,
    streak_bonus,
)


def test_difficulty_weight() -> None:
    assert difficulty_weight(0.2) == 0.7  # 简单
    assert difficulty_weight(0.5) == 1.0  # 中等
    assert difficulty_weight(0.8) == 1.5  # 困难
    assert difficulty_weight(0.95) == 2.0  # 压轴


def test_streak_bonus() -> None:
    assert streak_bonus(0) == 0.0
    assert streak_bonus(7) == 0.10
    assert streak_bonus(30) == 0.25
    assert streak_bonus(100) == 0.50
    assert streak_bonus(200) == 0.50


def test_correct_vs_wrong() -> None:
    correct = calculate_xp(is_correct=True, difficulty=0.5)
    wrong = calculate_xp(is_correct=False, difficulty=0.5)
    assert wrong.xp < correct.xp  # 答错 XP 远低于答对
    assert wrong.is_wrong is True  # 标记为答错
    assert wrong.xp == 1  # 答错仅给 1 XP 经验分


def test_new_question_bonus() -> None:
    new = calculate_xp(is_correct=True, is_new=True)
    review = calculate_xp(is_correct=True, is_new=False)
    assert new.xp > review.xp


def test_difficulty_affects_xp() -> None:
    easy = calculate_xp(is_correct=True, difficulty=0.2)
    hard = calculate_xp(is_correct=True, difficulty=0.95)
    assert hard.xp > easy.xp  # 鼓励挑战难题


def test_all_bonuses_stack() -> None:
    plain = calculate_xp(is_correct=True, difficulty=0.5)
    boosted = calculate_xp(
        is_correct=True, difficulty=0.5, streak_days=100,
        perfect=True, feynman=True, socratic=True,
    )
    assert boosted.xp > plain.xp
    # 倍率 = 1 + 0.5(连胜) + 0.2(完美) + 0.5(费曼) + 0.3(苏格拉底) = 2.5
    assert boosted.bonus_multiplier == pytest.approx(2.5)


def test_repeat_factor() -> None:
    assert repeat_factor(1) == 1.0
    assert repeat_factor(2) == 0.5
    assert repeat_factor(3) == 0.25
    assert repeat_factor(4) == 0.0
    assert repeat_factor(10) == 0.0


def test_repeat_anti_cheat() -> None:
    first = calculate_xp(is_correct=True, question_attempt_today=1)
    second = calculate_xp(is_correct=True, question_attempt_today=2)
    fourth = calculate_xp(is_correct=True, question_attempt_today=4)
    assert second.xp == pytest.approx(first.xp * 0.5, abs=1)
    assert fourth.xp == 0  # 第 4 次起无 XP


def test_new_card_decay() -> None:
    assert new_card_decay(0) == 1.0
    assert new_card_decay(25) == 0.75
    assert new_card_decay(60) == 0.50
    assert new_card_decay(150) == 0.25


def test_new_decay_applied() -> None:
    fresh = calculate_xp(is_correct=True, is_new=True, daily_new_count=0)
    many = calculate_xp(is_correct=True, is_new=True, daily_new_count=150)
    assert many.xp < fresh.xp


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
    r = calculate_xp(is_correct=False, question_attempt_today=5)
    assert r.xp >= 0


def test_breakdown_transparent() -> None:
    r = calculate_xp(is_correct=True, difficulty=0.9, is_new=True, feynman=True)
    assert r.breakdown["difficulty_weight"] == 2.0
    assert r.breakdown["new_weight"] == 1.5
    assert r.breakdown["feynman_bonus"] == 0.5
