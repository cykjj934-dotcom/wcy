# apex-fsrs

Project Apex 的 FSRS v5 记忆算法。基于三变量模型在遗忘临界点安排复习，效率比传统 SM-2 高 30%+。

## 核心算法

- **三变量模型**：难度 D、稳定性 S、可提取性 R。
- **遗忘曲线**（幂函数）：`R(t, S) = (1 + FACTOR·t/S)^DECAY`，DECAY=-0.5。
- **19 参数模型**：官方默认权重，支持个性化优化。
- **目标留存率**：默认 90%，可配置。
- **四级评分**：Again / Hard / Good / Easy。

## 功能

- **核心算法** `FSRS`：`review(card, rating)` 更新 D/S 并算下次间隔；`retrievability` / `interval_for_retention`。
- **复习调度** `ReviewScheduler`：与 apex-db 记忆状态表桥接，评分持久化、到期队列（超期优先）。
- **多维记忆追踪** `stats`：题目/知识点/解法/分类四维掌握度、记忆健康度、薄弱 TOP10、遗忘曲线、到期预测。
- **参数优化** `optimize`：基于复习序列的坐标下降，个性化遗忘曲线（纯 Python，无 torch）。

## 快速上手

```python
from apex_fsrs import FSRS, Rating, ReviewScheduler

fsrs = FSRS(request_retention=0.9)
card = fsrs.new_card()
r = fsrs.review(card, Rating.GOOD)
print(r.interval_days, r.card.stability, r.card.difficulty)

# 与数据库联动
sched = ReviewScheduler(db)
sched.schedule_review(question_id=1, rating=Rating.GOOD)
for item in sched.get_due_items(limit=20):
    print(item.question_id, item.overdue_days, item.retrievability)
```

## 测试

```bash
uv run pytest apex-fsrs/tests
```
