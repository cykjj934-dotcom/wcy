---
name: apex-review-engine
description: Project Apex 复盘引擎。周/月/季度周期性复盘、个人避坑手册（高频错误+根因+避坑口诀+对应练习）、三维动态知识图谱、薄弱点自动推送、方法论提炼。当任务涉及学习复盘、错题总结、知识体系梳理、避坑手册、薄弱点分析时使用。
---

# apex-review-engine

## 何时使用

- 生成周/月/季度学习复盘
- 生成个人避坑手册（具体到「在 X 题型 N 次犯 Y 错」）
- 三维知识图谱可视化掌握情况
- 薄弱点分析并自动推送对应难度练习题
- 提炼本期解题方法论

## 核心 API

| 名称 | 说明 |
|------|------|
| `generate_weekly_review(db, reference_date=..., client=None)` | 周复盘 → `ReviewResult` |
| `generate_monthly_review(db, year, month, client=None)` | 月复盘（含趋势） |
| `generate_quarterly_review(db, year, quarter, client=None)` | 季度复盘（含完整性评估） |
| `generate_handbook(db, period, ...)` / `render_handbook_markdown` | 避坑手册 |
| `push_for_weak_points(db, top=5)` | 薄弱点练习推送 |
| `analyze_weak_points / recommend_path` | 薄弱点分析/学习路径 |
| `build_mastery_graph / render_graph_html / render_graph_mermaid` | 三维知识图谱 |
| `extract_period_methodology(db, period)` | 方法论提炼 |
| `get_weekly_history / get_monthly_history` | 复盘历史 |
| `submit_weekly_job / submit_monthly_job / submit_quarterly_job` | 异步执行 |

## 避坑手册结构

本期概览 → 高频错误 TOP（场景/根因/避坑口诀/推荐练习）→ 方法论提炼 →
掌握度变化（↑↓）→ 下期重点。

## 薄弱点推送规则

- 红色（掌握度 < 60%）：推 5 道基础题
- 黄色（60-80%）：推 3 道提高题
- 绿色（≥80%）：已掌握，不推

## 约束

- 数据驱动：基于真实 attempts/掌握度，不空泛建议；复盘本地优先，AI 增强根因/口诀/方法论。
- 复用：知识图谱用 apex-graph，薄弱点用 apex-mistakes，掌握度用 apex-fsrs/apex-graph，方法论用 apex-methodology，费曼次数用 apex-feynman。
- 复盘持久化到 `reviews` 表（weekly/monthly/quarterly）；掌握度快照与对比存 `system_config`（`review:snapshot:<type>`），不改 schema。
