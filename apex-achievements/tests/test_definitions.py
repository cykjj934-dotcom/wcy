"""成就定义与奖励测试（精简版：12 个成就）。"""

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


def test_at_least_10_achievements() -> None:
    assert len(ACHIEVEMENTS) >= 10  # 精简后保留 12 个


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
    # 精简后覆盖 4 大里程碑类别
    assert {"题量", "成长", "连胜", "探索"} <= cats


def test_reward_for() -> None:
    assert reward_for(Rarity.COMMON) == 10
    assert reward_for(Rarity.RARE) == 50
    assert reward_for(Rarity.EPIC) == 200
    assert reward_for(Rarity.LEGENDARY) == 1000
    assert reward_for("legendary") == 1000


def test_xp_reward_property() -> None:
    streak7 = get_definition("streak_7")
    assert streak7.xp_reward == 50  # rare
    assert get_definition("streak_100").xp_reward == 1000  # legendary


def test_get_definition_missing() -> None:
    assert get_definition("不存在") is None


def test_by_category() -> None:
    grouped = by_category()
    assert "连胜" in grouped
    assert len(grouped["连胜"]) == 3  # 7/30/100 天


def test_total_possible_xp() -> None:
    assert total_possible_xp() == sum(a.xp_reward for a in ACHIEVEMENTS)
    assert total_possible_xp() > 0


def test_all_achievements_copy() -> None:
    a = all_achievements()
    a.clear()
    assert len(ACHIEVEMENTS) >= 10  # 原列表不受影响


def test_thresholds_positive() -> None:
    assert all(a.threshold > 0 for a in ACHIEVEMENTS)
