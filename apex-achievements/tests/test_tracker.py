"""成就追踪与解锁测试（精简版：12 个成就）。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, Question
from apex_achievements import ACHIEVEMENTS, AchievementTracker, Rarity


def test_seed_idempotent(db: Database) -> None:
    tracker = AchievementTracker(db)
    n1 = tracker.seed()
    assert n1 == len(ACHIEVEMENTS)
    n2 = tracker.seed()
    assert n2 == 0  # 幂等


def test_build_context(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    ctx = tracker.build_context(feynman_count=5)
    assert ctx["total_questions"] == 120
    assert ctx["total_correct"] == 110
    assert ctx["streak"] == 8
    assert ctx["total_xp"] == 1500
    assert ctx["feynman_count"] == 5  # 外部指标注入


def test_check_and_unlock(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    ctx = tracker.build_context()
    unlocked = tracker.check_and_unlock(ctx)
    names = {u.name for u in unlocked}
    # 120 题 -> 初学乍练 + 熟能生巧；连胜 8 -> 七日连斩；110 对 -> 百发百中；1500 XP -> 崭露头角
    assert "初学乍练" in names
    assert "七日连斩" in names
    assert "百发百中" in names
    assert "崭露头角" in names
    # 未达成的不解锁
    assert "千题之王" not in names


def test_unlock_persists_and_not_repeated(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    ctx = tracker.build_context()
    first = tracker.check_and_unlock(ctx)
    assert first  # 首次有解锁
    second = tracker.check_and_unlock(ctx)
    assert second == []  # 已解锁不再重复
    assert tracker.unlocked_count() == len(first)


def test_progress(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    ctx = tracker.build_context()
    progress = tracker.progress(ctx)
    assert len(progress) == len(ACHIEVEMENTS)
    q1000 = next(p for p in progress if p.key == "questions_1000")
    assert q1000.current == 120
    assert q1000.threshold == 1000
    assert 0 < q1000.progress < 1
    assert q1000.remaining == 880


def test_near_completion(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    ctx = tracker.build_context()
    near = tracker.near_completion(ctx, top=3)
    assert len(near) <= 3
    # 按进度降序且都未解锁未满
    assert all(not p.unlocked and p.progress < 1.0 for p in near)
    if len(near) >= 2:
        assert near[0].progress >= near[1].progress


def test_special_metric_via_extra(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    # 通过外部指标解锁"费曼实践者"（20 次）
    ctx = tracker.build_context(feynman_count=20)
    unlocked = tracker.check_and_unlock(ctx)
    assert any(u.key == "feynman_20" for u in unlocked)


def test_recent_unlocked(stats_db: Database) -> None:
    tracker = AchievementTracker(stats_db)
    tracker.seed()
    tracker.check_and_unlock(tracker.build_context())
    recent = tracker.recent_unlocked(limit=5)
    assert recent
    assert all(a.is_unlocked for a in recent)


def test_unlock_without_seed_auto_seeds(stats_db: Database) -> None:
    # 不先 seed，直接 check_and_unlock 也应能解锁（内部自动补 seed）
    tracker = AchievementTracker(stats_db)
    unlocked = tracker.check_and_unlock(tracker.build_context())
    assert unlocked
