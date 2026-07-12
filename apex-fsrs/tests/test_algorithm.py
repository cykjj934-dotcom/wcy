"""FSRS v5 核心算法测试。"""

from __future__ import annotations

import math

import pytest

from apex_fsrs import (
    FSRS,
    DEFAULT_PARAMETERS,
    InvalidParametersError,
    InvalidRatingError,
    Rating,
    State,
    interval_for_retention,
    retrievability,
)


def test_retrievability_at_zero_is_one() -> None:
    assert retrievability(0, 10) == pytest.approx(1.0)


def test_retrievability_decreases_with_time() -> None:
    r1 = retrievability(1, 10)
    r5 = retrievability(5, 10)
    r20 = retrievability(20, 10)
    assert 1.0 > r1 > r5 > r20 > 0.0


def test_retrievability_higher_stability_retains_more() -> None:
    # 相同时间，稳定性越高 R 越高
    assert retrievability(10, 50) > retrievability(10, 5)


def test_retrievability_zero_stability() -> None:
    assert retrievability(5, 0) == 0.0


def test_interval_for_retention() -> None:
    # 在间隔 = interval 处，R 应约等于目标留存率
    s = 20.0
    interval = interval_for_retention(s, 0.9)
    assert interval >= 1
    assert retrievability(interval, s) == pytest.approx(0.9, abs=0.05)


def test_interval_higher_retention_shorter() -> None:
    s = 50.0
    # 要求记得更牢（0.95）→ 间隔更短
    assert interval_for_retention(s, 0.95) <= interval_for_retention(s, 0.8)


def test_interval_invalid_retention() -> None:
    with pytest.raises(InvalidParametersError):
        interval_for_retention(10, 1.5)


def test_invalid_parameter_count() -> None:
    with pytest.raises(InvalidParametersError):
        FSRS([0.1, 0.2, 0.3])


def test_default_parameters_count() -> None:
    assert len(DEFAULT_PARAMETERS) == 19


def test_new_card_first_review() -> None:
    fsrs = FSRS()
    card = fsrs.new_card()
    assert card.is_new
    result = fsrs.review(card, Rating.GOOD)
    assert result.card.stability > 0
    assert 1.0 <= result.card.difficulty <= 10.0
    assert result.card.state is State.REVIEW
    assert result.card.reps == 1
    assert result.interval_days >= 1


def test_easy_gives_longer_interval_than_hard() -> None:
    fsrs = FSRS()
    card = fsrs.new_card()
    easy = fsrs.review(card, Rating.EASY)
    hard = fsrs.review(fsrs.new_card(), Rating.HARD)
    assert easy.interval_days >= hard.interval_days


def test_again_resets_and_counts_lapse() -> None:
    fsrs = FSRS()
    # 先 Good 建立记忆，再 Again
    card = fsrs.review(fsrs.new_card(), Rating.GOOD).card
    again = fsrs.review(card, Rating.AGAIN, elapsed_days=card.scheduled_days)
    assert again.card.lapses == 1
    assert again.card.state is State.RELEARNING
    # 遗忘后稳定性不超过原稳定性
    assert again.card.stability <= card.stability


def test_repeated_good_grows_stability() -> None:
    fsrs = FSRS()
    card = fsrs.new_card()
    stabilities = []
    for _ in range(4):
        result = fsrs.review(card, Rating.GOOD, elapsed_days=card.scheduled_days)
        card = result.card
        stabilities.append(card.stability)
    # 持续答对，稳定性递增（间隔越来越长）
    assert stabilities == sorted(stabilities)


def test_difficulty_increases_on_again() -> None:
    fsrs = FSRS()
    card = fsrs.review(fsrs.new_card(), Rating.GOOD).card
    d_before = card.difficulty
    after = fsrs.review(card, Rating.AGAIN, elapsed_days=card.scheduled_days).card
    assert after.difficulty >= d_before  # 答错→难度上升


def test_rating_from_score() -> None:
    assert Rating.from_score(0) is Rating.AGAIN
    assert Rating.from_score(1) is Rating.HARD
    assert Rating.from_score(2) is Rating.FAMILIAR
    assert Rating.from_score(3) is Rating.GOOD
    assert Rating.from_score(4) is Rating.EASY
    with pytest.raises(InvalidRatingError):
        Rating.from_score(9)


def test_review_accepts_int_rating() -> None:
    fsrs = FSRS()
    result = fsrs.review(fsrs.new_card(), 4)  # int 4 -> Rating.GOOD (5级映射: 0=AGAIN,1=HARD,2=FAMILIAR,3=GOOD,4=EASY)
    assert result.rating is Rating.GOOD


def test_review_invalid_rating() -> None:
    fsrs = FSRS()
    with pytest.raises(InvalidRatingError):
        fsrs.review(fsrs.new_card(), 99)


def test_preview_five_ratings() -> None:
    fsrs = FSRS()
    card = fsrs.review(fsrs.new_card(), Rating.GOOD).card
    preview = fsrs.preview(card)
    assert set(preview) == {Rating.AGAIN, Rating.HARD, Rating.FAMILIAR, Rating.GOOD, Rating.EASY}
    # Easy 间隔 >= Good >= Familiar >= Hard
    assert preview[Rating.EASY] >= preview[Rating.GOOD] >= preview[Rating.FAMILIAR] >= preview[Rating.HARD]
