# apex-mistakes

Project Apex 的错题本系统。自动归集错题、分析错误原因、追踪掌握情况，确保错题不再错。

## 功能

- **自动归集** `collector`：做错的题自动进错题本（derived from attempts），高频错题标记，错误类型识别（概念/计算/思路/审题/陷阱），严重程度分级。
- **错题本管理** `MistakeBook`：筛选（错误类型/严重度/掌握度/高频）、分页、标注错误类型/严重度/备注、移除/恢复。
- **掌握追踪** `mastery`：连续正确计数 → 未掌握/初步/基本/完全掌握（红橙黄绿），完全掌握可自动移除。
- **错题分析** `analysis`：统计、薄弱知识点 TOP10（错题数+正确率+建议）、高频错题 TOP10。
- **针对性练习** `practice`：随机/高频优先/最近优先/薄弱专项 4 种模式；记录练习结果更新掌握。

## 快速上手

```python
from apex_mistakes import MistakeBook, get_mistake_practice, get_weak_points, record_practice_result

book = MistakeBook(db)
for e in book.get_mistakes():
    print(e.question_id, e.mastery.value, e.wrong_count, e.error_types)

weak = get_weak_points(db, top=5)                      # 薄弱知识点 + 建议
queue = get_mistake_practice(db, count=10, mode="high_frequency")
for qid in queue:
    record_practice_result(db, qid, is_correct=True, auto_remove_mastered=True)
```

## 测试

```bash
uv run pytest apex-mistakes/tests
```
