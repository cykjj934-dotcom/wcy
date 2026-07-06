---
name: apex-fsrs
description: Project Apex FSRS v5 间隔重复记忆算法。计算记忆的难度/稳定性/可提取性、答题后更新记忆状态并算下次复习时间、生成到期复习队列、多维度掌握度分析、个性化参数优化。当任务涉及间隔复习、记忆调度、遗忘预测或掌握度分析时使用。
---

# apex-fsrs

## 何时使用

- 答题后更新记忆状态、计算下次复习时间
- 获取到期复习队列（按超期程度排序）
- 分析知识点/分类/方法掌握度、记忆健康度、薄弱点
- 优化个性化 FSRS 参数

## 核心 API

| 名称 | 说明 |
|------|------|
| `FSRS().review(card, rating)` | 评分→更新 D/S→下次间隔 |
| `retrievability(t, S)` / `interval_for_retention(S, R*)` | 遗忘曲线 / 反解间隔 |
| `ReviewScheduler(db).schedule_review / get_due_items / count_due` | 调度（持久化） |
| `knowledge_mastery / category_mastery / method_mastery / weak_knowledge_top` | 多维掌握度 |
| `memory_health / forgetting_curve / due_forecast` | 健康度/曲线/预测 |
| `optimize(sequences)` / `build_sequences_from_db(db)` | 参数优化 |

## 约束

- 评分为 `Rating.AGAIN/HARD/GOOD/EASY`（1-4），或用 `Rating.from_score(0-3)`。
- 默认目标留存率 90%（来自 apex-config 的 fsrs_request_retention）。
- 调度状态持久化到 apex-db 的 `memory_states` 表（question_id 唯一）。
- 参数优化需足够样本（默认 ≥8 次非首复习），纯 Python 坐标下降。
