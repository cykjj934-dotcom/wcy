"""成就定义与奖励测试。"""

from __future__ import annotations

import pytest

from apex_achievements import (
    ACHIEVEMENTS,
    Rarity,
    all_achievements,
    by_category,
    get_definition,
    reward_for,
    total_possible_xp,
)


def test_at_least_30_achievements() -> None:
    assert len(ACHIEVEMENTS) >= 30  # 验收：≥ 30 个成就


def test_unique_keys_and_names() -> None:
    keys = [a.key for a in ACHIEVEMENTS]
    names = [a.name for a in ACHIEVEMENTS]
    assert len(keys) == len(set(keys))  # key 唯一
    assert len(names) == len(set(names))  # 名称唯一


def test_all_rarities_present() -> None:
    rarities = {a.rarity for a in ACHIEVEMENTS}
    assert rarities == {Rarity.COMMON, Rarity.RARE, Rarity.EPIC, Rarity.LEGENDARY}


def test_categories_present() -> None:
    cats = {a.category for a in ACHIEVEMENTS}
    # 至少覆盖规格要求的几大类
    assert {"连胜", "题量", "分类精通", "质量", "探索", "稀有"} <= cats


def test_reward_for() -> None:
    assert reward_for(Rarity.COMMON) == 10
    assert reward_for(Rarity.RARE) == 50
    assert reward_for(Rarity.EPIC) == 200
    assert reward_for(Rarity.LEGENDARY) == 1000
    assert reward_for("legendary") == 1000


def test_xp_reward_property() -> None:
    streak3 = get_definition("streak_3")
    assert streak3.xp_reward == 10  # common
    assert get_definition("streak_365").xp_reward == 1000  # legendary


def test_get_definition_missing() -> None:
    assert get_definition("不存在") is None


def test_by_category() -> None:
    grouped = by_category()
    assert "连胜" in grouped
    assert len(grouped["连胜"]) == 5


def test_total_possible_xp() -> None:
    assert total_possible_xp() == sum(a.xp_reward for a in ACHIEVEMENTS)
    assert total_possible_xp() > 0


def test_all_achievements_copy() -> None:
    a = all_achievements()
    a.clear()
    assert len(ACHIEVEMENTS) >= 30  # 原列表不受影响


def test_thresholds_positive() -> None:
    assert all(a.threshold > 0 for a in ACHIEVEMENTS)
