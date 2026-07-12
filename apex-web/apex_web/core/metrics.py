"""学习画像：智力 / 专注力 / 自律 三指标。

全部基于真实做题数据的确定性统计（attempts / user_ability / daily_records / 连胜），
不调用任何 AI 模型——这类指标要的是可解释、可复现，而不是模型编造。

三个指标均为 0-100 分，数据不足时返回 score=None 并附带引导性提示。

算法口径（写在这里，改公式请同步更新）：

智力（≥10 次作答才计分）
    * IRT 能力值 θ（apex-adaptive 写入 user_ability 表）经 sigmoid 映射到 0-100；
    * 近 100 次作答的难度加权正确率（答对一道难题比答对十道送分题更能说明水平）；
    * 两者各占一半（无 θ 时全用加权正确率），再加近期进步趋势 ±5 分微调。

专注力（≥5 次作答才计分）
    * 会话切分：相邻作答间隔 ≤30 分钟视为同一次学习会话；
    * 深度 depth：平均每会话题数 / 12 封顶（一口气做 12 题以上视为满分深度）；
    * 稳定 stability：会话内前后半段正确率之差越小越稳（≥6 题的会话才参与）；
    * 节奏 rhythm：会话内单题用时的变异系数越小节奏越稳（有时长数据才参与，
      时长依赖前端上报 duration_seconds，历史数据缺失时该项权重自动让渡）。

自律（近 28 天有活动才计分）
    * 规律 regularity：28 天内活跃天数 / 20（每周学 5 天视为满分）；
    * 连胜 streak：当前连胜 / 7 封顶；
    * 目标 goal：活跃日中完成每日 XP 目标的比例（daily_records.is_goal_achieved）；
    * 复习 review：活跃日中做过复习的比例（daily_records.review_count）。
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

from apex_db import Database

from .util import safe_call

_SESSION_GAP_MINUTES = 30
_LEVELS = ((80, "优秀"), (65, "良好"), (45, "一般"), (0, "待提升"))


def _level(score: int) -> str:
    for threshold, name in _LEVELS:
        if score >= threshold:
            return name
    return "待提升"


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _parse_ts(raw: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except (TypeError, ValueError):
        return None


def _split_sessions(attempts: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """按时间间隔切分学习会话（attempts 需已按 created_at 升序）。"""
    sessions: list[list[dict[str, Any]]] = []
    gap = timedelta(minutes=_SESSION_GAP_MINUTES)
    for a in attempts:
        ts = a.get("_ts")
        if ts is None:
            continue
        if sessions and ts - sessions[-1][-1]["_ts"] <= gap:
            sessions[-1].append(a)
        else:
            sessions.append([a])
    return sessions


# ── 智力 ──────────────────────────────────────────────────────────


def _intelligence(db: Database, attempts: list[dict[str, Any]]) -> dict[str, Any]:
    if len(attempts) < 10:
        return {
            "score": None, "level": None, "components": {},
            "tip": f"再做 {10 - len(attempts)} 道题即可解锁智力评估",
        }

    recent = attempts[-100:]
    weight_sum = sum(float(a.get("difficulty") or 0.5) for a in recent)
    weighted_correct = sum(
        float(a.get("difficulty") or 0.5) for a in recent if a.get("is_correct")
    )
    wacc = weighted_correct / weight_sum if weight_sum else 0.0

    theta_row = safe_call(
        lambda: db.query_one("SELECT theta FROM user_ability ORDER BY id DESC LIMIT 1"), None
    )
    theta_score = None
    if theta_row is not None and theta_row.get("theta") is not None:
        theta_score = 100.0 / (1.0 + math.exp(-float(theta_row["theta"])))

    # 进步趋势：最近 30 题 vs 再往前 30 题的正确率之差
    bonus = 0.0
    if len(attempts) >= 60:
        last30 = attempts[-30:]
        prev30 = attempts[-60:-30]
        acc_last = sum(1 for a in last30 if a.get("is_correct")) / 30
        acc_prev = sum(1 for a in prev30 if a.get("is_correct")) / 30
        bonus = _clamp((acc_last - acc_prev) * 25, -5, 5)

    base = (0.5 * theta_score + 0.5 * wacc * 100) if theta_score is not None else wacc * 100
    score = int(round(_clamp(base + bonus, 0, 100)))

    weakest = "难度加权正确率" if wacc * 100 <= (theta_score or 100) else "IRT 能力值"
    return {
        "score": score,
        "level": _level(score),
        "components": {
            "irt_theta_score": round(theta_score, 1) if theta_score is not None else None,
            "weighted_accuracy": round(wacc, 3),
            "trend_bonus": round(bonus, 1),
        },
        "tip": "多挑战高一档难度的题，正确率的含金量会直接推高这项分数"
        if score < 80 else f"保持住，当前短板是{weakest}",
    }


# ── 专注力 ────────────────────────────────────────────────────────


def _focus(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    if len(attempts) < 5:
        return {
            "score": None, "level": None, "components": {},
            "tip": "完成一次 5 题以上的连续练习即可解锁专注力评估",
        }

    sessions = _split_sessions(attempts)
    if not sessions:
        return {"score": None, "level": None, "components": {}, "tip": "暂无有效学习会话"}

    depth = _clamp(statistics.mean(len(s) for s in sessions) / 12)

    stabilities = []
    for s in sessions:
        if len(s) >= 6:
            half = len(s) // 2
            acc1 = sum(1 for a in s[:half] if a.get("is_correct")) / half
            acc2 = sum(1 for a in s[half:] if a.get("is_correct")) / (len(s) - half)
            stabilities.append(1 - abs(acc1 - acc2))
    stability = statistics.mean(stabilities) if stabilities else 0.7

    rhythms = []
    for s in sessions:
        durations = [int(a.get("duration_seconds") or 0) for a in s]
        durations = [d for d in durations if d > 0]
        if len(durations) >= 4 and statistics.mean(durations) > 0:
            cv = statistics.pstdev(durations) / statistics.mean(durations)
            rhythms.append(_clamp(1 - cv / 1.5))
    rhythm = statistics.mean(rhythms) if rhythms else None

    if rhythm is not None:
        raw = 0.45 * depth + 0.35 * stability + 0.20 * rhythm
    else:
        raw = 0.56 * depth + 0.44 * stability  # 无时长数据时按比例让渡节奏项权重
    score = int(round(raw * 100))

    parts = {"depth": depth, "stability": stability, "rhythm": rhythm if rhythm is not None else -1}
    weakest_key = min(parts, key=lambda k: parts[k] if parts[k] >= 0 else 2)
    tips = {
        "depth": "试着一次连续完成 10-12 题再休息，专注深度会明显提升",
        "stability": "会话后半段正确率下滑明显，感到疲劳时及时休息比硬撑更高效",
        "rhythm": "单题用时忽快忽慢，审题节奏尽量保持均匀",
    }
    return {
        "score": score,
        "level": _level(score),
        "components": {
            "session_count": len(sessions),
            "avg_questions_per_session": round(statistics.mean(len(s) for s in sessions), 1),
            "depth": round(depth, 3),
            "stability": round(stability, 3),
            "rhythm": round(rhythm, 3) if rhythm is not None else None,
        },
        "tip": tips[weakest_key] if score < 80 else "专注状态很好，继续保持",
    }


# ── 自律 ──────────────────────────────────────────────────────────


def _discipline(db: Database, attempts: list[dict[str, Any]]) -> dict[str, Any]:
    cutoff = (datetime.now() - timedelta(days=28)).strftime("%Y-%m-%d")
    active_days = {a["created_at"][:10] for a in attempts if (a.get("created_at") or "") >= cutoff}
    if not active_days:
        return {
            "score": None, "level": None, "components": {},
            "tip": "近 28 天还没有学习记录，今天做一道题就是自律的开始",
        }

    regularity = _clamp(len(active_days) / 20)

    streak = 0
    try:
        from apex_db.crud import gamify
        stats = gamify.get_stats(db)
        streak = int(getattr(stats, "current_streak", 0) or 0)
    except Exception:
        pass
    streak_part = _clamp(streak / 7)

    rows = safe_call(
        lambda: db.query_all(
            "SELECT date, is_goal_achieved, review_count FROM daily_records WHERE date >= ?",
            (cutoff,),
        ),
        [],
    )
    records = {r["date"]: r for r in rows}
    goal_days = sum(1 for d in active_days if int((records.get(d) or {}).get("is_goal_achieved") or 0))
    review_days = sum(1 for d in active_days if int((records.get(d) or {}).get("review_count") or 0) > 0)
    goal_part = goal_days / len(active_days)
    review_part = review_days / len(active_days)

    score = int(round(100 * (0.40 * regularity + 0.25 * streak_part + 0.20 * goal_part + 0.15 * review_part)))

    parts = {"regularity": regularity, "streak": streak_part, "goal": goal_part, "review": review_part}
    weakest_key = min(parts, key=parts.get)
    tips = {
        "regularity": "每周固定学习 5 天以上，规律比时长更重要",
        "streak": "连胜刚起步，先保住每天至少做一道题",
        "goal": "多完成几次每日 XP 目标，目标达成率还有提升空间",
        "review": "别只刷新题，到期的复习及时清掉才能形成长期记忆",
    }
    return {
        "score": score,
        "level": _level(score),
        "components": {
            "active_days_28d": len(active_days),
            "current_streak": streak,
            "goal_hit_ratio": round(goal_part, 3),
            "review_day_ratio": round(review_part, 3),
        },
        "tip": tips[weakest_key] if score < 80 else "自律状态非常好，坚持就是胜利",
    }


# ── 汇总入口 ──────────────────────────────────────────────────────


def cognitive_metrics(db: Database) -> dict[str, Any]:
    """计算学习画像三指标，供 GET /api/metrics/cognitive 使用。

    只取近 90 天、至多最近 10000 条作答：三指标口径本就偏近期
    （智力近 100 条、自律近 28 天），全表扫描随数据积累线性变慢。
    注意 LIMIT 要套在按时间倒序的子查询里取"最近的"1 万条，再升序供会话切分。
    """
    rows = safe_call(
        lambda: db.query_all(
            "SELECT * FROM ("
            "  SELECT a.is_correct, a.duration_seconds, a.created_at, q.difficulty "
            "  FROM attempts a JOIN questions q ON a.question_id = q.id "
            "  WHERE a.created_at >= datetime('now', '-90 days') "
            "  ORDER BY a.created_at DESC LIMIT 10000"
            ") ORDER BY created_at ASC"
        ),
        [],
    )
    attempts = []
    for r in rows:
        a = dict(r)
        a["_ts"] = _parse_ts(a.get("created_at") or "")
        attempts.append(a)

    # 本周做题量：前端"学习画像"卡片直接展示的事实统计（周一起算）
    week_start = (datetime.now() - timedelta(days=datetime.now().weekday())).strftime("%Y-%m-%d")
    weekly_questions = sum(1 for a in attempts if (a.get("created_at") or "") >= week_start)

    return {
        "intelligence": _intelligence(db, attempts),
        "focus": _focus(attempts),
        "discipline": _discipline(db, attempts),
        "weekly_questions": weekly_questions,
        "sample_size": len(attempts),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
