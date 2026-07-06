# apex-review-scheduler

Project Apex 的复习调度器。智能安排每日复习内容，平衡新题与复习，防止复习量爆炸。

## 功能

- **每日复习计划** `get_daily_plan`：到期题数、新题配额、预估耗时、按优先级排序的题目列表（超期 > 到期 > 新题）。
- **复习量控制** `ReviewLimits` / `apply_limits`：每日最大复习量、新题配额、超前窗口。
- **多种复习模式** `build_queue`：FSRS（算法调度）/ 自由 / 错题 / 随机 / 专项（按知识点/分类）。
- **复习提醒** `generate_reminders`：每日学习、连胜将断、超期复习、里程碑庆祝。

## 快速上手

```python
from apex_review_scheduler import get_daily_plan, build_queue, ReviewMode, ReviewLimits

plan = get_daily_plan(db, limits=ReviewLimits(max_reviews_per_day=100, new_per_day=20))
print(f"复习 {plan.due_count} 题 + 新题 {plan.new_count} 题，约 {plan.est_minutes} 分钟")
for qid in plan.ordered_ids:
    ...  # 按顺序复习

wrong_queue = build_queue(db, ReviewMode.WRONG, limit=10)   # 只刷错题
topic_queue = build_queue(db, ReviewMode.TOPIC, category="导数")
```

## 测试

```bash
uv run pytest apex-review-scheduler/tests
```
