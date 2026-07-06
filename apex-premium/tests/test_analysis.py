"""好题深度分析与典藏库测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_premium import (
    AnalysisNotFoundError,
    PremiumManager,
    PremiumType,
    analyze_premium,
    get_analysis,
    get_premium_detail,
    get_premium_library,
    get_premium_stats,
    has_analysis,
)
from apex_premium.models import PremiumFilter


def test_local_analysis(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    analysis = analyze_premium(premium_db, ids["q1"])  # 无 client -> 本地
    assert analysis.source == "local"
    assert analysis.question_id == ids["q1"]
    # 用已有 2 种解法
    assert len(analysis.solutions) == 2
    assert analysis.optimal_solution  # q1 有最优解
    # 已持久化
    assert has_analysis(premium_db, ids["q1"]) is True


def test_ai_analysis(premium_db: Database, ai_client) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    client = ai_client({
        "background": "2023高考", "core_knowledge": ["导数运算", "单调性"],
        "solutions": [{"name": "求导", "content": "..."}],
        "optimal_solution": "求导最快", "approach": "先求导再讨论",
        "common_errors": ["忘记定义域"], "variants": ["改成含参"],
        "methodology": "导数应用三步法",
    })
    analysis = analyze_premium(premium_db, ids["q1"], client)
    assert analysis.source == "ai"
    assert "导数运算" in analysis.core_knowledge
    assert analysis.methodology == "导数应用三步法"


def test_ai_analysis_fallback(premium_db: Database, tmp_path) -> None:
    from apex_config import AppConfig
    from apex_deepseek import DeepSeekClient
    from apex_deepseek.exceptions import BudgetExceededError
    from apex_deepseek.transport import ScriptedTransport

    ids = premium_db._ids  # type: ignore[attr-defined]
    cfg = AppConfig(data_dir=tmp_path / "apex")
    client = DeepSeekClient(config=cfg, transport=ScriptedTransport([BudgetExceededError("超")]),
                            sleep_func=lambda _s: None)
    analysis = analyze_premium(premium_db, ids["q1"], client)
    assert analysis.source == "local"  # 回退


def test_get_analysis_missing(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    with pytest.raises(AnalysisNotFoundError):
        get_analysis(premium_db, ids["q1"])


def test_premium_library(premium_db: Database) -> None:
    mgr = PremiumManager(premium_db)
    mgr.auto_identify()
    lib = get_premium_library(premium_db)
    assert len(lib) == 2  # q1, q3
    # 按评分降序
    assert lib[0].rating >= lib[-1].rating


def test_library_filter_by_type(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], premium_type=PremiumType.CLASSIC)
    mgr.mark_premium(ids["q3"], premium_type=PremiumType.TECHNIQUE)
    classics = get_premium_library(premium_db, filter=PremiumFilter(premium_type=PremiumType.CLASSIC))
    assert len(classics) == 1
    assert classics[0].question_id == ids["q1"]


def test_library_filter_by_collection(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"])
    mgr.mark_premium(ids["q3"])
    mgr.add_to_collection("精选", ids["q1"])
    result = get_premium_library(premium_db, filter=PremiumFilter(collection="精选"))
    assert {e.question_id for e in result} == {ids["q1"]}


def test_premium_detail(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], rating=5, premium_type=PremiumType.CLASSIC)
    analyze_premium(premium_db, ids["q1"])
    detail = get_premium_detail(premium_db, ids["q1"])
    assert detail.entry.rating == 5
    assert detail.analysis is not None
    assert detail.entry.has_analysis is True


def test_detail_not_premium(premium_db: Database) -> None:
    from apex_premium import NotPremiumError

    ids = premium_db._ids  # type: ignore[attr-defined]
    with pytest.raises(NotPremiumError):
        get_premium_detail(premium_db, ids["q2"])


def test_premium_stats(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    mgr = PremiumManager(premium_db)
    mgr.mark_premium(ids["q1"], rating=5, premium_type=PremiumType.CLASSIC)
    mgr.mark_premium(ids["q3"], rating=4, premium_type=PremiumType.TECHNIQUE)
    analyze_premium(premium_db, ids["q1"])
    stats = get_premium_stats(premium_db)
    assert stats.total == 2
    assert stats.by_type["经典题"] == 1
    assert stats.analyzed_count == 1
    assert stats.avg_rating == 4.5
