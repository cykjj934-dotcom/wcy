"""好题标记与管理测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_premium import NotPremiumError, PremiumManager, PremiumType
from apex_premium.manager import AUTO_QUALITY_THRESHOLD


def test_mark_premium(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q2"], rating=5, premium_type=PremiumType.CLASSIC)
    assert mgr.is_premium(ids["q2"]) is True
    assert mgr.get_rating(ids["q2"]) == 5
    assert PremiumType.CLASSIC in mgr.get_types(ids["q2"])
    # 经典题同步 is_classic 标志
    from apex_db.crud import questions as qc

    assert qc.require(premium_db, ids["q2"]).is_classic is True


def test_mark_mother_syncs_flag(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], premium_type=PremiumType.MOTHER)
    from apex_db.crud import questions as qc

    assert qc.require(premium_db, ids["q1"]).is_mother_question is True


def test_rating_clamped(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], rating=10)
    assert mgr.get_rating(ids["q1"]) == 5  # 钳制到 5


def test_auto_identify(premium_db: Database) -> None:
    mgr = PremiumManager(premium_db)
    marked = mgr.auto_identify(threshold=AUTO_QUALITY_THRESHOLD)
    ids = premium_db._ids  # type: ignore[attr-defined]
    # q1(0.9), q3(0.85) >= 0.7 -> 识别；q2(0.4) 不识别
    assert ids["q1"] in marked and ids["q3"] in marked
    assert ids["q2"] not in marked


def test_unmark(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"])
    mgr.unmark_premium(ids["q1"])
    assert mgr.is_premium(ids["q1"]) is False


def test_multiple_types(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], premium_type=PremiumType.CLASSIC)
    mgr.store.add_type(ids["q1"], PremiumType.FINALE)
    types = mgr.get_types(ids["q1"])
    assert PremiumType.CLASSIC in types and PremiumType.FINALE in types


def test_collections(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"])
    mgr.create_collection("高考必刷")
    mgr.add_to_collection("高考必刷", ids["q1"])
    assert ids["q1"] in mgr.list_collection("高考必刷")
    assert "高考必刷" in mgr.list_collections()


def test_collection_requires_premium(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.create_collection("夹子")
    with pytest.raises(NotPremiumError):
        mgr.add_to_collection("夹子", ids["q2"])  # q2 不是好题


def test_collection_dedup(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"])
    mgr.add_to_collection("夹子", ids["q1"])
    mgr.add_to_collection("夹子", ids["q1"])
    assert mgr.list_collection("夹子").count(ids["q1"]) == 1
