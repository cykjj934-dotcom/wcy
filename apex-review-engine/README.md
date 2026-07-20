# apex-review-engine

Project Apex 第7批 · 模块 28 —— **复盘引擎**（解题方法提炼与知识图谱）。

将零散错题梳理成系统化解题方法论。不只是统计数据，而是生成专属**个人避坑手册**，
结合三维动态知识图谱，精准定位知识短板、定向补齐。

## 设计原则

- **数据驱动**：基于真实做题数据，不是空泛建议
- **actionable**：每条建议都知道具体该做什么
- **可视化**：知识图谱直观展示掌握情况
- **周期性**：周/月/季度复盘，形成闭环

## 个人避坑手册（示例结构）

```
📖 第 12 周个人避坑手册
📊 本期概览：做题 42 · 正确率 73.8% · 费曼 3 次
🎯 高频错误 TOP 3
  1. 【概念错误】×3：典型场景=函数 · 根因=… · 避坑口诀="…" · 推荐 5 道
💡 方法论提炼：定义域优先原则 / 含参分类法 / 结果检验三步法
📈 掌握度变化：函数单调性 ↑ / 对数运算 ↓ ← 注意
🎯 下期重点：攻克对数定义域 / 巩固分类讨论
```

## 快速上手

```python
from apex_review_engine import generate_weekly_review, render_handbook_markdown

review = generate_weekly_review(db, client=client)   # client 可为 None → 本地兜底
print(render_handbook_markdown(review.handbook))
for p in review.weak_points:
    print(p.name, p.level, "推荐", p.recommended_question_ids)
```

薄弱点练习推送：

```python
from apex_review_engine import push_for_weak_points
for p in push_for_weak_points(db, top=5):
    print(p.knowledge_name, "推荐题目", p.recommended_question_ids)
```

知识图谱构建与可视化由 apex-graph（数据）+ 前端 D3（渲染）负责。

## 模块结构

| 文件 | 职责 |
|------|------|
| `weekly.py` / `monthly.py` / `quarterly.py` | 周/月/季度复盘编排 + 持久化 |
| `mistake_book.py` | 避坑手册生成与渲染 |
| `weak_point.py` | 薄弱点分析与推送（掌握度数据复用 apex-graph） |
| `methodology.py` | 本期方法论提炼 |
| `weak_point.py` | 薄弱点分析与推送 |
| `statistics.py` | 统计 + 快照 + 持久化 |
| `models.py` | 数据模型 + 周期工具 |

## 测试

```bash
uv run pytest apex-review-engine/tests
```
