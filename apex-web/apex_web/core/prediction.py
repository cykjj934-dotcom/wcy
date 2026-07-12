"""高考分数预测（纯统计，无 AI）。

口径（对学生完全公开，UI 原样展示）：
  * 能力估计：近 90 天作答记录按难度星级分桶，Laplace 平滑正确率
    p(star) = (correct + 1) / (total + 2)。
  * 卷面映射：新高考结构（8 单选 + 3 多选 + 3 填空 + 5 解答 = 150 分），
    每节期望得分 = Σ 题分 × 该节难度带的平均正确率。
  * 整卷校准：若做过整卷（模拟/真题），用最近 3 卷平均得分率与模型各占一半
    混合——整卷成绩包含时间压力与综合状态，比单题统计更接近真实。
  * 多选漏选的部分分不计入（预测偏保守）。

样本越少置信越低：sample < 30 → low（±15 分），< 120 → medium（±10），否则 high（±6）。
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

from apex_db import Database

from .exam_papers import GAOKAO_STRUCTURE, GAOKAO_TOTAL_SCORE, get_exam_history
from .util import safe_call

_WINDOW_DAYS = 90


def _star_accuracy(db: Database) -> tuple[dict[int, dict[str, float]], int]:
    """近 N 天按星级的平滑正确率。返回 ({star: {acc, total}}, 总样本数)。"""
    since = (_dt.datetime.now() - _dt.timedelta(days=_WINDOW_DAYS)).isoformat(timespec="seconds")
    rows = safe_call(lambda: db.query_all(
        "SELECT q.difficulty AS d, a.is_correct AS ok "
        "FROM attempts a JOIN questions q ON q.id = a.question_id "
        "WHERE a.created_at >= ?", (since,)), [])
    buckets: dict[int, list[int]] = {s: [] for s in range(1, 6)}
    for r in rows:
        star = max(1, min(5, round(float(r["d"] or 0.5) * 5)))
        buckets[star].append(int(r["ok"] or 0))
    out: dict[int, dict[str, float]] = {}
    for star, oks in buckets.items():
        total = len(oks)
        correct = sum(oks)
        out[star] = {
            "acc": (correct + 1) / (total + 2),  # Laplace 平滑
            "total": total,
        }
    return out, len(rows)


def _band_accuracy(star_acc: dict[int, dict[str, float]], diff_range: tuple[int, int]) -> float:
    """难度带内按样本量加权的正确率；带内全无样本时用全体平滑均值。"""
    lo, hi = diff_range
    stars = [s for s in range(lo, hi + 1) if s in star_acc]
    weights = [max(1, star_acc[s]["total"]) for s in stars]
    if not stars:
        return 0.5
    return sum(star_acc[s]["acc"] * w for s, w in zip(stars, weights)) / sum(weights)


def gaokao_prediction(db: Database) -> dict[str, Any]:
    star_acc, sample = _star_accuracy(db)

    per_section = []
    model_score = 0.0
    for spec in GAOKAO_STRUCTURE:
        scores = spec.get("scores") or [spec["score_each"]] * spec["count"]
        possible = float(sum(scores))
        acc = _band_accuracy(star_acc, spec["diff_range"])
        expected = round(possible * acc, 1)
        model_score += expected
        band_total = sum(
            star_acc.get(s, {}).get("total", 0)
            for s in range(spec["diff_range"][0], spec["diff_range"][1] + 1))
        per_section.append({
            "section": spec["section"],
            "possible": possible,
            "expected": expected,
            "accuracy_used": round(acc, 3),
            "sample": int(band_total),
        })

    # 整卷历史校准（最近 3 卷得分率）
    history = get_exam_history(db, limit=10)
    full_paper_pcts = [
        float(h["percentage"]) for h in history
        if h.get("total_possible") and float(h["total_possible"]) >= 100
    ][:3]
    exam_based = (
        round(sum(full_paper_pcts) / len(full_paper_pcts) / 100 * GAOKAO_TOTAL_SCORE, 1)
        if full_paper_pcts else None
    )

    if exam_based is not None:
        predicted = round(0.5 * model_score + 0.5 * exam_based, 1)
    else:
        predicted = round(model_score, 1)
    predicted = max(0.0, min(float(GAOKAO_TOTAL_SCORE), predicted))

    if sample < 30:
        confidence, margin = "low", 15
    elif sample < 120:
        confidence, margin = "medium", 10
    else:
        confidence, margin = "high", 6

    return {
        "predicted_score": predicted,
        "total_score": GAOKAO_TOTAL_SCORE,
        "range_low": max(0, round(predicted - margin)),
        "range_high": min(GAOKAO_TOTAL_SCORE, round(predicted + margin)),
        "confidence": confidence,
        "sample_size": sample,
        "window_days": _WINDOW_DAYS,
        "model_score": round(model_score, 1),
        "exam_based_score": exam_based,
        "exam_count_used": len(full_paper_pcts),
        "per_section": per_section,
        "method": (
            f"近 {_WINDOW_DAYS} 天 {sample} 次作答按难度分桶的平滑正确率 × 新高考卷面结构"
            + (f"，并与最近 {len(full_paper_pcts)} 次整卷得分率对半混合" if full_paper_pcts else "")
            + "。多选漏选的部分分未计入，预测偏保守。"
        ),
    }
