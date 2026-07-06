---
name: apex-mistakes
description: Project Apex 错题本系统。自动归集做错的题、识别错误类型、追踪连续正确/掌握程度、分析薄弱知识点、生成针对性练习队列、记录练习结果。当任务涉及错题管理、薄弱点分析或错题强化练习时使用。
---

# apex-mistakes

## 何时使用

- 查看/筛选错题本，标注错误类型与备注
- 追踪错题掌握程度（连续正确次数）
- 分析薄弱知识点、高频错题
- 生成错题针对性练习并记录结果

## 核心 API

| 名称 | 说明 |
|------|------|
| `MistakeBook(db).get_mistakes / build_entry / count` | 错题列表/详情 |
| `MistakeBook.mark_error_type / set_severity / add_note / remove / auto_remove_mastered` | 标注/移除 |
| `mistake_stats(db)` / `get_weak_points(db)` / `high_frequency_mistakes(db)` | 分析 |
| `get_mistake_practice(db, mode=...)` / `record_practice_result(db, qid, is_correct=...)` | 练习 |
| `question_mastery(db, qid)` / `consecutive_correct(db, qid)` | 掌握追踪 |

## 约束

- 错题本是 attempts 的派生视图；移除/备注/类型覆盖存于 system_config，不改 schema。
- 掌握程度按连续正确：0 未掌握 / 1-2 初步 / 3-4 基本 / ≥5 完全；高频错题阈值 = 错 3 次。
- `record_practice_result` 会写入一条作答记录（review_type=重学），从而更新掌握。
